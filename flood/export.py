"""Run the committed queries and write their results for the static page (R3).

    uv run python flood/export.py

Writes site/data/join_map.json, join_notes.json, manifest.json and model.json (a summary of
flood/model_spatial.ossie.yaml for the page's diagrams). Opens the database read-only.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import re
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import ROOT, connect  # noqa: E402

OUT = ROOT / "site" / "data"


def run(con, sql_file: str) -> list[dict]:
    rel = con.execute((ROOT / "flood" / sql_file).read_text())
    cols = [d[0] for d in rel.description]
    return [dict(zip(cols, row)) for row in rel.fetchall()]


def model_summary() -> dict:
    """Tables, relationships and agent instructions from the combined model, each marked
    with the layer it belongs to (semantic: model.ossie.yaml; spatial: the bridge part)."""
    full = yaml.safe_load((ROOT / "flood/model_spatial.ossie.yaml").read_text())
    core = yaml.safe_load((ROOT / "flood/model.ossie.yaml").read_text())
    core_ds = {d["name"] for d in core["datasets"]}
    core_rel = {r["name"] for r in core.get("relationships", [])}
    text = full["ai_context"]["instructions"]
    items = [(int(n), t.strip()) for n, t in re.findall(r"\((\d)\)\s*(.*?)(?=\s\(\d\)\s|$)", text, re.S)]
    return {
        "model_file": "flood/model_spatial.ossie.yaml",
        "datasets": [{"name": d["name"], "layer": "core" if d["name"] in core_ds else "spatial",
                      "fields": len(d.get("fields", [])), "primary_key": d.get("primary_key"),
                      "has_ai_context": "ai_context" in d,
                      "field_notes": sum("ai_context" in f for f in d.get("fields", []))}
                     for d in full["datasets"]],
        "relationships": [{"name": r["name"], "from": r["from"], "to": r["to"],
                           "from_columns": r["from_columns"], "to_columns": r["to_columns"],
                           "cardinality": r.get("cardinality"), "ai_context": r.get("ai_context"),
                           "layer": "semantic" if r["name"] in core_rel else "spatial"}
                          for r in full.get("relationships", [])],
        "instructions": [{"n": n, "text": t} for n, t in items],
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "flood" / "manifest.json").read_text())
    con = connect()
    for name in ("join_map", "join_notes"):
        rows = run(con, f"{name}.sql")
        doc = {"query": f"flood/{name}.sql",
               "snapshot_finished": manifest.get("snapshot_finished"),
               "exported": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "rows": rows}
        (OUT / f"{name}.json").write_text(json.dumps(doc, indent=2, default=str) + "\n")
        print(f"{name}: {len(rows)} rows")
    # The snapshot manifest, for the page's source list and snapshot date.
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (OUT / "model.json").write_text(json.dumps(model_summary(), indent=2) + "\n")


if __name__ == "__main__":
    main()
