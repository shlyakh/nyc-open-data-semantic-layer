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

## Build findings, Dec 6 (stages 0 to 5)

Measured during the build. Every number here is produced by a committed script: `flood/manifest.json`, `flood/bridges_check.json`, `site/data/join_map.json` and `site/data/join_notes.json`.

- **311 changed its coding in 2026.** `complaint_type = 'Sewer'` ends on July 29, 2026. The same DEP requests continue under `Sewer Maintenance`, with renamed descriptors (`Flooding on Street` for `Street Flooding (SJ)`, `Backup` for `Sewer Backup (SA)`), and the two codings overlap in time. The snapshot keeps both: 210,729 requests.
- **Building centroids rarely fall inside a stormwater zone.** The flood polygons leave building footprints out. In the moderate current scenario, 335 building centroids fall inside a zone, but 1,863 buildings lie within 10 ft of a deep zone and 8,905 within 25 ft. The centroid bridge therefore undercounts the buildings a zone touches. Sensors, which sit in streets, match well: 236 of 496 sensors are inside a moderate current zone.
- **The Limited Flood geodatabase is unreadable** with GDAL 3.12 and DuckDB spatial (ESRI compressed storage). The other three scenarios load. Each layer is one multipolygon per category in EPSG:2263. Category 3 (future high tides) appears only in the sea level rise layers.
- **FloodNet's `council_district` holds community district codes** such as `QN14` for all 496 sensors.
- **The DuckDB and GeoPandas bridges agree row for row** (19,623, 942 and 208,725 rows). The tract join reproduces the published `boroct2020` for 861,665 of 861,717 matched buildings, the same as in planning. `bridges.sql` runs in under 8 s on this machine.
- **The tract join to the Flood Vulnerability Index** matches 2,209 of 2,325 tracts. `fshri` is a text quintile with 2 nulls.
- **Key cleaning:** 15 BES BBLs and 27 311 BBLs (`0000000000`) were set to null. 3 BES rows carry placeholder BINs (`2000000`, `3000000`, `5000000`). In this snapshot `bbl` and `pluto_bbl` in BES never differ.
- **Paging:** the 311 table lost 83 rows on the portal during one download. The snapshot now pages by keyset on `:id`, so a change mid-download cannot shift pages. The row check accepts any count between the portal's counts before and after the download.
- **DuckDB 2.0.1:** spatial installs; `ST_Transform` from EPSG:4326 needs `always_xy := true`. A session's time zone defaults to the machine's, so TIMESTAMPTZ values print in New York time on this machine.

## Spatial layer, Dec 6 (second round)

From `flood/bridges_check.json`, `site/data/join_map.json` and `site/data/spatial_timing.json`.

- **A centroid within 25 ft and a touching footprint largely agree.** In the moderate current scenario, 18,389 buildings have a centroid within 25 ft of a zone and 18,766 have a footprint touching one (extreme 2080: 147,165 and 146,966). Centroid inside a zone gives only 335. The two bridges, `building_stormwater` and `footprint_stormwater`, agree row for row between DuckDB and GeoPandas (241,435 and 274,486 rows).
- **Building Footprints** (`5zhs-2jue`): 1,082,914 polygons; 99.25% of BES buildings find a footprint by BIN; 16 footprints share a BIN, 21 carry a placeholder BIN.
- **What the spatial layer buys in speed** (this Mac, 8 cores, DuckDB 2.0.1):

| Task | Bridge | Join at query time, polygons cut first | Join at query time, published polygons |
| --- | --- | --- | --- |
| Q3: subgrade buildings in Queens CD 8 within 25 ft of the deep zone | 0.006 s | 0.22 s | 9.1 s |
| Every building within 25 ft of a moderate current zone | 0.003 s | 0.42 s | out of memory at 12.7 GiB after 6 s |
| Q6: tract with the most street flooding requests, 2026 | 0.008 s | (not needed) | 0.025 s |

  A careful query at query time is fast enough; a naive one is slow or fails. The tract join is cheap either way. The spatial layer's larger value may be correctness (coordinate systems, the masked footprints, the 25 ft rule) rather than speed; the 2×2 agent test measures that.
- **Q6's period** is January 1 to November 30, 2026, because 2025 street flooding requests are almost all in the older 311 coding, and that would not test the two codings.

