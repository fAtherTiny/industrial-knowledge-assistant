# API Reference

## `GET /health`
Returns `{"status":"ok","service":"Industrial Knowledge Assistant"}`.

## `GET /api/documents`
Returns a `documents` array containing `id`, `name`, `status`, `pages`, `chunks`, and `error`.

## `GET /api/search?q=<terms>`
Returns `results` with document ID/name, page number, passage content and lexical score. Empty query returns an empty array.

## `POST /ask`
Accepts JSON `{"question":"..."}` or form data. Returns `answer`, `citations`, `conversation_id`, `provider`, and `evidence_found`. Invalid/empty questions return HTTP 400. Provider failures return HTTP 502.

Citation objects include `ref`, `document_id`, `document`, `page`, `chunk_id`, and `score`. These point to actual database records and retrieved passages; page numbers are one-based when extracted.

## Upload and document endpoints
`POST /documents` accepts multipart field `file` and is intended for the browser form (CSRF token required). `GET /documents/<id>` displays source passages. `GET /documents/<id>/source` downloads the original. `POST /documents/<id>/delete` removes the record and cascaded chunks and attempts to remove the stored file.
