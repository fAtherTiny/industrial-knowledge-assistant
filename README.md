# Industrial Knowledge Assistant

A local-first Flask application for indexing technical documents, searching relevant passages, and asking questions with evidence references. This is an independent software product; it is not affiliated with any industrial company.

## What works

- Responsive dark technical workspace, document library, status and passage counts.
- Upload and extract PDF, DOCX, TXT, Markdown and CSV documents. PDF extraction prefers PyMuPDF for cleaner word spacing and page layout, with `pypdf` as a fallback; scanned/image-only PDFs still need OCR.
- Page-aware, paragraph-preserving passage chunking with SHA-256 content fingerprints and a re-index action for existing uploads.
- Transparent lexical retrieval, API search endpoint, and source references linking to real indexed document records and page numbers.
- Local extractive answer mode that selects relevant sentences from ranked evidence without requiring an API key; it is not an LLM and does not invent missing facts.
- Optional OpenAI-compatible hosted answer generation through `OPENAI_API_KEY`.
- Conversation history, an in-workspace PDF page renderer with website-controlled page navigation and zoom, citation links that open the exact referenced page, separate collapsible extracted-evidence passages, inline plain-text/Markdown/CSV previews, re-indexing with improved extraction, and deletion of source plus indexed passages. DOCX files remain downloads because browsers cannot natively preserve Word layout.
- Password-hashed accounts, isolated workspaces, owner/reviewer/member roles, expiring invite links, and workspace-scoped document and conversation access.
- Revision history with reviewer approval; only the current approved revision participates in search and answers.
- Monthly question quotas, workspace document caps, and a usage-event ledger. Limits are configured per workspace; payment collection and automatic upgrades are not implemented.
- CSRF protection for browser forms, upload size/extension controls, safe generated storage names, health endpoint, logging on answer errors.
- SQLite local database, Flask-Migrate support, Docker configuration and automated tests.

## Quick start (Windows CMD)

Install Python 3.10+ (3.11 recommended). From the extracted project folder:

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
flask --app run.py db upgrade
python run.py
```

Set a unique `SECRET_KEY` in `.env` for sessions that persist across restarts. On first run from localhost, open http://127.0.0.1:5003 and complete owner/workspace setup. The first owner claims existing local documents and conversations. The local development server uses port 5003 by default; set `PORT` to override it. The default local extractive mode requires no API key. The application loads settings from `.env` when present; the `ANSWER_PROVIDER=deterministic` value from older configuration files is automatically mapped to the new extractive mode. SQLite is used by default.

For non-loopback setup (including Docker), set a long random `SETUP_TOKEN` in `.env` and enter it during first-owner setup. The setup route is disabled after the first account is created.

### PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
flask --app run.py db upgrade
python run.py
```

## AI provider

Default `ANSWER_PROVIDER=extractive` ranks passages and returns a concise answer assembled from the most relevant source sentences with page citations. This local mode requires no API key and is not an LLM. To enable OpenAI hosted generation, set `ANSWER_PROVIDER=openai` and `OPENAI_API_KEY` in the process environment. Set `OPENAI_MODEL` optionally. This integration sends the question and retrieved excerpts to the provider; do not use it for confidential documents unless your organization's data policy permits it. The integration was not live-tested without credentials.

## Document processing

Uploads are processed synchronously during upload. This is suitable for a small local workspace, not a high-volume deployment. `MAX_UPLOAD_MB` defaults to 20. Supported extensions are PDF, DOCX, TXT, MD and CSV. Encrypted PDFs, image-only scanned PDFs, very large files, and malformed documents may fail or extract no text. OCR is not bundled; see `docs/ARCHITECTURE.md`.

## Database and migrations

Use the committed migration history for new and existing migration-managed databases:

```bat
flask --app run.py db upgrade
flask --app run.py db current
```

