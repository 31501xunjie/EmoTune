"""Meaningful contract tests for matching, playlist writes, and safe imports."""

import tempfile
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from db import Database
from importer import execute_import, preview
from legacy_csv import _binary, read_legacy_csv
from server import make_handler
from seed_demo import seed as seed_demo
from service import ApiError, EmoTuneService, now_iso


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.sqlite3"
        self.db = Database(f"sqlite:///{self.db_path.as_posix()}")
        self.db.init_demo_schema()
        self.service = EmoTuneService(self.db)
        self.service.seed_label_dictionary()
        now = now_iso()
        with self.db.transaction() as conn:
            self.song_ids = []
            for index, title in enumerate(("Bright", "Unknown", "Sad"), start=1):
                song_id = self.db.insert_id(conn, """
                    INSERT INTO songs (title, artist_display, album_title, created_at, updated_at)
                    VALUES (?, ?, NULL, ?, ?)
                """, (title, f"Artist {index}", now, now), "song_id")
                self.db.execute(conn, "INSERT INTO song_external_ids VALUES ('test', ?, ?)", (str(index), song_id))
                self.song_ids.append(song_id)
            self.db.execute(conn, """
                INSERT INTO song_tag (song_id, tag_code, value, status, annotation_source)
                VALUES (?, 'emotion_joy', 1, 'consistent_unverified', 'legacy_lyrics')
            """, (self.song_ids[0],))
            self.db.execute(conn, """
                INSERT INTO song_tag (song_id, tag_code, value, status, annotation_source)
                VALUES (?, 'emotion_joy', NULL, 'unknown', 'legacy_lyrics')
            """, (self.song_ids[1],))
            self.db.execute(conn, """
                INSERT INTO song_tag (song_id, tag_code, value, status, annotation_source)
                VALUES (?, 'emotion_joy', 0, 'consistent_unverified', 'legacy_lyrics')
            """, (self.song_ids[2],))
            brand_id = self.db.insert_id(conn, "INSERT INTO brand (brand_name) VALUES ('Test Brand')", (), "brand_id")
            self.campaign_id = self.db.insert_id(conn, """
                INSERT INTO campaign (brand_id, campaign_name, scenario, brief, created_at)
                VALUES (?, 'Test Campaign', NULL, NULL, ?)
            """, (brand_id, now), "campaign_id")
            self.playlist_id = self.db.insert_id(conn, """
                INSERT INTO playlist (campaign_id, playlist_name, status, created_at, updated_at)
                VALUES (?, 'Test Playlist', 'draft', ?, ?)
            """, (self.campaign_id, now, now), "playlist_id")

    def tearDown(self):
        self.temp.cleanup()

    def test_match_requires_explicit_label_and_discloses_legacy_basis(self):
        self.service.replace_campaign_tags(self.campaign_id, [
            {"tag_code": "emotion_joy", "rule_type": "required"},
        ])
        response = self.service.campaign_matches(self.campaign_id, page_size=10, include_unmatched=True)
        by_id = {item["song_id"]: item for item in response["items"]}
        self.assertEqual(by_id[self.song_ids[0]]["eligibility"], "eligible")
        self.assertEqual(by_id[self.song_ids[1]]["eligibility"], "needs_review")
        self.assertEqual(by_id[self.song_ids[2]]["eligibility"], "excluded")
        self.assertEqual(by_id[self.song_ids[0]]["match_basis"], "legacy_annotation_screen")
        self.assertIsNone(by_id[self.song_ids[0]]["gems_rating"])

    def test_playlist_add_duplicate_review_reorder_and_csv(self):
        self.service.add_playlist_item(self.playlist_id, {"song_id": self.song_ids[0], "selection_note": "match"})
        self.service.add_playlist_item(self.playlist_id, {"song_id": self.song_ids[1]})
        with self.assertRaises(ApiError) as error:
            self.service.add_playlist_item(self.playlist_id, {"song_id": self.song_ids[0]})
        self.assertEqual(error.exception.status, 409)
        self.service.reorder_playlist(self.playlist_id, [self.song_ids[1], self.song_ids[0]])
        ordered = self.service.playlist_detail(self.playlist_id)["items"]
        self.assertEqual([item["song_id"] for item in ordered], [self.song_ids[1], self.song_ids[0]])
        self.service.review_playlist_item(self.playlist_id, self.song_ids[0], {"review_status": "approved", "review_note": "ok"})
        updated = self.service.update_playlist(self.playlist_id, {"status": "final"})
        self.assertEqual(updated["status"], "final")
        _, export = self.service.playlist_csv(self.playlist_id)
        self.assertIn(b"Bright", export)
        self.assertNotIn(b"Unknown", export)

    def test_import_is_idempotent_and_conflicting_duplicate_tags_are_preserved(self):
        records = [
            self._record(1, "A-1", "Original", 1, "Chart A"),
            self._record(2, "A-1", "Original", 0, "Chart B"),
        ]
        first_preview = preview(records)
        self.assertEqual(first_preview["duplicate_source_ids"][0]["row_count"], 2)
        self.assertEqual(first_preview["duplicate_conflict_groups"], 1)
        self.assertEqual(first_preview["duplicate_conflicts"][0]["tag_codes"], ["emotion_sadness"])
        output = execute_import(self.db, records, file_name="test.csv", file_hash="abc", preview_hash=first_preview["preview_hash"])
        self.assertEqual(output["counts"]["insert"], 1)
        self.assertEqual(output["counts"]["conflict"], 1)
        self.assertEqual(self._count("SELECT count(*) AS n FROM songs WHERE title = 'Original'"), 1)
        annotation = self._row("SELECT value, status FROM song_tag WHERE tag_code = 'emotion_sadness' AND song_id = (SELECT song_id FROM songs WHERE title='Original')")
        self.assertIsNone(annotation["value"])
        self.assertEqual(annotation["status"], "conflict")
        again = execute_import(self.db, records, file_name="test.csv", file_hash="abc", preview_hash=first_preview["preview_hash"])
        self.assertEqual(self._count("SELECT count(*) AS n FROM songs WHERE title = 'Original'"), 1)
        self.assertEqual(again["counts"]["conflict"], 2)
        self.assertEqual(self._count("SELECT count(*) AS n FROM song_sources WHERE source_category IN ('Chart A','Chart B')"), 2)

    def test_import_does_not_overwrite_human_reviewed_annotation(self):
        with self.db.transaction() as conn:
            song_id = self.db.insert_id(conn, """
                INSERT INTO songs (title, artist_display, created_at, updated_at) VALUES ('Reviewed', 'Reviewer', ?, ?)
            """, (now_iso(), now_iso()), "song_id")
            self.db.execute(conn, "INSERT INTO song_external_ids VALUES ('test_platform', 'reviewed-1', ?)", (song_id,))
            self.db.execute(conn, """
                INSERT INTO song_tag (song_id, tag_code, value, status, annotation_source, reviewed_by, reviewed_at)
                VALUES (?, 'emotion_sadness', 1, 'human_reviewed', 'audio_listening', 'reviewer', ?)
            """, (song_id, now_iso()))
        record = self._record(1, "reviewed-1", "Reviewed", 0)
        report = preview([record])
        result = execute_import(self.db, [record], file_name="again.csv", file_hash=None, preview_hash=report["preview_hash"])
        self.assertEqual(result["counts"]["conflict"], 1)
        current = self._row("SELECT value, status, reviewed_by FROM song_tag WHERE tag_code='emotion_sadness' AND song_id=(SELECT song_id FROM song_external_ids WHERE source_song_id='reviewed-1')")
        self.assertEqual((current["value"], current["status"], current["reviewed_by"]), (1, "human_reviewed", "reviewer"))

    def test_legacy_values_keep_unknown_distinct_from_zero(self):
        self.assertIsNone(_binary(""))
        self.assertIsNone(_binary("无匹配标签"))
        self.assertEqual(_binary('"0"'), 0)
        self.assertEqual(_binary("1"), 1)
        self.assertIsInstance(_binary("0, 无匹配标签"), str)

    def test_legacy_csv_ignores_blank_rows_and_keeps_source_row_numbers(self):
        csv_path = Path(self.temp.name) / "legacy.csv"
        csv_path.write_text(
            "来源,歌曲ID,歌曲名称,艺术家\n"
            "排行榜,1,First,Artist A\n"
            " , , , \n"
            "排行榜,2,Second,Artist B\n",
            encoding="utf-8-sig",
        )
        records, _ = read_legacy_csv(csv_path, "test_platform")
        self.assertEqual([record["source_song_id"] for record in records], ["1", "2"])
        self.assertEqual([record["row_number"] for record in records], [1, 3])

    def test_http_search_route_returns_json(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.service))
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{httpd.server_port}/api/songs?q=Bright") as response:
                payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["total"], 1)
            self.assertEqual(payload["items"][0]["title"], "Bright")
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)

    def test_synthetic_seed_is_repeatable_and_does_not_duplicate(self):
        path = Path(self.temp.name) / "seed.sqlite3"
        with patch.dict(os.environ, {"EMOTUNE_DATABASE_URL": f"sqlite:///{path.as_posix()}"}):
            seed_demo()
            seed_demo()
            seeded_db = Database()
            with seeded_db.read() as conn:
                count = seeded_db.execute(conn, "SELECT count(*) AS n FROM songs").fetchone()["n"]
                demo_categories = seeded_db.execute(conn, "SELECT count(*) AS n FROM song_sources WHERE source_category='synthetic_demo'").fetchone()["n"]
        self.assertEqual(count, 8)
        self.assertEqual(demo_categories, 8)

    def _record(self, row, source_id, title, value, category=None):
        return {
            "row_number": row, "source_platform": "test_platform", "source_song_id": source_id,
            "title": title, "artist_display": "Sample Artist", "album_title": None, "lyrics_raw": None,
            "source_url": None, "source_categories": [category] if category else [],
            "annotations": [{"tag_code": "emotion_sadness", "value": value,
                             "status": "consistent_unverified", "annotation_source": "legacy_lyrics"}],
            "chart_observations": [], "raw_record": {"row": row},
        }

    def _count(self, query):
        with self.db.read() as conn:
            return self.db.execute(conn, query).fetchone()["n"]

    def _row(self, query):
        with self.db.read() as conn:
            return dict(self.db.execute(conn, query).fetchone())


if __name__ == "__main__":
    unittest.main()
