CREATE INDEX IF NOT EXISTS idx_external_ids_song
    ON song_external_ids(song_id);

CREATE INDEX IF NOT EXISTS idx_song_sources_category
    ON song_sources(source_category, song_id);

CREATE INDEX IF NOT EXISTS idx_song_tag_tag_song
    ON song_tag(tag_code, song_id, value, status);

CREATE INDEX IF NOT EXISTS idx_song_tag_review
    ON song_tag(status, song_id)
    WHERE status IN ('conflict', 'needs_review', 'unknown');

CREATE INDEX IF NOT EXISTS idx_chart_observation_lookup
    ON song_chart_observations(chart_code, import_batch_id, song_id, is_member);

CREATE INDEX IF NOT EXISTS idx_campaign_brand
    ON campaign(brand_id);

CREATE INDEX IF NOT EXISTS idx_campaign_tag_rule
    ON campaign_tag(campaign_id, rule_type, tag_code, weight);

CREATE INDEX IF NOT EXISTS idx_playlist_campaign
    ON playlist(campaign_id);

CREATE INDEX IF NOT EXISTS idx_playlist_item_song
    ON playlist_item(song_id);

CREATE INDEX IF NOT EXISTS idx_import_record_song
    ON import_record(song_id)
    WHERE song_id IS NOT NULL;
