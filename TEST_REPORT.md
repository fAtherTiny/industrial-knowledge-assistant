# Test and verification report

## Latest local verification

- `python -m pytest -q`: **23 passed** in the project virtual environment.
- `python -m compileall -q app`: **PASS**.
- `flask --app run.py db heads`: one head, `24922dba5988`.
- A temporary legacy database migration was previously tested with the team-workspace migration. The full upgrade/downgrade cycle for the current head has not been rerun in this verification.
- Docker image build was not run locally because the Docker CLI is unavailable. The new GitHub Actions workflow builds the image and exercises migration upgrade/downgrade paths; those remote CI checks have not run yet.

## Changes covered by this revision

- Replaced the PDF iframe/native-opener presentation with a website-controlled page reader. PDF pages are rendered to PNG by PyMuPDF and displayed inside the document detail page.
- Added previous/next page controls, a page number field, zoom controls, fit-to-width, and URL synchronization.
- Added a rendered-page route with page validation and bounded render scale.
- Added citation URLs that include the cited page and `#reader`, so clicking a source opens the correct page in the app.
- Added automated tests for PNG rendering, invalid page rejection, page deep links, and citation navigation.
- Added coverage for workspace access, revision approvals, quotas, document-processing errors, and answer-generation failures.

## Earlier review-environment record

- `python -m compileall -q /mnt/data/ika_review`: **PASS**.
- PyMuPDF smoke test created a two-page PDF, rendered page 2 to a PNG, reopened the PNG, checked page extraction, and verified an out-of-range page raises `IndexError`: **PASS**.
- ZIP integrity check: performed after packaging.
- Full pytest suite and live Flask route tests: **NOT RUN** because Flask and Flask-SQLAlchemy are not installed in this execution environment, and package network access is unavailable. The new route-level tests are included for execution in the project environment but are not claimed as passed.
- Headless Chromium interaction smoke test using a rendered Jinja template and generated PDF page images: **PASS** for initial page selection, previous/next navigation, page-state updates, zoom, and fit-to-width controls. This used mocked page-image responses rather than a live Flask server.
- Final visual inspection against a live Flask server: **NOT RUN** because the Flask runtime dependencies are unavailable here.

## Known limitations

- The PDF reader preserves visual appearance by rendering each page as an image. Text selection and in-page text search are not available in this reader; searchable text remains in the extracted-evidence section.
- Scanned PDF text still requires OCR for useful retrieval, even though its pages can be visually rendered.
- DOCX original layout is not rendered in-app; DOCX is available for download and extracted text review.
- The OpenAI provider still requires external credentials and network access.
