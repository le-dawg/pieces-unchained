"""Unit and mock-server integration tests for pieces_rest.py."""

from __future__ import annotations

import datetime as dt
import http.server
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "skills" / "pieces-unchained" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import pieces_rest  # noqa: E402


class _MockPiecesState:
    def __init__(self, signed_out: bool = False, empty_user_200: bool = False) -> None:
        self.signed_out = signed_out
        self.empty_user_200 = empty_user_200
        self.app_id = "app-uuid-1111"
        self.summaries: dict[str, dict] = {
            "ws-seed-1": {
                "id": "ws-seed-1",
                "name": "Existing Summary",
                "created": {"value": "2026-12-14T10:00:00Z"},
                "updated": {"value": "2026-12-14T10:00:00Z"},
                "tags": {"indices": {"tag-seed-1": 0}},
                "annotations": {"indices": {"ann-seed-1": 0}},
            }
        }
        self.tags: dict[str, dict] = {
            "tag-seed-1": {
                "id": "tag-seed-1",
                "text": "project",
                "summaries": {"indices": {"ws-seed-1": 0}},
            }
        }
        self.hints: dict[str, dict] = {
            "hint-seed-1": {"id": "hint-seed-1", "text": "Use local OpenAPI"}
        }
        self.connectors: list[dict] = [
            {"id": "conn-gcal-1", "application": "GCAL", "name": "Google Calendar"}
        ]
        self.batch_calls: list[tuple[str, dict]] = []
        self.counter = 0


