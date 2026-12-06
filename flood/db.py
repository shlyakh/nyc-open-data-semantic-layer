"""Connections to the two databases.

data/flood.duckdb    the snapshot: source tables only (stage 1)
data/spatial_layer.duckdb  the spatial layer: bridge tables built by spatial join (stage 2)

The layers are separate files so that the agent test can give an arm one, the other, both or
neither. Queries in this repository name tables without a schema; connect() puts both
databases on the search path.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "data" / "flood.duckdb"
SPATIAL = ROOT / "data" / "spatial_layer.duckdb"

SPATIAL_TABLES = ["stormwater_sub", "building_stormwater", "footprint_stormwater",
                  "sensor_stormwater", "request_tract"]


def connect(spatial: bool = True, write_spatial: bool = False) -> duckdb.DuckDBPyConnection:
    """Core database read-only; spatial layer attached read-only unless write_spatial."""
    if write_spatial:
        con = duckdb.connect(str(SPATIAL))
        con.execute("LOAD spatial")
        con.execute(f"ATTACH '{CORE}' AS flood (READ_ONLY)")
        con.execute("SET search_path = 'spatial_layer.main,flood.main'")
        return con
    con = duckdb.connect(str(CORE), read_only=True)
    con.execute("LOAD spatial")
    if spatial:
        con.execute(f"ATTACH '{SPATIAL}' AS spatial_layer (READ_ONLY)")
        con.execute("SET search_path = 'flood.main,spatial_layer.main'")
    return con
