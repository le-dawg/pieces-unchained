# Auth Diagnostics & Cross-Platform Paths

## 1. Three Observed Auth States in PiecesOS (`12.6.2`)

| State Code | HTTP Checks (`127.0.0.1:39300`) | Root Cause | Behavior & Action |
| :--- | :--- | :--- | :--- |
| `FULL` | `/.well-known/health` `200`, `GET /user` non-empty, REST `200`, MCP `200` | Signed in locally AND checked in within 72h | Both MCP and REST work; use `pieces_rest.py` for explicit tagging (`--tag`) and compact TOON output. |
| `MCP_GATED_REST_READY` | `/.well-known/health` `200`, `GET /user` populated, **MCP rejects** (`Pieces OS Check-in Required`), **REST returns `200`** | Cached local user (`kv_.users=1`), while 72h online check-in (`last_checked_in.dat`) lapsed or cloud endpoints (`allocation-server` 410, `api.pieces.app`, `/user/token/metadata` 504) failed | All REST reads, writes, tag links, and searches succeed 100% locally via `pieces_rest.py`. |
| `SIGNED_OUT_401` | `/.well-known/health` `200`, `GET /user` returns `{}`, REST returns **`401 Unauthenticated`** | `kv_.users` empty (`0` rows after sign-out or incomplete sign-in) | Only offline OS commands (`fs-*`, `browser-*`, `time-*`) run against localhost; REST requires signing in or pointing `--url` at another machine in your fleet. |
| `OFFLINE` | TCP connection refused / timed out across `39300..39333` | Pieces OS daemon stopped | Launch Pieces OS app or pass `--url http://<host>:39300`; offline OS commands still run. |

---

## 2. Port Auto-Discovery Order

1. Explicit `--url` flag, or `PIECES_REST_URL` / `PIECES_OS_URL` env var
2. Explicit `--port` flag, or `PIECES_REST_PORT` / `PIECES_OS_PORT` env var
3. Fast TCP + `GET /.well-known/version` scan of `127.0.0.1` ports `39300..39333`

---

## 3. Platform Paths (macOS vs. Windows)

| Artifact | macOS (`Darwin`) | Windows (`Windows`) |
| :--- | :--- | :--- |
| PiecesOS App Data | `~/Library/com.pieces.os/production/Pieces/` | `%LOCALAPPDATA%\Mesh Intelligent Technologies, Inc\Pieces OS\production\Pieces\` |
| Primary DB (Read-Only Inspect Only) | `couchbase.cblite2/db.sqlite3` | `couchbase.cblite2\db.sqlite3` |
| `pieces-unchained` Connect Cache | `~/.cache/pieces-unchained/connect.json` | `%LOCALAPPDATA%\pieces-unchained\connect.json` |
| Chrome History DB | `~/Library/Application Support/Google/Chrome/*/History` | `%LOCALAPPDATA%\Google\Chrome\User Data\*\History` |
| Edge / Brave History DB | `~/Library/Application Support/{Microsoft Edge,BraveSoftware/Brave-Browser}/*/History` | `%LOCALAPPDATA%\{Microsoft\Edge,BraveSoftware\Brave-Browser}\User Data\*\History` |
| Firefox History DB | `~/Library/Application Support/Firefox/Profiles/*/places.sqlite` | `%APPDATA%\Mozilla\Firefox\Profiles\*\places.sqlite` |
| Safari History DB | `~/Library/Safari/History.db` | N/A |
