import mimetypes
import uuid
from pathlib import Path
from datetime import timezone

from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash, jsonify, send_file, abort, make_response
from flask_login import current_user
from sqlalchemy import func, or_
from werkzeug.utils import secure_filename
from app import db
from app.models import Document, Chunk, Conversation, Message, UsageEvent, Workspace, WorkspaceMember, utcnow
from app.knowledge import ALLOWED_EXTENSIONS, extract_pages, chunk_pages, retrieve, answer_question, render_pdf_page
from app.usage import release_question, reserve_question
from app.workspaces import current_membership, current_workspace

bp = Blueprint("main", __name__)


def _workspace():
    workspace = current_workspace()
    if not workspace:
        abort(403)
    return workspace


def _document(document_id):
    doc = db.session.get(Document, document_id)
    if not doc or doc.workspace_id != _workspace().id:
        abort(404)
    return doc


def _require_reviewer():
    membership = current_membership()
    if not membership or membership.role not in {"owner", "reviewer"}:
        abort(403)


def _monthly_question_count(workspace):
    month = utcnow().strftime("%Y-%m")
    return workspace.questions_used if workspace.questions_period == month else 0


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
        doc.error = None
        db.session.commit()
    except Exception:
        current_app.logger.exception("Document processing failed for document %s", doc.id)
        db.session.rollback()
        doc = db.session.get(Document, doc.id)
        if doc:
            doc.status = "failed"
            doc.error = "Document processing failed. Check application logs for details."
            db.session.commit()

@bp.get("/")
def index():
    workspace = _workspace()
    docs = (
        Document.query
        .filter(
            Document.workspace_id == workspace.id,
            or_(Document.is_current.is_(True), Document.approval_status == "pending"),
        )
        .order_by(Document.created_at.desc())
        .all()
    )
    total_chunks = (
        db.session.query(func.count(Chunk.id))
        .join(Document)
        .filter(
            Document.workspace_id == workspace.id,
            Document.is_current.is_(True),
            Document.approval_status == "approved",
        )
        .scalar()
    )
    return render_template(
        "index.html",
        documents=docs,
        total_chunks=total_chunks,
        monthly_questions=_monthly_question_count(workspace),
    )

@bp.post("/documents")
def upload_document():
    workspace = _workspace()
    document_count = (
        db.session.query(func.count(func.distinct(Document.family_id)))
        .filter_by(workspace_id=workspace.id)
        .scalar()
    )
    if workspace.document_limit > 0 and document_count >= workspace.document_limit:
        flash("This workspace has reached its document limit.", "error")
        return redirect(url_for("main.index"))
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
    doc = Document(
        workspace_id=workspace.id,
        original_name=safe_name[:255],
        stored_name=stored,
        mime_type=mimetypes.guess_type(safe_name)[0] or "application/octet-stream",
        status="queued",
        version_number=1,
        approval_status="pending",
        uploaded_by_id=current_user.id,
    )
    db.session.add(doc)
    db.session.flush()
    doc.family_id = doc.id
    db.session.commit()
    process_document(doc)
    flash(
        f"Document processed: {doc.status}. It is pending approval before it can be used for answers.",
        "success" if doc.status in ("indexed", "empty") else "error",
    )
    return redirect(url_for("main.index"))

@bp.get("/documents/<int:document_id>")
def document_detail(document_id):
    doc = _document(document_id)
    requested_page = request.args.get("page", default=1, type=int) or 1
    initial_page = max(1, min(requested_page, max(1, doc.page_count or 1)))
    revisions = (
        Document.query
        .filter_by(workspace_id=doc.workspace_id, family_id=doc.family_id)
        .order_by(Document.version_number.desc())
        .all()
    )
    return render_template(
        "document.html",
        document=doc,
        revisions=revisions,
        initial_page=initial_page,
    )

@bp.post("/documents/<int:document_id>/reindex")
def reindex_document(document_id):
    _require_reviewer()
    doc = _document(document_id)
    process_document(doc)
    doc = db.session.get(Document, document_id)
    if doc and doc.status == "indexed":
        flash("Document re-indexed with the improved text extractor.", "success")
    else:
        flash(f"Re-indexing finished with status: {doc.status if doc else 'unknown'}.", "error")
    return redirect(url_for("main.document_detail", document_id=document_id))


