"""Create a small, explicitly synthetic dataset for API and D's page integration."""

from db import Database
from service import EmoTuneService, now_iso


def seed():
    db = Database()
    db.init_demo_schema()
    service = EmoTuneService(db)
    service.seed_label_dictionary()
    now = now_iso()
    songs = [
        ("First Light", "Mira North", "Paper Skies", 0),
        ("Quiet Harbor", "The Lanterns", "Night Letters", 1),
        ("Run With It", "Mira North & The Lanterns", "Open Roads", 0),
        ("Old Photograph", "Jun Park", "Rooms", 0),
        ("Tomorrow Again", "Jun Park", "Rooms", 1),
        ("No Label Yet", "Sora Vale", None, 0),
        ("Conflicted Sample", "The Lanterns", "Night Letters", 1),
        ("Unverified Calm", "Mira North", "Paper Skies", 0),
    ]
    tag_values = [
        {"emotion_joy": 1, "emotion_strength": 1, "legacy_tag_29": 0},
        {"emotion_calm": 1, "emotion_tension": 0, "legacy_tag_29": 1},
        {"emotion_joy": 1, "emotion_strength": 1, "legacy_tag_31": 1},
        {"emotion_nostalgia": 1, "emotion_sadness": 1, "legacy_tag_29": 1},
        {"emotion_joy": 0, "emotion_strength": 1, "legacy_tag_34": 1},
        {},
        {"emotion_joy": None, "emotion_tension": 1, "legacy_tag_29": 0},
        {"emotion_calm": 1, "emotion_joy": 1},
    ]
    statuses = [
        "consistent_unverified", "consistent_unverified", "consistent_unverified", "consistent_unverified",
        "consistent_unverified", "unknown", "conflict", "consistent_unverified",
    ]
    with db.transaction() as conn:
        if db.execute(conn, "SELECT count(*) AS n FROM songs").fetchone()["n"]:
            print("Demo data already exists; leaving it unchanged.")
            return
        brand_id = db.insert_id(conn, "INSERT INTO brand (brand_name) VALUES (?)", ("Demo Brand",), "brand_id")
        campaign_id = db.insert_id(conn, """
            INSERT INTO campaign (brand_id, campaign_name, scenario, brief, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (brand_id, "Spring Launch", "Outdoor event", "Upbeat, hopeful music with no confirmed sadness", now), "campaign_id")
        for index, ((title, artist, album, _), values, overall_status) in enumerate(zip(songs, tag_values, statuses), start=1):
            song_id = db.insert_id(conn, """
                INSERT INTO songs (title, artist_display, album_title, lyrics_raw, source_url, created_at, updated_at)
                VALUES (?, ?, ?, NULL, NULL, ?, ?)
            """, (title, artist, album, now, now), "song_id")
            db.execute(conn, "INSERT INTO song_external_ids (source_platform, source_song_id, song_id) VALUES (?, ?, ?)", ("demo", f"D{index:03d}", song_id))
            db.execute(conn, "INSERT INTO song_sources (song_id, source_category) VALUES (?, ?)", (song_id, "synthetic_demo"))
            for code, value in values.items():
                status = "unknown" if value is None else ("conflict" if overall_status == "conflict" and code == "emotion_joy" else "consistent_unverified")
                db.execute(conn, """
                    INSERT INTO song_tag (song_id, tag_code, value, status, annotation_source, annotation_version,
                                          review_note, reviewed_by, reviewed_at)
                    VALUES (?, ?, ?, ?, 'legacy_lyrics', NULL, NULL, NULL, NULL)
                """, (song_id, code, None if status in {"unknown", "conflict"} else value, status))

        db.execute(conn, "INSERT INTO charts (chart_code, chart_name) VALUES (?, ?)", ("demo_upbeat", "Synthetic upbeat sample"))
        batch_id = db.insert_id(conn, """
            INSERT INTO import_batch (file_name, file_hash, imported_at, status) VALUES (?, NULL, ?, 'completed')
        """, ("synthetic_demo", now), "import_batch_id")
        db.execute(conn, """
            INSERT INTO song_chart_observations (song_id, chart_code, import_batch_id, is_member, observation_status)
            SELECT song_id, 'demo_upbeat', ?, 1, 'observed' FROM song_external_ids
            WHERE source_platform = 'demo' AND source_song_id IN ('D001', 'D003', 'D005')
        """, (batch_id,))
        playlist_id = db.insert_id(conn, """
            INSERT INTO playlist (campaign_id, playlist_name, status, created_at, updated_at)
            VALUES (?, ?, 'draft', ?, ?)
        """, (campaign_id, "Spring Launch Draft", now, now), "playlist_id")
        db.execute(conn, "INSERT INTO playlist_item (playlist_id, song_id, position, selection_note, review_status) VALUES (?, 1, 1, ?, 'pending')", (playlist_id, "Synthetic example item"))
    print("Created synthetic demo records: 8 songs, sample tags, one campaign and one playlist.")


if __name__ == "__main__":
    seed()
