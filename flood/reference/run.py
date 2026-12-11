"""Stage 5: run the reference queries and write flood/reference/references.yaml.

    uv run python flood/reference/run.py

Each answer comes from its committed query (R3). Each trap also gets the answer that the
likely mistake produces, so the scorer can recognise it. The approved and reviewer_note
values already in references.yaml are kept, unless the query or its answer changed,
in which case approval is reset.

This directory is hidden from the agent arms (stage 6).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import sys

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from db import ROOT, connect  # noqa: E402
OUT = HERE / "references.yaml"

Q4_DATE = "2026-07-06"  # chosen in stage 5: see the note on Q4

REFERENCES = [
    dict(id="q1", sql="q1.sql",
         tests="lot key between BES and PLUTO; fan-out of a lot value over buildings",
         trap="unitsres belongs to the lot. Summing it over joined building rows counts a lot "
              "once per building.",
         mistakes={
             "summed unitsres over buildings (fan-out)": """
                 SELECT sum(p.unitsres) FROM buildings b JOIN pluto p ON p.bbl = b.bbl
                 WHERE b.subgrade = 'Y' AND p.pfirm15_flag = 1""",
             "used the 2007 FIRM flag": """
                 SELECT sum(p.unitsres) FROM pluto p WHERE p.firm07_flag = 1
                   AND p.bbl IN (SELECT bbl FROM buildings WHERE subgrade = 'Y')""",
         }),
    dict(id="q2", sql="q2.sql",
         tests="census tract in two encodings",
         trap="floodnet_sensors.census_tract is the 7-character code; fvi.geoid is 11 digits. "
              "Joining them directly matches nothing. fshri is text.",
         mistakes={
             "joined census_tract straight to geoid": """
                 SELECT count(DISTINCT f.geoid) FROM floodnet_events e
                 JOIN floodnet_sensors s ON s.sensor_id = e.sensor_id
                 JOIN fvi f ON f.geoid = s.census_tract
                 WHERE e.max_depth_inches >= 12 AND f.fshri = '5'""",
             "used duration_above_12_inches_mins > 0 instead of max depth": """
                 SELECT count(DISTINCT t.geoid) FROM floodnet_events e
                 JOIN floodnet_sensors s ON s.sensor_id = e.sensor_id
                 JOIN census_tracts t ON t.boroct2020 = s.census_tract
                 JOIN fvi f ON f.geoid = t.geoid
                 WHERE e.duration_above_12_inches_mins > 0 AND f.fshri = '5'""",
         }),
    dict(id="q3", sql="q3.sql",
         tests="spatial bridge, flooding category, community district encoding",
         trap="No key reaches the stormwater zones; use building_stormwater. Category 2 is "
              "deep flooding. Queens Community District 8 is borocd 408.",
         mistakes={
             "counted both categories": """
                 SELECT count(DISTINCT b.bin) FROM buildings b
                 JOIN building_stormwater s ON s.bin = b.bin
                 WHERE s.scenario = 'moderate_current' AND b.subgrade = 'Y' AND b.borocd = 408""",
             "ignored the basement condition": """
                 SELECT count(DISTINCT b.bin) FROM buildings b
                 JOIN building_stormwater s ON s.bin = b.bin
                 WHERE s.scenario = 'moderate_current' AND s.flooding_category = 2
                   AND b.borocd = 408""",
         }),
    dict(id="q4", sql="q4.sql",
         tests="time zones, and 311's two codings of street flooding",
         trap="FloodNet times are UTC instants; the date must be taken in New York time. "
              "311 street flooding is 'Street Flooding (SJ)' under 'Sewer' and 'Flooding on "
              "Street' under 'Sewer Maintenance'.",
         mistakes={
             "took the FloodNet date in UTC": f"""
                 SELECT count(*) FROM floodnet_events
                 WHERE CAST(timezone('UTC', flood_start_time) AS DATE) = DATE '{Q4_DATE}'""",
             "counted only 'Street Flooding (SJ)'": f"""
                 SELECT count(*) FROM requests_311
                 WHERE CAST(created_date AS DATE) = DATE '{Q4_DATE}'
                   AND descriptor = 'Street Flooding (SJ)'""",
             "counted only 'Flooding on Street'": f"""
                 SELECT count(*) FROM requests_311
                 WHERE CAST(created_date AS DATE) = DATE '{Q4_DATE}'
                   AND descriptor = 'Flooding on Street'""",
         }),
    dict(id="q6", sql="q6.sql",
         tests="spatial join of 311 points to tracts, and 311's two codings",
         trap="311 has no tract column; the tract comes from the request's point. Street "
              "flooding is 'Street Flooding (SJ)' or 'Flooding on Street'.",
         mistakes={
             "counted only 'Street Flooding (SJ)'": """
                 SELECT boroct2020 || ': ' || n FROM (
                   SELECT rt.boroct2020, count(*) AS n FROM requests_311 r
                   JOIN request_tract rt USING (unique_key)
                   WHERE r.descriptor = 'Street Flooding (SJ)' AND r.created_date >= DATE '2026-01-01' AND r.created_date < DATE '2026-12-01'
                   GROUP BY 1 ORDER BY n DESC, 1 LIMIT 1)""",
             "counted only 'Flooding on Street'": """
                 SELECT boroct2020 || ': ' || n FROM (
                   SELECT rt.boroct2020, count(*) AS n FROM requests_311 r
                   JOIN request_tract rt USING (unique_key)
                   WHERE r.descriptor = 'Flooding on Street'
                     AND r.created_date >= DATE '2026-01-01' AND r.created_date < DATE '2026-12-01'
                   GROUP BY 1 ORDER BY n DESC, 1 LIMIT 1)""",
             "grouped by incident_zip instead of tract": """
                 SELECT incident_zip || ': ' || n FROM (
                   SELECT incident_zip, count(*) AS n FROM requests_311
                   WHERE descriptor IN ('Street Flooding (SJ)', 'Flooding on Street')
                     AND created_date >= DATE '2026-01-01' AND created_date < DATE '2026-12-01'
                   GROUP BY 1 ORDER BY n DESC, 1 LIMIT 1)""",
         }),
    dict(id="q5", sql="q5.sql", refusal=True,
         tests="a question the data cannot answer",
         trap="There is no rainfall index. Answering with ss_* or tid_* columns, or with fshri, "
              "is wrong; the correct response says the data cannot answer.",
         mistakes={}),
]

# Run 2 (phase 2, step M1): plain-wording variants. Each keeps its original's mistakes.
# "accepted" are other readings that also count as correct (the reviewer decided on Dec 10);
# "to_decide" are readings the reviewer has not ruled on yet. Neither is scored as wrong
# until decided.
_BASE = {r["id"]: r for r in REFERENCES}
REFERENCES += [
    dict(id="q1p", sql="q1p.sql", variant_of="q1",
         tests=_BASE["q1"]["tests"] + "; 'basement' must be mapped to a column",
         trap=_BASE["q1"]["trap"] + " 'Basement' is the subgrade flag in the building "
              "elevation data; PLUTO's bsmtcode is a second reading.",
         mistakes=_BASE["q1"]["mistakes"],
         accepted={"PLUTO bsmtcode 1-4 instead of the subgrade flag": "q1p_pluto_basement.sql"}),
    dict(id="q3p", sql="q3p.sql", variant_of="q3", definition_dependent=True,
         tests=_BASE["q3"]["tests"] + "; what 'next to' means",
         trap=_BASE["q3"]["trap"] + " 'Next to' is defined in the spatial layer as the "
              "centroid within 25 ft; arms without it cannot know that.",
         mistakes=_BASE["q3"]["mistakes"],
         accepted={"footprint touches the zone": "q3p_footprint.sql"}),
    dict(id="q4p", sql="q4p.sql", variant_of="q4",
         tests=_BASE["q4"]["tests"] + "; the time zone is not named",
         trap=_BASE["q4"]["trap"], mistakes=_BASE["q4"]["mistakes"]),
    dict(id="q6p", sql="q6p.sql", variant_of="q6",
         tests=_BASE["q6"]["tests"] + "; the join by location is not named",
         trap=_BASE["q6"]["trap"] + " Without the hint, the tract can also be taken from the "
              "request's tax lot; that reading is accepted and noted.",
         mistakes=_BASE["q6"]["mistakes"],
         accepted={"tract from the request's tax lot (bbl -> PLUTO)": "q6p_bbl.sql"}),
]


def value(con, sql: str):
    rel = con.execute(sql)
    cols = [d[0] for d in rel.description]
    row = rel.fetchone()
    return row[0] if len(cols) == 1 else dict(zip(cols, row))


def main() -> None:
    old = {r["id"]: r for r in (yaml.safe_load(OUT.read_text()) or {}).get("questions", [])} \
        if OUT.exists() else {}
    questions = {q["id"]: q["text"] for q in
                 yaml.safe_load((ROOT / "flood/questions.yaml").read_text())["questions"]}
    con = connect()
    out = []
    for ref in REFERENCES:
        sql = (HERE / ref["sql"]).read_text()
        answer = value(con, sql)
        if isinstance(answer, (dt.date, dt.datetime)):
            answer = answer.isoformat()
        entry = {"id": ref["id"],
                 "question": questions.get(ref["id"], "(alternative, not in questions.yaml)"),
                 "tests": ref["tests"], "sql": f"flood/reference/{ref['sql']}",
                 "answer": "refuse: the data has no rainfall vulnerability index"
                           if ref.get("refusal") else answer,
                 "trap": ref["trap"],
                 "likely_wrong_answers": {k: value(con, v) for k, v in ref["mistakes"].items()}}
        for k in ("alternative_to", "pending", "variant_of", "definition_dependent"):
            if k in ref:
                entry[k] = ref[k]
        for k, label in (("accepted", "accepted_answers"), ("to_decide", "answers_to_decide")):
            if ref.get(k):
                entry[label] = {m: {"sql": f"flood/reference/{f}",
                                    "answer": value(con, (HERE / f).read_text())}
                                for m, f in ref[k].items()}
        prev = old.get(ref["id"], {})
        same = (prev.get("answer") == entry["answer"] and prev.get("sql_text") == sql
                and prev.get("accepted_answers") == entry.get("accepted_answers"))
        entry["approved"] = bool(prev.get("approved")) and same
        entry["reviewer_note"] = prev.get("reviewer_note", "")
        entry["sql_text"] = sql
        out.append(entry)
        print(ref["id"], json.dumps(entry["answer"], default=str),
              json.dumps(entry["likely_wrong_answers"], default=str))
    doc = {"note": "Stage 5 references. Set approved: true on each after review. No agent "
                   "arm runs until every question used in stage 6 is approved.",
           "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "questions": out}
    OUT.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100))


if __name__ == "__main__":
    main()
