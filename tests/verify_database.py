"""Read-only structural and API checks for the SQLite catalog."""

import argparse
import json
import sqlite3
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from db import Database
from server import make_handler
from service import EmoTuneService


REQUIRED_COLUMNS = {
    "songs": {"song_id", "title", "artist_display", "album_title", "lyrics_raw", "source_url"},
    "song_external_ids": {"source_platform", "source_song_id", "song_id"},
    "song_sources": {"song_id", "source_category"},
    "tags": {"tag_code", "tag_name", "category", "definition"},
    "song_tag": {"song_id", "tag_code", "value", "status", "annotation_source"},
    "charts": {"chart_code", "chart_name"},
    "song_chart_observations": {"song_id", "chart_code", "import_batch_id", "is_member", "observation_status"},
    "brand": {"brand_id", "brand_name"},
    "campaign": {"campaign_id", "brand_id", "campaign_name", "scenario", "brief", "created_at"},
    "campaign_tag": {"campaign_id", "tag_code", "rule_type", "weight"},
    "playlist": {"playlist_id", "campaign_id", "playlist_name", "status", "created_at", "updated_at"},
    "playlist_item": {"playlist_id", "song_id", "position", "selection_note", "review_status", "review_note"},
    "import_batch": {"import_batch_id", "file_name", "file_hash", "imported_at", "status"},
    "import_record": {"import_record_id", "import_batch_id", "row_number", "song_id", "action", "error_message", "raw_record", "processed_at"},
}


def inspect_database(path):
    uri = path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        foreign_key_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_key_errors:
            raise RuntimeError(f"Foreign key violations: {foreign_key_errors[:5]}")

        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        missing_tables = sorted(set(REQUIRED_COLUMNS) - tables)
        if missing_tables:
            raise RuntimeError(f"Missing tables: {missing_tables}")
        missing_columns = {}
        for table, expected in REQUIRED_COLUMNS.items():
            found = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
            absent = sorted(expected - found)
            if absent:
                missing_columns[table] = absent
        if missing_columns:
            raise RuntimeError(f"Missing columns: {missing_columns}")

        counts = {}
        for table in ("songs", "song_external_ids", "tags", "song_tag", "charts", "campaign", "playlist", "import_record"):
            counts[table] = conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        platforms = [
            {"source_platform": row[0], "song_count": row[1]}
            for row in conn.execute(
                "SELECT source_platform, count(*) FROM song_external_ids GROUP BY source_platform ORDER BY source_platform"
            )
        ]
    finally:
        conn.close()

    service = EmoTuneService(Database("sqlite:///" + path.resolve().as_posix()))
    api_counts = {
        "tags": service.list_tags()["total"],
        "charts": service.list_charts()["total"],
        "songs": service.list_songs(page_size=1)["total"],
        "campaigns": service.list_campaigns()["total"],
    }
    campaigns = service.list_campaigns()["items"]
    if campaigns:
        matches = service.campaign_matches(campaigns[0]["campaign_id"], page_size=1, include_unmatched=True)
        api_counts["sample_campaign_match_rows_checked"] = len(matches["items"])

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service))
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        with urlopen(f"http://127.0.0.1:{httpd.server_port}/api/songs?page_size=1") as response:
            http_payload = json.loads(response.read().decode("utf-8"))
            api_counts["http_search_status"] = response.status
            api_counts["http_search_total"] = http_payload["total"]
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)

    return {
        "database": str(path.resolve()),
        "integrity_check": integrity,
        "foreign_key_violations": 0,
        "missing_tables": [],
        "missing_columns": {},
        "row_counts": counts,
        "source_platforms": platforms,
        "service_read_smoke": api_counts,
        "note": "Service checks use SELECT queries; no database rows were changed.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        default=str(Path(__file__).resolve().parents[1] / "data/catalog.db"),
        help="SQLite database path; defaults to the preloaded catalog",
    )
    args = parser.parse_args()
    path = Path(args.database)
    if not path.is_file():
        parser.error(f"Database file does not exist: {path}")
    print(json.dumps(inspect_database(path), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
