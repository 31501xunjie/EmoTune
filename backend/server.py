"""Dependency-free local HTTP/JSON API server for EmoTune."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit

from db import Database
from service import ApiError, EmoTuneService


MAX_REQUEST_BYTES = 24 * 1024 * 1024


def _one(query, key, default=None):
    return query.get(key, [default])[0]


def _int_arg(query, key, default):
    value = _one(query, key, str(default))
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(422, "validation_error", f"{key} must be an integer") from exc


def make_handler(service, allowed_origins="*"):
    class Handler(BaseHTTPRequestHandler):
        server_version = "EmoTuneAPI/0.1"

        def log_message(self, fmt, *args):
            if os.getenv("EMOTUNE_ACCESS_LOG", "0") == "1":
                super().log_message(fmt, *args)

        def _cors(self):
            origin = self.headers.get("Origin")
            allowed = [value.strip() for value in allowed_origins.split(",") if value.strip()]
            if "*" in allowed:
                self.send_header("Access-Control-Allow-Origin", "*")
            elif origin in allowed:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

        def _send(self, status, payload=None, *, content_type="application/json; charset=utf-8", headers=None):
            body = b"" if payload is None else (payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8"))
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _body(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ApiError(400, "invalid_content_length", "Content-Length must be an integer") from exc
            if length < 0 or length > MAX_REQUEST_BYTES:
                raise ApiError(413, "request_too_large", "Request body exceeds 24 MiB")
            if not length:
                return {}
            try:
                value = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ApiError(400, "invalid_json", "Request body must be valid UTF-8 JSON") from exc
            if not isinstance(value, dict):
                raise ApiError(422, "validation_error", "Request body must be a JSON object")
            return value

        def _handle(self):
            parsed = urlsplit(self.path)
            path = unquote(parsed.path.rstrip("/") or "/")
            query = parse_qs(parsed.query, keep_blank_values=False)
            method = self.command
            try:
                if method == "GET" and path == "/health":
                    with service.db.read() as conn:
                        service.db.execute(conn, "SELECT 1").fetchone()
                    return self._send(200, {"status": "ok"})
                if method == "GET" and path == "/api/tags":
                    category = _one(query, "category")
                    if category and category not in {"lyric_emotion", "lyric_theme"}:
                        raise ApiError(422, "invalid_category", "category must be lyric_emotion or lyric_theme")
                    return self._send(200, service.list_tags(category))
                if method == "GET" and path == "/api/charts":
                    return self._send(200, service.list_charts())
                if method == "GET" and path == "/api/songs":
                    tag_value = _int_arg(query, "tag_value", 1)
                    return self._send(200, service.list_songs(
                        q=_one(query, "q"), tag_code=_one(query, "tag_code"), tag_value=tag_value,
                        chart_code=_one(query, "chart_code"), page=_int_arg(query, "page", 1),
                        page_size=_int_arg(query, "page_size", 20),
                    ))
                match = re.fullmatch(r"/api/songs/(\d+)", path)
                if method == "GET" and match:
                    return self._send(200, service.song_detail(int(match.group(1))))

                if method == "GET" and path == "/api/campaigns":
                    return self._send(200, service.list_campaigns())
                if method == "POST" and path == "/api/campaigns":
                    return self._send(201, service.create_campaign(self._body()))
                match = re.fullmatch(r"/api/campaigns/(\d+)", path)
                if method == "GET" and match:
                    return self._send(200, service.get_campaign(int(match.group(1))))
                if method == "PATCH" and match:
                    return self._send(200, service.update_campaign(int(match.group(1)), self._body()))
                match = re.fullmatch(r"/api/campaigns/(\d+)/tags", path)
                if method == "PUT" and match:
                    body = self._body()
                    return self._send(200, service.replace_campaign_tags(int(match.group(1)), body.get("tags")))
                match = re.fullmatch(r"/api/campaigns/(\d+)/matches", path)
                if method == "GET" and match:
                    flag = _one(query, "include_unmatched", "false").lower()
                    if flag not in {"true", "false"}:
                        raise ApiError(422, "validation_error", "include_unmatched must be true or false")
                    return self._send(200, service.campaign_matches(
                        int(match.group(1)), q=_one(query, "q"), chart_code=_one(query, "chart_code"),
                        page=_int_arg(query, "page", 1), page_size=_int_arg(query, "page_size", 20),
                        include_unmatched=(flag == "true"),
                    ))

                match = re.fullmatch(r"/api/campaigns/(\d+)/playlists", path)
                if method == "POST" and match:
                    return self._send(201, service.create_playlist(int(match.group(1)), self._body()))
                match = re.fullmatch(r"/api/playlists/(\d+)", path)
                if method == "GET" and match:
                    return self._send(200, service.playlist_detail(int(match.group(1))))
                if method == "PATCH" and match:
                    return self._send(200, service.update_playlist(int(match.group(1)), self._body()))
                match = re.fullmatch(r"/api/playlists/(\d+)/items", path)
                if method == "POST" and match:
                    return self._send(201, service.add_playlist_item(int(match.group(1)), self._body()))
                match = re.fullmatch(r"/api/playlists/(\d+)/items/(\d+)", path)
                if method == "DELETE" and match:
                    return self._send(200, service.remove_playlist_item(int(match.group(1)), int(match.group(2))))
                if method == "PATCH" and match:
                    return self._send(200, service.review_playlist_item(int(match.group(1)), int(match.group(2)), self._body()))
                match = re.fullmatch(r"/api/playlists/(\d+)/order", path)
                if method == "PUT" and match:
                    return self._send(200, service.reorder_playlist(int(match.group(1)), self._body().get("song_ids")))
                match = re.fullmatch(r"/api/playlists/(\d+)/export\.csv", path)
                if method == "GET" and match:
                    flag = _one(query, "approved_only", "true").lower()
                    if flag not in {"true", "false"}:
                        raise ApiError(422, "validation_error", "approved_only must be true or false")
                    name, data = service.playlist_csv(int(match.group(1)), approved_only=(flag == "true"))
                    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "playlist"
                    return self._send(200, data, content_type="text/csv; charset=utf-8-sig", headers={
                        "Content-Disposition": f'attachment; filename="{safe_name}.csv"'
                    })

                if method == "POST" and path == "/api/imports/preview":
                    return self._send(200, service.import_preview(self._body().get("records")))
                if method == "POST" and path == "/api/imports":
                    return self._send(201, service.import_execute(self._body()))

                return self._send(404, {"error": {"code": "route_not_found", "message": "Route not found"}})
            except ApiError as exc:
                return self._send(exc.status, {"error": {"code": exc.code, "message": exc.message, "details": exc.details}})
            except Exception:
                self.log_error("Unhandled request error")
                return self._send(500, {"error": {"code": "internal_error", "message": "Internal server error"}})

        def do_GET(self):
            self._handle()

        def do_POST(self):
            self._handle()

        def do_PUT(self):
            self._handle()

        def do_PATCH(self):
            self._handle()

        def do_DELETE(self):
            self._handle()

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

    return Handler


def main():
    db = Database()
    service = EmoTuneService(db)
    service.seed_label_dictionary()
    host = os.getenv("EMOTUNE_HOST", "127.0.0.1")
    port = int(os.getenv("EMOTUNE_PORT", "8000"))
    origins = os.getenv("EMOTUNE_CORS_ORIGINS", "*")
    httpd = ThreadingHTTPServer((host, port), make_handler(service, origins))
    print(f"EmoTune API listening on http://{host}:{port}")
    print(f"Database: {'PostgreSQL' if db.is_postgres else 'SQLite demo'}")
    print("Press Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
