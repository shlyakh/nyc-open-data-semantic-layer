"""M4: run spine/encodings.sql over the sample DB; write spine/encodings.json; print markdown.

    uv run python spine/sample_encodings.py   # once, to download the samples
    uv run python spine/encoding_table.py
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
DB = HERE / "encodings_sample.duckdb"
SQL = HERE / "encodings.sql"
OUT = HERE / "encodings.json"


def blocks(text: str) -> dict[str, str]:
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def run(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    # strip comment lines, split into statements; the last one is the result
    body = "\n".join(l for l in sql.splitlines() if not l.lstrip().startswith("--"))
    stmts = [s.strip() for s in body.split(";") if s.strip()]
    cur = None
    for s in stmts:
        cur = con.execute(s)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def md(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in rows:
        out.append("| " + " | ".join("" if r[c] is None else str(r[c]).replace("|", "/") for c in cols) + " |")
    return "\n".join(out)


def main() -> None:
    con = duckdb.connect(str(DB), read_only=False)
    results = {}
    for name, sql in blocks(SQL.read_text()).items():
        results[name] = run(con, sql)
    manifest = json.loads((HERE / "encodings_manifest.json").read_text())
    doc = {"generated": dt.date.today().isoformat(), "sample_downloaded": manifest["downloaded"],
           "encoding_table": results["encoding_table"], "tract_vintage": results["tract_vintage"],
           "nta_name_vintage": results["nta_name_vintage"], "nta_code_vintage": results["nta_code_vintage"]}
    OUT.write_text(json.dumps(doc, indent=2, default=str) + "\n")
    print("## Encoding table\n")
    print(md(results["encoding_table"], ["concept", "table", "column", "portal_type", "share_null", "top_shape", "top_shape_pct", "length_dist", "examples", "inferred_form"]))
    for name in ("tract_vintage", "nta_name_vintage", "nta_code_vintage"):
        print(f"\n## {name}\n")
        rows = results[name]
        print(md(rows, list(rows[0])))


if __name__ == "__main__":
    main()
