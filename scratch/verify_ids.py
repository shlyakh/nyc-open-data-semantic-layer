"""Planning check, Dec 10, 2026: confirm dataset IDs, row counts and key columns on the portal.

    python scratch/verify_ids.py

Writes verify_ids.json beside the working directory. Not part of the build.
"""
import json, subprocess, sys, concurrent.futures as cf
IDS="4mhf-duep qdq3-9eqn h2bn-gu9k ygpa-z7cr ndvq-4acm wvxf-dwi5 tesw-yqqr feu5-w2e2 59kj-x8nc 6z8x-wfk4 3h2n-5cm9 eabe-havv 43nn-pn8j hm78-6dwm 9nt8-h7nd h9gi-nx95 5zhs-2jue".split()
KEYS=("bbl","bin","boro","block","lot","buildingid","registrationid","nta","tract","zcta","zip","camis","community","council","cdta","geoid","latitude","longitude","the_geom","location","id")
def get(u,t=45):
    r=subprocess.run(["curl","-sS","-m",str(t),u],capture_output=True,text=True)
    return r.stdout
def one(i):
    out={"id":i}
    try:
        d=json.loads(get(f"https://data.cityofnewyork.us/api/views/{i}.json"))
        out["name"]=d.get("name"); out["type"]=d.get("viewType"); out["agency"]=(d.get("metadata",{}).get("custom_fields",{}).get("Dataset Information",{}) or {}).get("Agency")
        import datetime
        ts=d.get("rowsUpdatedAt"); out["updated"]=datetime.datetime.fromtimestamp(ts, datetime.UTC).strftime("%Y-%m-%d") if ts else None
        cols=[c["fieldName"] for c in d.get("columns",[]) if not c["fieldName"].startswith(":@")]
        out["ncols"]=len(cols); out["keycols"]=[c for c in cols if any(k in c.lower() for k in KEYS)]
        out["types"]={c["fieldName"]:c["dataTypeName"] for c in d.get("columns",[]) if c["fieldName"] in out["keycols"]}
    except Exception as e: out["err"]=str(e)[:100]
    try:
        c=json.loads(get(f"https://data.cityofnewyork.us/resource/{i}.json?$select=count(*)",60)); out["rows"]=int(list(c[0].values())[0])
    except Exception as e: out["rows"]="timeout/err"
    return out
with cf.ThreadPoolExecutor(6) as ex:
    res=list(ex.map(one,IDS))
json.dump(res,open("verify_ids.json","w"),indent=1)
for r in res:
    print(r["id"],"|",r.get("name"),"|",r.get("agency"),"| rows",r.get("rows"),"| cols",r.get("ncols"),"| upd",r.get("updated"),"|",r.get("err",""))
    print("    ", {k:v for k,v in r.get("types",{}).items()})
