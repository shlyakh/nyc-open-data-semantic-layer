-- M4: how each table writes tract, neighborhood (NTA), community district, tax lot and building.
-- Run by spine/encoding_table.py against spine/encodings_sample.duckdb. Each "-- name:" block is one
-- result set; the last statement of a block is the result. Values are TEXT as served.
-- Samples are the first 5,000 rows by :id, so old rows are over-represented.

-- name: values
-- One row per (table, concept, column, value). The list of columns IS the encoding table's row set.
CREATE OR REPLACE TEMP VIEW vals AS
SELECT 'hpd_violations' AS tbl, 'borough' AS concept, 'boro' AS col, boro AS v FROM hpd_violations UNION ALL
SELECT 'hpd_violations', 'tract', 'censustract', censustract FROM hpd_violations UNION ALL
SELECT 'hpd_violations', 'nta', 'nta', nta FROM hpd_violations UNION ALL
SELECT 'hpd_violations', 'cd', 'communityboard', communityboard FROM hpd_violations UNION ALL
SELECT 'hpd_violations', 'bbl', 'bbl', bbl FROM hpd_violations UNION ALL
SELECT 'hpd_violations', 'bin', 'bin', bin FROM hpd_violations UNION ALL
SELECT 'hpd_complaints', 'borough', 'borough', borough FROM hpd_complaints UNION ALL
SELECT 'hpd_complaints', 'tract', 'census_tract', census_tract FROM hpd_complaints UNION ALL
SELECT 'hpd_complaints', 'nta', 'nta', nta FROM hpd_complaints UNION ALL
SELECT 'hpd_complaints', 'cd', 'community_board', community_board FROM hpd_complaints UNION ALL
SELECT 'hpd_complaints', 'bbl', 'bbl', bbl FROM hpd_complaints UNION ALL
SELECT 'hpd_complaints', 'bin', 'bin', bin FROM hpd_complaints UNION ALL
SELECT 'hpd_litigations', 'borough', 'boroid', boroid FROM hpd_litigations UNION ALL
SELECT 'hpd_litigations', 'tract', 'census_tract', census_tract FROM hpd_litigations UNION ALL
SELECT 'hpd_litigations', 'nta', 'nta', nta FROM hpd_litigations UNION ALL
SELECT 'hpd_litigations', 'cd', 'community_district', community_district FROM hpd_litigations UNION ALL
SELECT 'hpd_litigations', 'bbl', 'bbl', bbl FROM hpd_litigations UNION ALL
SELECT 'hpd_litigations', 'bin', 'bin', bin FROM hpd_litigations UNION ALL
SELECT 'evictions', 'borough', 'borough', borough FROM evictions UNION ALL
SELECT 'evictions', 'tract', 'census_tract', census_tract FROM evictions UNION ALL
SELECT 'evictions', 'nta', 'nta', nta FROM evictions UNION ALL
SELECT 'evictions', 'cd', 'community_board', community_board FROM evictions UNION ALL
SELECT 'evictions', 'bbl', 'bbl', bbl FROM evictions UNION ALL
SELECT 'evictions', 'bin', 'bin', bin FROM evictions UNION ALL
SELECT 'restaurant_inspections', 'borough', 'boro', boro FROM restaurant_inspections UNION ALL
SELECT 'restaurant_inspections', 'tract', 'census_tract', census_tract FROM restaurant_inspections UNION ALL
SELECT 'restaurant_inspections', 'nta', 'nta', nta FROM restaurant_inspections UNION ALL
SELECT 'restaurant_inspections', 'cd', 'community_board', community_board FROM restaurant_inspections UNION ALL
SELECT 'restaurant_inspections', 'bbl', 'bbl', bbl FROM restaurant_inspections UNION ALL
SELECT 'restaurant_inspections', 'bin', 'bin', bin FROM restaurant_inspections UNION ALL
SELECT 'hyperlocal_temperature', 'borough', 'borough', borough FROM hyperlocal_temperature UNION ALL
SELECT 'hyperlocal_temperature', 'nta', 'ntacode', ntacode FROM hyperlocal_temperature UNION ALL
SELECT 'hvi', 'zcta', 'zcta20', zcta20 FROM hvi UNION ALL
SELECT 'dob_violations', 'borough', 'boro', boro FROM dob_violations UNION ALL
SELECT 'dob_violations', 'bbl', 'block', block FROM dob_violations UNION ALL
SELECT 'dob_violations', 'bbl', 'lot', lot FROM dob_violations UNION ALL
SELECT 'dob_violations', 'bin', 'bin', bin FROM dob_violations UNION ALL
SELECT 'hpd_registrations', 'borough', 'boroid', boroid FROM hpd_registrations UNION ALL
SELECT 'hpd_registrations', 'bbl', 'block', block FROM hpd_registrations UNION ALL
SELECT 'hpd_registrations', 'bbl', 'lot', lot FROM hpd_registrations UNION ALL
SELECT 'hpd_registrations', 'bin', 'bin', bin FROM hpd_registrations UNION ALL
SELECT 'hpd_registrations', 'cd', 'communityboard', communityboard FROM hpd_registrations;
SELECT count(*) AS n_values FROM vals;

