---
name: pieces-unchained
description: Use when PiecesOS MCP tools fail auth or subscription checks, when writing, tagging, reading, or searching Pieces long-term memory (WorkstreamSummaries, WorkstreamEvents, Annotations, Tags) via localhost:39300 REST, or when diagnosing PiecesOS connectivity on macOS and Windows.
license: MIT
metadata:
  version: "1.0.0"
  platforms: macos,windows
  runtime: python3.10-stdlib
---

# `pieces-unchained`: Zero-Dependency PiecesOS REST Drop-In

100% MECE replacement for all 69 PiecesOS MCP tools built on PiecesOS localhost OpenAPI REST (`127.0.0.1:39300..39333`) and native OS utilities. Uses Python 3.10+ standard library only (`python3` on macOS/Linux, `python` on Windows).

## Safety & Invariants

- **Never touch internal storage or auth files:** Never modify `last_checked_in.dat` or write raw SQLite/Fleece bytes into `couchbase.cblite2/db.sqlite3` or `vector_db/*.sqlite`.
- **Never spoof or bypass `401` sign-out state:** If local PiecesOS has no signed-in user record and REST returns `HTTP 401 Unauthenticated`, report that state directly via `health` rather than forging tokens.
- **Verify writes bidirectionally:** Confirm created `WorkstreamSummary` UUIDs and tag associations by reading back both the summary (`tags.indices`) and tag (`summaries.indices`).

## Command Routing Matrix

| Intent | Command (`python3 scripts/pieces_rest.py ...`) | Reference |
| :--- | :--- | :--- |
| Diagnose port, auth & MCP gate | `health` | [auth-diagnostics-and-platforms.md](./references/auth-diagnostics-and-platforms.md) |
| Save tagged memory | `create-memory --name ... --description ... --summary ... --tag project` | [openapi-schemas-and-examples.md](./references/openapi-schemas-and-examples.md) |
| Recall work history / ask Q&A | `search-memory --query ...` / `ask-memory --query ...` | [mcp-to-rest-mece-matrix.md](./references/mcp-to-rest-mece-matrix.md) |
| List UUIDs (`material_identifiers`) | `identifiers --type WORKSTREAM_SUMMARIES --limit 100` | [mcp-to-rest-mece-matrix.md](./references/mcp-to-rest-mece-matrix.md) |
| Hydrate 1 or N records | `snapshot --entity tag --id <uuid>` / `batch-snapshot --entity workstream_summary --ids <u1> <u2>` | [openapi-schemas-and-examples.md](./references/openapi-schemas-and-examples.md) |
| Entity FTS / Vector search | `search --entity tag --mode fts --query <q>` | [mcp-to-rest-mece-matrix.md](./references/mcp-to-rest-mece-matrix.md) |
| Manage tags & graph links | `tag-create --text project` / `associate ...` | [openapi-schemas-and-examples.md](./references/openapi-schemas-and-examples.md) |
| Local OS fallbacks (offline-safe) | `browser-activity`, `browser-lookup`, `fs-search-paths`, `fs-search-text`, `fs-read-chunk`, `time-compute`, `extract-temporal-range` | [mcp-to-rest-mece-matrix.md](./references/mcp-to-rest-mece-matrix.md) |

## Core Runbooks

### 1. Preflight Health Check
Run `health` first. Auto-discovers PiecesOS across `39300..39333` (override via `--url` or `PIECES_REST_URL`):
```bash
python3 scripts/pieces_rest.py health --format json
```
- `MCP_GATED_REST_READY`: MCP tools fail check-in while REST returns `200` — proceed with `pieces_rest.py`.
- `FULL`: Both MCP and REST healthy — prefer `pieces_rest.py` for explicit tagging and `--format toon`.
- `SIGNED_OUT_401` / `OFFLINE`: Only local OS subcommands (`fs-*`, `browser-*`, `time-*`) run locally, or target a healthy remote host via `--url`.

### 2. Archive Tagged Project / Session Memory
```bash
python3 scripts/pieces_rest.py create-memory \
  --name "Project Release: my-tool" \
  --description "Shipped v1.0 with full REST tests." \
  --summary-file summary.md \
  --tag project --tag release --format toon
```
Add `--dry-run` to preview the `SeededWorkstreamSummary`, tag creation, and association requests without writing.

### 3. Two-Step Recall & Hydration
Use `--format toon` on lists and batches to minimize token footprint:
```bash
python3 scripts/pieces_rest.py identifiers --type WORKSTREAM_SUMMARIES --limit 25 --format toon
python3 scripts/pieces_rest.py search-memory --query "repack-mac" --sort relevance --format toon
```

## Common Pitfalls & Mitigations

| Pitfall / Anti-Pattern | Mitigation |
| :--- | :--- |
| Using `create_pieces_memory` MCP tool | Fails when cloud check-in lapses (`validate_subscription.dart`) and drops custom tags; use `create-memory --tag ...` instead |
| Treating empty recent `annotations` FTS as no data | Recent annotations (~7 days) lag in FTS indexing; `search-memory` falls back to `WORKSTREAM_SUMMARIES` + `workstream_events` |
| Sending bare `{"iterable": [...]}` to batch endpoints | Wrap IDs in collection keys (e.g. `workstreamSummaries`, `tags`, `workstreamEvents`); handled automatically by `batch-snapshot` |
| Dumping full DAG JSON into context | Pass `--format toon` to emit compact headered tables |

## Verification Checklist
- [ ] `pieces_rest.py health` reports `FULL` or `MCP_GATED_REST_READY`.
- [ ] `create-memory` returns HTTP `200`/`204` status summary plus read-back confirmation of `tags.indices` and `summaries.indices`.
- [ ] For remote hosts, confirm `--url` connectivity cleanly before archiving.
