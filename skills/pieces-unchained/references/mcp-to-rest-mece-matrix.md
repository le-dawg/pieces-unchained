# MECE Parity Matrix: 69 PiecesOS MCP Tools -> `pieces_rest.py`

All **69** tools exposed by PiecesOS `pieces-mcp-server` (`12.6.2`) are partitioned below into **10 mutually exclusive, collectively exhaustive (MECE)** domains (`1 + 15 + 15 + 13 + 6 + 4 + 4 + 2 + 3 + 6 = 69`). No tool is omitted and no tool appears in multiple domains.

---

## Domain 1: Identifier Enumeration (1 tool)

| # | MCP Tool | `pieces_rest.py` Subcommand | Primary Local REST / Fallback | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `material_identifiers` | `identifiers --type <MATERIAL_TYPE>` | `POST /materials/identifiers` -> fallback `GET /*/identifiers` or `GET /*?transferables=false` | Supports all 14 `material_type` enum values (`WORKSTREAM_SUMMARIES`, `WORKSTREAM_EVENTS`, `ANNOTATIONS`, `TAGS`, `ANCHORS`, `ANCHOR_POINTS`, `HINTS`, `PERSONS`, `WEBSITES`, `RANGES`, `CONVERSATIONS`, `CONVERSATION_MESSAGES`, `WORKSTREAM_PATTERN_ENGINE_SOURCES`, `WORKSTREAM_PATTERN_ENGINE_SOURCE_WINDOWS`). |

---

## Domain 2: Single Entity Snapshots (15 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Exact Local REST Route | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 2 | `anchor_snapshot` | `snapshot --entity anchor --id <ID>` | `GET /anchor/{anchor}?transferables=true` | File/directory anchor |
| 3 | `anchor_point_snapshot` | `snapshot --entity anchor_point --id <ID>` | `GET /anchor_point/{anchor_point}` | Concrete filesystem path entry |
| 4 | `annotation_snapshot` | `snapshot --entity annotation --id <ID>` | `GET /annotation/{annotation}` | `DESCRIPTION` / `SUMMARY` / profile text |
| 5 | `connector_snapshot` | `snapshot --entity connector --id <ID>` | `POST /connectors/batch/fetch` (`{"connectors": [id]}`) | `GET /connector/{id}` returns `404`; batch fetch works |
| 6 | `conversation_snapshot` | `snapshot --entity conversation --id <ID>` | `GET /conversation/{conversation}?transferables=true` | Chat conversation thread |
| 7 | `conversation_message_snapshot` | `snapshot --entity conversation_message --id <ID>` | `GET /message/{message}?transferables=true` | Individual message in a conversation |
| 8 | `hint_snapshot` | `snapshot --entity hint --id <ID>` | `POST /hint/{hint}` | **Verified:** `GET /hint/{id}` returns `404`; `POST /hint/{id}` returns `200` |
| 9 | `person_snapshot` | `snapshot --entity person --id <ID>` | `GET /person/{person}?transferables=true` | Person entity |
| 10 | `range_snapshot` | `snapshot --entity range --id <ID>` | `GET /range/{range}` | Temporal `between` timestamps |
| 11 | `tag_snapshot` | `snapshot --entity tag --id <ID>` | `GET /tag/{tag}?transferables=true` | Tag + reverse `summaries`/`annotations` indices |
| 12 | `website_snapshot` | `snapshot --entity website --id <ID>` | `GET /website/{website}?transferables=true` | Website URL + title |
| 13 | `workstream_event_snapshot` | `snapshot --entity workstream_event --id <ID>` | `GET /workstream_event/{workstream_event}?transferables=true` | LTM captured desktop event |
| 14 | `workstream_summary_snapshot` | `snapshot --entity workstream_summary --id <ID>` | `GET /workstream_summary/{workstream_summary}?transferables=true` | High-level Pieces memory summary |
| 15 | `wpe_source_snapshot` | `snapshot --entity wpe_source --id <ID>` | `GET /workstream_pattern_engine/source/{identified_workstream_pattern_engine_source}` | OCR/vision source window identity |
| 16 | `wpe_source_window_snapshot` | `snapshot --entity wpe_source_window --id <ID>` | `GET /workstream_pattern_engine/source_window/{workstream_pattern_engine_source_window}?transferables=true` | Window grouping of WPE events |

