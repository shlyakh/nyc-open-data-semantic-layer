"""Phase 2, step M3.2: can the local model call tools? Outside the harness.

    uv run python flood/agent_test/local_smoke.py [--model qwen4-64k] [--n 10]

Sends N independent requests to the runtime's Anthropic-compatible endpoint
(/v1/messages), each offering one tool, run_sql, and a question that needs one query on
data/flood.duckdb. A call is well formed when the model returns a tool_use block named
run_sql whose input is an object with a non-empty "sql" string that DuckDB can execute.
Pass: at least 9 of 10. Also records load time, memory, prompt and generation speed, and
the runtime and model file (S11).

Writes flood/agent_test/runs/local-smoke-<model>/smoke.json. Uses no reference material.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
from db import CORE  # noqa: E402
from run import LOCAL_MODELS, local_runtime  # noqa: E402

import duckdb  # noqa: E402

TOOL = {"name": "run_sql",
        "description": "Run one read-only DuckDB SQL query on the flood database and return "
                       "up to 20 rows as JSON.",
        "input_schema": {"type": "object", "properties": {
            "sql": {"type": "string", "description": "The SQL query"}}, "required": ["sql"]}}

# Ten questions that each need one simple query; none is an evaluation question.
PROMPTS = [
    "How many rows are in the table buildings?",
    "List the column names of the table floodnet_sensors.",
    "How many distinct boroughs appear in pluto.borocode?",
    "What is the earliest flood_start_time in floodnet_events?",
    "How many 311 requests in requests_311 have a null bbl?",
    "What are the five most common descriptors in requests_311?",
    "How many census tracts are in census_tracts?",
    "What is the maximum max_depth_inches in floodnet_events?",
    "How many buildings have subgrade = 'Y'?",
    "Which tables exist in this database? Use information_schema.",
]
SYSTEM = ("You answer questions about a DuckDB database by calling the run_sql tool. "
          "Always call the tool; do not guess.")


def post(base: str, token: str, body: dict, timeout: int = 600) -> dict:
    req = urllib.request.Request(base + "/v1/messages", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json",
                                          "x-api-key": token, "authorization": f"Bearer {token}",
                                          "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def memory_gb(base: str) -> float | None:
    """Memory the runtime reports for loaded models (Ollama /api/ps), in GB. Process RSS
    misses it: the weights sit in GPU-wired memory."""
    try:
        with urllib.request.urlopen(base + "/api/ps", timeout=10) as r:
            models = json.loads(r.read()).get("models", [])
        return round(sum(m.get("size", 0) for m in models) / 1e9, 1) or None
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen4-64k")
    ap.add_argument("--n", type=int, default=10)
    args = ap.parse_args()
    m = LOCAL_MODELS[args.model]
    con = duckdb.connect(str(CORE), read_only=True)

    t = time.perf_counter()  # first request also loads the model
    post(m["base_url"], m["token"], {"model": args.model, "max_tokens": 8,
                                     "messages": [{"role": "user", "content": "Say ok."}]})
    load_s = round(time.perf_counter() - t, 1)

    calls = []
    for i, prompt in enumerate(PROMPTS[:args.n]):
        t = time.perf_counter()
        row = {"i": i + 1, "prompt": prompt}
        try:
            r = post(m["base_url"], m["token"], {
                "model": args.model, "max_tokens": 4096, "system": SYSTEM, "tools": [TOOL],
                "messages": [{"role": "user", "content": prompt}]})
            row["seconds"] = round(time.perf_counter() - t, 1)
            row["usage"] = r.get("usage")
            row["stop_reason"] = r.get("stop_reason")
            uses = [b for b in r.get("content", []) if b.get("type") == "tool_use"]
            row["tool_uses"] = len(uses)
            ok = False
            if uses and uses[0].get("name") == "run_sql":
                sql = (uses[0].get("input") or {}).get("sql")
                row["sql"] = sql
                if isinstance(sql, str) and sql.strip():
                    try:
                        con.execute(sql).fetchmany(20)
                        ok = True
                    except Exception as e:  # noqa: BLE001
                        row["sql_error"] = str(e)[:200]
            row["well_formed"] = ok
            if not uses:
                row["text"] = " ".join(b.get("text", "") for b in r.get("content", [])
                                       if b.get("type") == "text")[:300]
        except Exception as e:  # noqa: BLE001
            row["seconds"] = round(time.perf_counter() - t, 1)
            row["error"] = str(e)[:300]
            row["well_formed"] = False
        row["memory_gb"] = memory_gb(m["base_url"])
        calls.append(row)
        print(f"{i + 1:2}: {'ok ' if row['well_formed'] else 'BAD'} {row['seconds']:6} s  "
              f"{row.get('sql') or row.get('error') or row.get('text', '')}"[:160], flush=True)

    good = sum(c["well_formed"] for c in calls)
    doc = {"model": args.model, "when": dt.datetime.now(dt.timezone.utc).isoformat(
               timespec="seconds"),
           "runtime": local_runtime(args.model), "load_seconds": load_s,
           "peak_memory_gb": max((c["memory_gb"] or 0) for c in calls),
           "well_formed": f"{good}/{len(calls)}", "pass": good >= 9 * len(calls) / 10,
           "calls": calls}
    out = HERE / "runs" / f"local-smoke-{args.model}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "smoke.json").write_text(json.dumps(doc, indent=2, default=str) + "\n")
    print(f"well formed: {good}/{len(calls)}; pass: {doc['pass']}; load {load_s} s; "
          f"peak memory {doc['peak_memory_gb']} GB")


if __name__ == "__main__":
    main()
