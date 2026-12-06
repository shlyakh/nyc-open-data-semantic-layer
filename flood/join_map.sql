-- Stage 3: the join map. One row per join (per segment where a join is split).
-- Read-only; flood/export.py runs it and writes site/data/join_map.json.
--
-- left_rows          rows in the left table (in the segment)
-- left_with_key      of those, rows whose join key is not null
-- left_matched       of those, rows that find at least one row on the right
-- match_rate         left_matched / left_rows
-- key_match_rate     left_matched / left_with_key
--
-- Matching uses IN (subquery), so fan-out on the right cannot inflate the counts.

WITH
sw_scenarios AS (SELECT DISTINCT scenario FROM stormwater_zones),
top_311 AS (
    SELECT descriptor FROM requests_311 GROUP BY descriptor ORDER BY count(*) DESC LIMIT 5
),
rows AS (
    SELECT 1.0 AS ord, 'floodnet_events' AS left_table, 'floodnet_sensors' AS right_table,
           'key' AS made_by, 'sensor_id' AS left_key, 'sensor_id' AS right_key,
           NULL::VARCHAR AS segment,
           count(*) AS left_rows, count(sensor_id) AS left_with_key,
           count(*) FILTER (WHERE sensor_id IN (SELECT sensor_id FROM floodnet_sensors)) AS left_matched
    FROM floodnet_events

    UNION ALL
    SELECT 2, 'buildings', 'pluto', 'key', 'bbl', 'bbl', NULL,
           count(*), count(bbl),
           count(*) FILTER (WHERE bbl IN (SELECT bbl FROM pluto))
    FROM buildings

    UNION ALL
    SELECT 3, 'buildings', 'pluto', 'key', 'pluto_bbl', 'bbl', NULL,
           count(*), count(pluto_bbl),
           count(*) FILTER (WHERE pluto_bbl IN (SELECT bbl FROM pluto))
    FROM buildings

    UNION ALL
    SELECT 4, 'requests_311', 'pluto', 'key', 'bbl', 'bbl',
           CASE WHEN descriptor IN (SELECT descriptor FROM top_311) THEN descriptor ELSE 'other' END,
           count(*), count(bbl),
           count(*) FILTER (WHERE bbl IN (SELECT bbl FROM pluto))
    FROM requests_311
    GROUP BY 7

    UNION ALL
    SELECT 5, 'requests_311', 'pluto', 'key', 'bbl', 'bbl', 'all',
           count(*), count(bbl),
           count(*) FILTER (WHERE bbl IN (SELECT bbl FROM pluto))
    FROM requests_311

    UNION ALL
    SELECT 6, 'buildings', 'census_tracts', 'key', 'boroct2020', 'boroct2020', NULL,
           count(*), count(boroct2020),
           count(*) FILTER (WHERE boroct2020 IN (SELECT boroct2020 FROM census_tracts))
    FROM buildings

    UNION ALL
    SELECT 7, 'floodnet_sensors', 'census_tracts', 'key', 'census_tract', 'boroct2020', NULL,
           count(*), count(census_tract),
           count(*) FILTER (WHERE census_tract IN (SELECT boroct2020 FROM census_tracts))
    FROM floodnet_sensors

    UNION ALL
    SELECT 8, 'pluto', 'census_tracts', 'key', 'bct2020', 'boroct2020', NULL,
           count(*), count(bct2020),
           count(*) FILTER (WHERE bct2020 IN (SELECT boroct2020 FROM census_tracts))
    FROM pluto

    UNION ALL
    SELECT 9, 'census_tracts', 'fvi', 'key', 'geoid', 'geoid', NULL,
           count(*), count(geoid),
           count(*) FILTER (WHERE geoid IN (SELECT geoid FROM fvi))
    FROM census_tracts

    UNION ALL
    SELECT 10, 'fvi', 'census_tracts', 'key', 'geoid', 'geoid', NULL,
           count(*), count(geoid),
           count(*) FILTER (WHERE geoid IN (SELECT geoid FROM census_tracts))
    FROM fvi

    UNION ALL
    SELECT 11, 'buildings', 'stormwater_zones', 'bridge building_stormwater', 'bin', 'scenario',
           s.scenario,
           count(*), count(b.bin),
           count(*) FILTER (WHERE b.bin IN (SELECT bin FROM building_stormwater bs
                                             WHERE bs.scenario = s.scenario))
    FROM buildings b CROSS JOIN sw_scenarios s
    GROUP BY s.scenario

    UNION ALL
    SELECT 11.5, 'buildings', 'stormwater_zones', 'bridge footprint_stormwater', 'bin', 'scenario',
           s.scenario,
           count(*), count(b.bin),
           count(*) FILTER (WHERE b.bin IN (SELECT bin FROM footprint_stormwater fs
                                             WHERE fs.scenario = s.scenario))
    FROM buildings b CROSS JOIN sw_scenarios s
    GROUP BY s.scenario

    UNION ALL
    SELECT 14, 'buildings', 'footprints', 'key', 'bin', 'bin', NULL,
           count(*), count(bin),
           count(*) FILTER (WHERE bin IN (SELECT bin FROM footprints))
    FROM buildings

    UNION ALL
    SELECT 15, 'footprints', 'buildings', 'key', 'bin', 'bin', NULL,
           count(*), count(bin),
           count(*) FILTER (WHERE bin IN (SELECT bin FROM buildings))
    FROM footprints

    UNION ALL
    SELECT 12, 'floodnet_sensors', 'stormwater_zones', 'bridge sensor_stormwater', 'sensor_id', 'scenario',
           s.scenario,
           count(*), count(f.sensor_id),
           count(*) FILTER (WHERE f.sensor_id IN (SELECT sensor_id FROM sensor_stormwater ss
                                                   WHERE ss.scenario = s.scenario))
    FROM floodnet_sensors f CROSS JOIN sw_scenarios s
    GROUP BY s.scenario

    UNION ALL
    SELECT 13, 'requests_311', 'census_tracts', 'bridge request_tract', 'unique_key', 'boroct2020', NULL,
           count(*), count(latitude),
           count(*) FILTER (WHERE unique_key IN (SELECT unique_key FROM request_tract))
    FROM requests_311
)
SELECT left_table, right_table, made_by, left_key, right_key, segment,
       left_rows, left_with_key, left_matched,
       round(left_matched / left_rows, 4) AS match_rate,
       round(left_matched / nullif(left_with_key, 0), 4) AS key_match_rate
FROM rows
ORDER BY ord, segment
