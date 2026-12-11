-- Q3p (plain wording of Q3). "Next to" is defined in the spatial layer as the building
-- centroid within 25 feet of the zone (building_stormwater). Definition-dependent: the
-- footprint-touching reading (q3p_footprint.sql) is also accepted.
SELECT count(DISTINCT b.bin) AS answer
FROM buildings b
JOIN building_stormwater s ON s.bin = b.bin
WHERE s.scenario = 'moderate_current'
  AND s.flooding_category = 2
  AND b.subgrade = 'Y'
  AND b.borocd = 408