The repository already includes its Alembic environment and initial schema revision; do not run `db init` or generate another initial migration. For model changes, create a revision with `flask --app run.py db migrate -m "describe the schema change"`, review the generated migration, and commit it with the code. Back up existing databases before applying schema changes. A database previously created with `init-db` but missing `alembic_version` must be backed up and its schema checked before it is stamped as migration-managed.

## Tests

```bat
pip install -r requirements.txt
pytest -q
```

## Docker

```sh
docker compose up --build
```

The container listens on port 8000, binds to loopback by default, and stores SQLite/uploads in the mounted `./data` directory. Set unique `SECRET_KEY` and `SETUP_TOKEN` values in `.env`, set `COOKIE_SECURE=1` behind HTTPS, and use a production database before exposing it publicly. Docker startup applies migrations before launching Gunicorn.

## API

- `GET /health` — public health status.
- `GET /setup`, `GET/POST /login`, `POST /logout` — first-owner setup and account access.
- `GET /api/documents` — active-workspace document metadata and approval status (authentication required).
- `GET /api/search?q=...` — top lexical matches from current approved workspace revisions.
- `POST /ask` — JSON `{ "question": "..." }`; returns answer, citations, provider, and evidence flag, subject to the workspace monthly quota.
- `POST /documents` — upload a new document to the active workspace; it requires review before retrieval.
- `GET /documents/<id>?page=N#reader` — workspace-scoped document detail and reader.
- `POST /documents/<id>/revisions` — upload a revision for review.
- `POST /documents/<id>/approve` and `/reject` — reviewer/owner decisions.
- `GET /documents/<id>/page/<page>.png` — rendered PDF page image for the in-workspace reader.
- `GET /documents/<id>/source` — workspace-authorized original file response or preview.
- `POST /documents/<id>/delete` — reviewer/owner deletion of a revision and its indexed chunks.
- `GET /workspace`, `POST /workspace/invite` — member and usage view; owner-only invite generation.

All application pages and APIs except `/health`, login, first-run setup, and invite acceptance require authentication. Document and conversation access is scoped to the active workspace. Browser forms use CSRF protection. Do not treat this portfolio MVP as production-certified: it has no email delivery, email verification, password reset, SSO, payment processor, OCR, or formal compliance certification.

## Security notes

Read `docs/SECURITY.md` before deployment. Configure a unique strong secret, HTTPS secure cookies, reverse-proxy limits, backups and access controls. Uploaded files are private only to the extent that the host machine and network are protected. Invite links are bearer secrets; share them only with the intended teammate. Configure a setup token when running behind Docker or a reverse proxy.

## Limitations

- Retrieval is keyword overlap, not a vector database or semantic embedding model. A configurable retrieval design is documented, but embeddings/reranking are not shipped as an active pipeline.
- No OCR engine is bundled.
- No asynchronous job queue; processing is synchronous and status is primarily visible after processing completes.
- Email invitation delivery, email verification, password reset, SSO, and organization-wide identity management are not implemented.
- Subscription checkout, payment collection, automatic plan changes, AI credit top-ups, OCR, and OCR page metering are not implemented.
- OpenAI integration requires credentials and network access and was not live-tested in this environment.
- Production deployment still requires operational hardening, rate limiting, backup/restore drills, security review, and customer-policy validation.


## Re-indexing existing files

If a PDF was indexed before the improved extractor was installed, open that document in the library and choose **Re-index extracted text**. This rebuilds the passage index from the saved original file. It does not delete the original upload. The document page renders each PDF page inside the website using PyMuPDF. The website owns the page-number field, previous/next navigation, zoom controls, and fit-to-width behavior. A source citation such as “page 12” opens `/documents/<id>?page=12#reader`, so the reader displays page 12 directly. This reader renders pages as images to preserve their original visual layout; text selection inside the page image is not supported. Extracted passages remain available as separate evidence cards. DOCX files must be downloaded to preserve their original Word layout.
