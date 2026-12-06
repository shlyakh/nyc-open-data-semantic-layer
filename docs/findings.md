# Planning findings, Dec 6, 2026

Measurements taken while planning the prototype. Each is marked as measured (run against the live portal or live data that day) or read (taken from the portal's column metadata, some of it a cached copy up to ten weeks old). Re-measure everything in the build; these are starting points.

## How flat the data is

Read from column metadata.

- **Building Elevation and Subgrade** carries pre-joined geography on every row: council district, community district, 2020 tract, NTA code and name, CDTA code and name.
- **311** is one 48-column table. Taxi, park and bridge or highway columns sit beside the complaint columns and do not apply to flooding requests.
- **PLUTO** has 108 columns and carries both 2010 and 2020 tract codes plus two FEMA floodplain flags.
- **FloodNet** is the exception: two tables with a documented key, `sensor_id`.

## Key columns and their encodings

| Concept | Table | Column | Form |
| --- | --- | --- | --- |
| Tax lot (BBL) | Building Elevation and Subgrade | `bbl` | text |
| | PLUTO | `bbl` | number with decimals, such as `3053610075.00000000` |
| | 311 | `bbl` | text |
| Building (BIN) | Building Elevation and Subgrade | `bin` | number; the CSV API returns `5117231.0` |
| 2020 census tract | Building Elevation and Subgrade | `boroct2020` | 7 characters, such as `4088400` |
| | FloodNet sensors | `census_tract` | 7 characters |
| | PLUTO | `bct2020` | 7 characters |
| | Flood Vulnerability Index | `geoid` | 11 digits, such as `36085020702` |
| | 2020 census tracts | `boroct2020` and `geoid` | both; use as the crosswalk |
| Community district | Building Elevation and Subgrade | `borocd` | number |
| | FloodNet sensors | `community_board` | number, such as `414` |
| | 311 | `community_board` | text; format not checked |

311 has no census tract column.

## Counts

| Fact | Value | Status |
| --- | --- | --- |
| Building Elevation and Subgrade rows | 861,876 | measured |
| Distinct BBLs among those buildings | 809,856 | read |
| PLUTO rows, version 26v3 | 858,312 | read |
| PLUTO lots flagged in the 2015 preliminary FEMA floodplain | 65,834 | read |
| PLUTO lots flagged in the 2007 FEMA floodplain | 34,735 | read |
| FloodNet events | 3,714 | read |
| FloodNet sensors | 491, of which 44 have a removal date | read |
| 2020 census tracts | 2,325 | measured |

## 311 requests with a BBL

Measured against `erm2-nwe9` (2020 to present), `complaint_type = 'Sewer'`.

| Problem detail | Requests | With BBL | Share |
| --- | --- | --- | --- |
| Sewer Backup (Use Comments) (SA) | 75,642 | 74,440 | 98.4% |
| Catch Basin Clogged/Flooding (Use Comments) (SC) | 44,220 | 31,688 | 71.7% |
| Street Flooding (SJ) | 21,361 | 16,193 | 75.8% |
| Manhole Overflow (Use Comments) (SA1) | 5,933 | 3,775 | 63.6% |
| Highway Flooding (SH) | 530 | 26 | 4.9% |

A BBL being present does not show that it is the right lot for a street-level complaint. That is not yet checked.

## Spatial join timings

Measured on a two-core, 7 GB machine with DuckDB 2.0.0 (spatial extension), GeoPandas 1.2.1 and Shapely 2.2.0, on all 861,876 building points. Scripts are in `scratch/`.

| Join | Method | Time | Result |
| --- | --- | --- | --- |
| Buildings to 2,325 census tracts | DuckDB `ST_Within` | 2.1 s | 861,717 matched |
| | GeoPandas `sjoin` | 0.8 s | 861,717 matched |
| Buildings to Sandy inundation zone (492 polygons, 2.3 million vertices) | DuckDB `ST_Within` | 215 s | 59,540 buildings |
| | DuckDB after splitting multipolygons with `ST_Dump` | 202 s | 59,540 |
| | DuckDB after `ST_Subdivide(geom, 255)` | 14 s to prepare, 0.2 s to join | 59,540 |
| | GeoPandas `sjoin` | 0.4 s | 59,540 |

- The tract join reproduces the published `boroct2020` for 861,665 of the 861,717 matched buildings. 159 buildings matched no tract and 52 matched a different one, probably because the tract polygons are clipped to the shoreline.
- DuckDB's query plan shows a dedicated spatial join operator. The slow case is the point-in-polygon test on very large polygons, not the search for candidates.
- The Sandy zone stood in for the stormwater polygons, which could not be downloaded in the planning environment. Stormwater timings are not yet measured.

## DuckDB 2.0

- 2.0.0 was released Oct 21, 2026 as a long-term support release; 2.0.1 followed on Nov 20.
- Database files written by 2.0 cannot be read by earlier versions.
- Python API: relations no longer have `fetchone()`. Use `con.execute(...).fetchone()` or `rel.limit(1).fetchall()`.
- `ST_Subdivide` returns one geometry collection; wrap it as `UNNEST(ST_Dump(ST_Subdivide(geom, 255))).geom`.
- `ST_Read` loads GeoJSON with the geometry typed as `GEOMETRY('EPSG:4326')`.

## Apache Ossie

Read from the repository at commit `97fdc0b1b360e52ae1807539543fd93cc96a2065`.

- Specification version 0.3.0.dev0, marked draft.
- A model document has `version`, `name` and `datasets` at the top level. The earlier `semantic_model` wrapper is gone.
- Relationships are equality between paired fields. There is no join type, no expression and no spatial predicate. Many-to-many is unsupported.
- `ai_context` is a string or an object, with `instructions`, `synonyms` and `examples` as the recommended keys.
- A separate ontology specification defines entity types and value types.
- The validator is `validation/validate.py`; it needs `jsonschema`, `pyyaml` and `sqlglot`.

## Stormwater flood maps

Read, not downloaded.

- Published as one zip (`NYCFloodStormwaterFloodMaps.zip`, 33.8 MB), not as an API table.
- Scenarios named in the catalog: limited flood (1.77 inches per hour) and moderate flood (2.13 inches per hour) at current sea level, moderate flood with 2050 sea level rise, extreme flood (3.66 inches per hour) with 2080 sea level rise.
- `Flooding_Category` 1 is nuisance flooding, 4 inches to under 1 foot. Category 2 is deep and contiguous flooding, 1 foot and over. Layers with sea level rise appear to add a third category for future high tides; confirm on download.
- The maps show areas of at least 0.25 contiguous acres, with some smaller areas left by masking.

## Download behavior

Measured.

- One request for Building Elevation and Subgrade with `$limit=1000000` returned 349,155 rows and ended without an error. Four pages of 250,000 with `$order=bin` returned all 861,876.
- A `count(*)` on the same table timed out once at 40 s.
