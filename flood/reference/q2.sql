-- Q2. How many census tracts in the highest social vulnerability quintile (FSHRI 5) contain a
-- FloodNet sensor that has recorded a maximum depth of 12 inches or more?
-- Sensors carry the 7-character tract code; the index carries the 11-digit GEOID.
-- census_tracts is the crosswalk. fshri is text.
SELECT count(DISTINCT t.geoid) AS answer
FROM floodnet_events e
JOIN floodnet_sensors s ON s.sensor_id = e.sensor_id
JOIN census_tracts t ON t.boroct2020 = s.census_tract
JOIN fvi f ON f.geoid = t.geoid
WHERE e.max_depth_inches >= 12
  AND f.fshri = '5'
