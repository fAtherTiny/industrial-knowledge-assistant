# Requirements traceability

| Requirement | Implementation | Verification |
|---|---|---|
| Flask app factory/config | `app/__init__.py`, `config.py` | import/startup and route tests |
| Upload and validation | `app/routes.py` | `test_upload_search_detail_delete`, `test_reject_unsupported_upload` |
| PDF/DOCX/text extraction | `app/knowledge.py` | text extraction test; PDF/DOCX need fixture coverage |
| Page-aware chunking | `app/knowledge.py` | `test_text_extraction_preserves_form_feed_pages`, chunk test |
| Search/retrieval | `app/knowledge.py`, `/api/search` | retrieval and route tests |
| Evidence answer and citations | `answer_question`, `/ask` | deterministic retrieval and route tests |
| Insufficient evidence | `answer_question` | `test_retrieval_and_insufficient_evidence` |
| Document detail/delete | document routes and cascading relationship | route test |
| Conversation history | Conversation/Message models and routes | implemented; additional persistence test recommended |
| Health endpoint | `/health`, database connectivity probe | `test_home_and_health` |
| CSRF | Flask-WTF | browser form includes token; missing-token rejection test |
| Document processing failures | upload/index lifecycle | `test_document_processing_failure_is_logged_and_shown_safely` |
| Authentication and workspace access | `app/auth.py`, `app/workspaces.py`, workspace-scoped routes | login, roles and isolation route tests |
| Revision approvals and usage quotas | document review routes, `app/usage.py` | revision and quota route tests |
| Docker | `Dockerfile`, `docker-compose.yml`, `.dockerignore` | CI is configured to build the image; not run locally |
| Database migrations | committed Alembic history | temporary legacy upgrade previously tested; CI is configured to test clean upgrade/downgrade |
| Embeddings/vector retrieval | documented extension point only | not implemented in current release |
| OCR/background jobs | documented limitations | not implemented |
| In-workspace PDF reader | `app/knowledge.py:render_pdf_page`, `/documents/<id>/page/<page>.png`, `app/templates/document.html` | `test_pdf_page_renderer_returns_png_and_rejects_invalid_page`, `test_pdf_reader_renders_pages_and_citations_deep_link` |
| Citation deep links | `/ask`, `app/templates/ask.html`, document detail `page` query parameter | `test_pdf_reader_renders_pages_and_citations_deep_link` |
