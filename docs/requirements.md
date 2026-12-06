# Requirements: flood join map prototype

Draft for review, Dec 6, 2026. Nothing here is built yet.

## Purpose

Produce one public page that shows, for NYC flood datasets:

1. which joins between the datasets make sense, how each is made, and how often it works (the join map);
2. the same joins written as an Apache Ossie semantic model that anyone can reuse or correct;
3. a six-question illustration of whether the semantic layer (the model) and the spatial layer (precomputed spatial joins) change an AI agent's answers, each on its own and together.

The join map must be worth publishing by itself. The agent test is an illustration, not evidence: six questions cannot support a general claim, and the page must say so.

## Audience

- Reviewers of the NYC Open Data Week 2027 proposal, who will follow one link and spend a few minutes.
- Civic technologists and agency data staff who work with these datasets.
- Later: anyone who wants to correct or extend the semantic model.

## Deliverables

| ID | Deliverable | Done when |
| --- | --- | --- |
| D1 | Snapshot of the source tables in DuckDB 2.0 and Parquet | Row counts match the portal's counts on the snapshot date, recorded in a manifest |
| D2 | Three bridge tables built by spatial join | DuckDB and GeoPandas give identical row sets |
| D3 | Join map: one row per join with its match rate | Every number is produced by a committed query |
| D4 | Ossie semantic model for the tables | Passes the Ossie validator at the pinned commit |
| D5 | Six questions with reference SQL and answers | Yuri has reviewed each reference answer |
| D6 | Four-arm (2×2) agent run with a scorecard, plus a timing table for the spatial layer | Every arm ran in fresh sessions with no access to the references |
| D7 | One static page with D3, D4 and D6 | Opens from a public URL with no server |

## Sources

All from data.cityofnewyork.us. Dataset IDs were checked on Dec 6, 2026.

| Table | Dataset ID | Rows (Dec 6) | Notes |
| --- | --- | --- | --- |
| Building Elevation and Subgrade | `bsin-59hv` | 861,876 | One row per building centroid |
| PLUTO | `64uk-42ks` | 858,312 | Version 26v3; take selected columns only |
| FloodNet flood events | `aq7i-eu5q` | 3,714 | Updated often; record the snapshot date |
| FloodNet sensor metadata | `kb2e-tjy3` | 491 | |
| Flood Vulnerability Index | `mrjc-v9pm` | 2,209 | Storm surge and tidal indices only; 116 fewer rows than tracts |
| 2020 census tracts | `63ge-mke6` | 2,325 | Holds both tract encodings |
| 311 service requests, 2020 to present | `erm2-nwe9` | about 210,000 after filter | Filter: `complaint_type IN ('Sewer', 'Sewer Maintenance')`. 'Sewer' ends on July 29, 2026; the same requests continue as 'Sewer Maintenance' with renamed descriptors |
| Building Footprints | `5zhs-2jue` | about 1.08 million | Polygons; for the footprint bridge |
| Stormwater flood maps | `9i7c-xyvv` | 3 layers of 2 or 3 features | A zipped file, not an API table; the Limited Flood layer is unreadable |

## Bridge tables

| Bridge | From | To | Why no key works |
| --- | --- | --- | --- |
| `building_stormwater` | building centroid, within 25 ft | stormwater zone, per scenario | Flood polygons carry only a category, and leave footprints out |
| `footprint_stormwater` | building footprint, touching | stormwater zone, per scenario | Same |
| `sensor_stormwater` | sensor point | stormwater zone, per scenario | Same |
| `request_tract` | 311 request point | 2020 census tract | 311 has no tract column |

## Functional requirements

- **R1. Reproducible snapshot.** One command rebuilds D1 from the portal. A manifest records dataset ID, row count, download time and the portal's last-update date for each source.
- **R2. Two independent spatial implementations.** Bridge tables are built in DuckDB spatial and again in GeoPandas. A test fails if the two disagree on any row.
- **R3. Every published number has a query.** No number on the page is typed by hand.
- **R4. Types fixed at load.** BBL and BIN are stored as text of fixed width (10 and 7 digits) in every table, whatever the source type.
- **R5. Scenario is a column.** The stormwater scenario, which the source encodes in the layer name, becomes a column.
- **R6. Model validity.** The Ossie model validates against the schema at the pinned commit, and every relationship in it is backed by a row in the join map.
- **R7. Honest agent test.** Neighbouring arms differ in one thing only: whether the Ossie model is in context, or whether the spatial layer is in the database. Same model, same questions, same database file, fresh session per arm. Neither arm can read the reference answers or the other arm's output.
- **R8. One question the data cannot answer.** The correct response is to say so. Scoring has three outcomes: correct, wrong, refused.
- **R9. Static output.** The page is plain HTML with no server and no build step required to view it.

## Out of scope for this prototype

- NVIDIA Auto Ontology and the generated-model arm (the proposal's arm C).
- A Socrata MCP baseline (the proposal's arm A). The prototype's baseline is direct database access.
- More than six questions, more than one model, or repeated runs.
- Catch basins, green infrastructure, Sandy inundation zone, and any non-flood domain.
- Any flood risk or damage estimate. This project is about joining data correctly, not about risk.

## Constraints

- DuckDB 2.0.x, with Parquet copies of every table, because DuckDB files written by 2.0 cannot be read by earlier versions.
- Apache Ossie pinned to commit `97fdc0b1b360e52ae1807539543fd93cc96a2065` (specification version 0.3.0.dev0).
- Raw downloads are not committed. The snapshot script and the manifest are.
- Python managed with uv.

## Open questions for review

1. Does the 311 filter `complaint_type = 'Sewer'` cover enough, or should basement and water-leak complaints from other agencies be added?
2. Which PLUTO columns to keep. Proposed: `bbl`, `borocode`, `cd`, `bct2020`, `bldgclass`, `landuse`, `numbldgs`, `unitsres`, `yearbuilt`, `bsmtcode`, `firm07_flag`, `pfirm15_flag`, `latitude`, `longitude`.
3. Decided: Claude Opus 5.5, named on the page.
4. Where the page is served: GitHub Pages from this repository is assumed.
