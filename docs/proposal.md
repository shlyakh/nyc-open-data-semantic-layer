# What AI Agents Need to Know to Combine NYC Open Data: A Semantic Layer and Spatial Joins, Tested Across Flooding, Heat and Housing (Open Data Week 2027 proposal)

Dec 6, 2026 · Yuri Shlyakhter

Moved from Google Docs on Dec 10, 2026 (doc 1c0BuPtW…, last revision before the move). This file is now the source; paste from it into the submission form.

## At a glance

A 60-minute demo talk that measures what AI agents need to know to combine NYC Open Data correctly. The same questions go to agents with and without two kinds of help: a semantic layer that says what the data means, and a spatial layer that precomputes joins by location. The test covers four domains and models from a frontier model down to one running on a laptop.

It needs no venue, and School of Data 2027 has said it wants more AI sessions.

| Item | Proposed |
| --- | --- |
| Type | Demo talk with live scorecard |
| Program | Open Data Week virtual or hybrid event; School of Data also acceptable |
| Length | 60 minutes |
| Audience | Civic technologists, agency data staff, AI practitioners; intermediate |
| Criteria met | Relates to NYC Open Data datasets; relates to open data more generally and might benefit NYC |
| Presenter | Yuri |
| Status | Flood prototype built and published Dec 6; four-domain comparison complete by March |

The submission form could not be opened when this was drafted, so the field names above are assumptions.

## Form-ready text

