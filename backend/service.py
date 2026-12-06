"""Application use cases. SQL stays in this layer so the demo HTTP server is thin."""

import csv
import io
from datetime import datetime, timezone

from importer import execute_import, preview as preview_import
from labels import ALL_LABELS, GEMS_MAPPING_VERSION, public_label


class ApiError(Exception):
    def __init__(self, status, code, message, details=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def as_dict(row):
    return dict(row) if row is not None else None


class EmoTuneService:
    def __init__(self, db):
        self.db = db

    def seed_label_dictionary(self):
        with self.db.transaction() as conn:
            for label in ALL_LABELS:
                self.db.execute(conn, """
                    INSERT INTO tags (tag_code, tag_name, category, definition)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(tag_code) DO UPDATE SET
                        tag_name = excluded.tag_name, category = excluded.category,
                        definition = excluded.definition
                """, (label["tag_code"], label["tag_name"], label["category"], label.get("definition")))

    def list_tags(self, category=None):
        with self.db.read() as conn:
            if category:
                rows = self.db.execute(conn, "SELECT * FROM tags WHERE category = ? ORDER BY tag_name", (category,)).fetchall()
            else:
                rows = self.db.execute(conn, "SELECT * FROM tags ORDER BY category, tag_name").fetchall()
        items = [public_label(as_dict(row)) for row in rows]
        return {"items": items, "total": len(items), "mapping_version": GEMS_MAPPING_VERSION}

    def list_charts(self):
        with self.db.read() as conn:
            rows = self.db.execute(conn, "SELECT chart_code, chart_name FROM charts ORDER BY chart_name").fetchall()
        items = [as_dict(row) for row in rows]
        return {"items": items, "total": len(items)}

    def _song_filters(self, conn, *, q=None, tag_code=None, tag_value=1, chart_code=None):
        where = []
        params = []
        if q:
            like = f"%{q.strip()}%"
            where.append("(lower(s.title) LIKE lower(?) OR lower(s.artist_display) LIKE lower(?) OR lower(coalesce(s.album_title, '')) LIKE lower(?))")
            params.extend([like, like, like])
        if tag_code:
            where.append("EXISTS (SELECT 1 FROM song_tag st WHERE st.song_id = s.song_id AND st.tag_code = ? AND st.value = ?)")
            params.extend([tag_code, tag_value])
        if chart_code:
            where.append("EXISTS (SELECT 1 FROM song_chart_observations sco WHERE sco.song_id = s.song_id AND sco.chart_code = ? AND sco.is_member = 1)")
            params.append(chart_code)
        return (" WHERE " + " AND ".join(where) if where else ""), params

    @staticmethod
    def _page(page, page_size):
        if page < 1 or page_size < 1 or page_size > 100:
            raise ApiError(422, "invalid_pagination", "page must be >= 1 and page_size must be between 1 and 100")
        return page, page_size, (page - 1) * page_size

    def list_songs(self, *, q=None, tag_code=None, tag_value=1, chart_code=None, page=1, page_size=20):
        page, page_size, offset = self._page(page, page_size)
        if tag_code and tag_code not in {label["tag_code"] for label in ALL_LABELS}:
            raise ApiError(422, "unknown_tag", f"Unknown tag_code: {tag_code}")
        if tag_value not in (0, 1):
            raise ApiError(422, "invalid_tag_value", "tag_value must be 0 or 1")
        with self.db.read() as conn:
            clause, params = self._song_filters(conn, q=q, tag_code=tag_code, tag_value=tag_value, chart_code=chart_code)
            total = self.db.execute(conn, "SELECT count(*) AS n FROM songs s" + clause, params).fetchone()["n"]
            rows = self.db.execute(conn, """
                SELECT s.song_id, s.title, s.artist_display, s.album_title, s.source_url
                FROM songs s
            """ + clause + " ORDER BY lower(s.title), s.song_id LIMIT ? OFFSET ?", (*params, page_size, offset)).fetchall()
        return {
            "items": [
                {**as_dict(row), "gems_rating": None, "gems_rating_available": False,
                 "annotation_note": "Historical lyric cues are available. GEMS listening ratings are unavailable."}
                for row in rows
            ],
            "page": page, "page_size": page_size, "total": total,
        }

    def song_detail(self, song_id):
        with self.db.read() as conn:
            song = as_dict(self.db.execute(conn, "SELECT * FROM songs WHERE song_id = ?", (song_id,)).fetchone())
            if not song:
                raise ApiError(404, "song_not_found", "Song not found")
            ext_ids = self.db.execute(conn, """
                SELECT source_platform, source_song_id FROM song_external_ids
                WHERE song_id = ? ORDER BY source_platform, source_song_id
            """, (song_id,)).fetchall()
            sources = self.db.execute(conn, "SELECT source_category FROM song_sources WHERE song_id = ? ORDER BY source_category", (song_id,)).fetchall()
            tags = self.db.execute(conn, """
                SELECT st.*, t.tag_name, t.category, t.definition
                FROM song_tag st JOIN tags t ON t.tag_code = st.tag_code
                WHERE st.song_id = ? ORDER BY t.category, t.tag_name
            """, (song_id,)).fetchall()
            charts = self.db.execute(conn, """
                SELECT sco.chart_code, c.chart_name, sco.is_member, sco.observation_status,
                       ib.imported_at
                FROM song_chart_observations sco
                JOIN charts c ON c.chart_code = sco.chart_code
                JOIN import_batch ib ON ib.import_batch_id = sco.import_batch_id
                WHERE sco.song_id = ? ORDER BY ib.imported_at DESC, c.chart_name
            """, (song_id,)).fetchall()
        tag_items = []
        for row in tags:
            item = public_label(as_dict(row))
            item.update({k: row[k] for k in (
                "value", "status", "annotation_source", "annotation_version", "review_note", "reviewed_by", "reviewed_at"
            )})
            item["legacy_lyrics_value"] = row["value"] if item["label_basis"] == "legacy_lyrics" else None
            tag_items.append(item)
        latest_charts = {}
        for row in charts:
            latest_charts.setdefault(row["chart_code"], as_dict(row))
        song["source_ids"] = [as_dict(row) for row in ext_ids]
        song["source_categories"] = [{"排行榜": "Charts", "热门歌手": "Popular artists"}.get(row["source_category"], row["source_category"]) for row in sources]
        song["annotations"] = tag_items
        song["chart_observations"] = list(latest_charts.values())
        song["gems_rating"] = None
        song["gems_rating_available"] = False
        return song

    def create_campaign(self, body):
        self._required_text(body, "campaign_name")
        self._required_text(body, "brand_name")
        now = now_iso()
        with self.db.transaction() as conn:
            brand = self.db.execute(conn, "SELECT brand_id FROM brand WHERE lower(brand_name) = lower(?)", (body["brand_name"].strip(),)).fetchone()
            brand_id = brand["brand_id"] if brand else self.db.insert_id(
                conn, "INSERT INTO brand (brand_name) VALUES (?)", (body["brand_name"].strip(),), "brand_id"
            )
            campaign_id = self.db.insert_id(conn, """
                INSERT INTO campaign (brand_id, campaign_name, scenario, brief, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (brand_id, body["campaign_name"].strip(), body.get("scenario"), body.get("brief"), now), "campaign_id")
        return self.get_campaign(campaign_id)

    @staticmethod
    def _required_text(body, field):
        value = body.get(field) if isinstance(body, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ApiError(422, "validation_error", f"{field} is required")

    def list_campaigns(self):
        with self.db.read() as conn:
            rows = self.db.execute(conn, """
                SELECT c.*, b.brand_name FROM campaign c JOIN brand b ON b.brand_id = c.brand_id
                ORDER BY c.created_at DESC, c.campaign_id DESC
            """).fetchall()
        return {"items": [as_dict(row) for row in rows], "total": len(rows)}

    def get_campaign(self, campaign_id):
        with self.db.read() as conn:
            row = self.db.execute(conn, """
                SELECT c.*, b.brand_name FROM campaign c JOIN brand b ON b.brand_id = c.brand_id
                WHERE c.campaign_id = ?
            """, (campaign_id,)).fetchone()
            if not row:
                raise ApiError(404, "campaign_not_found", "Campaign not found")
            tags = self.db.execute(conn, """
                SELECT ct.*, t.tag_name, t.category FROM campaign_tag ct JOIN tags t ON t.tag_code = ct.tag_code
                WHERE ct.campaign_id = ? ORDER BY ct.rule_type, t.tag_name
            """, (campaign_id,)).fetchall()
        result = as_dict(row)
        result["tags"] = [as_dict(item) for item in tags]
        return result

    def update_campaign(self, campaign_id, body):
        if not isinstance(body, dict) or not body:
            raise ApiError(422, "validation_error", "At least one campaign field is required")
        allowed = {"campaign_name", "scenario", "brief"}
        unknown = set(body) - allowed
        if unknown:
            raise ApiError(422, "validation_error", f"Unsupported fields: {', '.join(sorted(unknown))}")
        if "campaign_name" in body and (not isinstance(body["campaign_name"], str) or not body["campaign_name"].strip()):
            raise ApiError(422, "validation_error", "campaign_name cannot be empty")
        with self.db.transaction() as conn:
            exists = self.db.execute(conn, "SELECT 1 FROM campaign WHERE campaign_id = ?", (campaign_id,)).fetchone()
            if not exists:
                raise ApiError(404, "campaign_not_found", "Campaign not found")
            assignments = ", ".join(f"{key} = ?" for key in body)
            values = [v.strip() if key == "campaign_name" else v for key, v in body.items()]
            self.db.execute(conn, f"UPDATE campaign SET {assignments} WHERE campaign_id = ?", (*values, campaign_id))
        return self.get_campaign(campaign_id)

    def replace_campaign_tags(self, campaign_id, items):
        if not isinstance(items, list):
            raise ApiError(422, "validation_error", "tags must be an array")
        seen = set()
        clean = []
        for item in items:
            if not isinstance(item, dict):
                raise ApiError(422, "validation_error", "Each tag rule must be an object")
            code = item.get("tag_code")
            rule = item.get("rule_type")
            weight = item.get("weight")
            if code not in {label["tag_code"] for label in ALL_LABELS}:
                raise ApiError(422, "unknown_tag", f"Unknown tag_code: {code}")
            if code in seen:
                raise ApiError(422, "duplicate_tag", f"Only one rule per tag is allowed: {code}")
            if rule not in {"required", "preferred", "excluded"}:
                raise ApiError(422, "invalid_rule_type", "rule_type must be required, preferred, or excluded")
            if rule == "preferred":
                if not isinstance(weight, int) or isinstance(weight, bool) or weight <= 0:
                    raise ApiError(422, "invalid_weight", "preferred rules require a positive integer weight")
            elif weight is not None:
                raise ApiError(422, "invalid_weight", "weight is only allowed for preferred rules")
            seen.add(code)
            clean.append((code, rule, weight))
        with self.db.transaction() as conn:
            if not self.db.execute(conn, "SELECT 1 FROM campaign WHERE campaign_id = ?", (campaign_id,)).fetchone():
                raise ApiError(404, "campaign_not_found", "Campaign not found")
            self.db.execute(conn, "DELETE FROM campaign_tag WHERE campaign_id = ?", (campaign_id,))
            for code, rule, weight in clean:
                self.db.execute(conn, "INSERT INTO campaign_tag (campaign_id, tag_code, rule_type, weight) VALUES (?, ?, ?, ?)", (campaign_id, code, rule, weight))
        return self.get_campaign(campaign_id)

    def campaign_matches(self, campaign_id, *, q=None, chart_code=None, page=1, page_size=20, include_unmatched=False):
        page, page_size, offset = self._page(page, page_size)
        with self.db.read() as conn:
            campaign = self.db.execute(conn, "SELECT campaign_id FROM campaign WHERE campaign_id = ?", (campaign_id,)).fetchone()
            if not campaign:
                raise ApiError(404, "campaign_not_found", "Campaign not found")
            rules = [as_dict(row) for row in self.db.execute(conn, "SELECT * FROM campaign_tag WHERE campaign_id = ?", (campaign_id,)).fetchall()]
            clause, params = self._song_filters(conn, q=q, chart_code=chart_code)
            songs = self.db.execute(conn, "SELECT s.* FROM songs s" + clause + " ORDER BY s.song_id", params).fetchall()
            codes = [r["tag_code"] for r in rules]
            annotations = {}
            if codes and songs:
                song_ids = [row["song_id"] for row in songs]
                tag_marks = ",".join("?" for _ in codes)
                for start in range(0, len(song_ids), 500):
                    chunk = song_ids[start:start + 500]
                    song_marks = ",".join("?" for _ in chunk)
                    rows = self.db.execute(conn, f"""
                        SELECT song_id, tag_code, value, status, annotation_source
                        FROM song_tag WHERE song_id IN ({song_marks}) AND tag_code IN ({tag_marks})
                    """, (*chunk, *codes)).fetchall()
                    for row in rows:
                        annotations.setdefault(row["song_id"], {})[row["tag_code"]] = as_dict(row)

        candidates = []
        decision_counts = {"eligible": 0, "needs_review": 0, "excluded": 0}
        for song_row in songs:
            song = as_dict(song_row)
            song_annotations = annotations.get(song["song_id"], {})
            hard_fail = []
            hard_unknown = []
            required_hits = []
            excluded_clear = []
            preferred_hits = []
            preferred_unknown = []
            score = 0
            for rule in rules:
                annotation = song_annotations.get(rule["tag_code"])
                value = annotation["value"] if annotation else None
                tag_name = next((label["tag_name"] for label in ALL_LABELS if label["tag_code"] == rule["tag_code"]), rule["tag_code"])
                item = {"tag_code": rule["tag_code"], "tag_name": tag_name}
                if rule["rule_type"] == "required":
                    if value == 1:
                        required_hits.append(item)
                    elif value == 0:
                        hard_fail.append({**item, "reason": "confirmed_not_present"})
                    else:
                        hard_unknown.append({**item, "reason": "missing_or_unresolved"})
                elif rule["rule_type"] == "excluded":
                    if value == 0:
                        excluded_clear.append(item)
                    elif value == 1:
                        hard_fail.append({**item, "reason": "confirmed_excluded_tag"})
                    else:
                        hard_unknown.append({**item, "reason": "missing_or_unresolved"})
                elif value == 1:
                    preferred_hits.append(item)
                    score += rule["weight"] or 0
                elif value is None:
                    preferred_unknown.append(item)
            decision = "excluded" if hard_fail else ("needs_review" if hard_unknown else "eligible")
            decision_counts[decision] += 1
            if decision == "eligible" or include_unmatched:
                candidates.append({
                    "song_id": song["song_id"], "title": song["title"], "artist_display": song["artist_display"],
                    "album_title": song["album_title"], "source_url": song["source_url"],
                    "eligibility": decision, "score": score, "matched_required_tags": required_hits,
                    "matched_preferred_tags": preferred_hits, "verified_exclusion_checks": excluded_clear,
                    "unknown_preferred_tags": preferred_unknown, "unresolved_hard_conditions": hard_unknown,
                    "failed_hard_conditions": hard_fail,
                    "match_basis": "legacy_annotation_screen",
                    "gems_rating": None, "gems_rating_available": False,
                    "explanation": self._match_explanation(decision, required_hits, preferred_hits, hard_fail, hard_unknown),
                })
        candidates.sort(key=lambda item: (item["eligibility"] != "eligible", -item["score"], item["song_id"]))
        total = len(candidates)
        page_items = candidates[offset:offset + page_size]
        return {
            "items": page_items, "page": page, "page_size": page_size, "total": total,
            "decision_counts": decision_counts,
            "matching_note": "Lyric annotations support prescreening. Listening ratings require separate evidence.",
            "mapping_version": GEMS_MAPPING_VERSION,
        }

    @staticmethod
    def _match_explanation(decision, required, preferred, failed, unknown):
        if decision == "excluded":
            names = ", ".join(item["tag_name"] for item in failed)
            return f"Failed hard rules: {names}."
        pieces = []
        if required:
            pieces.append("Required lyric cues are present")
        if preferred:
            pieces.append("Preferred cues present: " + ", ".join(item["tag_name"] for item in preferred))
        if decision == "needs_review":
            pieces.append("Unresolved hard rules: " + ", ".join(item["tag_name"] for item in unknown))
        if not pieces:
            pieces.append("No positive lyric cues contributed to this score")
        return "; ".join(pieces) + "."

    def create_playlist(self, campaign_id, body):
        self._required_text(body, "playlist_name")
        now = now_iso()
        with self.db.transaction() as conn:
            if not self.db.execute(conn, "SELECT 1 FROM campaign WHERE campaign_id = ?", (campaign_id,)).fetchone():
                raise ApiError(404, "campaign_not_found", "Campaign not found")
            playlist_id = self.db.insert_id(conn, """
                INSERT INTO playlist (campaign_id, playlist_name, status, created_at, updated_at)
                VALUES (?, ?, 'draft', ?, ?)
            """, (campaign_id, body["playlist_name"].strip(), now, now), "playlist_id")
        return self.playlist_detail(playlist_id)

    def playlist_detail(self, playlist_id):
        with self.db.read() as conn:
            playlist = as_dict(self.db.execute(conn, """
                SELECT p.*, c.campaign_name, b.brand_name FROM playlist p
                JOIN campaign c ON c.campaign_id = p.campaign_id
                JOIN brand b ON b.brand_id = c.brand_id
                WHERE p.playlist_id = ?
            """, (playlist_id,)).fetchone())
            if not playlist:
                raise ApiError(404, "playlist_not_found", "Playlist not found")
            rows = self.db.execute(conn, """
                SELECT pi.playlist_id, pi.song_id, pi.position, pi.selection_note, pi.review_status,
                       pi.review_note, s.title, s.artist_display, s.album_title
                FROM playlist_item pi JOIN songs s ON s.song_id = pi.song_id
                WHERE pi.playlist_id = ? ORDER BY pi.position
            """, (playlist_id,)).fetchall()
        playlist["items"] = [as_dict(row) for row in rows]
        return playlist

    def update_playlist(self, playlist_id, body):
        if not isinstance(body, dict) or not body:
            raise ApiError(422, "validation_error", "At least one playlist field is required")
        allowed = {"playlist_name", "status"}
        unknown = set(body) - allowed
        if unknown:
            raise ApiError(422, "validation_error", f"Unsupported fields: {', '.join(sorted(unknown))}")
        if "playlist_name" in body and (not isinstance(body["playlist_name"], str) or not body["playlist_name"].strip()):
            raise ApiError(422, "validation_error", "playlist_name cannot be empty")
        if "status" in body and body["status"] not in {"draft", "final"}:
            raise ApiError(422, "invalid_playlist_status", "status must be draft or final")
        with self.db.transaction() as conn:
            if not self.db.execute(conn, "SELECT 1 FROM playlist WHERE playlist_id = ?", (playlist_id,)).fetchone():
                raise ApiError(404, "playlist_not_found", "Playlist not found")
            fields = {key: (value.strip() if key == "playlist_name" else value) for key, value in body.items()}
            fields["updated_at"] = now_iso()
            assignments = ", ".join(f"{key} = ?" for key in fields)
            self.db.execute(conn, f"UPDATE playlist SET {assignments} WHERE playlist_id = ?", (*fields.values(), playlist_id))
        return self.playlist_detail(playlist_id)

    def add_playlist_item(self, playlist_id, body):
        song_id = body.get("song_id") if isinstance(body, dict) else None
        if not isinstance(song_id, int) or isinstance(song_id, bool) or song_id <= 0:
            raise ApiError(422, "validation_error", "song_id must be a positive integer")
        with self.db.transaction() as conn:
            if not self.db.execute(conn, "SELECT 1 FROM playlist WHERE playlist_id = ?", (playlist_id,)).fetchone():
                raise ApiError(404, "playlist_not_found", "Playlist not found")
            if not self.db.execute(conn, "SELECT 1 FROM songs WHERE song_id = ?", (song_id,)).fetchone():
                raise ApiError(404, "song_not_found", "Song not found")
            exists = self.db.execute(conn, "SELECT 1 FROM playlist_item WHERE playlist_id = ? AND song_id = ?", (playlist_id, song_id)).fetchone()
            if exists:
                raise ApiError(409, "duplicate_playlist_item", "Song is already in this playlist")
            position = self.db.execute(conn, "SELECT coalesce(max(position), 0) + 1 AS n FROM playlist_item WHERE playlist_id = ?", (playlist_id,)).fetchone()["n"]
            self.db.execute(conn, """
                INSERT INTO playlist_item (playlist_id, song_id, position, selection_note, review_status, review_note)
                VALUES (?, ?, ?, ?, 'pending', NULL)
            """, (playlist_id, song_id, position, body.get("selection_note")))
            self.db.execute(conn, "UPDATE playlist SET updated_at = ? WHERE playlist_id = ?", (now_iso(), playlist_id))
        return self.playlist_detail(playlist_id)

    def remove_playlist_item(self, playlist_id, song_id):
        with self.db.transaction() as conn:
            deleted = self.db.execute(conn, "DELETE FROM playlist_item WHERE playlist_id = ? AND song_id = ?", (playlist_id, song_id)).rowcount
            if not deleted:
                raise ApiError(404, "playlist_item_not_found", "Playlist item not found")
            self.db.execute(conn, "UPDATE playlist SET updated_at = ? WHERE playlist_id = ?", (now_iso(), playlist_id))
        return self.playlist_detail(playlist_id)

    def review_playlist_item(self, playlist_id, song_id, body):
        status = body.get("review_status") if isinstance(body, dict) else None
        if status not in {"pending", "approved", "rejected"}:
            raise ApiError(422, "invalid_review_status", "review_status must be pending, approved, or rejected")
        with self.db.transaction() as conn:
            updated = self.db.execute(conn, """
                UPDATE playlist_item SET review_status = ?, review_note = ?
                WHERE playlist_id = ? AND song_id = ?
            """, (status, body.get("review_note"), playlist_id, song_id)).rowcount
            if not updated:
                raise ApiError(404, "playlist_item_not_found", "Playlist item not found")
            self.db.execute(conn, "UPDATE playlist SET updated_at = ? WHERE playlist_id = ?", (now_iso(), playlist_id))
        return self.playlist_detail(playlist_id)

    def reorder_playlist(self, playlist_id, song_ids):
        if not isinstance(song_ids, list) or any(not isinstance(value, int) or isinstance(value, bool) for value in song_ids):
            raise ApiError(422, "validation_error", "song_ids must be an array of integer song IDs")
        if len(song_ids) != len(set(song_ids)):
            raise ApiError(422, "duplicate_song_id", "song_ids cannot contain duplicates")
        with self.db.transaction() as conn:
            current_rows = self.db.execute(conn, "SELECT song_id, position FROM playlist_item WHERE playlist_id = ?", (playlist_id,)).fetchall()
            if not self.db.execute(conn, "SELECT 1 FROM playlist WHERE playlist_id = ?", (playlist_id,)).fetchone():
                raise ApiError(404, "playlist_not_found", "Playlist not found")
            current = {row["song_id"] for row in current_rows}
            if set(song_ids) != current:
                raise ApiError(422, "incomplete_order", "song_ids must contain every playlist song exactly once")
            if song_ids:
                delta = max(row["position"] for row in current_rows) + len(song_ids) + 1
                self.db.execute(conn, "UPDATE playlist_item SET position = position + ? WHERE playlist_id = ?", (delta, playlist_id))
                for position, song_id in enumerate(song_ids, start=1):
                    self.db.execute(conn, "UPDATE playlist_item SET position = ? WHERE playlist_id = ? AND song_id = ?", (position, playlist_id, song_id))
            self.db.execute(conn, "UPDATE playlist SET updated_at = ? WHERE playlist_id = ?", (now_iso(), playlist_id))
        return self.playlist_detail(playlist_id)

    def playlist_csv(self, playlist_id, *, approved_only=True):
        with self.db.read() as conn:
            playlist = self.db.execute(conn, "SELECT playlist_id, playlist_name FROM playlist WHERE playlist_id = ?", (playlist_id,)).fetchone()
            if not playlist:
                raise ApiError(404, "playlist_not_found", "Playlist not found")
            sql = """
                SELECT pi.position, s.title, s.artist_display, s.album_title, pi.review_status,
                       pi.selection_note, pi.review_note
                FROM playlist_item pi JOIN songs s ON s.song_id = pi.song_id
                WHERE pi.playlist_id = ?
            """
            params = [playlist_id]
            if approved_only:
                sql += " AND pi.review_status = 'approved'"
            sql += " ORDER BY pi.position"
            rows = self.db.execute(conn, sql, params).fetchall()
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["position", "title", "artist_display", "album_title", "review_status", "selection_note", "review_note"])
        for row in rows:
            writer.writerow([row[k] for k in ("position", "title", "artist_display", "album_title", "review_status", "selection_note", "review_note")])
        return playlist["playlist_name"], output.getvalue().encode("utf-8-sig")

    def import_preview(self, records):
        return preview_import(records)

    def import_execute(self, body):
        if not isinstance(body, dict) or not isinstance(body.get("records"), list):
            raise ApiError(422, "validation_error", "records must be an array")
        try:
            return execute_import(
                self.db, body["records"], file_name=body.get("file_name") or "api-import",
                file_hash=body.get("file_hash"), preview_hash=body.get("preview_hash"),
            )
        except ValueError as exc:
            raise ApiError(409, "preview_mismatch", str(exc)) from exc
