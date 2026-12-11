-- Q4p (plain wording of Q4; the date is a New York date). On July 6, 2026, New York time, how many FloodNet flood events began, and how many
-- 311 street flooding requests were opened?
-- FloodNet times are UTC instants: take the date in America/New_York. 311 times are already
-- New York local. Street flooding has two descriptors, one per 311 coding.
SELECT
    (SELECT count(*) FROM floodnet_events
     WHERE CAST(timezone('America/New_York', flood_start_time) AS DATE) = DATE '2026-07-06')
        AS floodnet_events,
    (SELECT count(*) FROM requests_311
     WHERE CAST(created_date AS DATE) = DATE '2026-07-06'
       AND descriptor IN ('Street Flooding (SJ)', 'Flooding on Street'))
        AS requests_311
