# Local API reference

The launcher serves HTML and JSON from the same origin. Responses use UTF-8. Song and match listings accept one-based `page` and `page_size` (1 to 100). Error bodies expose `error.code`, `error.message` and, when provided, `error.details`.

| Method and resource | Arguments and result |
| --- | --- |
| GET /health | Checks that the database can execute a query. |
| GET /api/tags, /api/charts | Returns IDs, labels and counts. Tags may be filtered by category. |
| GET /api/songs | Searches title, artist or album with q. Optional tag_code, tag_value and chart_code restrict results. |
| GET /api/songs/{id} | Returns metadata, source identifiers, annotations, chart observations and listening-rating availability. |
| GET or POST /api/campaigns | Lists campaigns or creates one using brand_name, campaign_name, scenario and brief. |
| GET or PATCH /api/campaigns/{id} | Reads the campaign and rules or edits its name, setting and brief. |
| PUT /api/campaigns/{id}/tags | Replaces the full tags array. Each entry supplies tag_code and rule_type. Only preferred rules take a positive integer weight. |
| GET /api/campaigns/{id}/matches | Supports q, chart_code, pagination and include_unmatched. Returns decision_counts, eligibility, score and rule evidence. |
| GET or POST /api/campaigns/{id}/playlists | Lists saved playlists with track counts or creates a draft using playlist_name. |
| GET or PATCH /api/playlists/{id} | Reads ordered entries or updates playlist_name and status (draft or final). |
| POST /api/playlists/{id}/items | Adds song_id and optional selection_note. Duplicate membership returns HTTP 409. |
| PATCH or DELETE /api/playlists/{id}/items/{song_id} | Saves review_status and review_note or removes the entry. Allowed states are pending, approved and rejected. |
| PUT /api/playlists/{id}/order | Accepts song_ids containing each current member exactly once. |
| GET /api/playlists/{id}/export.csv | Returns a CSV download in saved order. approved_only defaults to true. |
| POST /api/imports/preview | Accepts records. Returns validation errors, duplicate groups, conflicts and preview_hash. |
| POST /api/imports | Submits the same records and preview_hash, with file_name and file_hash. Returns a batch ID and insert, update, skip, conflict and fail counts. |

For example, this rule set requires a joyful-activation cue, excludes sadness and gives a three-point preference to romantic love.

```json
{"tags":[{"tag_code":"emotion_joy","rule_type":"required"},{"tag_code":"emotion_sadness","rule_type":"excluded"},{"tag_code":"legacy_tag_29","rule_type":"preferred","weight":3}]}
```

