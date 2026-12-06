import time, sys, duckdb
from duckdb_extensions import import_extension
D=sys.argv[1]; con=duckdb.connect(); import_extension("spatial", con=con); con.execute("LOAD spatial")
con.execute(f"CREATE TABLE bes AS SELECT CAST(bin AS BIGINT) bin, ST_Point(longitude, latitude) geom FROM read_csv('{D}/bes_*.csv')")
con.execute(f"CREATE TABLE sandy AS SELECT * FROM ST_Read('{D}/sandy.geojson')")
print(con.execute("select ST_GeometryType(geom), count(*), max(ST_NPoints(geom)), sum(ST_NumGeometries(geom)) from sandy group by 1").fetchall())
con.execute("CREATE TABLE sandy_parts AS SELECT UNNEST(ST_Dump(geom)).geom AS geom FROM sandy")
print(con.execute("select count(*), max(ST_NPoints(geom)), avg(ST_NPoints(geom)) from sandy_parts").fetchall())
t=time.time()
n=con.execute("SELECT count(DISTINCT b.bin) FROM bes b JOIN sandy_parts s ON ST_Within(b.geom, s.geom)").fetchone()
print('DUCKDB sandy join on dumped parts s', round(time.time()-t,2), n)
print([r[0] for r in con.execute("select function_name from duckdb_functions() where function_name ilike 'st_%subdiv%' or function_name ilike '%prepare%' or function_name ilike 'st_%tile%' or function_name ilike 'st_%quad%'").fetchall()])
