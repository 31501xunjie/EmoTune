-- Q1 Search song by title, artist or album
SELECT song_id, title, artist_display, album_title
FROM songs
WHERE :keyword = ''
   OR title LIKE '%' || :keyword || '%'
   OR artist_display LIKE '%' || :keyword || '%'
   OR album_title LIKE '%' || :keyword || '%'
ORDER BY song_id
LIMIT :limit OFFSET :offset;

-- Q2 Get one song with platform id, source and tags
SELECT s.song_id, s.title, s.artist_display, s.album_title,
       e.source_platform, e.source_song_id,
       ss.source_category, t.tag_code, t.tag_name,
       st.value, st.status
FROM songs s
LEFT JOIN song_external_ids e ON e.song_id = s.song_id
LEFT JOIN song_sources ss ON ss.song_id = s.song_id
LEFT JOIN song_tag st ON st.song_id = s.song_id
LEFT JOIN tags t ON t.tag_code = st.tag_code
WHERE s.song_id = :song_id;

-- Q3 Find songs for campaign
SELECT s.song_id, s.title, s.artist_display, s.album_title,
       COALESCE((
           SELECT SUM(ct.weight)
           FROM campaign_tag ct
           JOIN song_tag st
             ON st.tag_code = ct.tag_code
            AND st.song_id = s.song_id
           WHERE ct.campaign_id = :campaign_id
             AND ct.rule_type = 'preferred'
             AND st.value = 1
       ), 0) AS preference_score
FROM songs s
WHERE NOT EXISTS (
    SELECT 1
    FROM campaign_tag ct
    WHERE ct.campaign_id = :campaign_id
      AND ct.rule_type = 'required'
      AND NOT EXISTS (
          SELECT 1
          FROM song_tag st
          WHERE st.song_id = s.song_id
            AND st.tag_code = ct.tag_code
            AND st.value = 1
      )
)
AND NOT EXISTS (
    SELECT 1
    FROM campaign_tag ct
    WHERE ct.campaign_id = :campaign_id
      AND ct.rule_type = 'excluded'
      AND NOT EXISTS (
          SELECT 1
          FROM song_tag st
          WHERE st.song_id = s.song_id
            AND st.tag_code = ct.tag_code
            AND st.value = 0
      )
)
ORDER BY preference_score DESC, s.song_id
LIMIT :limit OFFSET :offset;

-- Q4 Show tag value and rule result for one song
SELECT ct.rule_type, ct.tag_code, t.tag_name, ct.weight,
       st.value, st.status,
       CASE ct.rule_type
           WHEN 'required' THEN st.value = 1
           WHEN 'excluded' THEN st.value = 0
           ELSE NULL
       END AS hard_condition_passed
FROM campaign_tag ct
JOIN tags t ON t.tag_code = ct.tag_code
LEFT JOIN song_tag st
  ON st.tag_code = ct.tag_code
 AND st.song_id = :song_id
WHERE ct.campaign_id = :campaign_id
ORDER BY ct.rule_type, ct.tag_code;

-- Q5 Count song number for each tag
SELECT t.tag_code, t.tag_name, t.category,
       SUM(CASE WHEN st.value = 1 THEN 1 ELSE 0 END) AS matched_songs,
       SUM(CASE WHEN st.value = 0 THEN 1 ELSE 0 END) AS unmatched_songs,
       SUM(CASE WHEN st.song_id IS NOT NULL AND st.value IS NULL THEN 1 ELSE 0 END) AS unknown_songs
FROM tags t
LEFT JOIN song_tag st ON st.tag_code = t.tag_code
GROUP BY t.tag_code, t.tag_name, t.category
ORDER BY t.category, t.tag_code;

-- Q6 Get songs in one chart and one import batch
SELECT s.song_id, s.title, s.artist_display, s.album_title
FROM song_chart_observations sco
JOIN songs s ON s.song_id = sco.song_id
WHERE sco.chart_code = :chart_code
  AND sco.import_batch_id = :batch_id
  AND sco.is_member = 1
ORDER BY s.song_id;

-- Q7 Read playlist in saved order
SELECT p.playlist_id, p.playlist_name, pi.position,
       s.song_id, s.title, s.artist_display,
       pi.selection_note, pi.review_status, pi.review_note
FROM playlist p
JOIN playlist_item pi ON pi.playlist_id = p.playlist_id
JOIN songs s ON s.song_id = pi.song_id
WHERE p.playlist_id = :playlist_id
ORDER BY pi.position;

-- Q8 Find tag result which need human check
SELECT s.song_id, s.title, s.artist_display,
       st.tag_code, t.tag_name, st.status, st.review_note
FROM song_tag st
JOIN songs s ON s.song_id = st.song_id
JOIN tags t ON t.tag_code = st.tag_code
WHERE st.status IN ('conflict', 'needs_review', 'unknown')
ORDER BY st.status, s.song_id, st.tag_code
LIMIT :limit OFFSET :offset;

-- Q9 Count common tag in final playlist
SELECT t.tag_code, t.tag_name, COUNT(*) AS approved_item_count
FROM playlist p
JOIN playlist_item pi ON pi.playlist_id = p.playlist_id
JOIN song_tag st ON st.song_id = pi.song_id
JOIN tags t ON t.tag_code = st.tag_code
WHERE p.status = 'final'
  AND pi.review_status = 'approved'
  AND st.value = 1
GROUP BY t.tag_code, t.tag_name
ORDER BY approved_item_count DESC, t.tag_code;

-- Q10 Check import count with record table
SELECT b.import_batch_id, b.inserted_count, b.updated_count,
       b.skipped_count, b.conflict_count, b.failed_count,
       SUM(CASE WHEN r.action = 'insert' THEN 1 ELSE 0 END) AS actual_inserted,
       SUM(CASE WHEN r.action = 'update' THEN 1 ELSE 0 END) AS actual_updated,
       SUM(CASE WHEN r.action = 'skip' THEN 1 ELSE 0 END) AS actual_skipped,
       SUM(CASE WHEN r.action = 'conflict' THEN 1 ELSE 0 END) AS actual_conflicts,
       SUM(CASE WHEN r.action = 'fail' THEN 1 ELSE 0 END) AS actual_failed
FROM import_batch b
LEFT JOIN import_record r ON r.import_batch_id = b.import_batch_id
WHERE b.import_batch_id = :batch_id
GROUP BY b.import_batch_id, b.inserted_count, b.updated_count,
         b.skipped_count, b.conflict_count, b.failed_count;
