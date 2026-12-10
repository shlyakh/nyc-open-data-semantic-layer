# Implementation plan: phase 2

Draft for review, Dec 10, 2026. Written for a build with Claude Code on the local Mac (48 GB). Read [phase2-requirements.md](phase2-requirements.md) first; sources and measurements are in [phase2-research.md](phase2-research.md). The phase 1 plan, [implementation-plan.md](implementation-plan.md), stays as the record of what was built.

Each stage ends with a check. Do not start the next stage until it passes.

## Layout

```
spine/                 shared geography and identity tables, crosswalks, spine.ossie.yaml
flood/                 as built
heat/  housing/  restaurants/
                       each: snapshot.py, join_map.sql, model.ossie.yaml, manifest.json
eval/
  questions/           question text by tier
  reference/           SQL, answers, second-method checks (never visible to an agent)
  harness/             model-neutral harness
  runs/                one folder per run
models/build_combined.py   spine + domains -> the one Ossie document an agent sees
```

## Part 1. By Monday, Dec 14 (about 10 hours)

The aim is one honest new result for the proposal, using what already exists.

### M1. Plain-wording questions (1.5 h)

Write a second version of each flood question with the trap left unsaid.

| Question | Run 1 wording names | Plain version drops |
| --- | --- | --- |
| Q1 | "basement or cellar" | the gloss on subgrade space |
| Q3 | "centroid within 25 feet" | the distance and the point: "next to the deep-flooding zone" |
| Q4 | "New York time" | the time zone |
| Q6 | "judged by where each request is located" | the hint to join by location |

- Q3 plain is definition-dependent: its reference uses the spatial layer's 25 ft rule, which arms without the layers cannot know. Tag it and score it separately (requirement S6).
- Q2 and Q5 name no trap; keep them unchanged as controls.

**Check:** the reviewer approves each plain question and its reference before any run.

### M2. Smaller Claude models in the existing harness (2 h, mostly waiting)

`flood/agent_test/run.py` already takes a model. Run the canary, then all four arms on the six original and four plain questions with Claude Haiku 5.5 and Claude Sonnet 5.5, and the plain questions with Opus 5.5. Three runs each.

**Check:** canary passes for each model; audit flags nothing; `score.py` produces the scorecard.

### M3. One local model (3 h, hard stop)

1. Install Ollama, pull Qwen4-35B-A3B at 4-bit. Record the version, file hash and load time, and confirm memory stays under about 38 GB with a 32K context.
2. Smoke test outside the harness: ask it to call a tool that runs one SQL query. If tool calls fail three times in a row, switch to gpt-oss-20b.
3. Point the existing harness at Ollama's Anthropic-compatible endpoint and run arms A and D on the ten questions, one session at a time.
4. Watch the network during the first session. If any request leaves the machine, stop and fix the model mapping before continuing.

This puts a local model inside a harness built for Claude, so its result is an illustration with that caveat stated. If it is not working after three hours, stop: the Monday result is then the three Claude models, and the local model waits for stage 0.

**Check:** twenty local sessions finished or failed with a recorded cause; no outbound requests.

### M4. Encoding table (1.5 h)

Turn the "one concept, many encodings" table in the research notes into a committed query over small samples of the heat, housing and restaurant tables, and measure the two open items: which census year the tract numbers use, and whether HPD's neighborhood names are the 2010 or 2020 set.

**Check:** every cell comes from `spine/encodings.sql`.

### M5. Page and proposal (2 h)

- Add run 2 to the page: accuracy by model and arm, original against plain wording.
- Add the encoding table.
- Update the proposal: the 24 of 24 result and what it led to, the model range, the added domains, and the session's new central question.

**Check:** every number on the page traces to a file in `eval/runs/` or `site/data/`.

### What Monday can and cannot claim

Ten questions on three or four models show a direction. They do not support a general claim, and the page says so. If every model is still at the ceiling on plain wording, that is the result to report, and it makes the cross-domain questions the main event.

## Part 2. To the session

### Stage 0. Model-neutral harness (Dec 15 to 22)

- Build on Inspect AI, with two tools only: `run_sql(query)` on a read-only connection and `read_doc(name, part)` returning layer documents in parts. No shell, no web.
- Arms differ only in which documents `read_doc` can return.
- Fixed system prompt, turn limit, token limit and sampling settings. One automatic retry for a malformed tool call, counted.
- If Inspect AI does not handle local tool calls reliably, fall back to a single-file loop on the OpenAI-compatible API. The requirement is one harness for all models, not a particular library.

**Check:** Opus reproduces run 1 (at least 5 of 6 in arms A and D), and the same command runs Qwen4 through Ollama to completion on one question.

### Stage 1. Spine (Dec 20 to Jan 8)