def _make_handler(state: _MockPiecesState):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, obj) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_text(self, code: int, text: str) -> None:
            raw = text.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length == 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/.well-known/health":
                self._send_text(200, "ok:mock-pieces")
                return
            if path == "/.well-known/version":
                self._send_text(200, "12.6.2")
                return
            if path == "/user":
                if state.empty_user_200:
                    self._send_json(200, {})
                elif state.signed_out:
                    self._send_text(401, "Unauthenticated")
                else:
                    self._send_json(
                        200,
                        {
                            "user": {
                                "id": "user-1",
                                "email": "dev@example.com",
                                "descope": {"open_AI": {"api_key": "secret-key-should-redact"}},
                            }
                        },
                    )
                return
            if path == "/user/token/metadata":
                self._send_text(504, "Gateway Time-out")
                return
            if state.signed_out:
                self._send_text(401, "Unauthenticated")
                return
            if path == "/models":
                self._send_json(
                    200,
                    {"iterable": [{"id": "mod-gemini", "name": "Gemini Flash", "unique": "gemini-3.1-flash-lite"}]},
                )
                return
            if path == "/persons":
                self._send_json(200, {"iterable": [{"id": "person-1", "name": "Dabbido"}]})
                return
            if path == "/connectors":
                self._send_json(200, {"iterable": state.connectors})
                return
            if path == "/hint/hint-seed-1":
                self._send_text(404, "Route not found")
                return
            if path == "/connector/conn-gcal-1":
                self._send_text(404, "Route not found")
                return
            if path.startswith("/workstream_summary/"):
                ws_id = path.rsplit("/", 1)[-1]
                if ws_id in state.summaries:
                    self._send_json(200, state.summaries[ws_id])
                else:
                    self._send_text(404, "Not found")
                return
            if path.startswith("/tag/"):
                tid = path.rsplit("/", 1)[-1]
                if tid in state.tags:
                    self._send_json(200, state.tags[tid])
                else:
                    self._send_text(404, "Not found")
                return
            # Generic single snapshot fallback for remaining entity types
            for spec in pieces_rest.ENTITY_SPECS.values():
                prefix = spec["single_path"].split("{", 1)[0]
                if spec["single_method"] == "GET" and path.startswith(prefix):
                    item_id = path[len(prefix) :].strip("/")
                    self._send_json(200, {"id": item_id, "route": path})
                    return
            self._send_text(404, "Unknown route")

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            body = self._read_json()

            if path == "/model_context_protocol/2025-03-26/mcp":
                self._send_text(200, "Pieces OS Check-in Required")
                return
            if path == "/connect":
                self._send_json(200, {"application": {"id": state.app_id, "name": "OPEN_SOURCE"}})
                return
            if state.signed_out:
                self._send_text(401, "Unauthenticated")
                return

            if path == "/workstream_summaries/create":
                state.counter += 1
                ws_id = f"ws-created-{state.counter}"
                state.summaries[ws_id] = {
                    "id": ws_id,
                    "name": body.get("name"),
                    "created": {"value": "2026-12-14T12:00:00Z"},
                    "annotations": {"indices": {"ann-1": 0, "ann-2": 1}},
                    "tags": {"indices": {}},
                    "anchors": {"indices": {}},
                    "websites": {"indices": {}},
                }
                self._send_json(200, state.summaries[ws_id])
                return

            if path == "/tags/create":
                state.counter += 1
                tid = f"tag-created-{state.counter}"
                state.tags[tid] = {"id": tid, "text": body.get("text"), "summaries": {"indices": {}}}
                self._send_json(200, state.tags[tid])
                return

            if path == "/anchors/create":
                self._send_json(200, {"id": "anchor-created-1", "fullpath": body.get("fullpath")})
                return

            if path == "/websites/create":
                self._send_json(200, {"id": "website-created-1", "url": body.get("url")})
                return

            if path.startswith("/workstream_summary/") and "/tags/associate/" in path:
                parts = path.strip("/").split("/")
                ws_id, tag_id = parts[1], parts[4]
                state.summaries[ws_id]["tags"]["indices"][tag_id] = 0
                state.tags[tag_id]["summaries"]["indices"][ws_id] = 0
                self._send_text(204, "")
                return

            if path.startswith("/workstream_summary/") and "/tags/disassociate/" in path:
                parts = path.strip("/").split("/")
                ws_id, tag_id = parts[1], parts[4]
                state.summaries[ws_id]["tags"]["indices"].pop(tag_id, None)
                state.tags[tag_id]["summaries"]["indices"].pop(ws_id, None)
                self._send_text(204, "")
                return

            if path.startswith("/workstream_summary/") and (
                "/anchors/associate/" in path or "/websites/associate/" in path
            ):
                self._send_text(204, "")
                return

            if path == "/hint/hint-seed-1":
                self._send_json(200, state.hints["hint-seed-1"])
                return

            if path == "/materials/identifiers":
                self._send_json(
                    200,
                    {"material_type": body.get("material_type"), "identifiers": list(state.summaries.keys())[: body.get("limit", 10)]},
                )
                return

            if path == "/materials/search/vector":
                self._send_json(
                    200,
                    {"material_type": body.get("material_type"), "results": [{"identifier": "ws-seed-1", "score": 0.88}]},
                )
                return

            if path == "/qgpt/relevance":
                self._send_json(200, {"relevant": {"iterable": [{"identifier": "ws-seed-1"}]}})
                return

            # All 15 batch endpoints
            for spec in pieces_rest.ENTITY_SPECS.values():
                if path == spec["batch_path"]:
                    state.batch_calls.append((path, body))
                    req_ids = body.get(spec["batch_req_key"], [])
                    items = []
                    for iid in req_ids:
                        if iid in state.tags:
                            items.append(state.tags[iid])
                        elif iid in state.summaries:
                            items.append(state.summaries[iid])
                        elif iid == "conn-gcal-1":
                            items.append(state.connectors[0])
                        else:
                            items.append({"id": iid, "wrapper": spec["batch_req_key"]})
                    self._send_json(200, {spec["batch_resp_key"]: {"iterable": items, "indices": {}}, "notFound": []})
                    return

            # FTS / embeddings search routes
            if path.endswith("/search"):
                engine = (body.get("engines", {}).get("iterable") or [{}])[0]
                if path in ("/workstream_summaries/search", "/workstream_events/search") and "embeddings" in engine:
                    self._send_text(500, "Only fullText search and temporal search are supported")
                    return
                if path == "/tags/search":
                    q = (engine.get("query") or "").lower()
                    hits = [{"identifier": t["id"], "similarity": 0.99} for t in state.tags.values() if q in t["text"].lower()]
                    self._send_json(200, {"iterable": hits})
                    return
                self._send_json(200, {"iterable": [{"identifier": "ws-seed-1", "similarity": 0.91}]})
                return

            self._send_text(404, "Unknown POST")

    return Handler