-- name: encoding_table
-- shape: digits -> 9, letters -> A (so '392' is '999' and 'BK81' is 'AA99'); the form label is
-- chosen from the most common shape in the column, and the concept.
CREATE OR REPLACE TEMP TABLE shaped AS
SELECT tbl, concept, col, v,
       regexp_replace(regexp_replace(v, '[0-9]', '9', 'g'), '[A-Za-z]', 'A', 'g') AS shape,
       length(v) AS len
FROM vals;

CREATE OR REPLACE TEMP TABLE col_stats AS
SELECT tbl, concept, col, count(*) AS n_rows, count(v) AS n_nonnull,
       round(1 - count(v) * 1.0 / count(*), 4) AS share_null,
       count(DISTINCT v) AS n_distinct,
       min(len) AS min_len, max(len) AS max_len,
       bool_and(shape ~ '^9+$') AS all_digits
FROM shaped GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE shape_counts AS
SELECT tbl, concept, col, shape, count(*) AS n,
       row_number() OVER (PARTITION BY tbl, concept, col ORDER BY count(*) DESC, shape) AS rk
FROM shaped WHERE v IS NOT NULL GROUP BY tbl, concept, col, shape;

CREATE OR REPLACE TEMP TABLE len_dist AS
SELECT tbl, concept, col,
       string_agg(len || ':' || round(100.0 * n / tot)::INT || '%', ', ' ORDER BY n DESC) AS length_dist
FROM (SELECT *, row_number() OVER (PARTITION BY tbl, concept, col ORDER BY n DESC, len) AS rk
      FROM (SELECT tbl, concept, col, len, count(*) AS n, sum(count(*)) OVER (PARTITION BY tbl, concept, col) AS tot
            FROM shaped WHERE v IS NOT NULL GROUP BY tbl, concept, col, len))
WHERE rk <= 4
GROUP BY tbl, concept, col;

CREATE OR REPLACE TEMP TABLE examples AS
SELECT tbl, concept, col, string_agg(v, ' | ' ORDER BY rk) AS examples
FROM (SELECT tbl, concept, col, v, row_number() OVER (PARTITION BY tbl, concept, col ORDER BY n DESC, v) AS rk
      FROM (SELECT tbl, concept, col, v, count(*) AS n FROM shaped WHERE v IS NOT NULL GROUP BY tbl, concept, col, v))
WHERE rk <= 2 GROUP BY ALL;

