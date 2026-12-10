# Phase 2 research notes, Dec 10, 2026

Background for [phase2-requirements.md](phase2-requirements.md) and [phase2-plan.md](phase2-plan.md). Two kinds of evidence are kept apart:

- **Measured** means queried from data.cityofnewyork.us on Dec 10, 2026 (script: `scratch/verify_ids.py`).
- **Reported** means taken from a web source during a research pass that day and not checked further. Treat reported items as leads.

## Why phase 2

Run 1 (Dec 6) put the six flood questions to Claude Opus 5.5 in four arms: no layers, semantic layer, spatial layer, both. Every arm got every question right, 24 of 24. The layers cut effort (117 s with both against 191 s with none) but could not improve an accuracy that was already 100%.

Two reasons, from [findings.md](findings.md): each question named its own trap ("New York time", "25 feet", "basement or cellar"), and a frontier model checks the data before joining. Phase 2 removes both conditions: questions in plain wording across more domains, and smaller models, including local ones.

## Datasets: measured

All on data.cityofnewyork.us.

### Heat

| Table | ID | Rows | Columns | Keys seen |
| --- | --- | --- | --- | --- |
| Heat Vulnerability Index Rankings (DOHMH) | `4mhf-duep` | 184 | 2 | `zcta20` (text), `hvi` |
| Hyperlocal Temperature Monitoring (DOHMH) | `qdq3-9eqn` | 2,097,150 | 10 | `sensor_id`, `latitude`, `longitude`, `ntacode`, `day`, `hour` |
| Cool It! NYC 2020 Cooling Sites (Parks) | `h2bn-gu9k` | 271 | 10 | `omppropid`, `borough` |
| CoolingTower (DOHMH) | `ndvq-4acm` | not readable | 14 | `system_id`, `bin`, `bbl`, `ntacode`, `census_tract` |

- HVI by ZCTA is an even five-way split: 37, 37, 36, 37 and 37 areas in ranks 1 to 5. It is a rank, so averaging it is not meaningful.
- The hyperlocal temperature data was last updated in August 2021 and holds NTA codes in the 2010 form (`BK81`).
- The CoolingTower table lists its columns but the API answered "Cannot read rows for view ndvq-4acm". It may need another route or may have to be dropped.

### Housing

| Table | ID | Rows | Columns | Keys seen |
| --- | --- | --- | --- | --- |
| Housing Maintenance Code Violations (HPD) | `wvxf-dwi5` | 11,516,634 | 41 | `violationid`, `buildingid`, `registrationid`, `bbl` (text), `bin` (text), `boroid`, `block`, `lot`, `censustract`, `nta`, `communityboard` |
| Housing Maintenance Code Complaints and Problems (HPD) | `ygpa-z7cr` | count timed out | 33 | `complaint_id`, `problem_id`, `building_id`, `bbl` (number), `bin` (number), `census_tract`, `nta`, `community_board` |
| Multiple Dwelling Registrations (HPD) | `tesw-yqqr` | 187,127 | 16 | `registrationid`, `buildingid`, `bin`, `boroid`, `block`, `lot` |
| Registration Contacts (HPD) | `feu5-w2e2` | 744,753 | 15 | `registrationcontactid`, `registrationid` |
| Housing Litigations (HPD) | `59kj-x8nc` | 242,981 | 24 | `litigationid`, `buildingid`, `bbl`, `bin`, `census_tract`, `nta`, `community_district` |
| Evictions (DOI) | `6z8x-wfk4` | 138,555 | 20 | `bbl`, `bin`, `census_tract`, `nta`, `community_board`, `eviction_zip` |
| DOB Violations | `3h2n-5cm9` | 2,478,400 | 18 | `bin`, `boro`, `block`, `lot` |
| DOB Complaints Received | `eabe-havv` | 3,163,931 | 15 | `bin`, `community_board`, `zip_code` |

Two corrections to the research pass: the HPD tables and Evictions do carry `bbl` and `bin` columns, so BBL does not have to be assembled from borough, block and lot, and evictions are not address-only.

