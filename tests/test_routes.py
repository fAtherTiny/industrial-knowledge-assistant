import io
import logging
from pathlib import Path

from app import db
from app.models import Document, UsageEvent, User, Workspace, WorkspaceMember

def test_home_and_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/health").json["status"] == "ok"
    assert client.get("/api/documents").json == {"documents": []}

def test_upload_search_detail_delete(client, app):
    response = client.post("/documents", data={"file": (io.BytesIO(
        b"Lockout procedure: isolate power before opening panel."), "lockout.txt")},
        content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"lockout.txt" in response.data
    with app.app_context():
        doc = Document.query.filter_by(original_name="lockout.txt").first()
        assert doc.status == "indexed" and len(doc.chunks) == 1
        doc_id = doc.id
        stored_path = Path(app.config["UPLOAD_FOLDER"]) / doc.stored_name
        original_chunk_count = len(doc.chunks)
    library = client.get("/")
    assert library.status_code == 200
    assert b'id="status-filter"' in library.data
    assert b'aria-label="Delete lockout.txt revision' in library.data
    with app.app_context():
        doc = db.session.get(Document, doc_id)
        assert doc.approval_status == "pending"
    approved = client.post(f"/documents/{doc_id}/approve", follow_redirects=True)
    assert approved.status_code == 200
    assert b"now approved and current" in approved.data
    source_preview = client.get(f"/documents/{doc_id}/source")
    assert source_preview.status_code == 200
    assert source_preview.headers.get("Content-Disposition", "").startswith("inline")
    assert b"Lockout procedure" in source_preview.data
    source_preview.close()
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
    assert not stored_path.exists()
    assert client.get("/api/documents").json["documents"] == []

def test_reject_unsupported_upload(client):
    response = client.post("/documents", data={"file": (__import__("io").BytesIO(b"hello"), "thing.exe")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Unsupported format" in response.data


def test_pdf_reader_renders_pages_and_citations_deep_link(client, app):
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
    assert client.post(f"/documents/{doc_id}/approve").status_code == 302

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


def test_document_processing_failure_is_logged_and_shown_safely(client, app, monkeypatch, caplog):
    import app.routes as routes

    def fail_extraction(_path):
        raise RuntimeError("private parser detail")

    monkeypatch.setattr(routes, "extract_pages", fail_extraction)
    with caplog.at_level(logging.ERROR, logger="app.routes"):
        response = client.post("/documents", data={"file": (io.BytesIO(b"manual"), "manual.txt")},
                               content_type="multipart/form-data", follow_redirects=True)
    assert response.status_code == 200
    assert b"Document processing failed" in response.data
    assert b"private parser detail" not in response.data
    assert "private parser detail" in caplog.text
    with app.app_context():
        doc = Document.query.filter_by(original_name="manual.txt").first()
        assert doc.status == "failed"
        assert doc.error == "Document processing failed. Check application logs for details."

def test_failed_revision_is_reported_and_retry_clears_error(client, app, monkeypatch):
    import app.routes as routes

    client.post("/documents", data={"file": (io.BytesIO(b"Original procedure."), "original.txt")},
                content_type="multipart/form-data")
    with app.app_context():
        parent_id = Document.query.filter_by(original_name="original.txt").one().id

    def fail_extraction(_path):
        raise RuntimeError("private parser detail")

    monkeypatch.setattr(routes, "extract_pages", fail_extraction)
    response = client.post(
        f"/documents/{parent_id}/revisions",
        data={"file": (io.BytesIO(b"Updated procedure."), "revision.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Document processing failed" in response.data
    assert b"processed and awaiting review" not in response.data
    assert b"private parser detail" not in response.data
    with app.app_context():
        revision = Document.query.filter_by(original_name="revision.txt").one()
        revision_id = revision.id
        assert revision.status == "failed"

    monkeypatch.undo()
    retried = client.post(f"/documents/{revision_id}/reindex", follow_redirects=True)
    assert b"re-indexed" in retried.data
    with app.app_context():
        revision = db.session.get(Document, revision_id)
        assert revision.status == "indexed"
        assert revision.error is None

def test_empty_revision_reports_that_it_cannot_be_approved(client, app, monkeypatch):
    import app.routes as routes

    client.post("/documents", data={"file": (io.BytesIO(b"Original procedure."), "original.txt")},
                content_type="multipart/form-data")
    with app.app_context():
        parent_id = Document.query.filter_by(original_name="original.txt").one().id
    monkeypatch.setattr(routes, "extract_pages", lambda _path: [])
    response = client.post(
        f"/documents/{parent_id}/revisions",
        data={"file": (io.BytesIO(b"Not extractable."), "revision.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"no extractable text and cannot be approved" in response.data
    with app.app_context():
        revision = Document.query.filter_by(original_name="revision.txt").one()
        assert revision.status == "empty"


def test_state_changing_routes_require_csrf(client, app):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/documents", data={"file": (io.BytesIO(b"manual"), "manual.txt")},
                           content_type="multipart/form-data")
    assert response.status_code == 400


def test_anonymous_routes_require_login(anonymous_client):
    protected = anonymous_client.get("/")
    assert protected.status_code == 302
    assert "/login" in protected.headers["Location"]
    assert anonymous_client.post("/ask", json={"question": "How?"}).status_code == 401


def test_workspace_usage_dashboard_and_login_logout(client, app):
    workspace_page = client.get("/workspace")
    assert workspace_page.status_code == 200
    assert b"AI QUESTIONS THIS MONTH" in workspace_page.data
    assert b"INVITE TEAMMATE" in workspace_page.data
    with app.app_context():
        owner = User.query.one()
        assert owner.password_hash != "test-password-secure"
        assert owner.check_password("test-password-secure")

    assert client.post("/logout").status_code == 302
    assert client.get("/").status_code == 302
    signed_in = client.post("/login", data={
        "email": "OWNER@example.test",
        "password": "test-password-secure",
    })
    assert signed_in.status_code == 302
    assert client.get("/").status_code == 200


def test_remote_first_setup_requires_setup_token(anonymous_client, app):
    app.config["SETUP_TOKEN"] = "test-bootstrap-token"
    response = anonymous_client.post("/setup", environ_base={"REMOTE_ADDR": "192.0.2.10"}, data={
        "workspace_name": "Remote Workspace",
        "email": "owner@example.test",
        "password": "test-password-secure",
    })
    assert response.status_code == 403
    permitted = anonymous_client.post("/setup", environ_base={"REMOTE_ADDR": "192.0.2.10"}, data={
        "setup_token": "test-bootstrap-token",
        "workspace_name": "Remote Workspace",
        "email": "owner@example.test",
        "password": "test-password-secure",
    })
    assert permitted.status_code == 302


def test_invited_reviewer_joins_but_cannot_access_another_workspace(client, app):
    invited = client.post(
        "/workspace/invite",
        data={"email": "reviewer@example.test", "role": "reviewer"},
        follow_redirects=True,
    )
    assert invited.status_code == 200
    import re
    match = re.search(rb"/invites/([A-Za-z0-9_-]+)", invited.data)
    assert match
    token = match.group(1).decode("ascii")

    reviewer_client = app.test_client()
    accepted = reviewer_client.post(
        f"/invites/{token}",
        data={"password": "reviewer-password-secure"},
        follow_redirects=True,
    )
    assert accepted.status_code == 200
    assert b"You joined the workspace." in accepted.data

    with app.app_context():
        reviewer = User.query.filter_by(email="reviewer@example.test").one()
        reviewer_membership = WorkspaceMember.query.filter_by(user_id=reviewer.id).one()
        assert reviewer_membership.role == "reviewer"

        other_user = User(email="other@example.test")
        other_user.set_password("other-password-secure")
        other_workspace = Workspace(name="Separate Workspace")
        db.session.add_all([other_user, other_workspace])
        db.session.flush()
        db.session.add(WorkspaceMember(
            workspace_id=other_workspace.id,
            user_id=other_user.id,
            role="owner",
        ))
        other_document = Document(
            workspace_id=other_workspace.id,
            original_name="private.txt",
            stored_name="private.txt",
            status="indexed",
            approval_status="approved",
            family_id=999,
        )
        db.session.add(other_document)
        db.session.commit()
        private_document_id = other_document.id

    assert reviewer_client.get(f"/documents/{private_document_id}").status_code == 404


def test_revision_requires_approval_and_replaces_current_version(client, app):
    uploaded = client.post(
        "/documents",
        data={"file": (io.BytesIO(b"Inspect the original gasket before maintenance."), "pump.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert uploaded.status_code == 200
    with app.app_context():
        original = Document.query.filter_by(original_name="pump.txt").one()
        original_id = original.id
    assert client.post(f"/documents/{original_id}/approve").status_code == 302

    revision_response = client.post(
        f"/documents/{original_id}/revisions",
        data={"file": (io.BytesIO(b"Inspect the revised seal before maintenance."), "pump-revision.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert revision_response.status_code == 200
    with app.app_context():
        revision = Document.query.filter_by(original_name="pump-revision.txt").one()
        revision_id = revision.id
        assert revision.version_number == 2
        assert revision.approval_status == "pending"
        assert not revision.is_current

    assert client.post(f"/documents/{revision_id}/approve").status_code == 302
    with app.app_context():
        original = db.session.get(Document, original_id)
        revision = db.session.get(Document, revision_id)
        assert not original.is_current
        assert revision.is_current and revision.approval_status == "approved"
    answer = client.post("/ask", json={"question": "Which seal should maintenance inspect?"})
    assert answer.status_code == 200
    assert answer.json["citations"][0]["document"] == "pump-revision.txt"


def test_monthly_question_quota_is_enforced_and_recorded(client, app):
    with app.app_context():
        workspace = Workspace.query.one()
        workspace.question_limit = 1
        db.session.commit()

    first = client.post("/ask", json={"question": "What is in this workspace?"})
    second = client.post("/ask", json={"question": "Another question?"})
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json["used"] == 1
    with app.app_context():
        assert UsageEvent.query.filter_by(event_type="question", units=1).count() == 1


def test_document_limit_prevents_uploading_another_document(client, app):
    with app.app_context():
        workspace = Workspace.query.one()
        workspace.document_limit = 1
        db.session.commit()

    first = client.post(
        "/documents",
        data={"file": (io.BytesIO(b"First procedure."), "first.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    second = client.post(
        "/documents",
        data={"file": (io.BytesIO(b"Second procedure."), "second.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert first.status_code == second.status_code == 200
    assert b"reached its document limit" in second.data
    with app.app_context():
        assert Document.query.count() == 1


def test_member_cannot_approve_documents(client, app):
    invited = client.post(
        "/workspace/invite",
        data={"email": "member@example.test", "role": "member"},
        follow_redirects=True,
    )
    import re
    match = re.search(rb"/invites/([A-Za-z0-9_-]+)", invited.data)
    assert match
    member_client = app.test_client()
    accepted = member_client.post(
        f"/invites/{match.group(1).decode('ascii')}",
        data={"password": "member-password-secure"},
        follow_redirects=True,
    )
    assert accepted.status_code == 200

    uploaded = client.post(
        "/documents",
        data={"file": (io.BytesIO(b"Approval required."), "approval.txt")},
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 302
    with app.app_context():
        document_id = Document.query.filter_by(original_name="approval.txt").one().id
    assert member_client.post(f"/documents/{document_id}/approve").status_code == 403


def test_failed_answer_releases_reserved_quota(client, app, monkeypatch, caplog):
    import app.routes as routes

    with app.app_context():
        workspace = Workspace.query.one()
        workspace.question_limit = 1
        db.session.commit()

    def fail_answer(*_args):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(routes, "answer_question", fail_answer)
    failed = client.post("/ask", json={"question": "A first question?"})
    assert failed.status_code == 502
    assert "provider unavailable" not in failed.json["error"]
    assert "provider unavailable" in caplog.text
    monkeypatch.undo()
    retried = client.post("/ask", json={"question": "A retry after failure?"})
    assert retried.status_code == 200
    with app.app_context():
        workspace = Workspace.query.one()
        assert workspace.questions_used == 1
        assert UsageEvent.query.filter_by(event_type="question").count() == 1
