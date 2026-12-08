import os, uuid, mimetypes
from pathlib import Path
from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash, jsonify, send_file, abort, make_response
from werkzeug.utils import secure_filename
from app import db
from app.models import Document, Chunk, Conversation, Message
from app.knowledge import ALLOWED_EXTENSIONS, extract_pages, chunk_pages, retrieve, answer_question, render_pdf_page

bp = Blueprint("main", __name__)

def process_document(doc):
    path = Path(current_app.config["UPLOAD_FOLDER"]) / doc.stored_name
    try:
        doc.status = "processing"; db.session.commit()
        pages = extract_pages(path)
        chunks = chunk_pages(pages)
        # Re-indexing replaces prior passages; all writes remain in one transaction.
        Chunk.query.filter_by(document_id=doc.id).delete(synchronize_session=False)
        for ordinal, item in enumerate(chunks):
            db.session.add(Chunk(document_id=doc.id, ordinal=ordinal, **item))
        doc.page_count = len(pages)
        doc.status = "indexed" if chunks else "empty"
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        doc = db.session.get(Document, doc.id)
        if doc:
            doc.status = "failed"; doc.error = str(exc)[:1000]; db.session.commit()

@bp.get("/")
def index():
    docs = Document.query.order_by(Document.created_at.desc()).all()
    total_chunks = Chunk.query.count()
    return render_template("index.html", documents=docs, total_chunks=total_chunks)

