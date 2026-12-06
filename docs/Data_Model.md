# Data model and import rules

The seed catalog contains 4,324 source rows, 4,067 distinct songs, 13 core tags, 52,871 current song/tag results and 60 chart definitions. An internal song ID anchors playlist entries. The unique pair of source platform and source song ID identifies an external record. Equal titles on different platforms keep separate identities.

```mermaid
erDiagram
    brand ||--o{ campaign : owns
    campaign ||--o{ campaign_tag : sets
    tags ||--o{ campaign_tag : defines
    campaign ||--o{ playlist : contains
    playlist ||--o{ playlist_item : orders
    songs ||--o{ playlist_item : appears_in
    songs ||--o{ song_external_ids : has
    songs ||--o{ song_sources : has
    songs ||--o{ song_tag : receives
    tags ||--o{ song_tag : identifies
    songs ||--o{ song_chart_observations : appears_in
    charts ||--o{ song_chart_observations : tracks
    import_batch ||--o{ song_chart_observations : records
    import_batch ||--o{ import_record : audits
```

## Matching and review

Required rules need value 1. Excluded rules need a recorded 0. An explicit hard-rule failure excludes a song. If there is no such failure and a hard rule lacks a confirmed value, the song needs review. Eligible tracks meet every hard rule. Preferred matches add their weights. The score ranks tracks within the campaign. Playlist review is a separate editorial decision with its own note and status.

## Importing additional tracks

Use the **Imports** page with a UTF-8 JSON array or an object containing a records array. Each record requires source_platform, source_song_id, title and artist_display as strings. Source IDs must retain leading zeros. Album, lyrics, annotations and chart observations are optional. Preview before committing. Format-invalid rows are audited as failures while valid rows can proceed. Unexpected database errors roll back the transaction. Stable source identities permit repeat imports without duplicating songs. Human-reviewed values take precedence over conflicting incoming labels.

For the original CSV format, the optional command below generates a read-only preview with a hash. Its header names and missing-value markers are retained in their source language so original files remain readable.

```sh
python -B backend/import_legacy_csv.py --csv data/source.csv --source-platform legacy_unconfirmed
```

Use a verified source platform for any other dataset. To commit a legacy batch, launch the integrated application once to create the working database, then set EMOTUNE_DATABASE_URL to that database (for example, sqlite:///./workspace/emotune.db when running from the project root). Repeat the preview command with --execute and --confirm-hash followed by the preview hash. The seed catalog already contains the supplied CSV, so use examples/sample.json for the first demonstration.

## Interpreting evidence

Tags distinguish explicit presence, explicit absence and missing or unresolved evidence. The source annotation status counts are 52,098 consistent but unverified, 636 unknown, 99 needing review and 38 conflicting. Chart membership describes an observation in an import batch. The legacy platform code and theme semantics await confirmation. Original evidence is available in data/source.csv and import_record.raw_record. English label and chart display names preserve stable codes.

