-- Q1p, alternative route: "a building with a basement" read from PLUTO's bsmtcode
-- (1 to 4: a full or partial basement, above or below grade) instead of the building
-- elevation data's subgrade flag. bsmtcode describes the lot's primary building only.
SELECT sum(p.unitsres) AS answer
FROM pluto p
WHERE p.pfirm15_flag = 1
  AND p.bsmtcode BETWEEN 1 AND 4
