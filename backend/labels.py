"""Project-owned label mapping; legacy lyric labels are not GEMS ratings."""

GEMS_MAPPING_VERSION = "emotune_gems_mapping_v2"

EMOTION_LABELS = [{'tag_code': 'emotion_sadness',
  'tag_name': 'Sadness',
  'framework_code': 'gems_sadness',
  'framework_name': 'Sadness',
  'definition': 'Sadness or sorrow. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_tension',
  'tag_name': 'Tension',
  'framework_code': 'gems_tension',
  'framework_name': 'Tension',
  'definition': 'Tension, anxiety or pressure. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_warmth',
  'tag_name': 'Tenderness',
  'framework_code': 'gems_tenderness',
  'framework_name': 'Tenderness',
  'definition': 'Tenderness or affection. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_nostalgia',
  'tag_name': 'Nostalgia',
  'framework_code': 'gems_nostalgia',
  'framework_name': 'Nostalgia',
  'definition': 'Longing for the past. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_detachment',
  'tag_name': 'Transcendence',
  'framework_code': 'gems_transcendence',
  'framework_name': 'Transcendence',
  'definition': 'A sense of transcendence. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_calm',
  'tag_name': 'Peacefulness',
  'framework_code': 'gems_peacefulness',
  'framework_name': 'Peacefulness',
  'definition': 'Calm or relaxation. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_wonder',
  'tag_name': 'Wonder',
  'framework_code': 'gems_wonder',
  'framework_name': 'Wonder',
  'definition': 'Wonder or amazement. A legacy lyric cue is available for screening.'},
 {'tag_code': 'emotion_joy',
  'tag_name': 'Joyful activation',
  'framework_code': 'gems_joyful_activation',
  'framework_name': 'Joyful activation',
  'definition': 'Joy accompanied by energy or an urge to move. A legacy lyric cue is available for '
                'screening.'},
 {'tag_code': 'emotion_strength',
  'tag_name': 'Power',
  'framework_code': 'gems_power',
  'framework_name': 'Power',
  'definition': 'Strength or empowerment. A legacy lyric cue is available for screening.'}]

THEME_LABELS = [{'tag_code': 'legacy_tag_29',
  'tag_name': 'Romantic love',
  'definition': 'Legacy lyric theme: Romantic love. The mapping awaits semantic review.'},
 {'tag_code': 'legacy_tag_30',
  'tag_name': 'Family',
  'definition': 'Legacy lyric theme: Family. The mapping awaits semantic review.'},
 {'tag_code': 'legacy_tag_31',
  'tag_name': 'Friendship',
  'definition': 'Legacy lyric theme: Friendship. The mapping awaits semantic review.'},
 {'tag_code': 'legacy_tag_34',
  'tag_name': 'Personal growth',
  'definition': 'Legacy lyric theme: Personal growth. The mapping awaits semantic review.'}]

ALL_LABELS = [
    {**label, "category": "lyric_emotion"} for label in EMOTION_LABELS
] + [
    {**label, "category": "lyric_theme", "framework_code": None, "framework_name": None}
    for label in THEME_LABELS
]
LABEL_BY_CODE = {label["tag_code"]: label for label in ALL_LABELS}


def public_label(tag_row):
    """Return stable database code plus display/mapping metadata for clients."""
    base = LABEL_BY_CODE.get(tag_row["tag_code"], {})
    return {
        "tag_code": tag_row["tag_code"],
        "tag_name": base.get("tag_name", tag_row.get("tag_name")),
        "category": tag_row.get("category"),
        "definition": base.get("definition") or tag_row.get("definition"),
        "framework_code": base.get("framework_code"),
        "framework_name": base.get("framework_name"),
        "framework_version": GEMS_MAPPING_VERSION if base.get("framework_code") else None,
        "label_basis": "legacy_lyrics" if base.get("framework_code") else "lyric_theme",
        "gems_rating_available": False,
    }
