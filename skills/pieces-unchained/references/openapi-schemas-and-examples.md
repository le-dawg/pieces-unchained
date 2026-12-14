# PiecesOS `12.6.2` OpenAPI REST Schemas & Payloads

All examples below are verified against `pieces_os_client` OpenAPI models and live `http://127.0.0.1:39300` HTTP calls.

---

## 1. Handshake (`POST /connect`)

```json
POST /connect
Content-Type: application/json

{
  "application": {
    "name": "OPEN_SOURCE",
    "version": "1.0.0",
    "platform": "MACOS"
  }
}
```
Use `"WINDOWS"` or `"LINUX"` on non-macOS hosts. Returns `{"application": {"id": "<uuid>", ...}}`. Pass header `application: <uuid>` on subsequent API calls.

---

## 2. Tagged WorkstreamSummary Creation & Verification

### 2.1 Fetch Valid Model (`GET /models`)
Select a `Model` JSON object from `GET /models` (`iterable` array) or copy `summary.model` from an existing summary.

### 2.2 Create Summary + Annotations (`POST /workstream_summaries/create`)
```json
POST /workstream_summaries/create
Content-Type: application/json

{
  "name": "Project Release: my-tool",
  "mechanism": "EXTERNAL_AGENT",
  "model": { "...": "full Model object from GET /models" },
  "annotations": [
    {
      "text": "Short 1-2 sentence executive description.",
      "type": "DESCRIPTION",
      "mechanism": "MANUAL"
    },
    {
      "text": "# Detailed Markdown Summary\n\nInclude key files, root causes, decisions, and keywords.",
      "type": "SUMMARY",
      "mechanism": "MANUAL"
    }
  ]
}
```
Response: `HTTP 200` returning the created `WorkstreamSummary` with `"id": "<ws_id>"` and `"annotations": {"indices": {"<desc_id>": 0, "<summary_id>": 1}}`.

### 2.3 Resolve or Create Tag (`POST /tags/create`) & Associate (`HTTP 204`)
```json
POST /tags/create
Content-Type: application/json

{
  "text": "project",
  "mechanism": "MANUAL"
}
```
Response: `HTTP 200` returning `Tag` (`"id": "<tag_id>"`). Check `GET /tags` first to reuse existing tags matching `"text"` case-sensitively.

Link the tag to the summary:
```http
POST /workstream_summary/<ws_id>/tags/associate/<tag_id>
```
Response: `HTTP 204 No Content`.

### 2.4 Bidirectional Verification (`HTTP 200`)
- `GET /workstream_summary/<ws_id>` -> verify `<tag_id>` appears in `tags.indices`.
- `GET /tag/<tag_id>` -> verify `<ws_id>` appears in `summaries.indices`.

---

## 3. Search Payloads (`SearchInput`)

PiecesOS entity search endpoints expect a `SearchInput` body wrapping `engines.iterable`:

### Full-Text Search
```json
POST /workstream_summaries/search
Content-Type: application/json

{
  "engines": {
    "iterable": [
      {
        "query": "repack-mac",
        "full_text": {}
      }
    ]
  }
}
```

### Embeddings / Vector Search
Supported on `/tags/search`, `/hints/search`, `/signals/search`:
```json
POST /tags/search
Content-Type: application/json

{
  "engines": {
    "iterable": [
      {
        "query": "project release",
        "embeddings": {}
      }
    ]
  }
}
```
> Note: `/workstream_summaries/search` and `/workstream_events/search` reject `"embeddings": {}` with HTTP `500` (`Only fullText search and temporal search are supported`). Use `full_text`, `temporal`, or `POST /qgpt/relevance`.

### Temporal Filter Search
```json
POST /workstream_summaries/search
Content-Type: application/json

{
  "engines": {
    "iterable": [
      {
        "temporal": {
          "created": {
            "from": {"value": "2026-12-14T00:00:00Z"},
            "to": {"value": "2026-12-15T00:00:00Z"}
          }
        }
      }
    ]
  }
}
```

---

## 4. Batch Fetch Wrappers (`HTTP 200`)

All batch endpoints wrap UUID dicts `[{"id": "<uuid>"}]` under a collection-specific key:

| Entity | Endpoint | Request Wrapper Key | Response Collection Key |
| :--- | :--- | :--- | :--- |
| Workstream Summary | `POST /workstream_summaries/batch` | `workstreamSummaries` | `workstreamSummaries` |
| Workstream Event | `POST /workstream_events/batch/fetch` | `workstreamEvents` | `workstreamEvents` |
| Annotation | `POST /annotations/batch/fetch` | `annotations` | `annotations` |
| Tag | `POST /tags/batch/fetch` | `tags` | `tags` |
| Anchor | `POST /anchors/batch/fetch` | `anchors` | `anchors` |
| Anchor Point | `POST /anchor_points/batch/fetch` | `anchorPoints` | `anchorPoints` |
| Hint | `POST /hints/batch/fetch` | `hints` | `hints` |
| Person | `POST /persons/batch/fetch` | `persons` | `persons` |
| Website | `POST /websites/batch/fetch` | `websites` | `websites` |
| Range | `POST /ranges/batch/fetch` | `ranges` | `ranges` |
| Conversation | `POST /conversations/batch/fetch` | `conversations` | `conversations` |
| Conversation Message | `POST /messages/batch/fetch` | `conversationMessages` | `conversationMessages` |
| Connector | `POST /connectors/batch/fetch` | `connectors` | `connectors` |
| WPE Source | `POST /workstream_pattern_engine/sources/batch/fetch` | `workstreamPatternEngineSources` | `identifiedWorkstreamPatternEngineSources` |
| WPE Source Window | `POST /workstream_pattern_engine/source_windows/batch/fetch` | `workstreamPatternEngineSourceWindows` | `workstreamPatternEngineSourceWindows` |
