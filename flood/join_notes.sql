-- Stage 3: facts recorded beside the join map, not joins. Read-only.
-- One row per fact: topic, fact, value (text so every row has one type).

SELECT 'fan-out' AS topic, 'PLUTO lots with more than one building in BES' AS fact,
       count(*)::VARCHAR AS value
FROM (SELECT bbl FROM buildings WHERE bbl IS NOT NULL GROUP BY bbl HAVING count(*) > 1)
UNION ALL
SELECT 'fan-out', 'buildings standing on a lot shared with another building',
       sum(n)::VARCHAR
FROM (SELECT count(*) AS n FROM buildings WHERE bbl IS NOT NULL GROUP BY bbl HAVING count(*) > 1)
UNION ALL
SELECT 'fan-out', 'most buildings on one lot', max(n)::VARCHAR
FROM (SELECT count(*) AS n FROM buildings WHERE bbl IS NOT NULL GROUP BY bbl)
UNION ALL
SELECT 'fan-out', 'buildings whose bbl and pluto_bbl differ',
       count(*)::VARCHAR FROM buildings WHERE bbl IS DISTINCT FROM pluto_bbl
UNION ALL
SELECT 'fan-out', 'buildings with a placeholder BIN (borough digit then 000000)',
       count(*)::VARCHAR FROM buildings WHERE regexp_full_match(bin, '[1-5]000000')
UNION ALL
SELECT 'sensors', 'FloodNet sensors', count(*)::VARCHAR FROM floodnet_sensors
UNION ALL
SELECT 'sensors', 'floodnet_sensors.council_district values that are community district codes, not council districts',
       count(*)::VARCHAR FROM floodnet_sensors WHERE regexp_full_match(council_district, '[A-Z]{2}[0-9]{2}')
UNION ALL
SELECT 'sensors', 'FloodNet sensors with a removal date', count(date_removed)::VARCHAR
FROM floodnet_sensors
UNION ALL
SELECT 'sensors', 'FloodNet sensors with no recorded event',
       count(*)::VARCHAR FROM floodnet_sensors
WHERE sensor_id NOT IN (SELECT sensor_id FROM floodnet_events WHERE sensor_id IS NOT NULL)
UNION ALL
SELECT 'community district', 'buildings.borocd, examples',
       string_agg(borocd::VARCHAR, ', ' ORDER BY borocd)
FROM (SELECT DISTINCT borocd FROM buildings WHERE borocd IS NOT NULL ORDER BY borocd LIMIT 3)
UNION ALL
SELECT 'community district', 'pluto.cd, examples',
       string_agg(cd::VARCHAR, ', ' ORDER BY cd)
FROM (SELECT DISTINCT cd FROM pluto WHERE cd IS NOT NULL ORDER BY cd LIMIT 3)
UNION ALL
SELECT 'community district', 'floodnet_sensors.community_board, examples',
       string_agg(community_board::VARCHAR, ', ' ORDER BY community_board)
FROM (SELECT DISTINCT community_board FROM floodnet_sensors WHERE community_board IS NOT NULL ORDER BY community_board LIMIT 3)
UNION ALL
SELECT 'community district', 'requests_311.community_board, examples',
       string_agg(DISTINCT community_board, ' | ' ORDER BY community_board)
FROM (SELECT DISTINCT community_board FROM requests_311 WHERE community_board IS NOT NULL
      ORDER BY community_board LIMIT 3)
UNION ALL
SELECT 'community district', 'requests_311.community_board, distinct values',
       count(DISTINCT community_board)::VARCHAR FROM requests_311
UNION ALL
SELECT 'tracts', 'census tracts with no Flood Vulnerability Index row',
       count(*)::VARCHAR FROM census_tracts WHERE geoid NOT IN (SELECT geoid FROM fvi)
UNION ALL
SELECT 'tracts', 'fvi rows with a null fshri', count(*)::VARCHAR FROM fvi WHERE fshri IS NULL
UNION ALL
SELECT 'tracts', '311 requests matching more than one tract',
       count(*)::VARCHAR
