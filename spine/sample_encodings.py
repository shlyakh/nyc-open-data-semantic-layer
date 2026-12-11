"""M4: download small samples of key columns, as served, for the encoding table.

Writes spine/encodings_sample.duckdb (every column TEXT, exactly as the portal serves it)
and spine/encodings_manifest.json. Samples are the first N rows by :id; reference lists in full.

    uv run python spine/sample_encodings.py            # N = 5000
    uv run python spine/sample_encodings.py --rows 2000
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import duckdb
import requests

HERE = Path(__file__).resolve().parent
DB = HERE / "encodings_sample.duckdb"
MANIFEST = HERE / "encodings_manifest.json"
PORTAL = "https://data.cityofnewyork.us"

# table -> (dataset id, key columns, limit: None = sample size, or a number)
SAMPLES = {
    "hpd_violations": ("wvxf-dwi5", ["boroid", "boro", "block", "lot", "communityboard", "councildistrict", "censustract", "bin", "bbl", "nta"]),
    "hpd_complaints": ("ygpa-z7cr", ["borough", "block", "lot", "community_board", "council_district", "census_tract", "bin", "bbl", "nta"]),
    "hpd_litigations": ("59kj-x8nc", ["boroid", "block", "lot", "community_district", "council_district", "census_tract", "bin", "bbl", "nta"]),
    "evictions": ("6z8x-wfk4", ["borough", "community_board", "council_district", "census_tract", "bin", "bbl", "nta"]),
    "restaurant_inspections": ("43nn-pn8j", ["boro", "community_board", "council_district", "census_tract", "bin", "bbl", "nta"]),
    "hyperlocal_temperature": ("qdq3-9eqn", ["sensor_id", "borough", "ntacode"]),
    "hvi": ("4mhf-duep", ["zcta20", "hvi"]),
    "dob_violations": ("3h2n-5cm9", ["boro", "bin", "block", "lot"]),
    "hpd_registrations": ("tesw-yqqr", ["boroid", "boro", "block", "lot", "bin", "communityboard"]),
}
# reference lists, downloaded in full: table -> (dataset id, columns)
REFERENCES = {
    "ref_equiv2020": ("hm78-6dwm", ["geoid", "countyfips", "borocode", "boroname", "boroct2020", "ct2020", "ctlabel", "ntacode", "ntatype", "ntaname", "ntaabbrev", "cdtacode", "cdtatype", "cdtaname"]),
    "ref_nta2020": ("9nt8-h7nd", ["borocode", "boroname", "nta2020", "ntaname", "ntaabbrev", "ntatype", "cdta2020", "cdtaname"]),
    # 2010 tract -> 2010 NTA equivalency: also the 2010 NTA list (code + name)
    "ref_equiv2010": ("8ius-dhrr", ["borough", "_2010_nyc_borough_code", "_2010_census_tract", "neighborhood_tabulation_area_nta_code", "neighborhood_tabulation_area_nta_name"]),
    # 2010 census tract boundaries, attributes only (no geometry)
    "ref_tract2010": ("bmjq-373p", ["borocode", "boroname", "ct2010", "ctlabel", "boroct2010", "ntacode", "ntaname", "cdeligibil"]),
}

session = requests.Session()
session.headers["User-Agent"] = "nyc-semantic-layer-encodings/0.1"


def get(url: str, params: dict) -> requests.Response:
    for attempt in (1, 2):  # retry once
        try:
            r = session.get(url, params=params, timeout=120)
            r.raise_for_status()
            return r
        except (requests.RequestException,) as e:
            if attempt == 2:
                raise
            print(f"  retry after {e}")
            time.sleep(3)


def fetch(dataset_id: str, cols: list[str], limit: int) -> tuple[list[str], list[dict], dict]:
    meta = get(f"{PORTAL}/api/views/{dataset_id}.json", {}).json()
    have = {c["fieldName"]: c["dataTypeName"] for c in meta["columns"]}
    keep = [c for c in cols if c in have]
    rows = []
    page = 50_000
    while len(rows) < limit:
        params = {"$select": ",".join(keep), "$order": ":id", "$limit": min(page, limit - len(rows)), "$offset": len(rows)}
        batch = get(f"{PORTAL}/resource/{dataset_id}.json", params).json()
        rows += batch
        if len(batch) < params["$limit"]:
            break
        time.sleep(0.5)
    return keep, rows, {c: have[c] for c in keep}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=5000)
    args = ap.parse_args()
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    con.execute("CREATE TABLE portal_columns (tbl VARCHAR, dataset_id VARCHAR, col VARCHAR, portal_type VARCHAR)")
    manifest = {"downloaded": dt.date.today().isoformat(), "portal": PORTAL, "datasets": {}}
    jobs = [(t, i, c, args.rows, "sample") for t, (i, c) in SAMPLES.items()]
    jobs += [(t, i, c, 10**7, "reference") for t, (i, c) in REFERENCES.items()]
    for table, ds, cols, limit, kind in jobs:
        print(f"{table} ({ds})", flush=True)
        try:
            keep, rows, ptypes = fetch(ds, cols, limit)
        except Exception as e:  # record and continue
            print(f"  FAILED: {e}")
            manifest["datasets"][table] = {"id": ds, "kind": kind, "error": str(e)}
            continue
        con.execute(f'CREATE TABLE "{table}" ({", ".join(f"{c!r} VARCHAR".replace(chr(39), chr(34)) for c in keep)})')
        con.executemany(f'INSERT INTO "{table}" VALUES ({",".join("?" * len(keep))})',
                        [[None if r.get(c) is None else str(r[c]) for c in keep] for r in rows])
        con.executemany("INSERT INTO portal_columns VALUES (?, ?, ?, ?)", [[table, ds, c, ptypes[c]] for c in keep])
        missing = [c for c in cols if c not in keep]
        manifest["datasets"][table] = {"id": ds, "kind": kind, "rows": len(rows), "columns": keep,
                                       "columns_not_on_portal": missing}
        print(f"  {len(rows)} rows")
        time.sleep(0.5)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    con.close()


if __name__ == "__main__":
    main()