---

## Domain 3: Batch Entity Snapshots (15 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Exact Local REST Route & Request Key | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 17 | `anchors_batch_snapshot` | `batch-snapshot --entity anchor --ids ...` | `POST /anchors/batch/fetch` (`anchors`) | Bounded fallback via `ThreadPoolExecutor` |
| 18 | `anchor_points_batch_snapshot` | `batch-snapshot --entity anchor_point --ids ...` | `POST /anchor_points/batch/fetch` (`anchorPoints`) | Same |
| 19 | `annotations_batch_snapshot` | `batch-snapshot --entity annotation --ids ...` | `POST /annotations/batch/fetch` (`annotations`) | Same |
| 20 | `connectors_batch_snapshot` | `batch-snapshot --entity connector --ids ...` | `POST /connectors/batch/fetch` (`connectors`) | Same |
| 21 | `conversations_batch_snapshot` | `batch-snapshot --entity conversation --ids ...` | `POST /conversations/batch/fetch` (`conversations`) | Same |
| 22 | `conversation_messages_batch_snapshot` | `batch-snapshot --entity conversation_message --ids ...` | `POST /messages/batch/fetch` (`conversationMessages`) | Path uses `/messages/...`, key `conversationMessages` |
| 23 | `hints_batch_snapshot` | `batch-snapshot --entity hint --ids ...` | `POST /hints/batch/fetch` (`hints`) | Fallback uses `POST /hint/{id}` |
| 24 | `persons_batch_snapshot` | `batch-snapshot --entity person --ids ...` | `POST /persons/batch/fetch` (`persons`) | Same |
| 25 | `ranges_batch_snapshot` | `batch-snapshot --entity range --ids ...` | `POST /ranges/batch/fetch` (`ranges`) | Same |
| 26 | `tags_batch_snapshot` | `batch-snapshot --entity tag --ids ...` | `POST /tags/batch/fetch` (`tags`) | Same |
| 27 | `websites_batch_snapshot` | `batch-snapshot --entity website --ids ...` | `POST /websites/batch/fetch` (`websites`) | Same |
| 28 | `workstream_events_batch_snapshot` | `batch-snapshot --entity workstream_event --ids ...` | `POST /workstream_events/batch/fetch` (`workstreamEvents`) | Same |
| 29 | `workstream_summaries_batch_snapshot` | `batch-snapshot --entity workstream_summary --ids ...` | `POST /workstream_summaries/batch` (`workstreamSummaries`) | Note `/batch` without `/fetch` |
| 30 | `wpe_sources_batch_snapshot` | `batch-snapshot --entity wpe_source --ids ...` | `POST /workstream_pattern_engine/sources/batch/fetch` (`workstreamPatternEngineSources`) | Response key: `identifiedWorkstreamPatternEngineSources` |
| 31 | `wpe_source_windows_batch_snapshot` | `batch-snapshot --entity wpe_source_window --ids ...` | `POST /workstream_pattern_engine/source_windows/batch/fetch` (`workstreamPatternEngineSourceWindows`) | Response key: `workstreamPatternEngineSourceWindows` |

---

## Domain 4: Entity Full-Text Search (13 tools)

All routes accept `POST /<route>?transferables=true` with `{"engines": {"iterable": [{"query": "...", "full_text": {}}]}}` (and optional `"temporal"` block).

