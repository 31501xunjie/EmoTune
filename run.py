"""EmoTune local application. Python 3.10+."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
import os
import re
import sqlite3
import sys
import tempfile
from urllib.parse import urlsplit
import webbrowser

ROOT = Path(__file__).resolve().parent
def prepare_database(source, target):
    if target.exists():
        return
    if not source.is_file():
        raise SystemExit(f"Database source missing: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
        dest = sqlite3.connect(tmp)
        try:
            src.backup(dest)
        finally:
            src.close()
            dest.close()
        try:
            if os.name == "nt":
                tmp.rename(target)
            else:
                os.link(tmp, target)
        except FileExistsError:
            pass
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=ROOT / "workspace/emotune.db")
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    backend = ROOT / "backend"
    if not (backend / "server.py").is_file():
        parser.error("Missing backend/server.py. Extract the entire project before launching.")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(backend))
    from server import make_handler
    from db import Database
    from service import EmoTuneService

    source = ROOT / "data/catalog.db"
    target = args.database.resolve()
    if target == source.resolve() or (target.exists() and target.samefile(source)):
        parser.error("Choose a working database separate from the seed catalog.")
    prepare_database(source, target)
    db = Database("sqlite:///" + target.as_posix())
    service = EmoTuneService(db)
    files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
             "/controls.js": ("controls.js", "text/javascript"), "/style.css": ("style.css", "text/css"), "/sample.json": ("sample.json", "application/json")}

    class FrontendHandler(make_handler(service, allowed_origins="")):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path in files:
                name, mime = files[path]
                return self._send(200, ((ROOT / "examples" if name == "sample.json" else ROOT / "web") / name).read_bytes(), content_type=mime + "; charset=utf-8")
            match = re.fullmatch(r"/api/campaigns/(\d+)/playlists", path)
            if match:
                with db.read() as conn:
                    rows = conn.execute("""
                        SELECT p.playlist_id, p.playlist_name, p.status, count(i.song_id) AS song_count
                        FROM playlist p LEFT JOIN playlist_item i USING (playlist_id)
                        WHERE p.campaign_id = ? GROUP BY p.playlist_id ORDER BY p.playlist_id
                    """, (int(match.group(1)),)).fetchall()
                return self._send(200, {"items": [dict(row) for row in rows], "total": len(rows)})
            return super().do_GET()

    with ThreadingHTTPServer(("127.0.0.1", args.port), FrontendHandler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"EmoTune: {url}\nWorking database: {target}", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()