@bp.post("/documents/<int:document_id>/approve")
def approve_document(document_id):
    _require_reviewer()
    doc = _document(document_id)
    if doc.status != "indexed":
        flash("Only successfully indexed documents can be approved.", "error")
        return redirect(url_for("main.document_detail", document_id=document_id))
    Document.query.filter_by(
        workspace_id=doc.workspace_id,
        family_id=doc.family_id,
    ).update({Document.is_current: False}, synchronize_session="fetch")
    doc.is_current = True
    doc.approval_status = "approved"
    doc.approval_note = None
    doc.reviewed_by_id = current_user.id
    doc.reviewed_at = utcnow()
    db.session.commit()
    flash(f"Revision {doc.version_number} is now approved and current.", "success")
    return redirect(url_for("main.document_detail", document_id=document_id))


@bp.post("/documents/<int:document_id>/reject")
def reject_document(document_id):
    _require_reviewer()
    doc = _document(document_id)
    if doc.approval_status != "pending":
        flash("Only pending revisions can be rejected.", "error")
        return redirect(url_for("main.document_detail", document_id=document_id))
    doc.approval_status = "rejected"
    doc.approval_note = (request.form.get("approval_note") or "").strip()[:2000]
    doc.reviewed_by_id = current_user.id
    doc.reviewed_at = utcnow()
    db.session.commit()
    flash(f"Revision {doc.version_number} was rejected.", "success")
    return redirect(url_for("main.document_detail", document_id=document_id))