### Third domain and spine

| Table | ID | Rows | Columns | Keys seen |
| --- | --- | --- | --- | --- |
| DOHMH Restaurant Inspection Results | `43nn-pn8j` | 294,991 | 27 | `camis`, `bbl`, `bin`, `nta`, `census_tract`, `community_board`, `zipcode` |
| Motor Vehicle Collisions, Crashes (NYPD) | `h9gi-nx95` | 2,311,681 | 29 | `collision_id`, `latitude`, `longitude`, `zip_code`; no BBL or tract |
| 2020 Census Tracts to 2020 NTAs and CDTAs Equivalency (DCP) | `hm78-6dwm` | 2,327 | 14 | `geoid`, `boroct2020`, `ntacode`, `cdtacode` |
| 2020 Neighborhood Tabulation Areas (DCP) | `9nt8-h7nd` | 262 | 12 | `nta2020`, `cdta2020`, polygon |
| Building Footprints (OTI) | `5zhs-2jue` | 1,082,865 | 16 | `bin`, `base_bbl`, `mappluto_bbl`, polygon |

### One concept, many encodings (measured from sample rows)

This is the strongest new material for the talk. The same three concepts are written differently in almost every table.

| Concept | Table | Sample value |
| --- | --- | --- |
| Neighborhood (NTA) | HPD violations, complaints, litigations; evictions | a name: `Crown Heights (North)`, `Mount Hope` |
| | Restaurant inspections | a 2010 code: `BK81`, `QN21` |
| | Hyperlocal temperature | a 2010 code: `BK81` |
| | Flood tables, DCP equivalency | a 2020 code: six characters such as `BK0101` |
| Census tract | HPD violations | `392`, `23502` (no borough, no padding) |
| | Restaurant inspections | `089200` (six digits, no borough) |
| | Flood tables | `4088400` (borough plus six digits) |
| | Flood Vulnerability Index | `36085020702` (11-digit GEOID) |
| Community district | HPD violations | `12`, with borough in another column |
| | Restaurant inspections | `317` (borough digit plus district) |
| | FloodNet sensors | `QN14`, in a column named `council_district` |
| Tax lot (BBL) | HPD violations, restaurants, evictions | text |
| | HPD complaints | number |

Not yet measured: which census year the tract numbers in the HPD and restaurant tables refer to, and whether the NTA names are the 2010 or the 2020 set. Both are stage 1 checks.

## Datasets: reported, not checked

