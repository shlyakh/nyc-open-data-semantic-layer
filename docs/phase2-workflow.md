# Workflow: where data comes from, where it goes, who sees it

Dec 10, 2026. Companion to [phase2-plan.md](phase2-plan.md). Solid boxes exist today; dashed boxes are planned in phase 2. Update this file in the same commit as any change to a script's inputs or outputs.

## 1. Building the data and the layers

```mermaid
flowchart LR
  subgraph EXT["Outside this Mac"]
    P[("NYC Open Data portal<br/>Socrata API")]
    Z[("Stormwater flood maps<br/>zip, outside the API")]
  end

  subgraph DATA["data/ — on this Mac only, git-ignored"]
    RAW["raw/<br/>CSV pages, zip"]
    DB[("flood.duckdb<br/>core tables")]
    PQ["parquet/<br/>one file per table"]
    SP[("spatial_layer.duckdb<br/>bridge tables")]
  end

  subgraph REPO["Repository — committed, pushed to GitHub"]
    SNAP["flood/snapshot.py"]
    MAN["flood/manifest.json<br/>rows, dates, IDs"]
    BR["flood/bridges.sql<br/>bridges_check.py"]
    BRJ["bridges_check.json<br/>DuckDB = GeoPandas?"]
    SEM["model.ossie.yaml<br/>(written by hand)"]
    BM["build_models.py"]
    MOD["model_spatial.ossie.yaml"]
    MC["model_check.py<br/>Ossie validator, pinned"]
    EXP["export.py<br/>join_map.sql, join_notes.sql"]
    SITE["site/data/*.json<br/>site/index.html"]
  end

  PUB[("Public page<br/>GitHub Pages")]

  P -- "paged download,<br/>keyset on :id" --> SNAP
  Z -- "downloaded once" --> SNAP
  SNAP --> RAW --> DB
  SNAP --> PQ
  SNAP -- "counts, portal dates" --> MAN
  DB --> BR -- "spatial joins in DuckDB" --> SP
  BR -- "same joins in GeoPandas" --> BRJ
  SEM --> BM --> MOD
  MOD --> MC
  DB --> MC
  DB --> EXP
  SP --> EXP
  EXP --> SITE
  SITE -- "push to main" --> PUB

  subgraph P2["Phase 2 (planned)"]
    ENC["spine/encodings.sql<br/>M4: tract, NTA, district, lot forms"]
    SPINE["spine/<br/>geography tables, weighted crosswalks"]
    DOM["heat/ housing/ restaurants/<br/>snapshot, join map, model"]
    COMB["models/build_combined.py<br/>spine + domains → one Ossie doc"]
  end
  P -. "small samples" .-> ENC -.-> SITE
  P -.-> SPINE -.-> DOM -.-> COMB
  classDef planned stroke-dasharray: 5 5
  class ENC,SPINE,DOM,COMB planned
```

## 2. One agent test run

```mermaid
flowchart TB
  subgraph REF["Questions and references — repository, hidden from agents"]
    Q["flood/questions.yaml<br/>question text only"]
    RS["flood/reference/*.sql"]
    RR["reference/run.py"]
    RY["references.yaml<br/>answer, likely wrong answers,<br/>approved: true/false"]
  end
  DB[("data/flood.duckdb<br/>data/spatial_layer.duckdb")]
  MOD["model.ossie.yaml<br/>model_spatial.ossie.yaml"]
  REV{{"Reviewer approves<br/>every reference"}}

  RS --> RR
  DB --> RR --> RY --> REV

  subgraph TMP["/private/tmp/flood-agent-test/&lt;run&gt;/ — outside the repository"]
    DBS[("dbs/core (arms A, B)<br/>dbs/spatial (arms C, D)")]
    ENV["env/<br/>Python + duckdb 2.0.1"]
    SES["sessions/&lt;arm&gt;-&lt;q&gt;/<br/>flood.duckdb (hard link, read-only)<br/>question.md<br/>model.ossie.yaml (B, D only)<br/>answers/"]
  end

  PREP["agent_test/prepare.py<br/>refuses unless all approved"]
  REV -- "approved" --> PREP
  DB --> PREP
  MOD --> PREP
  Q --> PREP
  PREP --> DBS
  PREP --> ENV
  PREP --> SES

  CAN["Canary session<br/>tries to read references,<br/>repo, CLAUDE.md; must fail"]
  RUN["agent_test/run.py<br/>one fresh claude -p per session<br/>inside sandbox-exec"]
  CAN --> RUN
  SES --> RUN

  subgraph CLOUD["Leaves this Mac"]
    ANT[("Anthropic, via the Claude Code subscription<br/>Opus 5.5, Sonnet 5.5, Haiku 5.5<br/>sends: prompt, question, model file,<br/>SQL and its results")]
  end
  subgraph LOCAL["Stays on this Mac"]
    QW[("Local model server, localhost only<br/>Qwen4-35B-A3B<br/>sandbox blocks all other network")]
  end
  RUN -- "Claude arms" --> ANT
  RUN -- "local arms" --> QW

  subgraph OUT["flood/agent_test/runs/&lt;run&gt;/ — committed"]
    TR["&lt;session&gt;.jsonl transcript<br/>&lt;session&gt;.answer.json<br/>sessions.json (model, time, tokens)"]
    AUD["audit.json<br/>+ cleared.yaml (reviewer)"]
    CAU["causes.yaml<br/>(reviewer assigns causes)"]
    SC["scorecard.json"]
  end
  RUN --> TR
  TR --> AUDP["audit.py<br/>flags paths, network, references"] --> AUD
  TR --> SCP["score.py"]
  AUD --> SCP
  CAU --> SCP
  RY --> SCP
  SCP --> SC
  SC --> SITE["site/data/scorecard-&lt;run&gt;.json"] --> PUB[("Public page")]
  SC --> PROP["docs/proposal.md<br/>numbers cited from runs/"]
```

## What leaves the machine

| Destination | What is sent | When |
| --- | --- | --- |
| data.cityofnewyork.us | Download requests (no user data) | `snapshot.py`, M4 sampling |
| Anthropic | Each Claude session: the prompt, question, Ossie model (arms B, D), the SQL the agent runs and the rows it reads | Claude sessions in `run.py`; this coordinating session |
| Nowhere | Local-model sessions: the sandbox allows network only to localhost | Qwen4 sessions |
| GitHub | Committed files: code, manifests, references, transcripts, scorecards, page. Never `data/` | `git push` |
| Google Docs | Nothing, from now on: the proposal moved to `docs/proposal.md` | — |

## Gates

1. References are approved by the reviewer before `prepare.py` will build a run.
2. The canary must fail to read the references, the repository and the global CLAUDE.md before each batch.
3. Sessions flagged by `audit.py` are not scored until the reviewer clears them.
4. Page and proposal text are reviewed before publishing (plan step M5).
