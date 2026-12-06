import time, sys, duckdb
from duckdb_extensions import import_extension
D=sys.argv[1]; con=duckdb.connect(); import_extension("spatial", con=con); con.execute("LOAD spatial")
con.execute(f"CREATE TABLE bes AS SELECT CAST(bin AS BIGINT) bin, ST_Point(longitude, latitude) geom FROM read_csv('{D}/bes_*.csv')")
con.execute(f"CREATE TABLE sandy AS SELECT * FROM ST_Read('{D}/sandy.geojson')")
print(con.execute("select parameters, return_type from duckdb_functions() where function_name='ST_Subdivide'").fetchall())
t=time.time()
con.execute("CREATE TABLE sandy_sub AS SELECT UNNEST(ST_Dump(ST_Subdivide(geom, 255))).geom AS geom FROM sandy")
print('subdivide s', round(time.time()-t,2), con.execute("select count(*), max(ST_NPoints(geom)) from sandy_sub").fetchall())
t=time.time()
n=con.execute("SELECT count(DISTINCT b.bin) FROM bes b JOIN sandy_sub s ON ST_Intersects(b.geom, s.geom)").fetchone()
print('DUCKDB sandy join on subdivided s', round(time.time()-t,2), n)
