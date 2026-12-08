# Architecture

## Request flow

Flask application factory (`app.create_app`) initializes SQLAlchemy, Flask-Migrate and CSRF protection. Routes accept uploads, validate extension and size, store files under generated UUID filenames, extract text and page metadata, chunk text, and persist searchable passages. Query flow performs transparent lexical scoring over indexed chunks and passes ranked evidence to an answer-provider abstraction.

## Components

- `app/models.py`: document, passage, conversation and message persistence.
- `app/knowledge.py`: extraction adapters, page-aware chunking, lexical retrieval and answer provider selection.
- `app/routes.py`: HTML workflows and JSON endpoints.
- `config.py`: environment-backed runtime settings.
- SQLite: local default. PostgreSQL can be configured using `DATABASE_URL` plus an appropriate DB driver.

## Retrieval design and extension points

Current retrieval tokenizes alphanumeric terms and ranks passages by query-term coverage plus a small passage-coverage term. It is deterministic and has no embedding model dependency. For larger corpora, add an embedding provider interface that persists model/version metadata and vectors in a vector store (for example pgvector or FAISS), fuse dense results with lexical results, then rerank candidate passages. Keep lexical retrieval as a fallback. Validate every generated citation against the actual retrieved chunk IDs, and retain original document/page provenance.

## Extraction

TXT/MD/CSV preserve form-feed page breaks where present. PDF uses `pypdf` and retains page indices (one-based); DOCX paragraphs are extracted into a single logical page because DOCX does not have stable pagination independent of rendering. Scanned PDFs require an OCR adapter such as Tesseract plus PDF rasterization, neither of which is bundled.

## Background jobs

Current processing is synchronous. For production throughput, move extraction and indexing into a bounded worker queue (e.g. RQ/Celery) with durable job state, retry policy, timeouts, and per-document idempotency. Keep uploads quarantined until validation completes.

## AI providers

The deterministic provider displays evidence without pretending it is generated. The optional OpenAI provider sends retrieved excerpts and the question to the configured chat-completions API. The provider is opt-in and needs credentials/network. Retrieval and evidence display remain available without it.
