import pytest
from pathlib import Path
from app.knowledge import extract_pages, chunk_pages, retrieve, answer_question
from app.models import Document, Chunk
from app import db

def test_text_extraction_preserves_form_feed_pages(tmp_path):
    p = tmp_path / "manual.txt"
    p.write_text("Pump isolation: close valve A.\fRestart: verify pressure gauge.", encoding="utf-8")
    pages = extract_pages(p)
    assert pages == [(1, "Pump isolation: close valve A."), (2, "Restart: verify pressure gauge.")]
    chunks = chunk_pages(pages)
    assert [c["page_number"] for c in chunks] == [1, 2]

def test_retrieval_and_insufficient_evidence(app):
    with app.app_context():
        path = Path(app.config["UPLOAD_FOLDER"]) / "manual.txt"
        path.write_text("Before restart, verify pressure gauge reads zero.", encoding="utf-8")
        doc = Document(original_name="manual.txt", stored_name="manual.txt", status="indexed", page_count=1)
        db.session.add(doc); db.session.flush()
        for i, c in enumerate(chunk_pages(extract_pages(path))):
            db.session.add(Chunk(document_id=doc.id, ordinal=i, **c))
        db.session.commit()
        hits = retrieve("verify pressure gauge", [doc])
        assert hits and "pressure gauge" in hits[0][2].content
        answer, citations = answer_question("verify pressure gauge", hits)
        assert "[1]" in answer and citations[0]["page"] == 1
        empty_answer, empty_cites = answer_question("turbine coolant", [])
        assert "insufficient evidence" in empty_answer.lower()
        assert empty_cites == []

def test_chunking_overlap_and_hash():
    text = "A" * 1800
    chunks = chunk_pages([(7, text)], chunk_size=900, overlap=120)
    assert len(chunks) == 3
    assert chunks[0]["content"][-120:] == chunks[1]["content"][:120]
    assert all(len(c["content_hash"]) == 64 for c in chunks)


def test_pdf_text_cleanup_joins_line_wrapped_words():
    from app.knowledge import _clean_text
    cleaned = _clean_text("Python is a pow-\nershell-friendly language.\n\nIt supports lambdas.")
    assert "powershell-friendly" in cleaned
    assert "language.\n\nIt supports lambdas." in cleaned


def test_extractive_answer_selects_relevant_sentence(app):
    with app.app_context():
        doc = Document(id=99, original_name="python-guide.pdf", stored_name="guide.pdf", status="indexed")
        chunk = Chunk(id=101, document_id=99, ordinal=0, page_number=12,
                      content="Lambda functions are small anonymous functions in Python. Dictionaries store key-value pairs.",
                      content_hash="a" * 64)
        # Avoid a database relationship load: a minimal relationship-shaped object is enough for this test.
        doc.chunks = [chunk]
        hits = retrieve("What is a lambda function in Python?", [doc])
        answer, citations = answer_question("What is a lambda function in Python?", hits)
        assert "Lambda functions are small anonymous functions" in answer
        assert "Dictionaries store key-value pairs" not in answer
        assert citations and citations[0]["page"] == 12


def test_pdf_page_renderer_returns_png_and_rejects_invalid_page(tmp_path):
    import fitz
    from app.knowledge import render_pdf_page

    pdf_path = tmp_path / "reader-fixture.pdf"
    source = fitz.open()
    source.new_page(width=595, height=842).insert_text((72, 90), "First page")
    source.new_page(width=595, height=842).insert_text((72, 90), "Second page")
    source.save(pdf_path)
    source.close()

    png = render_pdf_page(pdf_path, 2, scale=1.5)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(IndexError):
        render_pdf_page(pdf_path, 3)
