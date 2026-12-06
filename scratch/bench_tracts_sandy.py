import time, sys, duckdb, geopandas as gpd, pandas as pd
D=sys.argv[1]
from duckdb_extensions import import_extension
con=duckdb.connect(); import_extension("spatial", con=con); con.execute("LOAD spatial"); print(duckdb.__version__)
t=time.time()
con.execute(f"""CREATE TABLE bes AS SELECT CAST(bin AS BIGINT) bin, bbl, subgrade, latitude, longitude, CAST(boroct2020 AS VARCHAR) boroct2020,
  ST_Point(longitude, latitude) AS geom FROM read_csv('{D}/bes_*.csv', all_varchar=false, types={{'bbl':'VARCHAR','boroct2020':'VARCHAR'}})""")
print('bes rows', con.execute("select count(*) from bes").fetchone(), 'load s', round(time.time()-t,1))
con.execute(f"CREATE TABLE tracts AS SELECT * FROM ST_Read('{D}/tracts.geojson')")
con.execute(f"CREATE TABLE sandy AS SELECT * FROM ST_Read('{D}/sandy.geojson')")
print(con.execute("describe tracts").fetchall())
print('tracts',con.execute("select count(*), sum(ST_NPoints(geom)) from tracts").fetchone(),'sandy',con.execute("select count(*), sum(ST_NPoints(geom)) from sandy").fetchone())
# DuckDB: tracts
t=time.time()
con.execute("CREATE TABLE j_tr AS SELECT b.bin, b.boroct2020, t.boroct2020 AS sj_ct FROM bes b JOIN tracts t ON ST_Within(b.geom, t.geom)")
dt=time.time()-t
print('DUCKDB tract join s', round(dt,2), con.execute("select count(*), count(distinct bin), sum((boroct2020=sj_ct)::int) from j_tr").fetchone())
print(con.execute("EXPLAIN SELECT b.bin FROM bes b JOIN tracts t ON ST_Within(b.geom, t.geom)").fetchall()[0][1][:1500])
t=time.time()
con.execute("CREATE TABLE j_sa AS SELECT DISTINCT b.bin FROM bes b JOIN sandy s ON ST_Within(b.geom, s.geom)")
print('DUCKDB sandy join s', round(time.time()-t,2), con.execute("select count(*) from j_sa").fetchone())
# GeoPandas
t=time.time()
df=pd.concat([pd.read_csv(f, dtype={'bbl':str,'boroct2020':str}) for f in sorted(__import__('glob').glob(f'{D}/bes_*.csv'))])
g=gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.longitude, df.latitude), crs=4326)
tr=gpd.read_file(f'{D}/tracts.geojson'); sa=gpd.read_file(f'{D}/sandy.geojson')
print('gpd load s', round(time.time()-t,1))
t=time.time(); j=gpd.sjoin(g, tr[['boroct2020','geometry']], predicate='within', how='inner'); 
print('GEOPANDAS tract join s', round(time.time()-t,2), len(j), (j.boroct2020_left==j.boroct2020_right).sum())
t=time.time(); j2=gpd.sjoin(g, sa[['geometry']], predicate='within', how='inner'); print('GEOPANDAS sandy join s', round(time.time()-t,2), j2.bin.nunique())
