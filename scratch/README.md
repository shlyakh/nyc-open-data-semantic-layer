# Planning benchmarks

The three scripts behind the spatial join timings in [docs/findings.md](../docs/findings.md). They are kept so the timings can be reproduced, and are not part of the build.

Each takes one argument, a directory holding:

- `bes_*.csv`: Building Elevation and Subgrade (`bsin-59hv`), paged, with columns `bin, bbl, subgrade, z_grade, z_floor, latitude, longitude, borocd, boroct2020, nta2020`
- `tracts.geojson`: 2020 census tracts (`63ge-mke6`)
- `sandy.geojson`: Sandy inundation zone (`5xsi-dfpx`)

They load the DuckDB spatial extension through the `duckdb-extensions` pip package, which was the only route available in the planning environment. On a normal machine, replace that line with `INSTALL spatial; LOAD spatial;`.
