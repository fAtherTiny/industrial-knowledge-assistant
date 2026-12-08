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
flask --app run.py init-db
python run.py
```

Open http://127.0.0.1:5000. The default local extractive mode requires no API key. The application loads settings from `.env` when present; the `ANSWER_PROVIDER=deterministic` value from older configuration files is automatically mapped to the new extractive mode. SQLite is used by default.

### PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
flask --app run.py init-db
python run.py
```

## AI provider

Default `ANSWER_PROVIDER=extractive` ranks passages and returns a concise answer assembled from the most relevant source sentences with page citations. This local mode requires no API key and is not an LLM. To enable OpenAI hosted generation, set `ANSWER_PROVIDER=openai` and `OPENAI_API_KEY` in the process environment. Set `OPENAI_MODEL` optionally. This integration sends the question and retrieved excerpts to the provider; do not use it for confidential documents unless your organization's data policy permits it. The integration was not live-tested without credentials.

## Document processing

Uploads are processed synchronously during upload. This is suitable for a small local workspace, not a high-volume deployment. `MAX_UPLOAD_MB` defaults to 20. Supported extensions are PDF, DOCX, TXT, MD and CSV. Encrypted PDFs, image-only scanned PDFs, very large files, and malformed documents may fail or extract no text. OCR is not bundled; see `docs/ARCHITECTURE.md`.

## Database and migrations

For a clean demo database, `flask --app run.py init-db` creates tables. For migration-driven environments:

```bat
flask --app run.py db init
flask --app run.py db migrate -m "initial schema"
flask --app run.py db upgrade
```

The migration repository is initialized by Flask-Migrate at runtime; generated revision files should be committed after creating the initial migration. Existing databases should be backed up before applying schema changes.

## Tests

```bat
pip install -r requirements.txt
pytest -q
```

## Docker

```sh
docker compose up --build
```

The container listens on port 8000 and stores SQLite/uploads in the mounted `./data` directory. Change `SECRET_KEY`, set `COOKIE_SECURE=1` behind HTTPS, and use a production database before exposing it publicly. Do not expose the development server to the public internet.

## API

- `GET /health` — health status.
- `GET /api/documents` — indexed document metadata and status.
- `GET /api/search?q=...` — top lexical matches with document and page metadata.
- `POST /ask` — JSON `{ "question": "..." }`, returns answer, citations, provider and evidence flag.
- `POST /documents` — multipart form upload; browser form includes CSRF token.
- `GET /documents/<id>?page=N#reader` — document detail, opening the reader at page N.
- `GET /documents/<id>/page/<page>.png` — rendered PDF page image for the in-workspace reader.
- `GET /documents/<id>/source` — original file response for download or plain-text preview.
- `POST /documents/<id>/delete` — delete document and indexed chunks.

The application is designed for a single trusted local user. It does **not** implement multi-user authentication/authorization. Do not expose it to untrusted networks as-is.

## Security notes

Read `docs/SECURITY.md` before deployment. Configure a unique strong secret, HTTPS secure cookies, reverse-proxy limits, backups and access controls. Uploaded files are private only to the extent that the host machine and network are protected. The source-download route currently relies on the single-user local deployment assumption.

## Limitations

- Retrieval is keyword overlap, not a vector database or semantic embedding model. A configurable retrieval design is documented, but embeddings/reranking are not shipped as an active pipeline.
- No OCR engine is bundled.
- No asynchronous job queue; processing is synchronous and status is primarily visible after processing completes.
- No login/multi-user access control; intended for local trusted use.
- OpenAI integration requires credentials and network access and was not live-tested in this environment.
- Production deployment requires operational hardening and security review.


## Re-indexing existing files

If a PDF was indexed before the improved extractor was installed, open that document in the library and choose **Re-index extracted text**. This rebuilds the passage index from the saved original file. It does not delete the original upload. The document page renders each PDF page inside the website using PyMuPDF. The website owns the page-number field, previous/next navigation, zoom controls, and fit-to-width behavior. A source citation such as “page 12” opens `/documents/<id>?page=12#reader`, so the reader displays page 12 directly. This reader renders pages as images to preserve their original visual layout; text selection inside the page image is not supported. Extracted passages remain available as separate evidence cards. DOCX files must be downloaded to preserve their original Word layout.
