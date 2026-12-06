"""Stage 2: build the bridge tables in DuckDB and rebuild them in GeoPandas (R2).

    uv run python flood/bridges_check.py --build   # run bridges.sql, then compare
    uv run python flood/bridges_check.py           # compare only

GeoPandas uses its own path for every step: pyproj for the transform, the unsubdivided
polygons (multipolygons exploded into parts), and an STRtree join. Both sides use
"intersects": "within" is false for a point on a boundary. Exits 1 if any bridge differs.
Writes the result to flood/bridges_check.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import ROOT, SPATIAL, connect  # noqa: E402

OUT = ROOT / "flood" / "bridges_check.json"


def points(con, sql: str, key: str, crs: str | None) -> gpd.GeoDataFrame:
    df = con.execute(sql).df()
    g = gpd.GeoDataFrame(df[[key]], geometry=gpd.points_from_xy(df.longitude, df.latitude),
                         crs="EPSG:4326")
    return g.to_crs(crs) if crs else g


def polygons(con, sql: str, cols: list[str], crs: str) -> gpd.GeoDataFrame:
    df = con.execute(sql).df()
    geom = shapely.from_wkb(df.pop("wkb").map(bytes))
    return gpd.GeoDataFrame(df[cols], geometry=geom, crs=crs).explode(index_parts=False)


def sjoin_keys(pts, polys, cols: list[str], **kw) -> set[tuple]:
    j = gpd.sjoin(pts, polys, how="inner", **({"predicate": "intersects"} | kw))
    return set(map(tuple, j[cols].drop_duplicates().itertuples(index=False)))


def duck_keys(con, table: str, cols: list[str]) -> set[tuple]:
    return set(con.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall())


def compare(name: str, duck: set, geo: set) -> dict:
    only_duck, only_geo = sorted(duck - geo), sorted(geo - duck)
    r = {"duckdb_rows": len(duck), "geopandas_rows": len(geo),
         "only_duckdb": len(only_duck), "only_geopandas": len(only_geo),
         "identical": not only_duck and not only_geo,
         "examples_only_duckdb": [list(map(str, x)) for x in only_duck[:5]],
         "examples_only_geopandas": [list(map(str, x)) for x in only_geo[:5]]}
    print(f"{name}: duckdb {len(duck):,}  geopandas {len(geo):,}  "
          f"only duckdb {len(only_duck)}  only geopandas {len(only_geo)}", flush=True)
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="run bridges.sql first")
    args = ap.parse_args()
    timings = {}
    if args.build:
        SPATIAL.unlink(missing_ok=True)
        con = connect(write_spatial=True)
        t = time.time()
        con.execute((ROOT / "flood" / "bridges.sql").read_text())
        timings["duckdb_build_s"] = round(time.time() - t, 1)
        print(f"bridges.sql ran in {timings['duckdb_build_s']} s", flush=True)
        con.close()
    con = connect()

    t = time.time()
    zones = polygons(con, "SELECT scenario, flooding_category, ST_AsWKB(geom) AS wkb "
                          "FROM stormwater_zones", ["scenario", "flooding_category"], "EPSG:2263")
    tracts = polygons(con, "SELECT boroct2020, ST_AsWKB(geom) AS wkb FROM census_tracts",
                      ["boroct2020"], "EPSG:4326")
    bpts = points(con, "SELECT bin, longitude, latitude FROM buildings "
                       "WHERE latitude IS NOT NULL AND longitude IS NOT NULL", "bin", None)
    spts = points(con, "SELECT sensor_id, longitude, latitude FROM floodnet_sensors "
                       "WHERE latitude IS NOT NULL AND longitude IS NOT NULL", "sensor_id",
                  "EPSG:2263")
    fdf = con.execute("SELECT bin, ST_AsWKB(geom) AS wkb FROM footprints "
                      "WHERE bin IS NOT NULL AND geom IS NOT NULL").df()
    fps = gpd.GeoDataFrame(fdf[["bin"]], geometry=shapely.from_wkb(fdf.wkb.map(bytes)),
                           crs="EPSG:4326").to_crs("EPSG:2263")
    rpts = points(con, "SELECT unique_key, longitude, latitude FROM requests_311 "
                       "WHERE latitude IS NOT NULL AND longitude IS NOT NULL", "unique_key", None)

    sw_cols = ["scenario", "flooding_category"]
    result = {
        "building_stormwater": compare(
            "building_stormwater", duck_keys(con, "building_stormwater", ["bin", *sw_cols]),
            sjoin_keys(bpts.to_crs("EPSG:2263"), zones, ["bin", *sw_cols],
                       predicate="dwithin", distance=25)),
        "footprint_stormwater": compare(
            "footprint_stormwater",
            duck_keys(con, "footprint_stormwater", ["bin", *sw_cols]),
            sjoin_keys(fps, zones, ["bin", *sw_cols])),
        "sensor_stormwater": compare(
            "sensor_stormwater", duck_keys(con, "sensor_stormwater", ["sensor_id", *sw_cols]),
            sjoin_keys(spts, zones, ["sensor_id", *sw_cols])),
        "request_tract": compare(
            "request_tract", duck_keys(con, "request_tract", ["unique_key", "boroct2020"]),
            sjoin_keys(rpts, tracts, ["unique_key", "boroct2020"])),
    }
    building_tract = sjoin_keys(bpts, tracts, ["bin", "boroct2020"])
    result["check_building_tract"] = compare(
        "building_tract", set(con.execute(
            "SELECT DISTINCT b.bin, t.boroct2020 FROM buildings b JOIN census_tracts t "
            "ON ST_Intersects(ST_Point(b.longitude, b.latitude), t.geom) "
            "WHERE b.latitude IS NOT NULL AND b.longitude IS NOT NULL").fetchall()),
        building_tract)
    timings["geopandas_s"] = round(time.time() - t, 1)

    # Does the spatial tract join reproduce the published boroct2020 on buildings?
    published = con.execute("SELECT bin, boroct2020 FROM buildings").df()
    joined = pd.DataFrame(sorted(building_tract), columns=["bin", "spatial"])
    m = published.merge(joined, on="bin", how="left")
    matched = m[m.spatial.notna()]
    agree = int((matched.spatial == matched.boroct2020).sum())
    n_matched_bins = int(matched.bin.nunique())
    result["published_tract_agreement"] = {
        "buildings": len(published), "buildings_matched": n_matched_bins,
        "buildings_unmatched": int(m[m.spatial.isna()].bin.nunique()),
        "rows_agreeing": agree, "share": round(agree / n_matched_bins, 5),
        "passes_99_9": agree / n_matched_bins >= 0.999,
    }
    print("published tract agreement:", result["published_tract_agreement"])
    result["timings"] = timings
    passed = all(result[k]["identical"] for k in
                 ("building_stormwater", "footprint_stormwater", "sensor_stormwater",
                  "request_tract",
                  "check_building_tract")) and result["published_tract_agreement"]["passes_99_9"]
    result["passed"] = passed
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print("check passed" if passed else "CHECK FAILED")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
