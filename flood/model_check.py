"""Stage 4 check for flood/model.ossie.yaml (R6).

    uv run python flood/model_check.py

1. The Ossie validator at the pinned commit exits 0.
2. Every relationship has a row in the join map (site/data/join_map.json, from export.py).
3. Every dataset and field exists in data/flood.duckdb with a matching datatype.
4. Every primary key and unique key is unique and non-null in the data, and every
   ManyToOne or OneToOne relationship really has at most one row on its "to" side.
Exits 1 on any failure.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import ROOT, connect  # noqa: E402

MODELS = [ROOT / "flood" / "model.ossie.yaml", ROOT / "flood" / "model_spatial.ossie.yaml"]

TYPES = {"VARCHAR": "String", "INTEGER": "Integer", "SMALLINT": "Integer", "BIGINT": "Integer",
         "DOUBLE": "Float", "FLOAT": "Float", "BOOLEAN": "Boolean", "DATE": "Date",
         "TIMESTAMP": "DateTime", "TIMESTAMP WITH TIME ZONE": "DateTimeTz"}


def ossie_type(duck: str) -> str:
    if duck.startswith("DECIMAL"):
        return "Decimal"
    if duck.startswith("GEOMETRY"):
        return "Opaque"
    return TYPES.get(duck, "?" + duck)


def main() -> None:
    fails: list[str] = []
    for model_path in MODELS:
        print(f"== {model_path.name}")
        check_model(model_path, fails)
    if fails:
        print("CHECK FAILED:\n  " + "\n  ".join(fails))
        sys.exit(1)
    print("check passed")


def check_model(MODEL: Path, fails: list[str]) -> None:
    r = subprocess.run([sys.executable, str(ROOT / "vendor/ossie/validation/validate.py"),
                        str(MODEL), "--report"], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        fails.append("Ossie validator failed: " + r.stdout.strip()[:500])

    model = yaml.safe_load(MODEL.read_text())
    datasets = {d["name"]: d for d in model["datasets"]}

    join_map = json.loads((ROOT / "site/data/join_map.json").read_text())["rows"]
    for rel in model.get("relationships", []):
        f, t, fc = rel["from"], rel["to"], rel["from_columns"][0]
        hit = any(
            (row["left_table"] == f and row["right_table"] == t and row["left_key"] == fc)
            or (row["left_table"] == t and row["right_table"] == f)
            or row["made_by"] == f"bridge {f}"
            for row in join_map)
        if not hit:
            fails.append(f"relationship {rel['name']}: no join map row")

    con = connect()
    for name, d in datasets.items():
        catalog, _, table = d["source"].split(".")
        cols = {c: ty for c, ty in con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_catalog = ? AND table_name = ?", [catalog, table]).fetchall()}
        if not cols:
            fails.append(f"{name}: table {table} not in the database")
            continue
        for fld in d.get("fields", []):
            col = fld["expression"]["sql"]
            if col not in cols:
                fails.append(f"{name}.{fld['name']}: column {col} not in {table}")
            elif fld.get("datatype") and ossie_type(cols[col]) != fld["datatype"]:
                fails.append(f"{name}.{fld['name']}: model says {fld['datatype']}, "
                             f"database has {cols[col]}")
        missing = set(cols) - {fld["expression"]["sql"] for fld in d.get("fields", [])}
        if missing:
            fails.append(f"{name}: columns not in the model: {sorted(missing)}")
        for key in [d.get("primary_key")] + list(d.get("unique_keys") or []):
            if not key:
                continue
            k = ", ".join(f'"{c}"' for c in key)
            nulls = " OR ".join(f'"{c}" IS NULL' for c in key)
            dup, null = con.execute(
                f"SELECT (SELECT count(*) FROM (SELECT {k} FROM {table} GROUP BY ALL "
                f"HAVING count(*) > 1)), (SELECT count(*) FROM {table} WHERE {nulls})").fetchone()
            if dup or null:
                fails.append(f"{name} key ({k}): {dup} duplicated values, {null} rows with a null")

    for rel in model.get("relationships", []):
        if rel.get("cardinality", "ManyToOne") not in ("ManyToOne", "OneToOne"):
            continue
        t = datasets[rel["to"]]["source"].split(".")[-1]
        k = ", ".join(rel["to_columns"])
        dup = con.execute(f"SELECT count(*) FROM (SELECT {k} FROM {t} WHERE "
                          f"{' AND '.join(c + ' IS NOT NULL' for c in rel['to_columns'])} "
                          f"GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
        if dup:
            fails.append(f"relationship {rel['name']}: {dup} duplicated keys on the 'to' side")

    print(f"{MODEL.name}: {len(datasets)} datasets, "
          f"{len(model.get('relationships', []))} relationships checked")


if __name__ == "__main__":
    main()