Tables: tax lots (PLUTO), buildings (footprints), 2020 tracts, tract to NTA to CDTA equivalency (`hm78-6dwm`), 2020 NTAs (`9nt8-h7nd`), NTA 2010 to 2020, community districts, 2020 ZCTAs, ZCTA to MODZCTA, UHF42, 2020 census blocks with population.

Crosswalks, each with a weight column:

| Crosswalk | Weight | Used for |
| --- | --- | --- |
| ZCTA to tract, ZCTA to NTA | block population | HVI, health rates |
| ZCTA to tract | residential units from PLUTO | housing measures |
| UHF42 to NTA, to community district | block population | health indicators |
| NTA 2010 to NTA 2020 | block population | tables still on 2010 codes |
| community district to CDTA | block population | district-level tables |

Also: a name-to-code table for neighborhoods, since the HPD tables hold names.

**Check:** every land tract maps to exactly one NTA and CDTA; weights sum to 1 within 1e-6 for every source area; each crosswalk reproduces citywide population within 0.1%; `spine.ossie.yaml` validates.

### Stage 2. Heat (Jan 9 to 18)

Load the heat tables. Confirm HVI's scale direction against the DOHMH definition and the NTA year by code format. Find a readable route to the cooling tower table or drop it.

**Check:** join map row for every heat join; HVI by ZCTA and by NTA compared through the crosswalk, with the disagreement reported.

### Stage 3. Housing (Jan 19 to Feb 1)

Load from 2020 on, selected columns only. Measure: share of violations whose BBL is in PLUTO; BIN against BBL on lots with several buildings; problems per complaint; contacts per registration; placeholder BINs.

**Check:** join map rows; the database stays under 10 GB; the three heaviest reference queries finish in under 30 s.

### Stage 4. Restaurants (Feb 2 to 6)

Load inspections. Measure rows per inspection, the count of `1/1/1900` dates, and BBL and BIN fill.

**Check:** a "latest grade per restaurant" query returns one row per `camis`.

### Stage 5. Questions and references (Jan 12 to Feb 13, alongside stages 2 to 4)

About 72 questions, 18 per tier, about 40% crossing domains, about 7 unanswerable. Draft examples, to be rewritten in plain wording:

| Tier | Example | What makes it hard |
| --- | --- | --- |
| 1 | How many restaurants currently hold a C grade? | One row per violation; latest inspection |
| 2 | Which landlords have the most buildings with open hazardous violations? | Contacts repeat per registration; name variants |
| 3 | How many apartments are in buildings next to a deep-flooding zone in the most heat-vulnerable ZIP areas? | Spatial bridge, then a weighted crosswalk |
| 4 | Do the most heat-vulnerable neighborhoods also have the most heat complaints? | "Heat complaints" are about winter heating |
| 4 | How many cooling towers are in the most heat-vulnerable neighborhoods? | Cooling towers are building equipment, not relief from heat |
| Unanswerable | Which buildings in a named neighborhood are rent-stabilized? | No such public table |

Process: the reference SQL is written and checked by a second method before any agent sees the question; the reviewer approves each; a second model may review wording for ambiguity but writes no references.

**Check:** 72 approved references; none readable from the harness.

### Stage 6. Pilot and run 3 (Feb 14 to Mar 7)

1. Pilot: 10 questions, all models, arms A and D. Measure time, tokens, cost and tool-call failures. Pick the local models on this evidence.
2. Full matrix from the requirements: 15 model-arm cells, 72 questions, 3 runs, 3,240 sessions.

Estimates, to be replaced by pilot measurements: Opus at run 1's $0.16 per session is about $140 for its four arms. Local sessions run one at a time; at two to three minutes each, Qwen4's three arms take about 22 to 32 hours, and gpt-oss-20b's two arms less. Plan four or five overnight runs.

**Check:** under 5% of sessions lost to harness errors; every session has a logged model version.

### Stage 7. Analysis and page (Mar 8 to 24)

- Accuracy by model, arm and tier; McNemar's test for A against D within each model.
- Error causes by model and arm.
- Correct refusals and wrong refusals.
- Time and cost per correct answer.
- A realistic-use table: Opus in Claude Code on 20 questions, to show whether the neutral harness results carry over.

**Check:** dry run of the session within the time limit; repository frozen and tagged.

## If time runs short

Cut in this order: restaurants, the small local model, arm C for Sonnet, the realistic-use table. Keep the spine, heat, housing, the main local model and the 72 questions.

## Risks

| Risk | Response |
| --- | --- |
| Smaller models are also at the ceiling on flood questions | Report it; the cross-domain tiers carry the result |
| Local models fail on tool calls, not on data | Count tool failures apart from wrong answers; one retry |
| Qwen4 is a week old and unsupported by a runtime | Fall back to gpt-oss-20b or GLM-4.7-Flash |
| Weighted crosswalks introduce their own error | Report each answer's sensitivity to the weight used |
| Ossie releases 0.3.0 before March | One day set aside to migrate |
| Open Data Week does not accept the session | The repository and page stand alone |
