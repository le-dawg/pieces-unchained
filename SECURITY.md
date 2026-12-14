# Security Policy

## Scope & Threat Model

`pieces-unchained` (`pieces_rest.py`) communicates strictly with the local [PiecesOS](https://pieces.app) daemon OpenAPI server on loopback (`http://127.0.0.1:39300..39333` unless explicitly overridden via `--url` or `PIECES_REST_URL`) and reads local OS artifacts in read-only mode.

### Security Guarantees

1. **Loopback Default Boundary**: Default discovery never scans non-loopback addresses. Override hosts only when intentionally targeting a trusted machine on a private VPN/ZeroTier mesh.
2. **Credential Redaction**: `get_user_persona` / `persona` automatically redacts sensitive cloud tokens (such as `descope.open_AI.api_key`) from stdout and TOON output.
3. **Read-Only File & SQLite Inspection**:
   - Browser history commands (`browser-activity`, `browser-lookup`) copy locked SQLite databases to a temporary snapshot before querying with `?mode=ro`, leaving active browser profiles untouched.
   - `pieces-unchained` never writes to or modifies `last_checked_in.dat`, Couchbase Lite internals, or `vector_db` files directly.
4. **No Cloud Exfiltration**: Q&A retrieval (`ask-memory`) uses local `/qgpt/relevance` + FTS hydration and never sends local memories to third-party inference APIs.

## Reporting a Vulnerability

If you discover a security issue (such as credential leakage in output, unsafe path handling, or unintended SQLite locking/mutation), please report it privately via **GitHub Private Vulnerability Reporting** (`Security -> Advisories -> Report a vulnerability`) rather than opening a public issue.
