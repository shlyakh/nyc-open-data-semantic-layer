"""What the spatial layer buys: the same questions answered three ways, timed.

    uv run python flood/spatial_timing.py

  bridge     look the answer up in a precomputed bridge table (spatial layer)
  subdivide  spatial join at query time, cutting the zone polygons first
  raw        spatial join at query time against the published polygons as they are

Every method must give the same answer, or the script fails. A run is stopped after
CAP seconds and recorded as not finished. Each run uses a fresh connection.
Writes site/data/spatial_timing.json.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import ROOT, connect  # noqa: E402

CAP = 600
OUT = ROOT / "site" / "data" / "spatial_timing.json"

BLD = """(SELECT bin, borocd, subgrade,
          ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2263', always_xy := true) AS g
          FROM buildings WHERE latitude IS NOT NULL)"""
STREET = "descriptor IN ('Street Flooding (SJ)', 'Flooding on Street')"

TASKS = [
    dict(
        id="q3",
        task="Subgrade buildings in Queens CD 8 within 25 ft of the deep zone, moderate_current",
        bridge="""
            SELECT count(DISTINCT b.bin) FROM buildings b JOIN building_stormwater s USING (bin)
            WHERE s.scenario = 'moderate_current' AND s.flooding_category = 2
              AND b.subgrade = 'Y' AND b.borocd = 408""",
        subdivide=f"""
            WITH z AS (SELECT UNNEST(ST_Dump(ST_Subdivide(geom, 255))).geom AS geom
                       FROM stormwater_zones
                       WHERE scenario = 'moderate_current' AND flooding_category = 2)
            SELECT count(DISTINCT b.bin) FROM {BLD} b JOIN z ON ST_DWithin(b.g, z.geom, 25)
            WHERE b.subgrade = 'Y' AND b.borocd = 408""",
        raw=f"""
            SELECT count(DISTINCT b.bin) FROM {BLD} b JOIN stormwater_zones z
              ON ST_DWithin(b.g, z.geom, 25)
            WHERE z.scenario = 'moderate_current' AND z.flooding_category = 2
              AND b.subgrade = 'Y' AND b.borocd = 408""",
    ),
    dict(
        id="citywide",
        task="All buildings within 25 ft of any zone of moderate_current (one bridge scenario)",
        bridge="""
            SELECT count(DISTINCT bin) FROM building_stormwater
            WHERE scenario = 'moderate_current'""",
        subdivide=f"""
            WITH z AS (SELECT UNNEST(ST_Dump(ST_Subdivide(geom, 255))).geom AS geom
                       FROM stormwater_zones WHERE scenario = 'moderate_current')
            SELECT count(DISTINCT b.bin) FROM {BLD} b JOIN z ON ST_DWithin(b.g, z.geom, 25)""",
        raw=f"""
            SELECT count(DISTINCT b.bin) FROM {BLD} b JOIN stormwater_zones z
              ON ST_DWithin(b.g, z.geom, 25)
            WHERE z.scenario = 'moderate_current'""",
    ),
    dict(
        id="q6",
        task="Census tract with the most 311 street flooding requests opened from January 1 to November 30, 2026",
        bridge=f"""
            SELECT rt.boroct2020, count(DISTINCT r.unique_key) AS n
            FROM requests_311 r JOIN request_tract rt USING (unique_key)
            WHERE {STREET} AND r.created_date >= DATE '2026-01-01' AND r.created_date < DATE '2026-12-01'
            GROUP BY 1 ORDER BY n DESC, 1 LIMIT 1""",
        subdivide=None,  # tracts are small polygons: nothing to cut
        raw=f"""
            SELECT t.boroct2020, count(DISTINCT r.unique_key) AS n
            FROM requests_311 r JOIN census_tracts t
              ON ST_Intersects(ST_Point(r.longitude, r.latitude), t.geom)
            WHERE {STREET} AND r.created_date >= DATE '2026-01-01' AND r.created_date < DATE '2026-12-01'
            GROUP BY 1 ORDER BY n DESC, 1 LIMIT 1""",
    ),
]


def timed(sql: str) -> dict:
    con = connect()
    timer = threading.Timer(CAP, con.interrupt)
    t = time.perf_counter()
    timer.start()
    try:
        row = con.execute(sql).fetchone()
        result = row[0] if len(row) == 1 else list(row)
        return {"seconds": round(time.perf_counter() - t, 3), "finished": True,
                "answer": result}
    except Exception as e:  # interrupted at the cap
        return {"seconds": round(time.perf_counter() - t, 1), "finished": False,
                "error": str(e).splitlines()[0][:120]}
    finally:
        timer.cancel()
        con.close()


def main() -> None:
    out, fails = [], []
    for task in TASKS:
        runs = {}
        for method in ("bridge", "subdivide", "raw"):
            if task[method] is None:
                continue
            runs[method] = timed(task[method])
            print(f"{task['id']:9} {method:9} {runs[method]}", flush=True)
        answers = {json.dumps(r["answer"], default=str) for r in runs.values() if r["finished"]}
        if len(answers) > 1:
            fails.append(f"{task['id']}: methods disagree: {answers}")
        out.append({"id": task["id"], "task": task["task"], "runs": runs})
    doc = {"query_file": "flood/spatial_timing.py", "cap_seconds": CAP,
           "machine": {"platform": platform.platform(), "cpus": os.cpu_count()},
           "measured": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "tasks": out, "failures": fails}
    OUT.write_text(json.dumps(doc, indent=2, default=str) + "\n")
    if fails:
        print("CHECK FAILED:", fails)
        sys.exit(1)


if __name__ == "__main__":
    main()