@bp.post("/documents/<int:document_id>/revisions")
def upload_revision(document_id):
    parent = _document(document_id)
    workspace = _workspace()
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Choose a revision file to upload.", "error")
        return redirect(url_for("main.document_detail", document_id=document_id))
    safe_name = secure_filename(file.filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        flash("Unsupported format. Upload PDF, DOCX, TXT, Markdown, or CSV.", "error")
        return redirect(url_for("main.document_detail", document_id=document_id))
    raw = file.stream.read(current_app.config["MAX_CONTENT_LENGTH"] + 1)
    if len(raw) > current_app.config["MAX_CONTENT_LENGTH"]:
        flash("File exceeds the upload size limit.", "error")
        return redirect(url_for("main.document_detail", document_id=document_id))
    if not raw:
        flash("The uploaded file is empty.", "error")
        return redirect(url_for("main.document_detail", document_id=document_id))

    latest_version = (
        db.session.query(func.max(Document.version_number))
        .filter_by(workspace_id=workspace.id, family_id=parent.family_id)
        .scalar()
        or parent.version_number
    )
    stored = f"{uuid.uuid4().hex}{suffix}"
    target = Path(current_app.config["UPLOAD_FOLDER"]) / stored
    target.write_bytes(raw)
    revision = Document(
        workspace_id=workspace.id,
        original_name=safe_name[:255],
        stored_name=stored,
        mime_type=mimetypes.guess_type(safe_name)[0] or "application/octet-stream",
        status="queued",
        version_number=latest_version + 1,
        family_id=parent.family_id,
        is_current=False,
        approval_status="pending",
        uploaded_by_id=current_user.id,
    )
    db.session.add(revision)
    db.session.commit()
    process_document(revision)
    if revision.status == "indexed":
        flash(f"Revision {revision.version_number} processed and awaiting review.", "success")
    elif revision.status == "empty":
        flash("Revision contains no extractable text and cannot be approved.", "error")
    else:
        flash("Revision processing failed. Check document details and application logs.", "error")
    return redirect(url_for("main.document_detail", document_id=revision.id))


@bp.get("/documents/<int:document_id>/source")
def document_source(document_id):
    doc = _document(document_id)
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
    doc = _document(document_id)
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
    _require_reviewer()
    doc = _document(document_id)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / doc.stored_name
    if doc.is_current:
        previous = (
            Document.query
            .filter(
                Document.workspace_id == doc.workspace_id,
                Document.family_id == doc.family_id,
                Document.id != doc.id,
                Document.approval_status == "approved",
            )
            .order_by(Document.version_number.desc())
            .first()
        )
        if previous:
            previous.is_current = True
    db.session.delete(doc)
    db.session.commit()
    try:
        path.unlink(missing_ok=True)
    except OSError:
        current_app.logger.exception("Unable to remove document file %s", path)
        flash("Document record and indexed passages were deleted, but the original file could not be removed. Check application logs.", "error")
    else:
        flash("Document and indexed passages deleted.", "success")
    return redirect(url_for("main.index"))


@bp.get("/workspace")
def workspace():
    membership = current_membership()
    if not membership:
        abort(403)
    workspace = membership.workspace
    members = (
        WorkspaceMember.query
        .filter_by(workspace_id=workspace.id)
        .order_by(WorkspaceMember.created_at)
        .all()
    )
    pending_count = Document.query.filter_by(
        workspace_id=workspace.id,
        approval_status="pending",
    ).count()
    document_count = (
        db.session.query(func.count(func.distinct(Document.family_id)))
        .filter_by(workspace_id=workspace.id)
        .scalar()
    )
    return render_template(
        "workspace.html",
        members=members,
        monthly_questions=_monthly_question_count(workspace),
        pending_count=pending_count,
        document_count=document_count,
    )

@bp.get("/ask")
def ask_page():
    workspace = _workspace()
    conversations = (
        Conversation.query
        .filter_by(workspace_id=workspace.id)
        .order_by(Conversation.created_at.desc())
        .limit(20)
        .all()
    )
    return render_template(
        "ask.html",
        conversations=conversations,
        monthly_questions=_monthly_question_count(workspace),
    )

@bp.post("/ask")
def ask():
    data = request.get_json(silent=True) or request.form
    query = (data.get("question") or "").strip()
    if not query or len(query) > 2000:
        return jsonify(error="Enter a question of up to 2,000 characters."), 400
    workspace = _workspace()
    reserved_month = reserve_question(workspace.id)
    if reserved_month is None:
        workspace = db.session.get(Workspace, workspace.id)
        return jsonify(
            error="This workspace has reached its monthly question limit.",
            used=_monthly_question_count(workspace),
            limit=workspace.question_limit,
        ), 429
    try:
        docs = Document.query.filter_by(
            workspace_id=workspace.id,
            status="indexed",
            is_current=True,
            approval_status="approved",
        ).all()
        hits = retrieve(query, docs)
        provider = current_app.config["ANSWER_PROVIDER"]
        response, citations = answer_question(query, hits, provider)
    except Exception:
        release_question(workspace.id, reserved_month)
        current_app.logger.exception("Answer generation failed")
        return jsonify(error="Answer generation failed. Check application logs for details."), 502
    for citation in citations:
        citation["url"] = url_for(
            "main.document_detail",
            document_id=citation["document_id"],
            page=citation.get("page") or 1,
            _anchor="reader",
        )
    conversation = Conversation(
        workspace_id=workspace.id,
        user_id=current_user.id,
        title=query[:200],
    )
    db.session.add(conversation)
    db.session.flush()
    db.session.add(Message(conversation_id=conversation.id, role="user", content=query))
    db.session.add(Message(conversation_id=conversation.id, role="assistant", content=response))
    db.session.add(UsageEvent(
        workspace_id=workspace.id,
        user_id=current_user.id,
        event_type="question",
        units=1,
    ))
    db.session.commit()
    return jsonify(answer=response, citations=citations, conversation_id=conversation.id,
                   provider=provider, evidence_found=bool(hits))

@bp.get("/conversations/<int:conversation_id>")
def conversation_detail(conversation_id):
    workspace = _workspace()
    conversation = Conversation.query.filter_by(
        id=conversation_id,
        workspace_id=workspace.id,
    ).first_or_404()
    return render_template("conversation.html", conversation=conversation)

@bp.get("/api/documents")
def api_documents():
    docs = (
        Document.query
        .filter_by(workspace_id=_workspace().id)
        .order_by(Document.created_at.desc())
        .all()
    )
    return jsonify(documents=[{
        "id": doc.id,
        "name": doc.original_name,
        "status": doc.status,
        "pages": doc.page_count,
        "chunks": len(doc.chunks),
        "version": doc.version_number,
        "approval_status": doc.approval_status,
        "error": doc.error,
    } for doc in docs])

@bp.get("/api/search")
def api_search():
    q = request.args.get("q","").strip()
    if not q: return jsonify(results=[])
    hits = retrieve(q, Document.query.filter_by(
        workspace_id=_workspace().id,
        status="indexed",
        is_current=True,
        approval_status="approved",
    ).all(), limit=10)
    return jsonify(results=[{"document_id":d.id,"document":d.original_name,"page":c.page_number,
                             "content":c.content,"score":round(s,4)} for s,d,c in hits])

@bp.errorhandler(413)
def too_large(_):
    return jsonify(error="Upload exceeds configured size limit."), 413
