# Security and deployment notes

- Use a long random `SECRET_KEY`; never commit `.env`.
- First-owner setup is available only while no users exist. It is restricted to loopback unless a `SETUP_TOKEN` is configured; Docker/reverse-proxy deployments must configure a long random setup token before first run.
- Passwords are stored as Werkzeug password hashes. Workspace routes check membership, and document, source, citation, API, and conversation lookups are scoped to the active workspace.
- Roles are `owner`, `reviewer`, and `member`. Owners invite users; owners and reviewers approve or reject revisions and delete documents. Invite URLs are bearer secrets, stored hashed, and expire after seven days.
- Only the current approved document revision is eligible for retrieval. Rejected and pending revisions remain out of assistant answers.
- Monthly question limits and document caps are enforced per workspace. Usage events record successful assistant questions; no payment collection or automatic subscription upgrades are enabled.
- CSRF protection is enabled for state-changing browser routes. JSON `/ask` uses the CSRF token header in the supplied UI.
- Upload extension allowlisting, generated filenames, empty-file checks and maximum byte limits are implemented. Extension checks are not a full malware/content-type scan.
- Do not run with debug enabled or expose the Flask development server publicly.
- Docker Compose binds to loopback by default. The project `.dockerignore` excludes local databases, uploaded documents, virtual environments, and `.env` files from image build contexts; the Compose data volume remains local persistent storage.
- Set secure cookies behind HTTPS (`COOKIE_SECURE=1`), terminate TLS at a trusted proxy, configure proxy/body limits, rotate keys, and back up database plus uploads.
- Hosted AI sends user questions and retrieved document passages to the configured provider. Review provider data terms and organizational policy first.
- The MVP does not provide password reset, email verification/delivery, SSO, login rate limiting, payment processing, OCR, malware scanning, file-signature checks, encrypted-at-rest storage, or a full audit trail. Add and independently review these controls before real commercial or safety-critical deployment.
- The workspace model is an initial SaaS foundation, not a compliance certification. Perform a threat model, authorization review, migration/restore testing, and independent penetration testing before onboarding real industrial customers.