def _run_cli(args: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = pieces_rest.main(args)
    return code, buf.getvalue()


class PiecesRestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state = _MockPiecesState(signed_out=False)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self.state))
        self.port = self.server.server_port
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def test_health_mcp_gated_rest_ready(self) -> None:
        code, out = _run_cli(["--url", self.base_url, "health"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["status"], "MCP_GATED_REST_READY")
        self.assertTrue(data["rest_write_ready"])

    def test_health_signed_out_401(self) -> None:
        self.state.signed_out = True
        code, out = _run_cli(["--url", self.base_url, "health"])
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["status"], "SIGNED_OUT_401")
        self.assertFalse(data["rest_write_ready"])

    def test_health_empty_user_200_and_models_401_is_signed_out(self) -> None:
        self.state.signed_out = True
        self.state.empty_user_200 = True
        code, out = _run_cli(["--url", self.base_url, "health"])
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["status"], "SIGNED_OUT_401")
        self.assertEqual(data["models_http_status"], 401)
        self.assertFalse(data["rest_write_ready"])

    def test_health_offline(self) -> None:
        # Close our server and fail discovery cleanly
        self.server.shutdown()
        self.server.server_close()
        with mock.patch("pieces_rest._load_connect_cache", return_value={}):
            with mock.patch("pieces_rest.socket.create_connection", side_effect=OSError("refused")):
                code, out = _run_cli(["health"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["status"], "OFFLINE")

    def test_create_memory_dry_run_and_live_tag_verification(self) -> None:
        code, dry = _run_cli(
            [
                "--url",
                self.base_url,
                "--dry-run",
                "create-memory",
                "--description",
                "Desc",
                "--summary",
                "Body",
                "--tag",
                "project",
                "--tag",
                "new-tag",
            ]
        )
        self.assertEqual(code, 0)
        dry_data = json.loads(dry)
        self.assertTrue(dry_data["dry_run"])
        self.assertEqual(len(self.state.summaries), 1)  # nothing written

        code2, live = _run_cli(
            [
                "--url",
                self.base_url,
                "create-memory",
                "--description",
                "Shipped pieces-unchained",
                "--summary",
                "Full details here.",
                "--tag",
                "project",
                "--tag",
                "pieces-unchained",
                "--file",
                str(Path(__file__).resolve()),
                "--website",
                "https://github.com/le-dawg/pieces-unchained",
            ]
        )
        self.assertEqual(code2, 0)
        res = json.loads(live)
        self.assertTrue(res["verified"])
        tags_by_text = {t["text"]: t for t in res["tags"]}
        self.assertFalse(tags_by_text["project"]["created"])  # reused existing
        self.assertTrue(tags_by_text["pieces-unchained"]["created"])  # created new
        self.assertTrue(tags_by_text["pieces-unchained"]["verified_on_summary"])
        self.assertTrue(tags_by_text["pieces-unchained"]["verified_on_tag"])

    def test_all_15_batch_wrappers_and_hint_connector_special_cases(self) -> None:
        for entity_key, spec in pieces_rest.ENTITY_SPECS.items():
            code, out = _run_cli(["--url", self.base_url, "batch-snapshot", "--entity", entity_key, "--ids", "id-alpha"])
            self.assertEqual(code, 0, msg=f"Failed batch-snapshot for {entity_key}: {out}")
            data = json.loads(out)
            self.assertIn(spec["batch_resp_key"], data)

        recorded = {path: body for path, body in self.state.batch_calls}
        self.assertIn("conversationMessages", recorded["/messages/batch/fetch"])
        self.assertIn("workstreamPatternEngineSources", recorded["/workstream_pattern_engine/sources/batch/fetch"])
        self.assertIn(
            "workstreamPatternEngineSourceWindows",
            recorded["/workstream_pattern_engine/source_windows/batch/fetch"],
        )

        # Single snapshot across all 15 entity types (including POST /hint/{id} and batch fallback for connector)
        for entity_key in pieces_rest.ENTITY_SPECS:
            target_id = (
                "hint-seed-1"
                if entity_key == "hint"
                else "conn-gcal-1"
                if entity_key == "connector"
                else "tag-seed-1"
                if entity_key == "tag"
                else "ws-seed-1"
                if entity_key == "workstream_summary"
                else "item-alpha"
            )
            s_code, s_out = _run_cli(["--url", self.base_url, "snapshot", "--entity", entity_key, "--id", target_id])
            self.assertEqual(s_code, 0, msg=f"Failed snapshot for {entity_key}: {s_out}")
            self.assertIsInstance(json.loads(s_out), dict)

    def test_search_memory_ask_memory_models_tag_ops_and_gcal(self) -> None:
        m_code, m_out = _run_cli(["--url", self.base_url, "models", "--match", "gemini", "--summary"])
        self.assertEqual(m_code, 0)
        self.assertEqual(json.loads(m_out)["count"], 1)

        sm_code, sm_out = _run_cli(["--url", self.base_url, "search-memory", "--query", "project"])
        self.assertEqual(sm_code, 0)
        sm_data = json.loads(sm_out)
        self.assertIn("workstream_summary", sm_data["modalities"])

        am_code, am_out = _run_cli(["--url", self.base_url, "ask-memory", "--query", "status", "--scope", "ltm"])
        self.assertEqual(am_code, 0)
        am_data = json.loads(am_out)
        self.assertEqual(am_data["qgpt_relevance_status"], 200)

        tc_code, tc_out = _run_cli(["--url", self.base_url, "tag-create", "--text", "milestone"])
        self.assertEqual(tc_code, 0)
        tid = json.loads(tc_out)["id"]

        ac_code, _ = _run_cli(["--url", self.base_url, "associate", "--summary-id", "ws-seed-1", "--tag-id", tid])
        self.assertEqual(ac_code, 0)
        self.assertIn(tid, self.state.summaries["ws-seed-1"]["tags"]["indices"])

        dc_code, _ = _run_cli(["--url", self.base_url, "disassociate", "--summary-id", "ws-seed-1", "--tag-id", tid])
        self.assertEqual(dc_code, 0)
        self.assertNotIn(tid, self.state.summaries["ws-seed-1"]["tags"]["indices"])

        gc_code, gc_out = _run_cli(["--url", self.base_url, "list-gcal-connectors"])
        self.assertEqual(gc_code, 0)
        self.assertEqual(len(json.loads(gc_out)["gcal_connectors"]), 1)

        tm_code, tm_out = _run_cli(
            ["time-compute", "--op", "add", "--timestamp", "2026-12-14T10:00:00Z", "--hours", "3"]
        )
        self.assertEqual(tm_code, 0)
        self.assertTrue(json.loads(tm_out)["result"].startswith("2026-12-14T13:00:00"))

    def test_identifiers_search_vector_and_toon_and_persona_redaction(self) -> None:
        i_code, i_out = _run_cli(["--url", self.base_url, "identifiers", "--type", "WORKSTREAM_SUMMARIES", "--limit", "5"])
        self.assertEqual(i_code, 0)
        self.assertEqual(json.loads(i_out)["identifiers"], ["ws-seed-1"])

        # workstream_summary vector routes safely to /materials/search/vector without 500
        v_code, v_out = _run_cli(
            ["--url", self.base_url, "search", "--entity", "workstream_summary", "--mode", "vector", "--query", "boltgun"]
        )
        self.assertEqual(v_code, 0)
        self.assertEqual(json.loads(v_out)["engine"], "materials_vector")

        p_code, p_out = _run_cli(["--url", self.base_url, "--format", "toon", "persona"])
        self.assertEqual(p_code, 0)
        self.assertIn("[REDACTED]", p_out)
        self.assertNotIn("secret-key-should-redact", p_out)

    def test_offline_os_fallbacks_fs_time_and_browser(self) -> None:
        root = Path(self.tmpdir.name)
        sample = root / "notes.md"
        sample.write_text("line1\nBoltgun pieces-unchained marker\nline3\n", encoding="utf-8")

        c1, o1 = _run_cli(["fs-search-paths", "--path", str(root), "--pattern", "*.md"])
        self.assertEqual(c1, 0)
        self.assertEqual(len(json.loads(o1)["matches"]), 1)

        c2, o2 = _run_cli(["fs-search-text", "--path", str(root), "--pattern", "marker"])
        self.assertEqual(c2, 0)
        self.assertEqual(json.loads(o2)["matches"][0]["line"], 2)

        c3, o3 = _run_cli(["fs-read-chunk", "--path", str(sample), "--start-line", "2", "--end-line", "2"])
        self.assertEqual(c3, 0)
        self.assertEqual(json.loads(o3)["lines"][0]["text"], "Boltgun pieces-unchained marker")

        # Mock Chrome SQLite + Bookmarks
        chrome_dir = root / "Chrome" / "Default"
        chrome_dir.mkdir(parents=True)
        hist_db = chrome_dir / "History"
        conn = sqlite3.connect(str(hist_db))
        conn.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT, visit_count INTEGER, last_visit_time INTEGER)")
        conn.execute(
            "INSERT INTO urls (url, title, visit_count, last_visit_time) VALUES (?, ?, ?, ?)",
            ("https://github.com/le-dawg", "le-dawg GitHub", 5, 13410000000000000),
        )
        conn.commit()
        conn.close()
        (chrome_dir / "Bookmarks").write_text(
            json.dumps(
                {"roots": {"bookmark_bar": {"children": [{"type": "url", "name": "Unchained", "url": "https://example.org/unchained"}]}}}
            ),
            encoding="utf-8",
        )

        cb, ob = _run_cli(["browser-lookup", "--browser-root", str(root / "Chrome"), "--query", "unchained"])
        self.assertEqual(cb, 0)
        self.assertEqual(json.loads(ob)["items"][0]["kind"], "bookmark")

        ct, ot = _run_cli(["extract-temporal-range", "--expression", "last 2 hours", "--now", "2026-12-14T12:00:00Z"])
        self.assertEqual(ct, 0)
        tdata = json.loads(ot)
        self.assertEqual(tdata["from_utc"], "2026-12-14T10:00:00Z")
        self.assertEqual(tdata["to_utc"], "2026-12-14T12:00:00Z")

        ce, _ = _run_cli(["external-boundary", "web_search"])
        self.assertEqual(ce, 2)

    def test_env_port_discovery_and_missing_summary_file(self) -> None:
        port = self.base_url.rsplit(":", 1)[-1]
        with mock.patch.dict(os.environ, {"PIECES_REST_PORT": port}, clear=False):
            self.assertEqual(pieces_rest.discover_base_url(), f"http://127.0.0.1:{port}")
        with mock.patch.dict(os.environ, {"PIECES_REST_PORT": "bad-port"}, clear=False):
            with self.assertRaises(pieces_rest.PiecesRestError):
                pieces_rest.discover_base_url()

        missing_path = str(Path(self.tmpdir.name) / "does-not-exist.md")
        code, out = _run_cli(
            [
                "--url",
                self.base_url,
                "create-memory",
                "--description",
                "Test missing file",
                "--summary-file",
                missing_path,
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("Summary file not found", out)


if __name__ == "__main__":
    unittest.main()
