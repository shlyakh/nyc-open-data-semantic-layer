# Implementation plan: phase 2

Draft for review, Dec 10, 2026. Written for a build with Claude Code on the local Mac (48 GB). Read [phase2-requirements.md](phase2-requirements.md) first; sources and measurements are in [phase2-research.md](phase2-research.md). The phase 1 plan, [implementation-plan.md](implementation-plan.md), stays as the record of what was built.

Each stage ends with a check. Do not start the next stage until it passes.

## For Claude Code: start here

1. Work on a branch from `main`. Read `docs/findings.md` for what run 1 showed, then this file.
2. Do Part 1 in order, M1 to M5. Nothing in Part 2 starts before Monday's submission.
3. **Stop for the reviewer** at these points and nowhere else: approval of each plain-wording question and its reference (M1); the result of the Qwen4 smoke test, before the harness is pointed at it (M3 step 2); the page text before it is published (M5).
4. **Can run unattended:** M2 once M1 is approved, the M4 queries, and the M3 sessions once step 3 has completed one session cleanly.
5. Never give an agent session access to `eval/reference/` or `flood/reference/`. Run the canary before every batch.
6. Every number that reaches the page or the proposal comes from a committed script. If a check in this plan fails, record why in `docs/findings.md` and stop; do not adjust the check.
7. Record what was measured in `docs/findings.md` under a dated heading, as in phase 1.

Data flow, storage locations and what leaves the machine: [phase2-workflow.md](phase2-workflow.md).

## Layout

```
spine/                 shared geography and identity tables, crosswalks, spine.ossie.yaml
flood/                 as built
heat/  housing/  restaurants/
                       each: snapshot.py, join_map.sql, model.ossie.yaml, manifest.json
eval/
  questions/           question text by tier
  reference/           SQL, answers, second-method checks (never visible to an agent)
  harness/             the Claude Code harness, moved from flood/agent_test and made domain-neutral
  runs/                one folder per run
models/build_combined.py   spine + domains -> the one Ossie document an agent sees
```

## Part 1. By Monday, Dec 14 (about 10 hours)

The aim is one honest new result for the proposal, using what already exists.

### M1. Plain-wording questions (1.5 h)

Write a second version of each flood question with the trap left unsaid.

| Question | Run 1 wording names | Plain version drops |
| --- | --- | --- |
| Q1 | "subgrade space (a basement or cellar)" | the dataset's term: plain version says "a building with a basement" |
| Q3 | "centroid within 25 feet", "subgrade space" | the distance and the point: "next to the deep-flooding zone"; "basement" as in Q1 |
| Q4 | "New York time" | the time zone |
| Q6 | "judged by where each request is located" | the hint to join by location |

- Q3 plain is definition-dependent: its reference uses the spatial layer's 25 ft rule, which arms without the layers cannot know. Tag it and score it separately (requirement S6). The footprint-touching reading is also accepted (decided Dec 10).
- Q6 plain: without the location hint, the tract can also come from the request's tax lot (311 `bbl` to PLUTO `bct2020`). Both readings are accepted, and the scorecard notes which one each answer used (decided Dec 10).
- Q1 plain: "basement" can also be read from PLUTO's `bsmtcode`. That reading is accepted and noted (decided Dec 10).
- Plain variants are `q1p`, `q3p`, `q4p`, `q6p` in `flood/questions.yaml`, with references in `flood/reference/` (alternatives in `*_footprint.sql`, `*_bbl.sql`, `*_pluto_basement.sql`).
- Q2 and Q5 name no trap; keep them unchanged as controls.

**Check:** the reviewer approves each plain question and its reference before any run.

### Tonight's pilot (Dec 10, limited scope)

Started early at the reviewer's request, once the data is rebuilt and the references are approved: Claude Haiku 5.5, arms A and D, the ten questions, one run each (20 sessions); then the Qwen4 smoke test, and arm D on two questions if it passes. The pilot's purpose is to find harness problems and measure session time; its scores are reported as a pilot only.

The flood data is rebuilt from the portal on Dec 10 (the Dec 6 snapshot is on another machine). Reference answers are recomputed; any that moved since run 1 are listed in `docs/findings.md`, and their approval resets.

### M2. Smaller Claude models in the existing harness (2 h, mostly waiting)

`flood/agent_test/run.py` already takes a model; `prepare.py --questions ... --arms ... --repeats 3` builds one directory per session and run, named like `A-q1p-r2`. Use one run ID per model (`run2-haiku`, `run2-sonnet`, `run2-opus`). Run the canary, then all four arms on the six original and four plain questions with Claude Haiku 5.5 and Claude Sonnet 5.5, and the plain questions with Opus 5.5. Three runs each.

**Check:** canary passes for each model; audit flags nothing; `score.py` produces the scorecard.

### M3. Qwen4 locally (3 h, hard stop)

