"""Adapter from the supplied legacy CSV headers to the normalized import contract."""

import csv
import hashlib

from source_charts import SOURCE_CHARTS


EMOTION_SOURCE_COLUMNS = {
    "emotion_sadness": "消极-悲伤",
    "emotion_tension": "消极-紧张感",
    "emotion_warmth": "中性-温情",
    "emotion_nostalgia": "中性-怀旧",
    "emotion_detachment": "中性-超脱",
    "emotion_calm": "中性-平静",
    "emotion_wonder": "积极-惊叹",
    "emotion_joy": "积极-喜悦",
    "emotion_strength": "积极-力量感",
}
THEME_SOURCE_COLUMNS = {
    "legacy_tag_29": "主题内容-情感-爱情",
    "legacy_tag_30": "情感-亲情",
    "legacy_tag_31": "情感-友情",
    "legacy_tag_34": "个人成长",
}


def _binary(cell):
    value = (cell or "").strip().strip('"').strip()
    if not value or value.lower() in {"nan", "none", "null"} or value == "无匹配标签":
        return None
    if value in {"0", "0.0"}:
        return 0
    if value in {"1", "1.0"}:
        return 1
    return value


def read_legacy_csv(path, source_platform):
    """Yield records without guessing a platform or treating blanks as negatives."""
    path = str(path)
    with open(path, "rb") as source_file:
        file_hash = hashlib.sha256(source_file.read()).hexdigest()

    records = []
    with open(path, "r", encoding="utf-8-sig", newline="") as source_file:
        reader = csv.DictReader(source_file)
        if not reader.fieldnames:
            raise ValueError("CSV is empty or has no header")
        required = {"歌曲ID", "歌曲名称", "艺术家"}
        missing = required.difference(reader.fieldnames)
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")
        chart_names = []
        if "Beatport全球电子舞曲榜" in reader.fieldnames:
            start = reader.fieldnames.index("Beatport全球电子舞曲榜")
            end = reader.fieldnames.index("中文慢摇DJ榜", start) if "中文慢摇DJ榜" in reader.fieldnames[start:] else start
            chart_names = reader.fieldnames[start:end + 1]

        for row_number, row in enumerate(reader, start=1):
            # Ignore truly empty physical CSV rows (often a trailing newline),
            # while retaining source row numbers for any later records.
            if not any(isinstance(value, str) and value.strip() for value in row.values()):
                continue
            annotations = []
            for code, column in {**EMOTION_SOURCE_COLUMNS, **THEME_SOURCE_COLUMNS}.items():
                value = _binary(row.get(column))
                annotations.append({
                    "tag_code": code,
                    "value": value,
                    "status": "unknown" if value is None else "consistent_unverified",
                    "annotation_source": "legacy_lyrics",
                    "annotation_version": None,
                })
            source = (row.get("来源") or "").strip()
            charts = []
            for name in chart_names:
                value = _binary(row.get(name))
                if value is None:
                    continue
                charts.append({
                    "chart_code": SOURCE_CHARTS.get(name, (name, name))[0],
                    "chart_name": SOURCE_CHARTS.get(name, (name, name))[1],
                    "is_member": value,
                    "observation_status": "observed",
                })
            records.append({
                "row_number": row_number,
                "source_platform": source_platform,
                "source_song_id": (row.get("歌曲ID") or "").strip(),
                "title": (row.get("歌曲名称") or "").strip(),
                "artist_display": (row.get("艺术家") or "").strip(),
                "album_title": (row.get("专辑") or "").strip() or None,
                "lyrics_raw": (row.get("歌词") or "").strip() or None,
                "source_url": None,
                "source_categories": [source] if source else [],
                "annotations": annotations,
                "chart_observations": charts,
                "raw_record": row,
            })
    return records, file_hash
