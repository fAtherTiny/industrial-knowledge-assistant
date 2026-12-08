# Security and deployment notes

- Use a long random `SECRET_KEY`; never commit `.env`.
- CSRF protection is enabled for state-changing browser routes. JSON `/ask` uses the CSRF token header in the supplied UI.
- Upload extension allowlisting, generated filenames, empty-file checks and maximum byte limits are implemented. Extension checks are not a full malware/content-type scan.
- Do not run with debug enabled or expose the Flask development server publicly.
- The application has no user authentication or authorization. Treat it as a single-user local tool and bind it to loopback unless a reverse proxy with authentication and network restrictions is configured.
- Download and deletion endpoints are not safe for untrusted multi-user exposure until authorization is added.
- Set secure cookies behind HTTPS (`COOKIE_SECURE=1`), terminate TLS at a trusted proxy, configure proxy/body limits, rotate keys, and back up database plus uploads.
- Hosted AI sends user questions and retrieved document passages to the configured provider. Review provider data terms and organizational policy first.
- Consider malware scanning, archive-bomb limits, file-signature checks, encrypted-at-rest storage and audit logging before enterprise deployment.