@bp.post("/documents")
def upload_document():
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Choose a document to upload.", "error"); return redirect(url_for("main.index"))
    safe_name = secure_filename(file.filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        flash("Unsupported format. Upload PDF, DOCX, TXT, Markdown, or CSV.", "error")
        return redirect(url_for("main.index"))
    raw = file.stream.read(current_app.config["MAX_CONTENT_LENGTH"] + 1)
    if len(raw) > current_app.config["MAX_CONTENT_LENGTH"]:
        flash("File exceeds the upload size limit.", "error"); return redirect(url_for("main.index"))
    if not raw:
        flash("The uploaded file is empty.", "error"); return redirect(url_for("main.index"))
    stored = f"{uuid.uuid4().hex}{suffix}"
    target = Path(current_app.config["UPLOAD_FOLDER"]) / stored
    target.write_bytes(raw)
    doc = Document(original_name=safe_name[:255], stored_name=stored,
                   mime_type=mimetypes.guess_type(safe_name)[0] or "application/octet-stream", status="queued")
    db.session.add(doc); db.session.commit()
    process_document(doc)
    flash(f"Document processed: {doc.status}.", "success" if doc.status in ("indexed","empty") else "error")
    return redirect(url_for("main.index"))

@bp.get("/documents/<int:document_id>")
def document_detail(document_id):
    doc = db.get_or_404(Document, document_id)
    requested_page = request.args.get("page", default=1, type=int) or 1
    initial_page = max(1, min(requested_page, max(1, doc.page_count or 1)))
    return render_template("document.html", document=doc, initial_page=initial_page)

@bp.post("/documents/<int:document_id>/reindex")
def reindex_document(document_id):
    doc = db.get_or_404(Document, document_id)
    process_document(doc)
    doc = db.session.get(Document, document_id)
    if doc and doc.status == "indexed":
        flash("Document re-indexed with the improved text extractor.", "success")
    else:
        flash(f"Re-indexing finished with status: {doc.status if doc else 'unknown'}.", "error")
    return redirect(url_for("main.document_detail", document_id=document_id))


@bp.get("/documents/<int:document_id>/source")
def document_source(document_id):
    doc = db.get_or_404(Document, document_id)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / doc.stored_name
    if not path.is_file(): abort(404)
    # Let browsers render PDFs and plain-text formats inline. Office formats
    # stay downloads because browsers do not preserve their native layout.
    suffix = Path(doc.original_name).suffix.lower()
    inline_types = {".pdf", ".txt", ".md", ".csv"}
    response = send_file(
        path,
        as_attachment=suffix not in inline_types,
        download_name=doc.original_name,
        mimetype=doc.mime_type,
    )
    if suffix in {".txt", ".md", ".csv"}:
        response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@bp.get("/documents/<int:document_id>/page/<int:page_number>.png")
def document_page_image(document_id, page_number):
    """Serve a rendered page to the first-party document reader UI."""
    doc = db.get_or_404(Document, document_id)
    if Path(doc.original_name).suffix.lower() != ".pdf":
        abort(404)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / doc.stored_name
    if not path.is_file():
        abort(404)
    try:
        scale = request.args.get("scale", default=1.25, type=float) or 1.25
        png = render_pdf_page(path, page_number, scale=scale)
    except IndexError:
        abort(404)
    except Exception:
        current_app.logger.exception("Unable to render PDF page %s for document %s", page_number, document_id)
        abort(500)
    response = make_response(png)
    response.headers["Content-Type"] = "image/png"
    response.headers["Content-Disposition"] = "inline"
    response.headers["Cache-Control"] = "private, max-age=300"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.post("/documents/<int:document_id>/delete")
def delete_document(document_id):
    doc = db.get_or_404(Document, document_id)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / doc.stored_name
    db.session.delete(doc); db.session.commit()
    try: path.unlink(missing_ok=True)
    except OSError: current_app.logger.exception("Unable to remove document file %s", path)
    flash("Document and indexed chunks deleted.", "success")
    return redirect(url_for("main.index"))

@bp.get("/ask")
def ask_page():
    conversations = Conversation.query.order_by(Conversation.created_at.desc()).limit(20).all()
    return render_template("ask.html", conversations=conversations)

@bp.post("/ask")
def ask():
    data = request.get_json(silent=True) or request.form
    query = (data.get("question") or "").strip()
    if not query or len(query) > 2000:
        return jsonify(error="Enter a question of up to 2,000 characters."), 400
    docs = Document.query.filter_by(status="indexed").all()
    hits = retrieve(query, docs)
    provider = current_app.config["ANSWER_PROVIDER"]
    try:
        response, citations = answer_question(query, hits, provider)
    except Exception as exc:
        current_app.logger.exception("Answer generation failed")
        return jsonify(error=f"Answer generation failed: {exc}"), 502
    for citation in citations:
        citation["url"] = url_for(
            "main.document_detail",
            document_id=citation["document_id"],
            page=citation.get("page") or 1,
            _anchor="reader",
        )
    conversation = Conversation(title=query[:200])
    db.session.add(conversation); db.session.flush()
    db.session.add(Message(conversation_id=conversation.id, role="user", content=query))
    db.session.add(Message(conversation_id=conversation.id, role="assistant", content=response))
    db.session.commit()
    return jsonify(answer=response, citations=citations, conversation_id=conversation.id,
                   provider=provider, evidence_found=bool(hits))

@bp.get("/conversations/<int:conversation_id>")
def conversation_detail(conversation_id):
    conversation = db.get_or_404(Conversation, conversation_id)
    return render_template("conversation.html", conversation=conversation)

@bp.get("/api/documents")
def api_documents():
    docs = Document.query.order_by(Document.created_at.desc()).all()
    return jsonify(documents=[{"id":d.id,"name":d.original_name,"status":d.status,
                               "pages":d.page_count,"chunks":len(d.chunks),"error":d.error} for d in docs])

@bp.get("/api/search")
def api_search():
    q = request.args.get("q","").strip()
    if not q: return jsonify(results=[])
    hits = retrieve(q, Document.query.filter_by(status="indexed").all(), limit=10)
    return jsonify(results=[{"document_id":d.id,"document":d.original_name,"page":c.page_number,
                             "content":c.content,"score":round(s,4)} for s,d,c in hits])

@bp.errorhandler(413)
def too_large(_):
    return jsonify(error="Upload exceeds configured size limit."), 413
