# SQLite field dictionary

Derived from the shipped catalog. A primary-key number indicates the column order within its key. Foreign keys and checks are also defined in database/schema.sql.

## songs

One record per internal song, with the credited artist, album and optional lyrics.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| song_id | INTEGER | 1 | No |
| title | TEXT | — | Yes |
| artist_display | TEXT | — | Yes |
| album_title | TEXT | — | No |
| lyrics_raw | TEXT | — | No |
| source_url | TEXT | — | No |
| created_at | TEXT | — | Yes |
| updated_at | TEXT | — | Yes |

## song_external_ids

Unique platform and external ID pairs resolve to stable internal song IDs.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| source_platform | TEXT | 1 | Yes |
| source_song_id | TEXT | 2 | Yes |
| song_id | INTEGER | — | Yes |

Foreign key: song_id → songs.song_id.

## song_sources

Distinct collection categories attached to each song.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| song_id | INTEGER | 1 | Yes |
| source_category | TEXT | 2 | Yes |

Foreign key: song_id → songs.song_id.

## tags

Stable codes, controlled labels, categories and definitions.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| tag_code | TEXT | 1 | No |
| tag_name | TEXT | — | Yes |
| category | TEXT | — | Yes |
| definition | TEXT | — | No |

## song_tag

Current values and annotation provenance per song and tag.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| song_id | INTEGER | 1 | Yes |
| tag_code | TEXT | 2 | Yes |
| value | INTEGER | — | No |
| status | TEXT | — | Yes |
| annotation_source | TEXT | — | Yes |
| annotation_version | TEXT | — | No |
| review_note | TEXT | — | No |
| reviewed_by | TEXT | — | No |
| reviewed_at | TEXT | — | No |
| updated_at | TEXT | — | Yes |

Foreign key: tag_code → tags.tag_code.

Foreign key: song_id → songs.song_id.

## charts

Stable chart codes and readable chart names.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| chart_code | TEXT | 1 | No |
| chart_name | TEXT | — | Yes |

## song_chart_observations

Observed chart membership by song and import batch.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| song_id | INTEGER | 1 | Yes |
| chart_code | TEXT | 2 | Yes |
| import_batch_id | INTEGER | 3 | Yes |
| is_member | INTEGER | — | No |
| observation_status | TEXT | — | Yes |

Foreign key: import_batch_id → import_batch.import_batch_id.

Foreign key: chart_code → charts.chart_code.

Foreign key: song_id → songs.song_id.

## brand

Brand identity shared by campaigns.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| brand_id | INTEGER | 1 | No |
| brand_name | TEXT | — | Yes |

## campaign

Campaign name, setting and selection brief.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| campaign_id | INTEGER | 1 | No |
| brand_id | INTEGER | — | Yes |
| campaign_name | TEXT | — | Yes |
| scenario | TEXT | — | No |
| brief | TEXT | — | No |
| created_at | TEXT | — | Yes |

Foreign key: brand_id → brand.brand_id.

## campaign_tag

Campaign rules and positive weights for preferences.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| campaign_id | INTEGER | 1 | Yes |
| tag_code | TEXT | 2 | Yes |
| rule_type | TEXT | — | Yes |
| weight | INTEGER | — | No |

Foreign key: tag_code → tags.tag_code.

Foreign key: campaign_id → campaign.campaign_id.

## playlist

A campaign-owned playlist and its draft or final status.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| playlist_id | INTEGER | 1 | No |
| campaign_id | INTEGER | — | Yes |
| playlist_name | TEXT | — | Yes |
| status | TEXT | — | Yes |
| created_at | TEXT | — | Yes |
| updated_at | TEXT | — | Yes |

Foreign key: campaign_id → campaign.campaign_id.

## playlist_item

Ordered membership, selection rationale, review state and reviewer note.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| playlist_id | INTEGER | 1 | Yes |
| song_id | INTEGER | 2 | Yes |
| position | INTEGER | — | Yes |
| selection_note | TEXT | — | No |
| review_status | TEXT | — | Yes |
| review_note | TEXT | — | No |

Foreign key: song_id → songs.song_id.

Foreign key: playlist_id → playlist.playlist_id.

## import_batch

Import identity, file hash, timestamp, status and outcome counts.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| import_batch_id | INTEGER | 1 | No |
| file_name | TEXT | — | Yes |
| file_hash | TEXT | — | No |
| imported_at | TEXT | — | Yes |
| status | TEXT | — | Yes |
| inserted_count | INTEGER | — | Yes |
| updated_count | INTEGER | — | Yes |
| skipped_count | INTEGER | — | Yes |
| conflict_count | INTEGER | — | Yes |
| failed_count | INTEGER | — | Yes |

## import_record

Per-row source evidence, disposition and errors.

| Column | Declared type | Primary-key position | NOT NULL declaration |
| --- | --- | --- | --- |
| import_record_id | INTEGER | 1 | No |
| import_batch_id | INTEGER | — | Yes |
| row_number | INTEGER | — | Yes |
| song_id | INTEGER | — | No |
| action | TEXT | — | Yes |
| error_message | TEXT | — | No |
| raw_record | TEXT | — | Yes |
| processed_at | TEXT | — | Yes |

Foreign key: song_id → songs.song_id.

Foreign key: import_batch_id → import_batch.import_batch_id.