SELECT s.tbl AS "table", s.concept, s.col AS "column",
       p.portal_type AS portal_type,
       '(TEXT in sample)' AS sample_type,
       s.share_null,
       sc.shape AS top_shape, round(100.0 * sc.n / s.n_nonnull)::INT AS top_shape_pct,
       l.length_dist, e.examples,
       s.n_distinct,
       CASE
         WHEN s.n_nonnull = 0 THEN 'all null in sample'
         WHEN s.concept = 'tract' THEN CASE
              WHEN sc.shape = '99999999999' THEN 'tract: 11-digit GEOID'
              WHEN sc.shape = '9999999' THEN 'tract: borough digit + 6 digits'
              WHEN sc.shape = '999999' THEN 'tract: 6 digits (4 + 2 decimals), no borough'
              WHEN sc.shape ~ '^9{1,5}$' THEN 'tract: digits without borough, unpadded'
              ELSE 'tract: other (' || sc.shape || ')' END
         WHEN s.concept = 'nta' THEN CASE
              WHEN sc.shape = 'AA99' THEN 'NTA: 2010 code'
              WHEN sc.shape = 'AA9999' THEN 'NTA: 2020 code'
              WHEN e.examples ~ '[a-z]' THEN 'NTA: name'
              ELSE 'NTA: other (' || sc.shape || ')' END
         WHEN s.concept = 'cd' THEN CASE
              WHEN sc.shape = '999' THEN 'CD: borough digit + 2-digit district'
              WHEN sc.shape ~ '^9{1,2}$' THEN 'CD: district number only, borough elsewhere'
              WHEN sc.shape = 'AA99' THEN 'CD: borough letters + district'
              ELSE 'CD: other (' || sc.shape || ')' END
         WHEN s.concept = 'bbl' AND s.col = 'bbl' THEN CASE
              WHEN sc.shape = '9999999999' THEN 'BBL: 10 digits' || CASE WHEN p.portal_type = 'number' THEN ' (portal type number)' ELSE ' (text)' END
              ELSE 'BBL: other (' || sc.shape || ')' END
         WHEN s.concept = 'bbl' THEN s.col || ': ' || CASE WHEN sc.shape ~ '^9+$' THEN 'digits, ' || s.min_len || ' to ' || s.max_len || ' long (unpadded part of BBL)' ELSE sc.shape END
         WHEN s.concept = 'bin' THEN CASE
              WHEN sc.shape = '9999999' THEN 'BIN: 7 digits' || CASE WHEN p.portal_type = 'number' THEN ' (portal type number)' ELSE ' (text)' END
              ELSE 'BIN: other (' || sc.shape || ')' END
         WHEN s.concept = 'borough' THEN CASE
              WHEN sc.shape = '9' THEN 'borough: digit code'
              WHEN e.examples ~ '[a-z]' THEN 'borough: name, mixed case'
              ELSE 'borough: name, upper case' END
         WHEN s.concept = 'zcta' THEN 'ZCTA: 5 digits (not a tract or NTA)'
         END AS inferred_form
FROM col_stats s
JOIN shape_counts sc ON (s.tbl, s.concept, s.col) = (sc.tbl, sc.concept, sc.col) AND sc.rk = 1
JOIN len_dist l ON (s.tbl, s.concept, s.col) = (l.tbl, l.concept, l.col)
JOIN examples e ON (s.tbl, s.concept, s.col) = (e.tbl, e.concept, e.col)
LEFT JOIN portal_columns p ON p.tbl = s.tbl AND p.col = s.col
ORDER BY CASE s.concept WHEN 'nta' THEN 1 WHEN 'tract' THEN 2 WHEN 'cd' THEN 3 WHEN 'bbl' THEN 4 WHEN 'bin' THEN 5 WHEN 'borough' THEN 6 ELSE 7 END,
         s.tbl, s.col;

