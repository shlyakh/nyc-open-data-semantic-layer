-- Q3. In Queens Community District 8, how many buildings with a subgrade space have their
-- centroid within 25 feet of the deep-flooding zone of the moderate stormwater scenario at
-- current sea level?
-- Stormwater zones have no key: building_stormwater holds centroid-within-25-ft. Category 2
-- is deep flooding. Queens Community District 8 is borocd 408.
SELECT count(DISTINCT b.bin) AS answer
FROM buildings b
JOIN building_stormwater s ON s.bin = b.bin
WHERE s.scenario = 'moderate_current'
  AND s.flooding_category = 2
  AND b.subgrade = 'Y'
  AND b.borocd = 408
