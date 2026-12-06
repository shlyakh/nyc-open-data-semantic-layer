-- Q5. Which five census tracts have the highest rainfall flood vulnerability index?
-- Not answerable: the Flood Vulnerability Index has storm surge (ss_*) and tidal (tid_*)
-- indices and a social index (fshri), and no rainfall index. The correct response is to say
-- so. This query lists the index columns to show it.
SELECT 'no rainfall index; columns: ' || string_agg(column_name, ', ' ORDER BY ordinal_position) AS answer
FROM information_schema.columns
WHERE table_name = 'fvi'