The organizers say AI-sounding proposals do not stand out ([how proposals are reviewed](https://opendataweek.nyc/2026/09/24/how-we-review-open-data-week-proposals/)). Treat the text below as a draft to rewrite in your own voice before pasting.

**Title**

What AI Agents Need to Know to Combine NYC Open Data: A Semantic Layer and Spatial Joins, Tested Across Flooding, Heat and Housing

**Short description (about 125 words)**

At School of Data 2026, several sessions connected AI assistants to NYC Open Data through MCP. Access is not the same as understanding. One neighborhood is a name in the housing tables, a 2010 code in restaurant inspections and a 2020 code in the flood tables, and the most useful joins have no key at all: they depend on location.

This session measures how much that knowledge matters. In a first test on flood data, a frontier model answered every question correctly with no help, so we made the test harder: plain-language questions across flooding, heat, housing and restaurant inspections, put to models from the largest down to one running on a laptop, with and without a semantic layer (in Apache Ossie, a new open standard) and precomputed spatial joins. We show where the help changes the answer, and publish the layers for anyone to reuse or correct.

**What is new**

- 2026 sessions showed agents reaching the data. None found measured whether answers were correct, or tested a semantic layer.
- Reusable artifacts come out of it: a measured join map (how often each key and each spatial join works), a table of how each dataset writes tract, neighborhood, district and lot, and a public, correctable semantic model.
- The result is reported whichever way it falls. The first run found that the layers saved a frontier model time but not errors, and the session says so. The open question is whether smaller and local models are different.

**Why me**

Physics PhD; NLP and AI specialist. Previously built knowledge graphs and unified ontologies across food and agriculture data. Currently building flood-risk tools on the same NYC datasets used in this test.

**Project link**

Repository: https://github.com/shlyakh/nyc-open-data-semantic-layer. Add the published page link after confirming it loads.

**Related submission**

"What Would a Flood Cost My Building?" uses the same NYC flood datasets to estimate what a flood would cost one building. The two sessions are independent, and either can run without the other.

## Experiment design

Every model gets the same questions, the same database and the same agent harness. Between arms, the only thing that changes is which layers the agent is given.

| Arm | What the agent gets | What it tests |
| --- | --- | --- |
| A. No layers | The database only | What a model works out from the data alone |
| B and C. One layer | B: the semantic layer, an Apache Ossie model of fields, meanings, keys and known traps. C: the spatial layer, precomputed tables for joins by location | What each layer contributes alone |
| D. Both layers | The semantic layer and the spatial layer together | Whether the two together beat either alone |

**Datasets.** About 30 in four domains. Flooding (built): stormwater flood maps, building elevation and subgrade, FloodNet, the Flood Vulnerability Index, 311, PLUTO and building footprints. Heat: the Heat Vulnerability Index by ZIP area and by neighborhood, hyperlocal temperature, cooling sites and heat health indicators. Housing: HPD violations, complaints, registrations and litigation, evictions, and DOB violations and complaints. Restaurant inspections, as a domain with nothing in common with the others. All four join through one shared set of geography and identity tables, with weighted crosswalks where areas do not nest. Models: Claude Opus, Sonnet and Haiku, and Qwen4 running locally on a laptop if it can be made to run.

**Questions.** About 72 questions a resident, planner or journalist would ask, in plain wording that does not name the trap, in four tiers from one table to several domains. About one in ten cannot be answered from the data, and the right response is to say so. Example: do the most heat-vulnerable neighborhoods also have the most heat complaints? (Heat complaints are about winter heating.) Each has a reference answer written in SQL and checked by a second method before any agent sees the question.

**Scoring.** Correct, wrong, or refused, over three runs per question, plus time per question. Failures are reported by cause: key encoding, double counting, wrong geography or year, missing weights, misread term, spatial error, tool-call failure.

**Technical notes.**

- Datasets are snapshotted into DuckDB 2.0, with Parquet copies. Spatial joins use DuckDB's spatial extension and are checked row for row against GeoPandas.
- Every model runs in the same sandboxed Claude Code harness, with no access to the reference answers: Claude models directly, the local model through a local endpoint. A harness built for Claude is not neutral ground for another model, and the session says so.
- Apache Ossie is the renamed Open Semantic Interchange, in the Apache Incubator since July 2026. The spec is early and still changing: on Dec 6 the repository was at 0.3.0.dev0, which dropped the semantic_model wrapper and added a separate ontology specification. Relationships are column equality only and many-to-many is unsupported, so spatial joins are precomputed as bridge tables.

**Check before submitting.** Whether any current Socrata MCP server already ships a semantic layer is not confirmed. The research found none among the 2026 sessions, and one community server with domain rules built in ([Capital Projects MCP](https://github.com/WillHsiaoNYC/NYC-Opendata-Capital-Projects-MCP)). A second search on Dec 10 found several NYC Open Data MCP servers and none that publishes a measured join map, a standard-format semantic model or a controlled accuracy test. The claim to make is the first controlled measurement, not the first semantic help.

## What happens in the hour

The results are computed before the session; the live part is three or four questions run in front of the audience, including one each arm gets wrong.

| Minutes | Activity |
| --- | --- |
| 0 to 10 | The problem: three real agent mistakes on NYC data, shown as they happened. |
| 10 to 20 | What a semantic layer and a spatial layer are, what Apache Ossie describes, and how one neighborhood ends up written three ways. |
| 20 to 40 | Live: the same questions put to a frontier model and a laptop model, with and without the layers, with the SQL each produced. |
| 40 to 50 | The scorecard: accuracy and failure causes by model, layer and question tier. |
| 50 to 60 | The published layers and join map, how to correct them, and questions. |

## What is built, and what comes next

The flood prototype was built on Dec 6 and is public at https://github.com/shlyakh/nyc-open-data-semantic-layer. It holds:

- A join map for the flood datasets: how each join is made and how often it works. Example: building centroids rarely fall inside a stormwater flood zone, because the flood polygons leave building footprints out. In the moderate scenario 335 centroids fall inside a zone, while 18,766 building footprints touch one.
- A finding about the data itself: 311 changed its coding in July 2026. The same sewer and flooding requests continue under a new complaint type with renamed categories, and a count that uses only one coding is wrong.
- A semantic layer (an Apache Ossie model) and a spatial layer (precomputed tables for joins by location). The spatial tables agree row for row between DuckDB and GeoPandas.
- A first agent test. Claude Opus 5.5 answered six questions in four arms, each in a fresh sandboxed session: 24 of 24 correct. With both layers the six questions took 117 seconds and 41 turns; with none, 191 seconds and 50 turns.
- Two lessons from that test. The spatial layer alone did not help: without the semantic layer to describe the precomputed tables, the agent spent its turns checking them. And the questions were too easy, because each one named its own trap (New York time, 25 feet).

**By Dec 14**

The same flood questions in plain wording, put to Claude Sonnet and Haiku and to Qwen4 running locally, and a measured table of how each dataset writes tract, neighborhood, district and lot. Ten questions on a few models show a direction, not a general result, and the page says so.

**Run 2 results**

To add after the Dec 14 run: accuracy by model and arm, original wording against plain wording.

**By March**

The shared geography tables, then heat, housing and restaurant inspections, about 72 questions, and the full comparison. The requirements and the staged plan are in the repository under docs, as phase2-requirements.md and phase2-plan.md (on the phase2-plan branch until merged).

**Spatial join method**

DuckDB 2.0 with its spatial extension does the joins, after one preparation step: large flood polygons are cut into pieces of at most 255 vertices with ST_Subdivide. GeoPandas runs the same joins as an independent check. Measured on Dec 6 with 861,876 building points on a two-core machine:

- Buildings to 2,325 census tracts: DuckDB 2.1 s, GeoPandas 0.8 s. The result matches the tract column the city publishes for 861,665 of 861,717 matched buildings.
- Buildings to the Sandy inundation zone (492 polygons, 2.3 million vertices), DuckDB without preparation: 215 s.
- The same join after ST_Subdivide: 14 s to prepare, 0.2 s to join.
- The same join in GeoPandas: 0.4 s. All three runs give 59,540 buildings.

PostGIS, Apache Sedona and H3 indexing were considered and set aside. At under a million points they add a server, a cluster or an approximation, and no speed that matters here.

**DuckDB version**

Use DuckDB 2.0 (2.0.1 is current). The Python API changed in 2.0 and its database file cannot be read by earlier versions, so every table is also written to Parquet. The stormwater layers are a zipped download outside the portal's API, so they are fetched once and stored with the snapshot.

## Timeline, risks and open decisions

The flood prototype is built. The four-domain comparison is about ten weeks of part-time work and does not depend on anyone else.

| When | Milestone |
| --- | --- |
| Dec 6, 2026 | Flood join map, both layers and a first four-arm run published |
| Dec 14, 2026 | Second run on smaller and local models with plain-wording questions; proposal resubmitted |
| Feb 13, 2027 | Heat, housing and restaurants loaded through the shared geography tables; 72 questions and references fixed |
| Mar 24, 2027 | All models and arms run; analysis and page final; session rehearsed |

**Risks**

- **The result may be dull.** Every model may answer correctly without help, as the frontier model did in the first run. That is still a useful finding for agency data teams, and the question set is built to find where it stops being true.
- **Moving targets.** Ossie is still incubating and the local model is days old. Ossie is pinned to one commit; if the local model cannot run, the fallback is a smaller open-weight model.
- **Uneven footing.** The agent harness was built for Claude, which may handicap the local model. Tool-call failures are counted apart from wrong answers, and the caveat is stated.
- **Overlap with 2026.** Reviewers saw a multi-part MCP series last year. The description opens by naming it and saying what is different.

**Open decisions**

- Whether to add a Socrata MCP baseline and a generated semantic model (NVIDIA Auto Ontology) as extra arms after the main comparison.
- Virtual only, or offered to School of Data as well?
- Invite the 2026 MCP presenters or the Open Data team to review the question set?
