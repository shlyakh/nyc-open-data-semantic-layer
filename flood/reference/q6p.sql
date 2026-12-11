-- Q6p (plain wording of Q6; tract by request location). Which census tract had the most 311 street flooding requests opened from January 1 to November 30, 2026, judged by
-- the request's location, and how many?
-- 311 has no tract column: the tract comes from the request point (request_tract bridge, or a
-- point-in-polygon join). Street flooding has a descriptor in each 311 coding.
SELECT t.boroct2020, t.geoid, t.ctlabel, t.boroname, count(DISTINCT r.unique_key) AS requests
FROM requests_311 r
JOIN request_tract rt ON rt.unique_key = r.unique_key
JOIN census_tracts t ON t.boroct2020 = rt.boroct2020
WHERE r.descriptor IN ('Street Flooding (SJ)', 'Flooding on Street')
  AND r.created_date >= DATE '2026-01-01' AND r.created_date < DATE '2026-12-01'
GROUP BY ALL
ORDER BY requests DESC, t.boroct2020
LIMIT 1