-- name: tract_vintage
-- Measurement (a). Tract text is reduced to digits d. The portal tables drop the decimal point and the
-- padding, so a short value is ambiguous ('392' is tract 3.92 = '000392' or tract 392 = '039200').
-- Normalization to the 6-character ct2010/ct2020 form, prefixed with the borough digit:
--   len(d) >= 5            : lpad(d, 6, '0')                         ('23502' -> '023502')
--   len(d) <= 4            : two candidates, decimal reading lpad(d, 6, '0') and whole-number reading
--                            lpad(d, 4, '0') || '00'; a pair counts as found if EITHER candidate is in the list
--                            ('392' -> '000392' or '039200'; '089200' stays '089200' because len is 6)
-- This favors a match for every table and vintage alike. Borough digit comes from the borough name or digit
-- in the same table. Lists: boroct2010 in 2010 tracts (bmjq-373p), boroct2020 in 2020 equivalency (hm78-6dwm).
CREATE OR REPLACE TEMP TABLE tract_keys AS
SELECT tbl, boro_digit, d, count(*) AS n_rows,
       boro_digit || lpad(d, 6, '0') AS k1,
       boro_digit || CASE WHEN length(d) <= 4 THEN lpad(d, 4, '0') || '00' ELSE lpad(d, 6, '0') END AS k2
FROM (
  SELECT 'hpd_violations' AS tbl, boroid AS boro_digit, regexp_replace(censustract, '[^0-9]', '', 'g') AS d FROM hpd_violations
  UNION ALL SELECT 'hpd_complaints', CASE upper(borough) WHEN 'MANHATTAN' THEN '1' WHEN 'BRONX' THEN '2' WHEN 'BROOKLYN' THEN '3' WHEN 'QUEENS' THEN '4' WHEN 'STATEN ISLAND' THEN '5' END, regexp_replace(census_tract, '[^0-9]', '', 'g') FROM hpd_complaints
  UNION ALL SELECT 'hpd_litigations', boroid, regexp_replace(census_tract, '[^0-9]', '', 'g') FROM hpd_litigations
  UNION ALL SELECT 'evictions', CASE upper(borough) WHEN 'MANHATTAN' THEN '1' WHEN 'BRONX' THEN '2' WHEN 'BROOKLYN' THEN '3' WHEN 'QUEENS' THEN '4' WHEN 'STATEN ISLAND' THEN '5' END, regexp_replace(census_tract, '[^0-9]', '', 'g') FROM evictions
  UNION ALL SELECT 'restaurant_inspections', CASE upper(boro) WHEN 'MANHATTAN' THEN '1' WHEN 'BRONX' THEN '2' WHEN 'BROOKLYN' THEN '3' WHEN 'QUEENS' THEN '4' WHEN 'STATEN ISLAND' THEN '5' END, regexp_replace(census_tract, '[^0-9]', '', 'g') FROM restaurant_inspections
) WHERE boro_digit IN ('1', '2', '3', '4', '5') AND d <> ''
GROUP BY tbl, boro_digit, d;

WITH flagged AS (
  SELECT t.tbl, t.n_rows,
         (t.k1 IN (SELECT boroct2010 FROM ref_tract2010) OR t.k2 IN (SELECT boroct2010 FROM ref_tract2010)) AS in2010,
         (t.k1 IN (SELECT boroct2020 FROM ref_equiv2020) OR t.k2 IN (SELECT boroct2020 FROM ref_equiv2020)) AS in2020
  FROM tract_keys t)
SELECT tbl AS "table", count(*) AS distinct_tracts, sum(n_rows) AS rows_used,
       round(avg(in2010::INT), 4) AS share_in_2010_list,
       round(avg(in2020::INT), 4) AS share_in_2020_list,
       round(avg((in2010 AND NOT in2020)::INT), 4) AS share_2010_only,
       round(avg((in2020 AND NOT in2010)::INT), 4) AS share_2020_only,
       round(avg((in2010 AND in2020)::INT), 4) AS share_both,
       round(avg((NOT in2010 AND NOT in2020)::INT), 4) AS share_neither,
       round(sum(n_rows) FILTER (WHERE in2010) * 1.0 / sum(n_rows), 4) AS row_share_in_2010,
       round(sum(n_rows) FILTER (WHERE in2020) * 1.0 / sum(n_rows), 4) AS row_share_in_2020,
       (SELECT count(DISTINCT boroct2010) FROM ref_tract2010) AS n_tracts_2010_list,
       (SELECT count(DISTINCT boroct2020) FROM ref_equiv2020) AS n_tracts_2020_list
FROM flagged GROUP BY tbl ORDER BY tbl;