1. **Can it run?** Ollama 0.40.21 (Homebrew, run as a service on 127.0.0.1:11434), model `qwen4` (the MLX build Ollama serves on Apple Silicon), wrapped as `qwen4-64k` with a 64K context (`flood/agent_test/Modelfile.qwen4-64k`). Chosen Dec 10 because Ollama serves the Anthropic Messages API natively, with no proxy, and stays useful for other work. Qwen4-35B-A3B has 56.8B parameters in total, so every 4-bit build is 32 to 36 GB (measured Dec 10 from the registry and Hugging Face file sizes), against a GPU memory limit of 37.4 GiB (40.2 GB). If the 64K context does not fit, try 32K, then raise the limit with `sudo sysctl iogpu.wired_limit_mb=44000` (the reviewer runs it; it resets on restart). A 3-bit build (about 31 GB) is the last resort, because it changes the model under test. Fallback runtime: `llama-server` with the Unsloth GGUF. Record the runtime version, file hash and load time, and confirm memory stays under about 38 GB with a 32K context.
2. **Can it call tools?** Outside the harness, ask it to call a tool that runs one SQL query, ten times (`flood/agent_test/local_smoke.py`). Pass is at least nine well-formed calls.
3. **Can it work in the harness?** Point the existing harness at the runtime's Anthropic-compatible endpoint and run arms A and D on the ten questions, one session at a time. Map every model name Claude Code may request, including its background model, to the local model.
4. **Does anything leave the machine?** The sandbox for local sessions allows network connections to localhost only, so a request bound elsewhere fails rather than leaks; the local canary checks this with `curl`. Also watch the network during the first session. If any request goes out, stop and fix the mapping before continuing.

A local model inside a harness built for Claude is not on equal footing, and the page says so. If step 1 or 2 fails, repeat them with gpt-oss-20b. If step 3 is not working after three hours in total, stop: the Monday result is then the three Claude models, and Qwen4 is reported as attempted, with the reason.

**Check:** twenty local sessions finished or failed with a recorded cause; no outbound requests.

### M4. Encoding table (1.5 h)

Turn the "one concept, many encodings" table in the research notes into a committed query over small samples of the heat, housing and restaurant tables, and measure the two open items: which census year the tract numbers use, and whether HPD's neighborhood names are the 2010 or 2020 set.

**Check:** every cell comes from `spine/encodings.sql`.

### M5. Page and proposal (2 h)

- Add run 2 to the page: accuracy by model and arm, original against plain wording.
- Add the encoding table.
- Update the proposal: the 24 of 24 result and what it led to, the model range, the added domains, and the session's new central question.

The proposal now lives in `docs/proposal.md` (moved from Google Docs on Dec 10).

**Check:** every number on the page traces to a file in `eval/runs/` or `site/data/`.

### What Monday can and cannot claim

Ten questions on three or four models show a direction. They do not support a general claim, and the page says so. If every model is still at the ceiling on plain wording, that is the result to report, and it makes the cross-domain questions the main event.

## Part 2. To the session

### Stage 0. One harness for every domain and model, no API key (Dec 15 to 22)

- Move `flood/agent_test` to `eval/harness` and remove what is flood-specific: the prompt, the database name, the list of layer files per arm.
- Add a model table: for each model, how Claude Code reaches it (subscription, or a local endpoint with its environment settings), its context size and a session time limit.
- Record per session: malformed tool calls, retries, and whether the session hit the context limit. Run 1 did not need these; a local model will.
- Keep the sandbox, the canary and the audit as they are, and add the network check from M3 to the canary for local models.
- Fallback, only if Qwen4 cannot work inside Claude Code: a single-file loop with one `run_sql` tool on the runtime's OpenAI-compatible API, for the local model alone. Its results go in a separate table (requirement S8).

**Check:** Opus reproduces run 1 in the moved harness (at least 5 of 6 in arms A and D); Qwen4 completes all six flood questions in arm D, right or wrong, with no outbound requests.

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

1. Pilot: 10 questions, all models, arms A and D. Measure time per session, tool-call failures, and how many Claude sessions fit in a day on the subscription.
2. Full matrix from the requirements: 13 model-arm cells, 72 questions, 3 runs, 2,808 sessions. Of these, 2,160 are Claude sessions (864 Opus, 864 Sonnet, 432 Haiku) and 648 are Qwen4.

Estimates, to be replaced by pilot measurements: there is no per-session charge, but the subscription's usage limits set the pace, so the Claude runs are spread over one to two weeks, Opus last. Local sessions run one at a time; at two to three minutes each, Qwen4's three arms take about 22 to 32 hours, in three or four overnight runs.

If the subscription limits make three runs impractical for Opus, run Opus once per question and say so; Opus was the most stable model in run 1.

**Check:** under 5% of sessions lost to harness errors; every session has a logged model version.

### Stage 7. Analysis and page (Mar 8 to 24)

- Accuracy by model, arm and tier; McNemar's test for A against D within each model.
- Error causes by model and arm.
- Correct refusals and wrong refusals.
- Time and cost per correct answer.

**Check:** dry run of the session within the time limit; repository frozen and tagged.

## If time runs short

Cut in this order: restaurants, arm C for Sonnet, the second and third runs for Opus. Keep the spine, heat, housing, Qwen4 and the 72 questions.

## Risks

| Risk | Response |
| --- | --- |
| Smaller models are also at the ceiling on flood questions | Report it; the cross-domain tiers carry the result |
| Local models fail on tool calls, not on data | Count tool failures apart from wrong answers; one retry |
| Qwen4 is a week old and may lack a runtime build or reliable tool calls | Steps 1 and 2 of M3 test this first; fall back to gpt-oss-20b |
| A harness built for Claude handicaps the local model | Say so on the page; count tool-call failures apart from wrong answers; a neutral harness with an API key stays an option |
| Subscription usage limits slow the Claude runs | Measure in the pilot; spread runs; one run for Opus if needed |
| Weighted crosswalks introduce their own error | Report each answer's sensitivity to the weight used |
| Ossie releases 0.3.0 before March | One day set aside to migrate |
| Open Data Week does not accept the session | The repository and page stand alone |
