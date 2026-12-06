"""Preflight and idempotent import of the normalized song records."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json

from labels import LABEL_BY_CODE


VALID_RULE_STATUSES = {"consistent_unverified", "conflict", "needs_review", "unknown", "human_reviewed"}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical_hash(records):
    payload = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_records(records):
    errors_by_index = {}
    normalized = []
    if not isinstance(records, list):
        return [], [{"row_number": None, "errors": ["records must be a JSON array"]}]
    if len(records) > 20000:
        return [], [{"row_number": None, "errors": ["a single import is limited to 20000 rows"]}]

    seen_rows = set()
    for index, original in enumerate(records, start=1):
        errors = []
        if not isinstance(original, dict):
            errors.append("record must be a JSON object")
            row = {"row_number": index, "raw_record": original}
        else:
            row = dict(original)
        row_number = row.get("row_number", index)
        if not isinstance(row_number, int) or isinstance(row_number, bool) or row_number <= 0:
            errors.append("row_number must be a positive integer")
            row_number = index
        if row_number in seen_rows:
            errors.append("row_number must be unique within the batch")
        seen_rows.add(row_number)
        row["row_number"] = row_number

        for field in ("source_platform", "source_song_id", "title", "artist_display"):
            value = row.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{field} is required and must be non-empty text")
            else:
                row[field] = value.strip()
        for field in ("album_title", "lyrics_raw", "source_url"):
            value = row.get(field)
            row[field] = value.strip() if isinstance(value, str) and value.strip() else None

        categories = row.get("source_categories", [])
        if not isinstance(categories, list) or any(not isinstance(v, str) or not v.strip() for v in categories):
            errors.append("source_categories must be an array of non-empty strings")
            categories = []
        row["source_categories"] = sorted({v.strip() for v in categories})

        annotations = row.get("annotations", [])
        if not isinstance(annotations, list):
            errors.append("annotations must be an array")
            annotations = []
        seen_tags = set()
        clean_annotations = []
        for annotation in annotations:
            if not isinstance(annotation, dict):
                errors.append("each annotation must be an object")
                continue
            code = annotation.get("tag_code")
            if not isinstance(code, str) or code not in LABEL_BY_CODE:
                errors.append(f"unknown tag_code: {code!r}")
                continue
            if code in seen_tags:
                errors.append(f"duplicate annotation tag_code: {code}")
                continue
            seen_tags.add(code)
            value = annotation.get("value")
            if value not in (None, 0, 1) or isinstance(value, bool):
                errors.append(f"{code}: value must be 0, 1, or null")
                continue
            status = annotation.get("status")
            if status not in VALID_RULE_STATUSES:
                errors.append(f"{code}: invalid annotation status")
                continue
            if value is None and status not in {"conflict", "needs_review", "unknown"}:
                errors.append(f"{code}: null value requires conflict, needs_review, or unknown status")
            if value in (0, 1) and status not in {"consistent_unverified", "human_reviewed"}:
                errors.append(f"{code}: explicit value requires consistent_unverified or human_reviewed status")
            if status == "human_reviewed" and (not annotation.get("reviewed_by") or not annotation.get("reviewed_at")):
                errors.append(f"{code}: human_reviewed requires reviewed_by and reviewed_at")
            clean_annotations.append({
                "tag_code": code,
                "value": value,
                "status": status,
                "annotation_source": annotation.get("annotation_source") or "legacy_lyrics",
                "annotation_version": annotation.get("annotation_version"),
                "review_note": annotation.get("review_note"),
                "reviewed_by": annotation.get("reviewed_by"),
                "reviewed_at": annotation.get("reviewed_at"),
            })
        row["annotations"] = clean_annotations

        charts = row.get("chart_observations", [])
        if not isinstance(charts, list):
            errors.append("chart_observations must be an array")
            charts = []
        clean_charts = []
        seen_charts = set()
        for observation in charts:
            if not isinstance(observation, dict):
                errors.append("each chart observation must be an object")
                continue
            code = observation.get("chart_code")
            name = observation.get("chart_name") or code
            value = observation.get("is_member")
            if not isinstance(code, str) or not code.strip() or not isinstance(name, str) or not name.strip():
                errors.append("chart_code and chart_name must be non-empty text")
                continue
            code = code.strip()
            if code in seen_charts:
                errors.append(f"duplicate chart_code: {code}")
                continue
            seen_charts.add(code)
            if value not in (None, 0, 1) or isinstance(value, bool):
                errors.append(f"{code}: is_member must be 0, 1, or null")
                continue
            clean_charts.append({
                "chart_code": code,
                "chart_name": name.strip(),
                "is_member": value,
                "observation_status": observation.get("observation_status") or ("observed" if value is not None else "unknown"),
            })
        row["chart_observations"] = clean_charts
        raw = row.get("raw_record", original)
        if not isinstance(raw, (dict, list, str, int, float, bool)) and raw is not None:
            errors.append("raw_record must be JSON serializable")
            raw = {}
        row["raw_record"] = raw
        try:
            json.dumps(raw, ensure_ascii=False)
        except (TypeError, ValueError):
            errors.append("raw_record must be JSON serializable")
            row["raw_record"] = {}

        normalized.append(row)
        if errors:
            errors_by_index[index] = {"row_number": row_number, "errors": errors}

    id_counts = Counter(
        (row.get("source_platform"), row.get("source_song_id"))
        for row in normalized
        if row.get("source_platform") and row.get("source_song_id")
    )
    duplicates = [
        {"source_platform": key[0], "source_song_id": key[1], "row_count": count}
        for key, count in sorted(id_counts.items()) if count > 1
    ]
    grouped = defaultdict(list)
    for row in normalized:
        if row.get("source_platform") and row.get("source_song_id"):
            grouped[(row["source_platform"], row["source_song_id"])].append(row)
    duplicate_conflicts = []
    for key, group in sorted(grouped.items()):
        if len(group) < 2:
            continue
        fields = []
        for field in ("title", "artist_display"):
            values = {row.get(field) for row in group if row.get(field)}
            if len(values) > 1:
                fields.append(field)
        annotation_values = defaultdict(set)
        chart_values = defaultdict(set)
        for row in group:
            for item in row["annotations"]:
                if item["value"] is not None:
                    annotation_values[item["tag_code"]].add(item["value"])
            for item in row["chart_observations"]:
                if item["is_member"] is not None:
                    chart_values[item["chart_code"]].add(item["is_member"])
        tag_codes = sorted(code for code, values in annotation_values.items() if len(values) > 1)
        chart_codes = sorted(code for code, values in chart_values.items() if len(values) > 1)
        if fields or tag_codes or chart_codes:
            duplicate_conflicts.append({
                "source_platform": key[0], "source_song_id": key[1],
                "fields": fields, "tag_codes": tag_codes, "chart_codes": chart_codes,
            })
    return normalized, list(errors_by_index.values()), duplicates, duplicate_conflicts


def preview(records):
    normalized, errors, duplicates, duplicate_conflicts = validate_records(records)
    return {
        "preview_hash": canonical_hash(records),
        "row_count": len(records) if isinstance(records, list) else 0,
        "valid_rows": len(normalized) - len(errors),
        "invalid_rows": len(errors),
        "duplicate_source_ids": duplicates,
        "duplicate_conflicts": duplicate_conflicts,
        "duplicate_conflict_groups": len(duplicate_conflicts),
        "errors": errors,
        "valid_rows_to_process": len(normalized) - len(errors),
        "invalid_rows_to_audit": len(errors),
        "note": "Legacy annotations supply lyric cues. GEMS listening ratings are unavailable.",
    }


def _get(db, conn, sql, params=()):
    row = db.execute(conn, sql, params).fetchone()
    return dict(row) if row is not None else None


def _rows(db, conn, sql, params=()):
    return [dict(row) for row in db.execute(conn, sql, params).fetchall()]


def _insert_annotation(db, conn, song_id, item):
    db.execute(conn, """
        INSERT INTO song_tag
            (song_id, tag_code, value, status, annotation_source, annotation_version,
             review_note, reviewed_by, reviewed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        song_id, item["tag_code"], item["value"], item["status"], item["annotation_source"],
        item.get("annotation_version"), item.get("review_note"), item.get("reviewed_by"), item.get("reviewed_at"),
    ))