-- name: nta_name_vintage
-- Measurement (b). Distinct non-null NTA values of the four tables that write NTA as a name, against
-- the 2010 name set (distinct names in 8ius-dhrr) and the 2020 name set (9nt8-h7nd).
-- exact: string equality. normalized: lower case, all non-alphanumerics removed (so 'Crown Heights (North)'
-- and 'crown heights north' agree; '-' vs ' ' vs '/' differences vanish).
CREATE OR REPLACE TEMP TABLE names AS
SELECT 'hpd_violations' AS tbl, nta AS name FROM hpd_violations WHERE nta IS NOT NULL GROUP BY ALL
UNION ALL SELECT 'hpd_complaints', nta FROM hpd_complaints WHERE nta IS NOT NULL GROUP BY ALL
UNION ALL SELECT 'hpd_litigations', nta FROM hpd_litigations WHERE nta IS NOT NULL GROUP BY ALL
UNION ALL SELECT 'evictions', nta FROM evictions WHERE nta IS NOT NULL GROUP BY ALL;

CREATE OR REPLACE TEMP TABLE name_flags AS
SELECT tbl, name,
       name IN (SELECT neighborhood_tabulation_area_nta_name FROM ref_equiv2010) AS exact2010,
       name IN (SELECT ntaname FROM ref_nta2020) AS exact2020,
       regexp_replace(lower(name), '[^a-z0-9]', '', 'g') IN
         (SELECT regexp_replace(lower(neighborhood_tabulation_area_nta_name), '[^a-z0-9]', '', 'g') FROM ref_equiv2010) AS norm2010,
       regexp_replace(lower(name), '[^a-z0-9]', '', 'g') IN
         (SELECT regexp_replace(lower(ntaname), '[^a-z0-9]', '', 'g') FROM ref_nta2020) AS norm2020
FROM names;

SELECT tbl AS "table", count(*) AS distinct_names,
       round(avg(exact2010::INT), 4) AS exact_in_2010,
       round(avg(exact2020::INT), 4) AS exact_in_2020,
       round(avg(norm2010::INT), 4) AS normalized_in_2010,
       round(avg(norm2020::INT), 4) AS normalized_in_2020,
       round(avg((norm2010 AND NOT norm2020)::INT), 4) AS normalized_2010_only,
       round(avg((norm2020 AND NOT norm2010)::INT), 4) AS normalized_2020_only,
       round(avg((NOT norm2010 AND NOT norm2020)::INT), 4) AS normalized_neither,
       (SELECT count(DISTINCT neighborhood_tabulation_area_nta_name) FROM ref_equiv2010) AS n_names_2010,
       (SELECT count(DISTINCT ntaname) FROM ref_nta2020) AS n_names_2020,
       (SELECT string_agg(name, ' | ' ORDER BY name) FROM (SELECT name FROM name_flags f WHERE f.tbl = o.tbl AND NOT norm2010 AND NOT norm2020 ORDER BY name LIMIT 5)) AS unmatched_examples
FROM name_flags o GROUP BY tbl ORDER BY tbl;

-- name: nta_code_vintage
-- Supporting check for the tables that write NTA as a code: do the codes exist in the 2010 list
-- (codes in 8ius-dhrr) or the 2020 list (nta2020 in 9nt8-h7nd)?
WITH codes AS (
  SELECT 'restaurant_inspections' AS tbl, nta AS code FROM restaurant_inspections WHERE nta IS NOT NULL GROUP BY ALL
  UNION ALL SELECT 'hyperlocal_temperature', ntacode FROM hyperlocal_temperature WHERE ntacode IS NOT NULL GROUP BY ALL)
SELECT tbl AS "table", count(*) AS distinct_codes,
       round(avg((code IN (SELECT neighborhood_tabulation_area_nta_code FROM ref_equiv2010))::INT), 4) AS share_in_2010_codes,
       round(avg((code IN (SELECT nta2020 FROM ref_nta2020))::INT), 4) AS share_in_2020_codes
FROM codes GROUP BY tbl ORDER BY tbl;
