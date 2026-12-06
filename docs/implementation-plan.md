# Implementation plan: flood join map prototype

Draft for review, Dec 6, 2026. Written for a build with Claude Code on a local machine. Read [requirements.md](requirements.md) first and [findings.md](findings.md) for the measurements behind the choices here.

Estimated build time is about four hours. Each stage ends with a check; do not start the next stage until the check passes.

## Layout

```
flood/
  snapshot.py            stage 1
  bridges.sql            stage 2
  bridges_check.py       stage 2
  join_map.sql           stage 3
  model.ossie.yaml       stage 4
  questions.yaml         stage 5 (questions only)
  reference/             stage 5 (SQL and answers; hidden from the agent arms)
  agent_test/            stage 6
  site/index.html        stage 7
data/                    not committed
  raw/  parquet/  flood.duckdb  manifest.json
vendor/ossie/            Ossie checkout at the pinned commit, or a git submodule
```

## Stage 0. Environment (15 min)

- uv project, Python 3.12 or later. Dependencies: `duckdb` 2.0.x, `geopandas`, `pyogrio`, `shapely`, `pyyaml`, `jsonschema`, `sqlglot`, `requests`.
- In DuckDB run `INSTALL spatial; LOAD spatial;`.
- Check out Apache Ossie at commit `97fdc0b1b360e52ae1807539543fd93cc96a2065`.

**Check:** `SELECT ST_Within(ST_Point(0,0), ST_GeomFromText('POLYGON((-1 -1,1 -1,1 1,-1 1,-1 -1))'))` returns true, and the Ossie validator passes on its own `examples/minimal.yaml`.

The spatial extension was tested during planning on DuckDB 2.0.0 only. If it does not install on 2.0.1, use 2.0.0 and note it in the manifest.

## Stage 1. Snapshot (30 min)

Download each source to `data/raw/`, load into `data/flood.duckdb`, and write a Parquet copy.

- Use the SoQL CSV endpoint, `https://data.cityofnewyork.us/resource/<id>.csv`.
- **Page every large table** with `$limit`, `$offset` and a stable `$order`. During planning, a single request for Building Elevation and Subgrade with `$limit=1000000` returned only 349,155 rows and no error.
- Census tracts come from the `.geojson` endpoint.
- The stormwater maps come from `https://data.cityofnewyork.us/download/9i7c-xyvv/application/zip`, a zip of about 34 MB named `NYCFloodStormwaterFloodMaps.zip`. Its contents were not inspected during planning. Expect one geodatabase or shapefile per scenario; list the layers first and record their names in the manifest.
- Apply requirement R4 at load: `bbl` as 10-digit text, `bin` as 7-digit text. The API returns BIN as `5117231.0` and PLUTO stores BBL as a number with decimals.
- Apply requirement R5: one `stormwater_zones` table with a `scenario` column.
- Store FloodNet event times as timestamps with time zone, set to UTC. The source column is in GMT.
- Write `data/manifest.json`.

**Check:** row counts equal `SELECT count(*)` from the portal for each table; BES has 861,876 rows; every `bbl` matches `^[1-5][0-9]{9}$` or is null; every `bin` matches `^[1-5][0-9]{6}$`.

## Stage 2. Bridge tables (45 min)

Build the three bridges from requirements.md in DuckDB spatial.

- **Subdivide large polygons first.** `CREATE TABLE stormwater_sub AS SELECT scenario, flooding_category, UNNEST(ST_Dump(ST_Subdivide(geom, 255))).geom AS geom FROM stormwater_zones`. Without this step a point-in-polygon join against 492 large polygons took 215 s during planning; with it, 14 s to prepare and 0.2 s to join.
- Join on the subdivided table with `ST_Intersects`, then take distinct keys, because a point on a cut line can match two pieces.
- Put all layers in one coordinate system before joining. Building, sensor and 311 points are longitude and latitude (EPSG:4326). Check the stormwater layers' system on load; the ArcGIS copy is in Web Mercator.
- A building in both a nuisance and a deep polygon of one scenario keeps the deeper category.
- `bridges_check.py` rebuilds each bridge with `geopandas.sjoin(predicate="within")` and compares.

**Check:** for each bridge, the DuckDB and GeoPandas key sets are identical. For `request_tract`, also run the same join on building points and confirm it reproduces the published `boroct2020` column for at least 99.9% of matched buildings (planning result: 861,665 of 861,717).

## Stage 3. Join map (30 min)

`join_map.sql` produces one row per join with: left table, right table, how it is made (key or bridge), key columns, left rows, left rows with a non-null key, left rows that match, and match rate.

Joins to measure:

| Join | Made by |
| --- | --- |
| FloodNet events to sensors | `sensor_id` |
| Buildings to PLUTO lots | `bbl` |
| 311 requests to PLUTO lots, by problem detail | `bbl` |
| Buildings to census tracts | `boroct2020` |
| Sensors to census tracts | `census_tract` to `boroct2020` |
| PLUTO lots to census tracts | `bct2020` to `boroct2020` |
| Census tracts to Flood Vulnerability Index | `geoid` |
| Buildings to stormwater zones, per scenario | bridge |
| Sensors to stormwater zones, per scenario | bridge |
| 311 requests to census tracts | bridge |

