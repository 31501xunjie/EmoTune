PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS songs (
    song_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    artist_display TEXT NOT NULL CHECK (length(trim(artist_display)) > 0),
    album_title TEXT,
    lyrics_raw TEXT,
    source_url TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS song_external_ids (
    source_platform TEXT NOT NULL,
    source_song_id TEXT NOT NULL,
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE RESTRICT,
    PRIMARY KEY (source_platform, source_song_id)
);
CREATE INDEX IF NOT EXISTS ix_song_external_ids_song ON song_external_ids(song_id);

CREATE TABLE IF NOT EXISTS song_sources (
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE CASCADE,
    source_category TEXT NOT NULL CHECK (length(trim(source_category)) > 0),
    PRIMARY KEY (song_id, source_category)
);

CREATE TABLE IF NOT EXISTS tags (
    tag_code TEXT PRIMARY KEY,
    tag_name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('lyric_emotion', 'lyric_theme')),
    definition TEXT
);

CREATE TABLE IF NOT EXISTS song_tag (
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE CASCADE,
    tag_code TEXT NOT NULL REFERENCES tags(tag_code) ON DELETE RESTRICT,
    value INTEGER CHECK (value IN (0, 1) OR value IS NULL),
    status TEXT NOT NULL CHECK (status IN ('consistent_unverified', 'conflict', 'needs_review', 'unknown', 'human_reviewed')),
    annotation_source TEXT NOT NULL,
    annotation_version TEXT,
    review_note TEXT,
    reviewed_by TEXT,
    reviewed_at TEXT,
    PRIMARY KEY (song_id, tag_code),
    CHECK (
        (status IN ('conflict', 'needs_review', 'unknown') AND value IS NULL)
        OR (status IN ('consistent_unverified', 'human_reviewed') AND value IN (0, 1))
    ),
    CHECK (status <> 'human_reviewed' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS ix_song_tag_tag_value ON song_tag(tag_code, value, song_id);

CREATE TABLE IF NOT EXISTS charts (
    chart_code TEXT PRIMARY KEY,
    chart_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_batch (
    import_batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    file_hash TEXT,
    imported_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'completed_with_errors', 'failed')),
    inserted_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    conflict_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS song_chart_observations (
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE CASCADE,
    chart_code TEXT NOT NULL REFERENCES charts(chart_code) ON DELETE RESTRICT,
    import_batch_id INTEGER NOT NULL REFERENCES import_batch(import_batch_id) ON DELETE RESTRICT,
    is_member INTEGER CHECK (is_member IN (0, 1) OR is_member IS NULL),
    observation_status TEXT NOT NULL CHECK (observation_status IN ('observed', 'unknown')),
    PRIMARY KEY (song_id, chart_code, import_batch_id)
);
CREATE INDEX IF NOT EXISTS ix_chart_observation_member ON song_chart_observations(chart_code, is_member, song_id);

CREATE TABLE IF NOT EXISTS brand (
    brand_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_name TEXT NOT NULL UNIQUE CHECK (length(trim(brand_name)) > 0)
);

CREATE TABLE IF NOT EXISTS campaign (
    campaign_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_id INTEGER NOT NULL REFERENCES brand(brand_id) ON DELETE RESTRICT,
    campaign_name TEXT NOT NULL CHECK (length(trim(campaign_name)) > 0),
    scenario TEXT,
    brief TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaign_tag (
    campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id) ON DELETE CASCADE,
    tag_code TEXT NOT NULL REFERENCES tags(tag_code) ON DELETE RESTRICT,
    rule_type TEXT NOT NULL CHECK (rule_type IN ('required', 'preferred', 'excluded')),
    weight INTEGER,
    PRIMARY KEY (campaign_id, tag_code),
    CHECK (
        (rule_type = 'preferred' AND weight IS NOT NULL AND weight > 0)
        OR (rule_type <> 'preferred' AND weight IS NULL)
    )
);

CREATE TABLE IF NOT EXISTS playlist (
    playlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id) ON DELETE RESTRICT,
    playlist_name TEXT NOT NULL CHECK (length(trim(playlist_name)) > 0),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'final')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS playlist_item (
    playlist_id INTEGER NOT NULL REFERENCES playlist(playlist_id) ON DELETE CASCADE,
    song_id INTEGER NOT NULL REFERENCES songs(song_id) ON DELETE RESTRICT,
    position INTEGER NOT NULL CHECK (position > 0),
    selection_note TEXT,
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending', 'approved', 'rejected')),
    review_note TEXT,
    PRIMARY KEY (playlist_id, song_id),
    UNIQUE (playlist_id, position)
);

CREATE TABLE IF NOT EXISTS import_record (
    import_record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_batch_id INTEGER NOT NULL REFERENCES import_batch(import_batch_id) ON DELETE RESTRICT,
    row_number INTEGER NOT NULL CHECK (row_number > 0),
    song_id INTEGER REFERENCES songs(song_id) ON DELETE SET NULL,
    action TEXT NOT NULL CHECK (action IN ('insert', 'update', 'skip', 'conflict', 'fail')),
    error_message TEXT,
    raw_record TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    UNIQUE (import_batch_id, row_number)
);
