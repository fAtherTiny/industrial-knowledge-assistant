from pathlib import Path
from app import db
from app.models import Document, Chunk

def test_home_and_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/health").json["status"] == "ok"
    assert client.get("/api/documents").json == {"documents": []}

def test_upload_search_detail_delete(client, app):
    response = client.post("/documents", data={"file": ( __import__("io").BytesIO(
        b"Lockout procedure: isolate power before opening panel."), "lockout.txt")},
        content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"lockout.txt" in response.data
    with app.app_context():
        doc = Document.query.filter_by(original_name="lockout.txt").first()
        assert doc.status == "indexed" and len(doc.chunks) == 1
        doc_id = doc.id
        original_chunk_count = len(doc.chunks)
    source_preview = client.get(f"/documents/{doc_id}/source")
    assert source_preview.status_code == 200
    assert source_preview.headers.get("Content-Disposition", "").startswith("inline")
    assert b"Lockout procedure" in source_preview.data
    reindex = client.post(f"/documents/{doc_id}/reindex", follow_redirects=True)
    assert reindex.status_code == 200
    assert b"re-indexed with the improved text extractor" in reindex.data
    with app.app_context():
        doc = db.session.get(Document, doc_id)
        assert doc.status == "indexed"
        assert len(doc.chunks) == original_chunk_count
        assert [chunk.ordinal for chunk in doc.chunks] == list(range(original_chunk_count))
    result = client.get("/api/search?q=isolate+power")
    assert result.status_code == 200 and result.json["results"]
    answer = client.post("/ask", json={"question":"How should power be handled?"})
    assert answer.status_code == 200
    assert "isolate power" in answer.json["answer"].lower()
    assert answer.json["citations"][0]["document"] == "lockout.txt"
    assert client.get(f"/documents/{doc_id}").status_code == 200
    assert client.post(f"/documents/{doc_id}/delete", follow_redirects=True).status_code == 200
    assert client.get("/api/documents").json["documents"] == []

def test_reject_unsupported_upload(client):
    response = client.post("/documents", data={"file": (__import__("io").BytesIO(b"hello"), "thing.exe")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Unsupported format" in response.data


def test_pdf_reader_renders_pages_and_citations_deep_link(client, app):
    import io
    import fitz

    pdf = fitz.open()
    pdf.new_page(width=595, height=842).insert_text((72, 90), "General safety introduction.")
    pdf.new_page(width=595, height=842).insert_text((72, 90), "Pump inspection requires verifying the pressure gauge before restart.")
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    buffer.seek(0)

    uploaded = client.post("/documents", data={"file": (buffer, "pump-manual.pdf")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert uploaded.status_code == 200
    with app.app_context():
        doc = Document.query.filter_by(original_name="pump-manual.pdf").first()
        assert doc is not None and doc.status == "indexed"
        doc_id = doc.id

    page = client.get(f"/documents/{doc_id}/page/2.png")
    assert page.status_code == 200
    assert page.mimetype == "image/png"
    assert page.data.startswith(b"\x89PNG\r\n\x1a\n")
    assert client.get(f"/documents/{doc_id}/page/99.png").status_code == 404

    detail = client.get(f"/documents/{doc_id}?page=2#reader")
    assert detail.status_code == 200
    assert b'value="2"' in detail.data
    assert f"/documents/{doc_id}/page/2.png".encode() in detail.data

    answer = client.post("/ask", json={"question": "What does pump inspection require?"})
    assert answer.status_code == 200
    assert answer.json["citations"]
    assert "page=2" in answer.json["citations"][0]["url"]
    assert answer.json["citations"][0]["url"].endswith("#reader")