Also record, as notes on the page rather than joins: buildings per lot (fan-out), sensors with a removal date, and the community-district encodings found in each table.

**Check:** the 311 BBL fill rates agree with findings.md to within the growth of the table since Dec 6.

## Stage 4. Ossie model (45 min)

Write `flood/model.ossie.yaml` by hand.

- Top level: `version: "0.3.0.dev0"`, `name`, `description`, `ai_context`, `datasets`, `relationships`. There is no `semantic_model` wrapper in this version.
- One dataset per table, including the three bridges. Each with `source`, `primary_key`, and `fields` with `description` and `datatype`.
- Relationships are column equality only, with cardinality `ManyToOne`, `OneToMany` or `OneToOne`. Many-to-many is not supported, which is why bridges are datasets.
- Put the traps in `ai_context`, at model level or on the dataset or field they belong to:
  - Summing a lot-level PLUTO value after joining to buildings double counts.
  - The Flood Vulnerability Index covers storm surge and tidal flooding only. It has no rainfall index. Its `fshri` column is a social index and applies to any flood type.
  - FloodNet times are UTC; 311 times are New York local time.
  - Stormwater category 1 is nuisance flooding (4 inches to under 1 foot), category 2 is deep and contiguous flooding (1 foot and over). FloodNet's `duration_above_4_inches_mins` and `duration_above_12_inches_mins` use the same thresholds.
  - Census tracts appear as a 7-character borough-plus-tract code and as an 11-digit GEOID; the tract table holds both.
  - A FloodNet sensor measures street flooding at one point. No event does not mean no flooding nearby.
- Optional, only if time allows: an ontology file declaring BBL, BIN and tract code as value types, validated with `--schema ontology/ontology.json`.

**Check:** `python vendor/ossie/validation/validate.py flood/model.ossie.yaml --report` exits 0, and every relationship has a row in the join map.

## Stage 5. Questions and references (45 min)

Five questions, one per kind of join. Wording below is a draft; pick the specific district, scenario and dates from the data so each answer is a clear number.

| # | Tests | Draft question |
| --- | --- | --- |
| Q1 | Lot key, type mismatch, fan-out | How many buildings with a subgrade space stand on lots inside FEMA's 2015 preliminary floodplain? |
| Q2 | Tract key in two encodings | What is the average social vulnerability score (FSHRI) of census tracts where a FloodNet sensor has recorded flooding of 12 inches or more? |
| Q3 | Spatial bridge | In one named community district, how many buildings with a subgrade space lie in the deep-flooding zone of the moderate stormwater scenario at current sea level? |
| Q4 | Time zone | On one named storm date, New York time, how many FloodNet flood events began, and how many 311 street-flooding requests were opened? |
| Q5 | Not answerable | Which five census tracts have the highest rainfall flood vulnerability index? |

- `flood/questions.yaml` holds the question text only.
- `flood/reference/` holds the SQL, the answer and a one-line note on the trap for each. For Q5 the reference is "the data has no rainfall vulnerability index".
- Choose the Q4 date so that some events fall on a different calendar day in UTC than in New York time; otherwise the question does not test anything.

**Check:** Yuri reads each reference query and answer and marks it approved in the file. No agent arm runs before this.

## Stage 6. Agent test (45 min)

Two arms, run as fresh Claude Code sessions or subagents with no shared context.

| Arm | Given |
| --- | --- |
| A | Read-only access to `data/flood.duckdb` and the question |
| B | The same, plus `flood/model.ossie.yaml` |

Protocol:

1. Copy the database and, for arm B, the model file into an empty working directory per arm. Nothing else from this repository goes in: no `reference/`, no `docs/`, no `join_map.sql`, no bridge-building SQL.
2. Give each arm the same instruction: answer the question from the database, write the final SQL and the answer to `answers/q<N>.json`, and say so if the data cannot answer it.
3. One fresh session per question per arm, so earlier questions do not teach later ones.
4. Record the model name, date, and tokens and wall time where the tool reports them.
5. `agent_test/score.py` compares each answer with the reference: correct, wrong or refused. For wrong answers, a person assigns a cause: wrong key, wrong type, fan-out, wrong time zone, wrong category, invented column, other.

**Check:** ten answer files exist, the scorecard is generated by the script, and the working directories contained no reference material.

Known weakness to state on the page: the bridge tables are in the database for both arms, so arm A can find them by reading the schema. The test measures the value of the model's explanations, not of the bridges themselves.

## Stage 7. Page (30 min)

One `site/index.html`, no framework.

1. One paragraph: what this is and that flooding is the first domain.
2. The join map table.
3. Three or four of the clearest traps, each with its number.
4. The scorecard, with the statement that five questions are an illustration.
5. Links to the model file, the snapshot manifest and the proposal.

Serve with GitHub Pages.

**Check:** the page loads from the public URL in a private browser window, and every number on it can be traced to `join_map.sql` or the scorecard.

## If time runs short

Cut in this order: the optional ontology file, stage 6 arm timings, `sensor_stormwater`, then the agent test itself. A page with only the join map and the model still meets the purpose.
