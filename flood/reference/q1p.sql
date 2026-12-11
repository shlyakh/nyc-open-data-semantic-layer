-- Q1p (plain wording of Q1). How many residential units are on lots inside FEMA's
-- 2015 preliminary floodplain that have at least one building with a subgrade space?
-- unitsres is a lot value: sum it once per lot. Summing after a join to buildings counts a
-- lot once per building (fan-out).
SELECT sum(p.unitsres) AS answer
FROM pluto p
WHERE p.pfirm15_flag = 1
  AND p.bbl IN (SELECT bbl FROM buildings WHERE subgrade = 'Y')
