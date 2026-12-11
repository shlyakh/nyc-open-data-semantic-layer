"""Stage 1: snapshot the flood source tables from NYC Open Data.

Downloads every source to data/raw/, loads it into data/flood.duckdb with fixed types,
writes a Parquet copy of each table to data/parquet/, and writes flood/manifest.json.

    uv run python flood/snapshot.py               # download and load
    uv run python flood/snapshot.py --skip-download   # reload from data/raw/

Requirements applied here: R1 (one command, manifest), R4 (BBL and BIN as fixed-width text),
R5 (stormwater scenario as a column).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import sys
import time
import zipfile
from pathlib import Path

import duckdb
import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
PARQUET = DATA / "parquet"
DB = DATA / "flood.duckdb"
MANIFEST = ROOT / "flood" / "manifest.json"

PORTAL = "https://data.cityofnewyork.us"
PAGE = 100_000  # one 1,000,000-row request was silently truncated at 349,155 during planning

# Each tabular source: dataset id, columns to keep, optional filter, and type overrides.
# Columns not overridden take a type from the portal's column metadata.
SOURCES = {
    "buildings": dict(
        id="bsin-59hv",
        select=["bin", "bbl", "pluto_bbl", "borough", "block", "lot", "address", "z_grade",
                "z_floor", "subgrade", "latitude", "longitude", "council", "borocd",
                "boroct2020", "nta2020", "cdta2020"],
        ints=["borough", "block", "lot", "council", "borocd"],
        keys={"bin": 7, "bbl": 10, "pluto_bbl": 10},
    ),
    "pluto": dict(
        id="64uk-42ks",
        select=["bbl", "borocode", "cd", "bct2020", "bldgclass", "landuse", "numbldgs",
                "unitsres", "yearbuilt", "bsmtcode", "firm07_flag", "pfirm15_flag",
                "latitude", "longitude"],
        ints=["borocode", "cd", "landuse", "numbldgs", "unitsres", "yearbuilt", "bsmtcode",
              "firm07_flag", "pfirm15_flag"],
        keys={"bbl": 10},
    ),
    "floodnet_events": dict(
        id="aq7i-eu5q",
        select=["sensor_id", "sensor_name", "flood_start_time", "flood_end_time",
                "max_depth_inches", "onset_time_mins", "drain_time_mins", "duration_mins",
                "duration_above_4_inches_mins", "duration_above_12_inches_mins",
                "duration_above_24_inches_mins"],
        utc=["flood_start_time", "flood_end_time"],
    ),
    "floodnet_sensors": dict(
        id="kb2e-tjy3",
        select=["sensor_id", "sensor_name", "date_installed", "date_removed",
                "tidally_influenced", "street_name", "borough", "zipcode", "community_board",
                "council_district", "census_tract", "nta", "latitude", "longitude",
                "lowest_point_height_delta_inches"],
        ints=["community_board"],  # council_district holds codes like QN14: kept as text
    ),
    "fvi": dict(
        id="mrjc-v9pm",
        select=["geoid", "fshri", "ss_cur", "ss_50s", "ss_80s", "tid_20s", "tid_50s", "tid_80s"],
    ),
    "requests_311": dict(
        id="erm2-nwe9",
        select=["unique_key", "created_date", "closed_date", "agency", "complaint_type",
                "descriptor", "location_type", "incident_zip", "incident_address", "borough",
                "community_board", "council_district", "bbl", "status", "latitude",
                "longitude"],
        # 'Sewer' ends on 2026-07-29; DEP's requests continue as 'Sewer Maintenance' with
        # renamed descriptors ('Flooding on Street' for 'Street Flooding (SJ)'). Keep both.
        where="complaint_type IN ('Sewer', 'Sewer Maintenance')",
        keys={"bbl": 10},
    ),
    "footprints": dict(
        id="5zhs-2jue",
        select=["bin", "base_bbl", "mappluto_bbl", "doitt_id", "construction_year",
                "height_roof", "ground_elevation", "feature_code", "last_status_type",
                "the_geom"],
        ints=["doitt_id", "construction_year", "feature_code"],
        keys={"bin": 7, "base_bbl": 10, "mappluto_bbl": 10},
        geoms={"the_geom": "geom"},  # WKT in the CSV; EPSG:4326
    ),
}

TRACTS = dict(id="63ge-mke6")
STORMWATER = dict(id="9i7c-xyvv", url=f"{PORTAL}/download/9i7c-xyvv/application/zip")

# Stormwater folder names carry the scenario (R5). Matched against the geodatabase name.
SCENARIOS = [
    ("Limited_Flood_1_77_inches_per_hr_with_Current", "limited_current", 1.77, "current"),
    ("Moderate_Flood_2_13_inches_per_hr_with_Current", "moderate_current", 2.13, "current"),
    ("Moderate_Flood_2_13_per_hr_with_2050", "moderate_2050", 2.13, "2050"),
    ("Extreme_Flood_3_66_inches_per_hr_with_2080", "extreme_2080", 3.66, "2080"),
]

SOCRATA_TYPES = {"number": "DOUBLE", "calendar_date": "TIMESTAMP", "checkbox": "BOOLEAN",
                 "text": "VARCHAR", "url": "VARCHAR"}

session = requests.Session()


def get(url: str, params: dict | None = None, timeout: int = 300, stream: bool = False):
    """GET with retries: the portal returns intermittent 503s and slow counts."""
    for attempt in range(7):
        try:
            r = session.get(url, params=params, timeout=timeout, stream=stream)
            if r.status_code < 500 and r.status_code != 429:
                r.raise_for_status()
                return r
            err = f"HTTP {r.status_code}"
        except (requests.ConnectionError, requests.Timeout,
                requests.exceptions.ChunkedEncodingError) as e:  # reset mid-body, Dec 10
            err = type(e).__name__
        wait = min(2 ** attempt * 2, 60)
        print(f"  retry {attempt + 1} after {err}; waiting {wait}s", flush=True)
        time.sleep(wait)
    raise RuntimeError(f"giving up on {url} {params}")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def metadata(dataset_id: str) -> dict:
    return get(f"{PORTAL}/api/views/{dataset_id}.json", timeout=60).json()


def portal_count(dataset_id: str, where: str | None) -> int:
    params = {"$select": "count(*) AS n"}
    if where:
        params["$where"] = where
    return int(get(f"{PORTAL}/resource/{dataset_id}.json", params, timeout=180).json()[0]["n"])


def download_table(name: str, src: dict) -> dict:
    out = RAW / name
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("page_*.csv"):
        old.unlink()
    meta = metadata(src["id"])
    cols = {c["fieldName"] for c in meta["columns"]}
    missing = [c for c in src["select"] if c not in cols]
    if missing:
        raise SystemExit(f"{name}: columns not on the portal: {missing}")
    where = src.get("where")
    started = now()
    before = portal_count(src["id"], where)
    # Keyset paging on the system row id: unlike $offset, a row deleted or added during the
    # download cannot shift later pages and cause a skip or a duplicate.
    rows, page, last = 0, 0, None
    while True:
        conds = [f"({where})"] if where else []
        if last is not None:
            conds.append(f":id > '{last}'")
        params = {"$select": ",".join([":id", *src["select"]]), "$order": ":id",
                  "$limit": PAGE}
        if conds:
            params["$where"] = " AND ".join(conds)
        r = get(f"{PORTAL}/resource/{src['id']}.csv", params)
        path = out / f"page_{page:03d}.csv"
        path.write_bytes(r.content)
        with path.open(newline="", encoding="utf-8") as f:
            ids = [rec[0] for rec in csv.reader(f)][1:]
        n = len(ids)
        if n:
            last = ids[-1]
        rows += n
        print(f"  {name} page {page}: {n:,} rows ({rows:,} so far)", flush=True)
        page += 1
        if n < PAGE:
            break
    after = portal_count(src["id"], where)
    return {
        "dataset_id": src["id"], "portal_name": meta["name"],
        "portal_rows_updated_at": dt.datetime.fromtimestamp(
            meta["rowsUpdatedAt"], dt.timezone.utc).isoformat(),
        "filter": where, "columns": src["select"], "paging": "keyset on :id", "page_size": PAGE,
        "pages": page, "rows_downloaded": rows,
        "portal_count_before": before, "portal_count_after": after,
        "download_started": started, "download_finished": now(),
        "column_types": {c["fieldName"]: c["dataTypeName"] for c in meta["columns"]
                         if c["fieldName"] in src["select"]},
    }


def download_tracts() -> dict:
    out = RAW / "census_tracts"
    out.mkdir(parents=True, exist_ok=True)
    meta = metadata(TRACTS["id"])
    started = now()
    # Without $limit the endpoint returns only the first 1,000 features.
    r = get(f"{PORTAL}/resource/{TRACTS['id']}.geojson", {"$limit": 5000, "$order": ":id"})
    (out / "tracts.geojson").write_bytes(r.content)
    n = len(r.json()["features"])
    return {
        "dataset_id": TRACTS["id"], "portal_name": meta["name"],
        "portal_rows_updated_at": dt.datetime.fromtimestamp(
            meta["rowsUpdatedAt"], dt.timezone.utc).isoformat(),
        "format": "geojson", "rows_downloaded": n,
        "portal_count_before": portal_count(TRACTS["id"], None),
        "portal_count_after": portal_count(TRACTS["id"], None),
        "download_started": started, "download_finished": now(),
    }


def download_stormwater() -> dict:
    out = RAW / "stormwater"
    out.mkdir(parents=True, exist_ok=True)
    meta = metadata(STORMWATER["id"])
    started = now()
    r = get(STORMWATER["url"], timeout=600)
    zpath = out / "NYCFloodStormwaterFloodMaps.zip"
    zpath.write_bytes(r.content)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(out)
    return {
        "dataset_id": STORMWATER["id"], "portal_name": meta["name"],
        "portal_rows_updated_at": dt.datetime.fromtimestamp(
            meta["rowsUpdatedAt"], dt.timezone.utc).isoformat(),
        "format": "zip of file geodatabases", "url": STORMWATER["url"],
        "zip_bytes": zpath.stat().st_size,
        "download_started": started, "download_finished": now(),
    }


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(DB))
    con.execute("INSTALL spatial; LOAD spatial;")
    # Key normalisation (R4): accept '5117231', '5117231.0', '3053610075.00000000';
    # anything that is not a whole number of the right width with a borough digit becomes NULL.
    con.execute("""
        CREATE OR REPLACE MACRO norm_key(x, width) AS (
            CASE WHEN regexp_full_match(trim(x), '[0-9]+(\\.0*)?')
                  AND regexp_full_match(split_part(trim(x), '.', 1), '[1-5][0-9]{' || (width - 1) || '}')
                 THEN split_part(trim(x), '.', 1) END)
    """)
    return con


def load_table(con, name: str, src: dict, info: dict) -> dict:
    types = info["column_types"]
    exprs, stats = [], {}
    for col in src["select"]:
        q = f'"{col}"'
        if col in src.get("geoms", {}):
            exprs.append(f"ST_GeomFromText({q}) AS {src['geoms'][col]}")
            continue
        if col in src.get("keys", {}):
            e = f"norm_key({q}, {src['keys'][col]})"
        elif col in src.get("utc", []):
            # Source column is GMT with no offset: read it as UTC.
            e = f"timezone('UTC', CAST({q} AS TIMESTAMP))"
        elif col in src.get("ints", []):
            e = f"CAST(CAST({q} AS DOUBLE) AS INTEGER)"
        else:
            e = f"CAST({q} AS {SOCRATA_TYPES.get(types[col], 'VARCHAR')})"
        exprs.append(f"{e} AS {q}")
    files = str(RAW / name / "page_*.csv")
    con.execute(f"""
        CREATE OR REPLACE TABLE {name} AS
        SELECT {', '.join(exprs)}
        FROM read_csv('{files}', header = true, all_varchar = true)
    """)
    for col, width in src.get("keys", {}).items():
        raw_nonnull, kept = con.execute(f"""
            SELECT count("{col}"), count(norm_key("{col}", {width}))
            FROM read_csv('{files}', header = true, all_varchar = true)
            WHERE nullif(trim("{col}"), '') IS NOT NULL
        """).fetchone()
        stats[col] = {"width": width, "source_non_empty": raw_nonnull,
                      "valid": kept, "set_to_null": raw_nonnull - kept}
    return stats


def load_tracts(con) -> None:
    path = RAW / "census_tracts" / "tracts.geojson"
    con.execute(f"""
        CREATE OR REPLACE TABLE census_tracts AS
        SELECT boroct2020, geoid, ctlabel, borocode, boroname, ct2020, ntaname, nta2020,
               cdta2020, cdtaname, cdeligibil, geom
        FROM ST_Read('{path}')
    """)


def load_stormwater(con) -> list[dict]:
    layers, parts = [], []
    gdbs = sorted(glob.glob(str(RAW / "stormwater" / "**" / "*.gdb"), recursive=True))
    for gdb in gdbs:
        base = Path(gdb).name
        match = [s for s in SCENARIOS if s[0] in base]
        if len(match) != 1:
            raise SystemExit(f"unrecognised stormwater layer {base}")
        code, rain, sea = match[0][1:]
        entry = {"geodatabase": base, "scenario": code, "rainfall_in_per_hr": rain,
                 "sea_level": sea}
        try:
            n = con.execute(f"SELECT count(Flooding_Category) FROM ST_Read('{gdb}')").fetchone()[0]
            crs = con.execute(f"SELECT DISTINCT ST_CRS(Shape) FROM ST_Read('{gdb}')").fetchall()
            entry.update(status="loaded", features=n, crs=[c[0] for c in crs])
            parts.append(f"""
                SELECT '{code}' AS scenario, {rain} AS rainfall_in_per_hr, '{sea}' AS sea_level,
                       CAST(Flooding_Category AS SMALLINT) AS flooding_category,
                       ST_Force2D(Shape) AS geom
                FROM ST_Read('{gdb}')""")
        except duckdb.Error as e:
            # The Limited Flood geodatabase uses ESRI compressed storage (CDF), which GDAL
            # cannot read. Recorded, not loaded.
            entry.update(status="unreadable", error=str(e).splitlines()[0][:200])
        layers.append(entry)
        print(f"  stormwater {code}: {entry['status']}", flush=True)
    con.execute("CREATE OR REPLACE TABLE stormwater_zones AS " + " UNION ALL ".join(parts))
    return layers


def check(con, manifest: dict) -> list[str]:
    """Stage 1 check. Returns a list of failures; empty means pass."""
    fails = []
    for name, info in manifest["sources"].items():
        if "portal_count_after" not in info:
            continue
        loaded = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        info["rows_loaded"] = loaded
        lo = min(info["portal_count_before"], info["portal_count_after"])
        hi = max(info["portal_count_before"], info["portal_count_after"])
        # A live table can change during the download; accept a count between the two.
        if not (loaded == info["rows_downloaded"] and lo <= loaded <= hi):
            fails.append(f"{name}: loaded {loaded}, downloaded {info['rows_downloaded']}, "
                         f"portal {info['portal_count_before']} -> {info['portal_count_after']}")
    for name, src in SOURCES.items():
        for col, width in src.get("keys", {}).items():
            bad = con.execute(f"""SELECT count(*) FROM {name} WHERE "{col}" IS NOT NULL
                AND NOT regexp_full_match("{col}", '[1-5][0-9]{{{width - 1}}}')""").fetchone()[0]
            if bad:
                fails.append(f"{name}.{col}: {bad} values break the {width}-digit form")
    for table, key in (("buildings", "bin"), ("pluto", "bbl"), ("requests_311", "unique_key"),
                       ("floodnet_sensors", "sensor_id"), ("fvi", "geoid")):
        dup = con.execute(f"SELECT count(*) - count(DISTINCT {key}) FROM {table}").fetchone()[0]
        if dup:
            fails.append(f"{table}.{key}: {dup} duplicated values")
    nobin = con.execute("SELECT count(*) FROM buildings WHERE bin IS NULL").fetchone()[0]
    if nobin:
        fails.append(f"buildings.bin: {nobin} rows without a valid BIN")
    return fails


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-download", action="store_true",
                    help="reload from data/raw/ using the download records in the manifest")
    ap.add_argument("--only", nargs="+", metavar="TABLE",
                    help="download only these tabular sources; reuse the rest from data/raw/")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    PARQUET.mkdir(parents=True, exist_ok=True)

    if args.skip_download:
        manifest = json.loads(MANIFEST.read_text())
    elif args.only:
        manifest = json.loads(MANIFEST.read_text())
        for name in args.only:
            print(f"download {name} ({SOURCES[name]['id']})", flush=True)
            manifest["sources"][name] = download_table(name, SOURCES[name])
        manifest.setdefault("redownloaded", []).append({"tables": args.only, "at": now()})
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    else:
        manifest = {"snapshot_started": now(), "sources": {}}
        for name, src in SOURCES.items():
            print(f"download {name} ({src['id']})", flush=True)
            manifest["sources"][name] = download_table(name, src)
        print("download census_tracts", flush=True)
        manifest["sources"]["census_tracts"] = download_tracts()
        print("download stormwater", flush=True)
        manifest["sources"]["stormwater_zones"] = download_stormwater()
        manifest["snapshot_finished"] = now()
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")

    if DB.exists():
        DB.unlink()
    con = connect()
    for name, src in SOURCES.items():
        print(f"load {name}", flush=True)
        manifest["sources"][name]["key_normalisation"] = load_table(
            con, name, src, manifest["sources"][name])
    load_tracts(con)
    manifest["sources"]["census_tracts"]["rows_loaded"] = con.execute(
        "SELECT count(*) FROM census_tracts").fetchone()[0]
    manifest["sources"]["stormwater_zones"]["layers"] = load_stormwater(con)
    manifest["sources"]["stormwater_zones"]["rows_loaded"] = con.execute(
        "SELECT count(*) FROM stormwater_zones").fetchone()[0]

    tables = [r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main' "
        "ORDER BY table_name").fetchall()]
    for t in tables:
        con.execute(f"COPY {t} TO '{PARQUET / (t + '.parquet')}' (FORMAT parquet)")

    fails = check(con, manifest)
    manifest["environment"] = {
        "duckdb": duckdb.__version__,
        "spatial": con.execute("SELECT extension_version FROM duckdb_extensions() "
                               "WHERE extension_name = 'spatial'").fetchone()[0],
        "python": sys.version.split()[0],
    }
    manifest["tables"] = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                          for t in tables}
    manifest["check"] = {"passed": not fails, "failures": fails, "at": now()}
    con.close()
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["tables"], indent=2))
    if fails:
        print("CHECK FAILED:\n  " + "\n  ".join(fails))
        sys.exit(1)
    print("check passed")


if __name__ == "__main__":
    main()