| # | MCP Tool | `pieces_rest.py` Subcommand | Exact Local REST Route | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 32 | `anchors_full_text_search` | `search --entity anchor --mode fts` | `POST /anchors/search?transferables=true` | File/directory anchor search |
| 33 | `annotations_full_text_search` | `search --entity annotation --mode fts` | `POST /annotations/search?transferables=true` | Notes & profile annotations |
| 34 | `connectors_full_text_search` | `search --entity connector --mode fts` | `POST /connectors/search?transferables=true` | Fallback local filter over `GET /connectors` if empty |
| 35 | `conversations_full_text_search` | `search --entity conversation --mode fts` | `POST /conversations/search?transferables=true` | Conversation titles & context |
| 36 | `conversation_messages_full_text_search` | `search --entity conversation_message --mode fts` | `POST /messages/search?transferables=true` | Message content |
| 37 | `hints_full_text_search` | `search --entity hint --mode fts` | `POST /hints/search?transferables=true` | Prompt & code hints |
| 38 | `persons_full_text_search` | `search --entity person --mode fts` | `POST /persons/search?transferables=true` | Names/handles |
| 39 | `tags_full_text_search` | `search --entity tag --mode fts` | `POST /tags/search?transferables=true` | Tag labels |
| 40 | `websites_full_text_search` | `search --entity website --mode fts` | `POST /websites/search?transferables=true` | URLs & page titles |
| 41 | `workstream_events_full_text_search` | `search --entity workstream_event --mode fts` | `POST /workstream_events/search?transferables=true` | LTM desktop capture events |
| 42 | `workstream_summaries_full_text_search` | `search --entity workstream_summary --mode fts` | `POST /workstream_summaries/search?transferables=true` | Primary episodic memory summaries |
| 43 | `wpe_sources_full_text_search` | `search --entity wpe_source --mode fts` | `POST /workstream_pattern_engine/sources/search?transferables=true` | Source app identifiers |
| 44 | `wpe_source_windows_full_text_search` | `search --entity wpe_source_window --mode fts` | `POST /workstream_pattern_engine/source_windows/search?transferables=true` | Window titles |

---

## Domain 5: Entity & Cross-Entity Vector Search (6 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Verified Local REST Route & Fallback Behavior | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 45 | `hints_vector_search` | `search --entity hint --mode vector` | `POST /hints/search?transferables=true` (`{"embeddings": {}}`) | Native `embeddings` engine |
| 46 | `materials_vector_search` | `search --entity materials --mode vector` | `POST /materials/search/vector` (`material_type`, `query`, `threshold`, `limit`) | **Verified:** `threshold` is required (default `0.35`) |
| 47 | `signals_vector_search` | `search --entity signals --mode vector` | `POST /signals/search` (`{"embeddings": {}}`) -> fallback `/search/neural_code` | Cross-modal signal search |
| 48 | `tags_vector_search` | `search --entity tag --mode vector` | `POST /tags/search?transferables=true` (`{"embeddings": {}}`) | Native `embeddings` engine |
| 49 | `workstream_events_vector_search` | `search --entity workstream_event --mode vector` | `POST /materials/search/vector` (`WORKSTREAM_EVENTS`) -> fallback `/qgpt/relevance` + `full_text` | `/workstream_events/search` rejects `"embeddings": {}` with HTTP `500`; handled automatically |
| 50 | `workstream_summaries_vector_search` | `search --entity workstream_summary --mode vector` | `POST /materials/search/vector` (`WORKSTREAM_SUMMARIES`) -> fallback `/qgpt/relevance` + `full_text` | `/workstream_summaries/search` rejects `"embeddings": {}` with HTTP `500`; `/materials/search/vector` returns ranked UUIDs cleanly |

---

