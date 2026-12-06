PRAGMA foreign_keys = ON;

BEGIN;

CREATE TABLE songs (
    song_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    artist_display TEXT NOT NULL,
    album_title TEXT,
    lyrics_raw TEXT,
    source_url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (length(trim(title)) > 0),
    CHECK (length(trim(artist_display)) > 0)
);

CREATE TABLE song_external_ids (
    source_platform TEXT NOT NULL,
    source_song_id TEXT NOT NULL,
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE RESTRICT,
    PRIMARY KEY (source_platform, source_song_id),
    CHECK (length(trim(source_platform)) > 0),
    CHECK (length(trim(source_song_id)) > 0)
);

CREATE TABLE song_sources (
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE CASCADE,
    source_category TEXT NOT NULL,
    PRIMARY KEY (song_id, source_category),
    CHECK (length(trim(source_category)) > 0)
);

CREATE TABLE tags (
    tag_code TEXT PRIMARY KEY,
    tag_name TEXT NOT NULL,
    category TEXT NOT NULL,
    definition TEXT,
    CHECK (category IN ('lyric_emotion', 'lyric_theme')),
    CHECK (length(trim(tag_name)) > 0)
);

CREATE TABLE song_tag (
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE CASCADE,
    tag_code TEXT NOT NULL REFERENCES tags(tag_code) ON DELETE RESTRICT,
    value INTEGER,
    status TEXT NOT NULL,
    annotation_source TEXT NOT NULL DEFAULT 'legacy_import',
    annotation_version TEXT,
    review_note TEXT,
    reviewed_by TEXT,
    reviewed_at TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (song_id, tag_code),
    CHECK (value IS NULL OR value IN (0, 1)),
    CHECK (status IN ('consistent_unverified', 'conflict', 'needs_review', 'unknown', 'human_reviewed')),
    CHECK (status NOT IN ('conflict', 'needs_review', 'unknown') OR value IS NULL),
    CHECK (status <> 'consistent_unverified' OR value IS NOT NULL),
    CHECK (
        status <> 'human_reviewed'
        OR (value IS NOT NULL AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    )
);

CREATE TABLE charts (
    chart_code TEXT PRIMARY KEY,
    chart_name TEXT NOT NULL,
    CHECK (length(trim(chart_name)) > 0)
);

CREATE TABLE import_batch (
    import_batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    file_hash TEXT,
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'running',
    inserted_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    conflict_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    CHECK (status IN ('running', 'completed', 'completed_with_errors', 'failed')),
    CHECK (inserted_count >= 0 AND updated_count >= 0 AND skipped_count >= 0),
    CHECK (conflict_count >= 0 AND failed_count >= 0)
);

CREATE TABLE song_chart_observations (
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE CASCADE,
    chart_code TEXT NOT NULL REFERENCES charts(chart_code) ON DELETE RESTRICT,
    import_batch_id INTEGER NOT NULL REFERENCES import_batch(import_batch_id) ON DELETE RESTRICT,
    is_member INTEGER,
    observation_status TEXT NOT NULL,
    PRIMARY KEY (song_id, chart_code, import_batch_id),
    CHECK (is_member IS NULL OR is_member IN (0, 1)),
    CHECK (observation_status IN ('observed', 'unknown')),
    CHECK (
        (observation_status = 'observed' AND is_member IS NOT NULL)
        OR (observation_status = 'unknown' AND is_member IS NULL)
    )
);

CREATE TABLE brand (
    brand_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_name TEXT NOT NULL,
    CHECK (length(trim(brand_name)) > 0)
);

CREATE TABLE campaign (
    campaign_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_id INTEGER NOT NULL REFERENCES brand(brand_id) ON DELETE RESTRICT,
    campaign_name TEXT NOT NULL,
    scenario TEXT,
    brief TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (length(trim(campaign_name)) > 0)
);

CREATE TABLE campaign_tag (
    campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id) ON DELETE CASCADE,
    tag_code TEXT NOT NULL REFERENCES tags(tag_code) ON DELETE RESTRICT,
    rule_type TEXT NOT NULL,
    weight INTEGER,
    PRIMARY KEY (campaign_id, tag_code),
    CHECK (rule_type IN ('required', 'preferred', 'excluded')),
    CHECK (
        (rule_type = 'preferred' AND weight > 0)
        OR (rule_type IN ('required', 'excluded') AND weight IS NULL)
    )
);

CREATE TABLE playlist (
    playlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id) ON DELETE RESTRICT,
    playlist_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (length(trim(playlist_name)) > 0),
    CHECK (status IN ('draft', 'final'))
);

CREATE TABLE playlist_item (
    playlist_id INTEGER NOT NULL REFERENCES playlist(playlist_id) ON DELETE CASCADE,
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE RESTRICT,
    position INTEGER NOT NULL,
    selection_note TEXT,
    review_status TEXT NOT NULL DEFAULT 'pending',
    review_note TEXT,
    PRIMARY KEY (playlist_id, song_id),
    UNIQUE (playlist_id, position),
    CHECK (position > 0),
    CHECK (review_status IN ('pending', 'approved', 'rejected'))
);

CREATE TABLE import_record (
    import_record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_batch_id INTEGER NOT NULL REFERENCES import_batch(import_batch_id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    song_id INTEGER REFERENCES songs(song_id) ON DELETE RESTRICT,
    action TEXT NOT NULL,
    error_message TEXT,
    raw_record TEXT NOT NULL,
    processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (import_batch_id, row_number),
    CHECK (row_number > 0),
    CHECK (action IN ('insert', 'update', 'skip', 'conflict', 'fail'))
);

COMMIT;