def _apply_annotation(db, conn, song_id, item):
    current = _get(db, conn, "SELECT * FROM song_tag WHERE song_id = ? AND tag_code = ?", (song_id, item["tag_code"]))
    if current is None:
        _insert_annotation(db, conn, song_id, item)
        return True, False
    incoming_value = item["value"]
    if current["status"] == "human_reviewed":
        if incoming_value is None or incoming_value == current["value"]:
            return False, False
        return False, True
    if current["status"] == "conflict":
        return False, incoming_value is not None
    if incoming_value is None:
        return False, False
    if current["value"] is None:
        db.execute(conn, """
            UPDATE song_tag SET value = ?, status = ?, annotation_source = ?, annotation_version = ?,
                review_note = ?, reviewed_by = ?, reviewed_at = ?
            WHERE song_id = ? AND tag_code = ?
        """, (
            incoming_value, item["status"], item["annotation_source"], item.get("annotation_version"),
            item.get("review_note"), item.get("reviewed_by"), item.get("reviewed_at"), song_id, item["tag_code"],
        ))
        return True, False
    if current["value"] == incoming_value:
        return False, False
    note = "Conflicting imported values; manual review required."
    db.execute(conn, """
        UPDATE song_tag SET value = NULL, status = 'conflict', review_note = ?
        WHERE song_id = ? AND tag_code = ?
    """, (note, song_id, item["tag_code"]))
    return True, True