FROM (SELECT unique_key FROM request_tract GROUP BY unique_key HAVING count(*) > 1)
UNION ALL
SELECT 'stormwater', 'buildings in more than one category of one scenario',
       count(*)::VARCHAR
FROM (SELECT bin, scenario FROM building_stormwater GROUP BY ALL HAVING count(*) > 1)
UNION ALL
SELECT 'stormwater', 'buildings whose centroid is within 10 ft of a deep zone, moderate_current',
       count(DISTINCT b.bin)::VARCHAR
FROM (SELECT bin, ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2263', always_xy := true) AS g
      FROM buildings WHERE latitude IS NOT NULL) b
JOIN stormwater_sub z ON z.scenario = 'moderate_current' AND z.flooding_category = 2
 AND ST_DWithin(b.g, z.geom, 10)
UNION ALL
SELECT 'stormwater', 'buildings whose centroid is within 25 ft of a deep zone, moderate_current',
       count(DISTINCT b.bin)::VARCHAR
FROM (SELECT bin, ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2263', always_xy := true) AS g
      FROM buildings WHERE latitude IS NOT NULL) b
JOIN stormwater_sub z ON z.scenario = 'moderate_current' AND z.flooding_category = 2
 AND ST_DWithin(b.g, z.geom, 25)
UNION ALL
SELECT 'footprints', 'footprints sharing a BIN with another footprint',
       (count(*) - count(DISTINCT bin))::VARCHAR FROM footprints WHERE bin IS NOT NULL
UNION ALL
SELECT 'footprints', 'footprints with a placeholder BIN (borough digit then 000000)',
       count(*)::VARCHAR FROM footprints WHERE regexp_full_match(bin, '[1-5]000000')
UNION ALL
SELECT '311 coding', 'last request coded complaint_type Sewer',
       CAST(max(created_date) AS DATE)::VARCHAR FROM requests_311 WHERE complaint_type = 'Sewer'
UNION ALL
SELECT '311 coding', 'requests coded Sewer',
       count(*)::VARCHAR FROM requests_311 WHERE complaint_type = 'Sewer'
UNION ALL
SELECT '311 coding', 'requests coded Sewer Maintenance',
       count(*)::VARCHAR FROM requests_311 WHERE complaint_type = 'Sewer Maintenance'
UNION ALL
SELECT '311 coding', 'street flooding requests Jan 1 to Nov 30, 2026: Street Flooding (SJ)',
       count(*)::VARCHAR FROM requests_311 WHERE descriptor = 'Street Flooding (SJ)'
       AND created_date >= DATE '2026-01-01' AND created_date < DATE '2026-12-01'
UNION ALL
SELECT '311 coding', 'street flooding requests Jan 1 to Nov 30, 2026: Flooding on Street',
       count(*)::VARCHAR FROM requests_311 WHERE descriptor = 'Flooding on Street'
       AND created_date >= DATE '2026-01-01' AND created_date < DATE '2026-12-01'
UNION ALL
SELECT 'stormwater', 'building centroids inside a moderate_current zone',
       count(DISTINCT b.bin)::VARCHAR
FROM (SELECT bin, ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2263', always_xy := true) AS g
      FROM buildings WHERE latitude IS NOT NULL) b
JOIN stormwater_sub z ON z.scenario = 'moderate_current' AND ST_Intersects(b.g, z.geom)
UNION ALL
SELECT 'time', 'FloodNet events whose calendar date differs between UTC and New York time',
       count(*)::VARCHAR FROM floodnet_events
       WHERE CAST(timezone('UTC', flood_start_time) AS DATE)
          <> CAST(timezone('America/New_York', flood_start_time) AS DATE)
UNION ALL
SELECT 'time', 'FloodNet events', count(*)::VARCHAR FROM floodnet_events
UNION ALL
SELECT 'time', 'floodnet_events.flood_start_time type',
       any_value(typeof(flood_start_time)) FROM floodnet_events
UNION ALL
SELECT 'time', 'requests_311.created_date type',
       any_value(typeof(created_date)) FROM requests_311
