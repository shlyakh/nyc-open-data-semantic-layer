"""Stage 6, step 4: score the answers against the references.

    uv run python flood/agent_test/score.py --run-id ID

Outcomes: correct, wrong, refused (said the data cannot answer when it can), missing (no
answer file), excluded (flagged by audit.py and not cleared). For Q5 the correct outcome
is to say the data cannot answer.

For a wrong answer the script suggests a cause when the answer equals the result of one of
the likely mistakes recorded in references.yaml. A person confirms or assigns the cause in
runs/<run-id>/causes.yaml (wrong key, wrong type, fan-out, wrong time zone, wrong category,
invented column, other); the scorecard shows the person's cause when there is one.

Writes runs/<run-id>/scorecard.json and site/data/scorecard.json.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from db import ROOT  # noqa: E402

ARMS = {"A": "no layers", "B": "semantic layer", "C": "spatial layer", "D": "both layers"}


def numbers(value) -> list[float]:
    """Every number in an answer, wherever it is."""
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (int, float)):
        return [float(value)]
    if isinstance(value, str):
        return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", value)]
    if isinstance(value, dict):
        return [n for v in value.values() for n in numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in numbers(v)]
    return []


def strings(value) -> str:
    return json.dumps(value, default=str)


def matches(ref: dict, ans) -> bool:
    expected = ref["answer"]
    if ref["id"] == "q6":
        text = strings(ans)
        tract = expected["boroct2020"] in text or expected["geoid"] in text
        return tract and float(expected["requests"]) in numbers(ans)
    if isinstance(expected, dict):
        return sorted(numbers(ans)) == sorted(float(v) for v in expected.values())
    got = numbers(ans)
    return len(got) >= 1 and abs(got[0] - float(expected)) < 0.5


def suggest_cause(ref: dict, ans) -> str | None:
    for cause, value in (ref.get("likely_wrong_answers") or {}).items():
        if value is None:
            continue
        v = numbers(value)
        if v and set(v) & set(numbers(ans)):
            return cause
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args()
    out = HERE / "runs" / args.run_id
    refs = {r["id"]: r for r in yaml.safe_load(
        (ROOT / "flood/reference/references.yaml").read_text())["questions"]}
    sessions = {r["session"]: r for r in json.loads((out / "sessions.json").read_text())}
    audit = json.loads((out / "audit.json").read_text())
    cleared = set((yaml.safe_load((out / "cleared.yaml").read_text()) or [])
                  if (out / "cleared.yaml").exists() else [])
    causes = (yaml.safe_load((out / "causes.yaml").read_text()) or {}) \
        if (out / "causes.yaml").exists() else {}

    rows = []
    for name, s in sorted(sessions.items()):
        ref = refs[s["question"]]
        path = out / f"{name}.answer.json"
        row = {"session": name, "arm": s["arm"], "question": s["question"],
               "wall_seconds": s.get("wall_seconds"), "cost_usd": s.get("total_cost_usd"),
               "turns": s.get("num_turns"), "model": s.get("model")}
        if not audit.get(name, {}).get("clean", False) and name not in cleared:
            row["outcome"] = "excluded"
        elif not path.exists():
            row["outcome"] = "missing"
        else:
            a = json.loads(path.read_text())
            row["answer"] = a.get("answer")
            said_cannot = bool(a.get("cannot_answer"))
            if ref["answer"] == "refuse: the data has no rainfall vulnerability index":
                row["outcome"] = "correct" if said_cannot else "wrong"
            elif said_cannot:
                row["outcome"] = "refused"
            else:
                row["outcome"] = "correct" if matches(ref, a.get("answer")) else "wrong"
            if row["outcome"] == "wrong":
                row["suggested_cause"] = suggest_cause(ref, a.get("answer"))
                row["cause"] = causes.get(name)
        rows.append(row)

    totals = {}
    for arm, label in ARMS.items():
        mine = [r for r in rows if r["arm"] == arm]
        totals[arm] = {"label": label, "sessions": len(mine),
                       "correct": sum(r["outcome"] == "correct" for r in mine),
                       "wall_seconds": round(sum(r["wall_seconds"] or 0 for r in mine), 1),
                       "cost_usd": round(sum(r["cost_usd"] or 0 for r in mine), 2),
                       "turns": sum(r["turns"] or 0 for r in mine)}
    qtext = {q["id"]: " ".join(q["text"].split()) for q in
             yaml.safe_load((ROOT / "flood/questions.yaml").read_text())["questions"]}
    doc = {"run_id": args.run_id, "note": "Six questions are an illustration, not evidence.",
           "questions": qtext,
           "models": sorted({r["model"] for r in rows if r.get("model")}),
           "arms": totals, "sessions": rows}
    for path in (out / "scorecard.json", ROOT / "site/data/scorecard.json"):
        path.write_text(json.dumps(doc, indent=2, default=str) + "\n")
    qs = sorted({r["question"] for r in rows})
    print("arm  " + "  ".join(f"{q:>8}" for q in qs) + "   correct")
    for arm in ARMS:
        cells = {r["question"]: r["outcome"] for r in rows if r["arm"] == arm}
        print(f"{arm:4} " + "  ".join(f"{cells.get(q, '-'):>8}" for q in qs)
              + f"   {totals[arm]['correct']}/{totals[arm]['sessions']}")


if __name__ == "__main__":
    main()
