# pieces-unchained

> **Tired of losing access to your memory system? Unwilling to pay protection money? This is your solution.**

[![Agent Skills](https://img.shields.io/badge/Agent_Skills-v1.0-111827?style=for-the-badge)](https://agentskills.io)
[![Platforms](https://img.shields.io/badge/Platform-macOS_%7C_Windows-0A66C2?style=for-the-badge)](https://github.com/le-dawg/pieces-unchained)
[![Dependencies](https://img.shields.io/badge/Dependencies-Python_Stdlib_Only-22C55E?style=for-the-badge)](https://www.python.org)
[![MCP Parity](https://img.shields.io/badge/MCP_Parity-69%2F69_MECE-8B5CF6?style=for-the-badge)](./skills/pieces-unchained/references/mcp-to-rest-mece-matrix.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge)](./LICENSE)

**Zero-dependency drop-in replacement for the PiecesOS MCP server across macOS and Windows.** Talks straight to PiecesOS localhost OpenAPI REST (`127.0.0.1:39300..39333`) + safe native OS fallbacks — making the gated `/model_context_protocol/*/mcp` server obsolete whenever Pieces locks you behind `"Pieces OS Check-in Required"` or drops custom tags on `create_pieces_memory`.

---

## Why PiecesOS Locks Out Your Agents (and How This Fixes It)

| Operation | PiecesOS MCP (`pieces-mcp-server`) | `pieces-unchained` (`pieces_rest.py`) |
| :--- | :--- | :--- |
| Online check-in lapsed (>72h / firewall / offline token) | **Blocked on all 69 tools** (`Pieces OS Check-in Required`) | **Works (`HTTP 200`)** whenever local user session is cached (`MCP_GATED_REST_READY`) |
| Write a `WorkstreamSummary` with explicit tags (`project`, `release`) | **Impossible** (`create_pieces_memory` has no `tags` parameter) | **First-class `--tag` creation, `/tags/associate`, and bidirectional read-back check** |
| Fetch `hint` or `connector` snapshots | Hardcoded behind MCP | **Exact REST mappings** (`POST /hint/{id}`, `POST /connectors/batch/fetch`) |
| Search memory across workstream summaries & events | Errors cleanly only via MCP proxy | **Vector + FTS + temporal + QGPT relevance (`POST /materials/search/vector`, `/qgpt/relevance`)** |
| Read browser history, search files, compute time | Dead when MCP locks | **Offline-safe native Python fallbacks** (even when PiecesOS is stopped or `401`) |
| Token overhead in agent context | Verbose JSON schemas | **`--format toon`** strips OpenAPI noise cleanly |

**Strict Safety Guarantees:**
- Never modifies `last_checked_in.dat`, Couchbase Lite SQLite databases (`couchbase.cblite2`), or `vector_db/*.sqlite`.
- Never spoofs cloud OAuth tokens. If local PiecesOS has zero cached account (`HTTP 401 Unauthenticated`), `health` reports `SIGNED_OUT_401` honestly while offline `fs-*`, `browser-*`, and `time-*` commands remain functional.

---

## Quick Start

### Install the Agent Skill (Cross-Harness)

**Universal CLI (`npx skills`):**
```bash
npx skills add le-dawg/pieces-unchained -g
```

**Direct Clone — macOS / Linux:**
```bash
git clone https://github.com/le-dawg/pieces-unchained.git ~/.agents/skills/pieces-unchained-repo
ln -sfn ~/.agents/skills/pieces-unchained-repo/skills/pieces-unchained ~/.agents/skills/pieces-unchained
```

**Direct Clone — Windows (PowerShell):**
```powershell
git clone https://github.com/le-dawg/pieces-unchained.git "$env:USERPROFILE\.agents\skills\pieces-unchained-repo"
Copy-Item -Recurse -Force "$env:USERPROFILE\.agents\skills\pieces-unchained-repo\skills\pieces-unchained" "$env:USERPROFILE\.agents\skills\pieces-unchained"
```

---

## CLI Usage (`pieces_rest.py`)

Zero pip installs. Works anywhere Python `3.10+` exists (`python3` on macOS/Linux, `python` on Windows).

### 1. Diagnose Daemon, Auth & MCP Gate State
```bash
python3 skills/pieces-unchained/scripts/pieces_rest.py health
```
Returns one of four actionable states:
- `FULL` — REST and user token metadata healthy.
- `MCP_GATED_REST_READY` — MCP blocked by check-in gate while local REST read/write is open (`200`).
- `SIGNED_OUT_401` — No cached user in local PiecesOS (`HTTP 401`); REST writes unavailable until signed in once.
- `OFFLINE` — PiecesOS daemon not running on `39300..39333`; offline OS commands still run.

### 2. Archive a Memory with Explicit Tags, File Anchors & Websites
```bash
python3 skills/pieces-unchained/scripts/pieces_rest.py create-memory \
  --name "Project Release: my-project" \
  --description "Published v1.0 with automated REST verification." \
  --summary-file CHANGELOG.md \
  --tag project --tag release \
  --file ./README.md \
  --website https://github.com/le-dawg/pieces-unchained \
  --format toon
```
Pass `--dry-run` first to inspect every payload without writing.

### 3. Recall, Search & Hydrate
```bash
# List recent WorkstreamSummary UUIDs cleanly
python3 skills/pieces-unchained/scripts/pieces_rest.py identifiers --type WORKSTREAM_SUMMARIES --limit 25 --format toon

# Multi-modality FTS recall with batch hydration
python3 skills/pieces-unchained/scripts/pieces_rest.py search-memory --query "pieces-unchained" --sort relevance --format toon

# Cross-entity vector similarity search
python3 skills/pieces-unchained/scripts/pieces_rest.py search --entity workstream_summary --mode vector --query "macos installer"

# Local QGPT evidence gathering without cloud LLM lock-in
python3 skills/pieces-unchained/scripts/pieces_rest.py ask-memory --query "What did we ship yesterday?" --format toon
```

---

## Usage for AI Coding Agents

Load `pieces-unchained` automatically in Antigravity, Claude Code, Codex CLI, Cursor, Windsurf, Kiro, OpenCode, Cline, Kilo Code, or Hermes. Once installed globally, your agent knows to:
1. Run `health` to classify `MCP_GATED_REST_READY` vs `SIGNED_OUT_401` vs `OFFLINE`.
2. Route all 69 MCP operations directly through `scripts/pieces_rest.py` with `--format toon`.
3. Verify every `create-memory` + tag association bidirectionally on both `/workstream_summary/{id}` and `/tag/{tag_id}`.

Full 69-tool parity breakdown: [references/mcp-to-rest-mece-matrix.md](./skills/pieces-unchained/references/mcp-to-rest-mece-matrix.md)

---

## Development & Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Honest Caveats
- **Complete Sign-Out (`HTTP 401`):** If PiecesOS has zero cached user identity (e.g., never signed in or wiped app data), localhost REST rejects `/workstream_summaries/create` with `401`. Only local OS subcommands (`browser-*`, `fs-*`, `time-*`, `extract-temporal-range`) execute until one local sign-in occurs.
- **External Cloud Connectors:** Google Calendar event mutations (`get/create/patch/delete_gcal_event`) and Perplexity `web_search` inside the official MCP rely on remote OAuth / hosted APIs and intentionally fail closed (`exit 2`) with explicit guidance toward native Calendar or web search tools.

---

## License

[MIT](./LICENSE) — Copyright (c) 2026 [le-dawg](https://github.com/le-dawg)
