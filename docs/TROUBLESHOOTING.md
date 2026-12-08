# Troubleshooting

**`flask` is not recognized:** activate the virtual environment, then use `python -m flask --app run.py init-db`.

**Database missing tables:** run `flask --app run.py init-db` for a new local database. For managed schema changes, use Flask-Migrate commands.

**PDF has no extracted text:** it may be scanned/image-only or encrypted. OCR is not bundled; create a searchable PDF or add an OCR adapter.

**Upload fails:** confirm the extension is PDF/DOCX/TXT/MD/CSV and file size is under `MAX_UPLOAD_MB`.

**No answer evidence:** retrieval is lexical. Try technical terms from the manual, check document status is `indexed`, and inspect the document's extracted passages.

**Hosted provider error:** verify `ANSWER_PROVIDER=openai`, `OPENAI_API_KEY`, model access and network connectivity. No key is required for deterministic mode.

**Port already in use:** set `PORT=5001` before starting the app.

**Windows path or permission errors:** extract the project into a writable folder and ensure the process can write to `data/documents`.