- **HVI by neighborhood.** The DOHMH Environment and Health Data Portal publishes HVI by NTA and by CDTA, with data files in the [nychealth/EHDP-data](https://github.com/nychealth/EHDP-data) repository. The NTA set is probably the 2020 one.
- **HVI scale direction.** The [DOHMH portal](https://a816-dohbesp.nyc.gov/IndicatorPublic/data-features/hvi/) is reported to treat 1 as lowest risk; an [IBO report from October 2025](https://www.ibo.nyc.gov/assets/ibo/downloads/pdf/environment/2025/2025-october-cooling-centers-how-nyc-beats-the-heat.pdf) is reported to describe 1 as highest. Confirm before writing any question.
- **Health geographies.** UHF42 and UHF34 neighborhoods are built from ZIP codes, not tracts. MODZCTA merges small ZCTAs. Sources: [DOHMH geography guide](https://a816-dohbesp.nyc.gov/IndicatorPublic/data-stories/geographies/), [ZCTA to MODZCTA table](https://github.com/nychealth/coronavirus-data/blob/master/Geography-resources/README.md), [UHF shapefiles](https://github.com/nycehs/NYC_geography).
- **Crosswalk tooling.** The [nycxwalks](https://github.com/kjhealy/nycxwalks) package publishes area-overlap tables between 15 NYC geographies.
- **Heat indicators** (heat-stress emergency visits, heat mortality) are in EHDP-data by UHF42, community district, NTA or MODZCTA depending on the indicator.
- **Indoor cooling centers** are not published as data; the IBO obtained them by request.
- **Restaurant inspections:** one row per violation, so an inspection with several violations repeats; the date `1/1/1900` marks a restaurant not yet inspected.
- **HPD complaints:** one row per problem, about 1.8 problems per complaint; `HEAT/HOT WATER` means a lack of heating in winter.

## Local models: reported, not checked

Nothing here was run. The research pass found no published text-to-SQL scores (BIRD, Spider 2.0) for any of these models, so the pilot in the plan is the evidence.

| Model | Reported facts | Fit on a 48 GB Mac |
| --- | --- | --- |
| Qwen4-35B-A3B | Released Dec 4, 2026; Apache 2.0; about 27 GB, 31 to 37 GB at 4-bit; context up to 1M tokens ([model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)) | Fits at 4-bit with the context capped |
| gpt-oss-20b | 21B parameters, 3.6B active; runs within 16 GB; Apache 2.0 | Fits easily |
| GLM-4.7-Flash | 30B, MIT license | Should fit |
| Devstral Small 2 | 24B; supports tool calling | Should fit |
| Gemma 4 26B-A4B | 25.2B, 3.8B active; 256K context; Apache 2.0 | Should fit |
| gpt-oss-120b | 117B parameters | Does not fit |

Runtimes, as reported: Ollama serves an OpenAI-compatible API and, since v0.14, a subset of the Anthropic Messages API (tool calls and streaming work; prompt caching and `tool_choice` do not). LM Studio and llama.cpp serve similar endpoints. Claude Code can be pointed at such an endpoint, but Anthropic does not support that use, and background calls may still go to the cloud unless remapped.

## Evidence on semantic layers: reported, not checked

- **data.world** (Sequeda, Allemang and Jacob, arXiv:2311.07509): GPT-4 accuracy on 43 enterprise questions rose from 16.7% on SQL alone to 54.2% with a knowledge graph.
- **dbt Labs** ([2026 benchmark update](https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026)): on a modeled project, Sonnet 4.6 scored 90.0% with text-to-SQL and 98.2% with the semantic layer. Frontier models have narrowed the gap, and semantic-layer failures show up as refusals, not wrong numbers.
- **Cube** (arXiv 2604.25149): on 99 questions, a 4 KB semantic document raised accuracy by 17 to 23 points for three frontier models.

Run 1 here agrees with the dbt result: well-specified questions with few hops are now within a frontier model's reach.

## Question count

For a paired comparison with McNemar's test at 5% significance and 80% power: about 57 questions detect a 20-point accuracy difference when 30% of questions are discordant, and about 154 detect a 10-point difference when 20% are. Repeated runs measure run-to-run variation; they do not replace more questions.

## Related work: reported

Several Socrata and NYC Open Data MCP servers exist: [civic-ai-tools](https://github.com/npstorey/civic-ai-tools), BetaNYC's [grounding-ai-with-ny-open-data](https://github.com/BetaNYC/grounding-ai-with-ny-open-data), [mcp-nychousing](https://github.com/haksanlulz/mcp-nychousing) and the [Capital Projects MCP](https://github.com/WillHsiaoNYC/NYC-Opendata-Capital-Projects-MCP), which builds domain rules in. None was found to publish a measured join map, a standard-format semantic model or a controlled accuracy test. OTI's metadata work and the School of Data 2026 sessions were not searched.

## Ossie and Auto Ontology: reported

- Ossie's only tagged release is 0.1.1; the development series is 0.3.0.dev0 and the next release is planned as 0.3.0-incubating. The spec defines no cross-model references, so a multi-domain model has to be one generated document.
- NVIDIA Auto Ontology is reported to connect to DuckDB, to export Ossie YAML, and to accept any OpenAI-compatible endpoint. One user report says it could not read a DuckDB 2.0 file.

## Not reachable during research

Leaderboards for BIRD, Spider 2.0 and LiveSQLBench; the Gemma 4 model card; the Qwen4 benchmark table (published as an image); dataset pages for ACRIS, DOF sales, PAD, LION, tree canopy, Local Law 84 and 97, NOAA stations and DOE schools.
