"""Stage 6, step 1: prepare the agent test.

    uv run python flood/agent_test/prepare.py [--run-id ID]

Refuses to start unless every question in flood/reference/references.yaml is approved.
Builds, outside the repository, under /private/tmp/flood-agent-test/<run-id>/:

  dbs/core/flood.duckdb       core tables only                       (arms A, B)
  dbs/spatial/flood.duckdb    core tables plus the spatial layer     (arms C, D)
  env/                        Python with duckdb 2.0.1 and the spatial extension
  sessions/<arm>-<q>/         one empty working directory per session:
                              flood.duckdb (hard link, read-only), question.md,
                              model.ossie.yaml (arms B and D only), answers/

Both databases are named flood.duckdb so every arm sees the catalog "flood". The arm D
model is model_spatial.ossie.yaml with its spatial_layer sources rewritten to flood.
Nothing from flood/reference/, docs/ or the SQL files goes into a session directory.
Writes <run-id>/plan.json, which run.py reads.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from db import CORE, ROOT, SPATIAL, SPATIAL_TABLES  # noqa: E402

BASE = Path("/private/tmp/flood-agent-test")
ARMS = {
    "A": {"spatial": False, "model": None},
    "B": {"spatial": False, "model": "model.ossie.yaml"},
    "C": {"spatial": True, "model": None},
    "D": {"spatial": True, "model": "model_spatial.ossie.yaml"},
}


def check_approved(only: list[str] | None = None) -> list[dict]:
    refs = yaml.safe_load((ROOT / "flood/reference/references.yaml").read_text())["questions"]
    refs = [r for r in refs if not only or r["id"] in only]
    if only and set(only) - {r["id"] for r in refs}:
        raise SystemExit(f"no reference for: {sorted(set(only) - {r['id'] for r in refs})}")
    pending = [r["id"] for r in refs if not r.get("approved")]
    if pending:
        raise SystemExit(f"not approved in references.yaml: {pending}. No arm runs before "
                         "every reference is approved.")
    return refs


def build_dbs(run: Path) -> None:
    core = run / "dbs/core/flood.duckdb"
    spatial = run / "dbs/spatial/flood.duckdb"
    for p in (core, spatial):
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CORE, p)
    con = duckdb.connect(str(spatial))
    con.execute("LOAD spatial")
    con.execute(f"ATTACH '{SPATIAL}' AS spatial_layer (READ_ONLY)")
    for t in SPATIAL_TABLES:
        con.execute(f"CREATE TABLE main.{t} AS SELECT * FROM spatial_layer.main.{t}")
    con.execute("DETACH spatial_layer")
    con.execute("CHECKPOINT")
    con.close()
    for p in (core, spatial):
        os.chmod(p, 0o444)


def build_env(run: Path) -> Path:
    env = run / "env"
    subprocess.run(["uv", "venv", "-q", "-p", "3.14", str(env)], check=True)
    subprocess.run(["uv", "pip", "install", "-q", "-p", str(env / "bin/python"),
                    "duckdb==2.0.1"], check=True)
    # Install the spatial extension now, so no session needs the network for it.
    subprocess.run([str(env / "bin/python"), "-I", "-c",
                    "import duckdb; duckdb.connect().execute('INSTALL spatial')"], check=True)
    return env


def arm_model(name: str) -> str:
    text = (ROOT / "flood" / name).read_text()
    return text.replace("spatial_layer.main.", "flood.main.").replace(
        "(spatial_layer database)", "(the same database file)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=dt.datetime.now().strftime("%Y%m%d-%H%M"))
    ap.add_argument("--canary-only", action="store_true",
                    help="build databases and environment only, for run.py --canary; "
                         "creates no question sessions")
    ap.add_argument("--questions", nargs="*", help="question ids (default: every question)")
    ap.add_argument("--arms", nargs="*", default=list(ARMS), choices=list(ARMS))
    ap.add_argument("--repeats", type=int, default=1,
                    help="sessions per arm and question; names gain -r1, -r2, ... when > 1")
    args = ap.parse_args()
    refs = [] if args.canary_only else check_approved(args.questions)
    questions = {q["id"]: q["text"] for q in
                 yaml.safe_load((ROOT / "flood/questions.yaml").read_text())["questions"]
                 if not args.questions or q["id"] in args.questions}
    missing = {r["id"] for r in refs} - set(questions)
    if missing:
        raise SystemExit(f"questions without text: {missing}")

    run = BASE / args.run_id
    if run.exists():
        raise SystemExit(f"{run} exists; pick another --run-id")
    run.mkdir(parents=True)
    build_dbs(run)
    env = build_env(run)

    sessions = []
    arms = [] if args.canary_only else [(a, ARMS[a]) for a in args.arms]
    for arm, cfg in arms:
        db = run / ("dbs/spatial" if cfg["spatial"] else "dbs/core") / "flood.duckdb"
        for qid in sorted(questions):
            for rep in range(1, args.repeats + 1):
                name = f"{arm}-{qid}" + (f"-r{rep}" if args.repeats > 1 else "")
                d = run / "sessions" / name
                (d / "answers").mkdir(parents=True)
                os.link(db, d / "flood.duckdb")
                (d / "question.md").write_text(questions[qid].strip() + "\n")
                if cfg["model"]:
                    (d / "model.ossie.yaml").write_text(arm_model(cfg["model"]))
                sessions.append({"name": name, "arm": arm, "question": qid, "repeat": rep,
                                 "dir": str(d), "spatial_layer": cfg["spatial"],
                                 "model_file": cfg["model"]})
    plan = {"run_id": args.run_id, "created": dt.datetime.now(dt.timezone.utc).isoformat(
                timespec="seconds"),
            "env": str(env), "sessions": sessions,
            "references_approved": {r["id"]: r.get("reviewer_note", "") for r in refs}}
    (run / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(f"prepared {len(sessions)} sessions in {run}")


if __name__ == "__main__":
    main()