## Agent test, run1 (Dec 6)

From `flood/agent_test/runs/run1/` (`sessions.json`, `audit.json`, `scorecard.json`). Model
claude-opus-5-5 through Claude Code 2.1.323, one fresh sandboxed session per arm and question,
24 sessions, two at a time. References approved by the reviewer before the run.

- **Every arm answered every question correctly** (24 of 24, Q5 correctly refused). The audit
  flagged no session.
- **The layers changed effort, not correctness:**

| Arm | Correct | Wall time, six questions | Turns | Estimated cost |
| --- | --- | --- | --- | --- |
| A, no layers | 6 of 6 | 191 s | 50 | $0.93 |
| B, semantic layer | 6 of 6 | 130 s | 43 | $0.99 |
| C, spatial layer | 6 of 6 | 195 s | 56 | $1.13 |
| D, both layers | 6 of 6 | 117 s | 41 | $0.80 |

- **Why the traps did not bite.** Each question names its own trap (New York time, 25 feet,
  "basement or cellar"), and without the model the agent queried the data before joining: arm A
  answered Q1 with a semi-join on lots (no fan-out), found both 311 codings for Q4 and Q6, and
  ran the 25 ft spatial join on the published polygons for Q3 itself.
- **The spatial layer alone did not help.** Arm C took as long as arm A and cost the most: with
  undocumented bridge tables the agent spent turns checking what they held (C-q6: 15 tool calls,
  63 s, comparing the bridge with a direct spatial join). With the model describing them (arm D),
  Q3 and Q6 took 19 s each.
- **What this does not show.** Six specific questions, one model, one run. Vaguer questions,
  weaker models or larger schemas are where the layers should matter more; that is untested.

## Phase 2 pilot, Dec 10

From `flood/agent_test/runs/pilot-haiku/`, `runs/pilot-qwen4/` and `runs/local-smoke-qwen4-64k/`. One run per session, so these are harness checks, not results.

- **Data rebuilt from the portal.** The Dec 6 snapshot was on another machine. All six run 1 reference answers are unchanged on the Dec 10 data; 311 has 211,134 rows (405 more). Every bridge agrees row for row between DuckDB and GeoPandas. The portal reset one download mid-response; `snapshot.py` now retries that error.
- **Plain-wording references** (approved Dec 10): q1p 149,604 (PLUTO `bsmtcode` reading, 127,947, also accepted); q3p 47 (footprint-touching reading, 48, also accepted; definition-dependent); q4p 39 and 233; q6p Queens tract 19.03 with 59 (tract by tax lot, same tract with 51, also accepted).
- **Qwen4 runs locally inside Claude Code.** Ollama 0.40.21, model `qwen4` (4-bit, 35 GB on disk), 64K context: 26.3 GB in use, all on the GPU. Every 4-bit build of this model is 32 to 36 GB (56.8B parameters in total); the reported 22 GB was wrong. Smoke test: 10 of 10 well-formed tool calls. Ollama reuses about 18K tokens of Claude Code's prompt per request. The sandbox limits local sessions to localhost, and the canary's `curl` to the outside network failed.
- **Pilot, Haiku 5.5, arms A and D, ten questions; Qwen4, arm D, q1p and q4p.** Flagged sessions cleared by the reviewer (`cleared.yaml`): Haiku A 8 of 9 plus the definition-dependent q3p; Haiku D 9 of 9 plus q3p; Qwen4 D 2 of 2. Haiku's one miss, A-q4, found both 311 codings and still counted only one (194 for 233). Haiku A answered q3p with the footprint reading (48) by running the spatial join itself.
- **Time.** Haiku sessions took 18 to 40 s, except arm A on Q3 and q3p (139 s and 259 s, spatial joins at query time). Qwen4 sessions took 92 and 132 s.
- **Isolation gap found and closed.** Six Haiku sessions wrote scripts to shared `/tmp`, and one installed DuckDB from PyPI into `/tmp`. No session read another's files (one filename, `/tmp/flood_answer_writer.py`, was written by two sessions, each before use). The sandbox now denies `/tmp` outside the session's own directories, and the audit flags it. Claude sessions keep network access for the API, so the audit remains the check on downloads.