def _apply_chart(db, conn, song_id, item, batch_id):
    db.execute(conn, """
        INSERT INTO charts (chart_code, chart_name) VALUES (?, ?)
        ON CONFLICT(chart_code) DO NOTHING
    """, (item["chart_code"], item["chart_name"]))
    existing = _get(db, conn, """
        SELECT is_member FROM song_chart_observations
        WHERE song_id = ? AND chart_code = ? AND import_batch_id = ?
    """, (song_id, item["chart_code"], batch_id))
    old = existing["is_member"] if existing else None
    value = 1 if 1 in (old, item["is_member"]) else (0 if 0 in (old, item["is_member"]) else None)
    status = "observed" if value is not None else "unknown"
    db.execute(conn, """
        INSERT INTO song_chart_observations
            (song_id, chart_code, import_batch_id, is_member, observation_status)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(song_id, chart_code, import_batch_id) DO UPDATE SET
            is_member = excluded.is_member, observation_status = excluded.observation_status
    """, (song_id, item["chart_code"], batch_id, value, status))


def _process_row(db, conn, row, batch_id):
    now = utc_now()
    ext = _get(db, conn, """
        SELECT song_id FROM song_external_ids
        WHERE source_platform = ? AND source_song_id = ?
    """, (row["source_platform"], row["source_song_id"]))
    changed = False
    conflict = False
    is_new = ext is None
    if ext is None:
        song_id = db.insert_id(conn, """
            INSERT INTO songs (title, artist_display, album_title, lyrics_raw, source_url, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            row["title"], row["artist_display"], row.get("album_title"), row.get("lyrics_raw"),
            row.get("source_url"), now, now,
        ), "song_id")
        db.execute(conn, """
            INSERT INTO song_external_ids (source_platform, source_song_id, song_id) VALUES (?, ?, ?)
        """, (row["source_platform"], row["source_song_id"], song_id))
        changed = True
        action = "insert"
    else:
        song_id = ext["song_id"]
        current = _get(db, conn, "SELECT * FROM songs WHERE song_id = ?", (song_id,))
        if current["title"] != row["title"] or current["artist_display"] != row["artist_display"]:
            conflict = True
        for field in ("album_title", "lyrics_raw", "source_url"):
            incoming = row.get(field)
            old = current.get(field)
            if incoming is None or incoming == old:
                continue
            if old is None:
                db.execute(conn, f"UPDATE songs SET {field} = ? WHERE song_id = ?", (incoming, song_id))
                changed = True
            else:
                conflict = True

    for category in row["source_categories"]:
        prior = _get(db, conn, "SELECT 1 AS found FROM song_sources WHERE song_id = ? AND source_category = ?", (song_id, category))
        if prior is None:
            db.execute(conn, "INSERT INTO song_sources (song_id, source_category) VALUES (?, ?)", (song_id, category))
            changed = True

    for annotation in row["annotations"]:
        was_changed, has_conflict = _apply_annotation(db, conn, song_id, annotation)
        changed = changed or was_changed
        conflict = conflict or has_conflict

    for chart in row["chart_observations"]:
        _apply_chart(db, conn, song_id, chart, batch_id)

    if changed:
        db.execute(conn, "UPDATE songs SET updated_at = ? WHERE song_id = ?", (now, song_id))
    action = "conflict" if conflict else ("insert" if is_new else ("update" if changed else "skip"))
    return song_id, action, "Conflicting values were kept for review; human-reviewed annotations are preserved." if conflict else None


def execute_import(db, records, *, file_name, file_hash, preview_hash):
    result = preview(records)
    if preview_hash != result["preview_hash"]:
        raise ValueError("preview_hash does not match these records; run preview again")
    normalized, errors, _, _ = validate_records(records)
    errors_by_row = {item["row_number"]: "; ".join(item["errors"]) for item in errors}
    counts = Counter()
    now = utc_now()
    with db.transaction() as conn:
        batch_id = db.insert_id(conn, """
            INSERT INTO import_batch
                (file_name, file_hash, imported_at, status, inserted_count, updated_count,
                 skipped_count, conflict_count, failed_count)
            VALUES (?, ?, ?, 'running', 0, 0, 0, 0, 0)
        """, (file_name, file_hash, now, ), "import_batch_id")

        for index, row in enumerate(normalized, start=1):
            row_no = row["row_number"]
            if row_no in errors_by_row:
                action, song_id, error = "fail", None, errors_by_row[row_no]
            else:
                song_id, action, error = _process_row(db, conn, row, batch_id)
            counts[action] += 1
            raw_record = row.get("raw_record", row)
            db.execute(conn, """
                INSERT INTO import_record
                    (import_batch_id, row_number, song_id, action, error_message, raw_record, processed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                batch_id, row_no, song_id, action, error, db.json_value(raw_record), utc_now(),
            ))

        status = "completed_with_errors" if counts["fail"] or counts["conflict"] else "completed"
        db.execute(conn, """
            UPDATE import_batch SET status = ?, inserted_count = ?, updated_count = ?,
                skipped_count = ?, conflict_count = ?, failed_count = ?
            WHERE import_batch_id = ?
        """, (
            status, counts["insert"], counts["update"], counts["skip"], counts["conflict"], counts["fail"], batch_id,
        ))
    return {
        "import_batch_id": batch_id,
        "status": status,
        "counts": {
            "insert": counts["insert"], "update": counts["update"], "skip": counts["skip"],
            "conflict": counts["conflict"], "fail": counts["fail"],
        },
        "preview_hash": result["preview_hash"],
    }
