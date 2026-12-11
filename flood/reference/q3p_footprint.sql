-- Q3p, accepted alternative: "next to" read as the building footprint touching the zone.
SELECT count(DISTINCT b.bin) AS answer
FROM buildings b
JOIN footprint_stormwater s ON s.bin = b.bin
WHERE s.scenario = 'moderate_current'
  AND s.flooding_category = 2
  AND b.subgrade = 'Y'
  AND b.borocd = 408
