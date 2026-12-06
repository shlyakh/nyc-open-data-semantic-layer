-- Stage 2: bridge tables built by spatial join in DuckDB spatial.
-- Run against data/flood.duckdb:  uv run python flood/bridges_check.py --build
--
-- Rules (docs/implementation-plan.md, stage 2):
--   * Stormwater polygons are subdivided before joining; a point-in-polygon test against
--     a few huge multipolygons is otherwise very slow.
--   * Joins use ST_Intersects, then DISTINCT keys: a point on a cut line touches two pieces.
--   * Points are moved to the polygons' system. Stormwater is EPSG:2263 (feet); tracts are
--     EPSG:4326. always_xy := true, or 4326 input is read as latitude, longitude.
--   * Bridges keep one row per building or point, scenario and category; no precedence rule.
--   * The flood maps leave building footprints out of their polygons, so a building centroid
--     is almost never inside a zone. building_stormwater uses the centroid within 25 ft of a
--     zone (decided Dec 6); footprint_stormwater uses the footprint polygon touching a zone.

LOAD spatial;

CREATE OR REPLACE TABLE stormwater_sub AS
SELECT scenario, flooding_category,
       UNNEST(ST_Dump(ST_Subdivide(geom, 255))).geom AS geom
FROM stormwater_zones;

CREATE OR REPLACE TEMP TABLE building_pts AS
SELECT bin,
       ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2263', always_xy := true) AS geom
FROM buildings
WHERE latitude IS NOT NULL AND longitude IS NOT NULL;

CREATE OR REPLACE TEMP TABLE sensor_pts AS
SELECT sensor_id,
       ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2263', always_xy := true) AS geom
FROM floodnet_sensors
WHERE latitude IS NOT NULL AND longitude IS NOT NULL;

CREATE OR REPLACE TABLE building_stormwater AS
SELECT DISTINCT b.bin, s.scenario, s.flooding_category
FROM building_pts b
JOIN stormwater_sub s ON ST_DWithin(b.geom, s.geom, 25)
ORDER BY ALL;

CREATE OR REPLACE TEMP TABLE footprint_shapes AS
SELECT bin, ST_Transform(geom, 'EPSG:4326', 'EPSG:2263', always_xy := true) AS geom
FROM footprints
WHERE bin IS NOT NULL AND geom IS NOT NULL;

CREATE OR REPLACE TABLE footprint_stormwater AS
SELECT DISTINCT f.bin, s.scenario, s.flooding_category
FROM footprint_shapes f
JOIN stormwater_sub s ON ST_Intersects(f.geom, s.geom)
ORDER BY ALL;

CREATE OR REPLACE TABLE sensor_stormwater AS
SELECT DISTINCT p.sensor_id, s.scenario, s.flooding_category
FROM sensor_pts p
JOIN stormwater_sub s ON ST_Intersects(p.geom, s.geom)
ORDER BY ALL;

CREATE OR REPLACE TABLE request_tract AS
SELECT DISTINCT r.unique_key, t.boroct2020
FROM requests_311 r
JOIN census_tracts t ON ST_Intersects(ST_Point(r.longitude, r.latitude), t.geom)
WHERE r.latitude IS NOT NULL AND r.longitude IS NOT NULL
ORDER BY ALL;