## Domain 6: Memory Synthesis, Search & Creation (4 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Verified Local REST Pipeline | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 51 | `create_pieces_memory` | `create-memory` | `POST /connect` -> `GET /models` -> `POST /workstream_summaries/create` -> `GET /tags` + `POST /tags/create` -> `POST /workstream_summary/{id}/tags/associate/{tag_id}` -> anchors/websites -> bidirectional `GET` verification | Surpasses MCP `create_pieces_memory` by adding first-class `--tag`, `--file`, and `--url` linking + read-back verification. |
| 52 | `search_memory` | `search-memory` | Parallel FTS + temporal across `workstream_summaries`, `workstream_events`, `hints`, `annotations`, `tags`, `persons`, `websites` + batch hydration | Supports `--persons`, `--hints`, `--sources`, `--modalities`, `--created-from/--to`, `--sort recency\|relevance`, `--mode standard\|lean`. |
| 53 | `ask_memory` | `ask-memory` | `POST /qgpt/relevance` (`{"query", "options": {"database": true, "question": false}}`) + `search-memory` evidence hydration | Never relies on cloud LLM generation; returns ranked local evidence for the calling agent. |
| 54 | `ask_pieces_ltm` | `ask-memory --scope ltm` | Same + recent `WORKSTREAM_EVENTS` / `WORKSTREAM_SUMMARIES` temporal window | Alias scope prioritizing recent desktop LTM events and summaries. |

---

## Domain 7: Persona, Temporal Utilities & Web Search (4 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Implementation / Boundary | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 55 | `get_user_persona` | `persona` | `GET /user` + `GET /persons` + `GET /annotations` filtered to `HIERARCHICAL_PROFILE_SUMMARY` | Redacts `descope.open_AI.api_key` in output |
| 56 | `extract_temporal_range` | `extract-temporal-range` | Pure deterministic Python NL date-range parser relative to local/UTC reference time | Works even when PiecesOS is offline |
| 57 | `time_compute` | `time-compute` | Pure Python stdlib `datetime` + `zoneinfo` arithmetic (`now`, `add`, `diff`, `convert`) | Works even when PiecesOS is offline |
| 58 | `web_search` | `boundary-check web-search` (explicit non-zero boundary) | **Explicit Boundary:** Use the host agent's native `search_web` / `curl` tool | External cloud service (Perplexity proxy inside gated MCP) — never spoofed. |

---

## Domain 8: Browser Activity & Bookmarks (2 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Implementation | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 59 | `browser_activity` | `browser-activity` | Safe copy-then-read-only `sqlite3` over local Chrome, Brave, Edge, Firefox, and Safari history DBs (`macOS` + `Windows`) | Works offline and handles locked DB files cleanly without modifying browser state |
| 60 | `browser_lookup` | `browser-lookup` | Same + Chrome/Brave/Edge `Bookmarks` JSON and Firefox `moz_bookmarks` lookup (+ optional `GET /os/browser/favicons?url=...`) | Works offline |

---

## Domain 9: Local Filesystem Tools (3 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Implementation | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 61 | `filesystem_search_paths` | `fs-search-paths` | Cross-platform `os.walk` + `fnmatch` glob matcher with `skip-dir` / depth controls | Works offline on macOS & Windows |
| 62 | `filesystem_search_text` | `fs-search-text` | Ripgrep (`rg`) when present or pure-Python streaming regex/substring fallback | Works offline |
| 63 | `filesystem_read_chunk` | `fs-read-chunk` | Bounded UTF-8 safe line/byte chunk reader (`--start-line`, `--end-line`) | Works offline |

---

## Domain 10: Google Calendar Connectors (6 tools)

| # | MCP Tool | `pieces_rest.py` Subcommand | Implementation / Boundary | Notes |
| :-: | :--- | :--- | :--- | :--- |
| 64 | `list_gcal_connectors` | `list-gcal-connectors` | `GET /connectors` filtered to Google Calendar entries (optional `--id`) | Inspects locally connected calendars via REST |
| 65 | `get_gcal_event` | **Explicit Boundary** | Use native Calendar CLI/MCP (`gws` / `gog` / Google Calendar integration) | Gated external OAuth event read |
| 66 | `get_gcal_events` | **Explicit Boundary** | Same | Gated external OAuth event list |
| 67 | `create_gcal_event` | **Explicit Boundary** | Same | Gated external OAuth event write |
| 68 | `patch_gcal_event` | **Explicit Boundary** | Same | Gated external OAuth event update |
| 69 | `delete_gcal_event` | **Explicit Boundary** | Same | Gated external OAuth event delete |
