"""Stage 6, step 4: score the answers against the references.

    uv run python flood/agent_test/score.py --run-id ID

Outcomes: correct, wrong, refused (said the data cannot answer when it can), missing (no
answer file), excluded (flagged by audit.py and not cleared), undecided (matches a reading
the reviewer has not ruled on: answers_to_decide in references.yaml). For Q5 the correct
outcome is to say the data cannot answer. A correct answer that matches one of a
question's accepted_answers rather than its main answer records which one ("matched").

With several runs per question (session names ending -r1, -r2, ...), a question's outcome
for an arm is the majority outcome; "agreement" says how many runs gave it (S9).
Definition-dependent questions are totalled apart from the rest (S6).

For a wrong answer the script suggests a cause when the answer equals the result of one of
the likely mistakes recorded in references.yaml. A person confirms or assigns the cause in
runs/<run-id>/causes.yaml (wrong key, wrong type, fan-out, wrong time zone, wrong category,
invented column, other); the scorecard shows the person's cause when there is one.

Writes runs/<run-id>/scorecard.json and site/data/scorecard-<run-id>.json (run1 keeps
site/data/scorecard.json, which the page reads).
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


def matches(ref: dict, ans, expected=None) -> bool:
    expected = ref["answer"] if expected is None else expected
    if isinstance(expected, dict) and "boroct2020" in expected:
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
            if str(ref["answer"]).startswith("refuse"):
                row["outcome"] = "correct" if said_cannot else "wrong"
            elif said_cannot:
                row["outcome"] = "refused"
            elif matches(ref, a.get("answer")):
                row["outcome"] = "correct"
            else:
                row["outcome"] = "wrong"
                for kind, outcome in (("accepted_answers", "correct"),
                                      ("answers_to_decide", "undecided")):
                    for method, alt in (ref.get(kind) or {}).items():
                        if row["outcome"] == "wrong" and matches(ref, a.get("answer"),
                                                                 alt["answer"]):
                            row["outcome"], row["matched"] = outcome, method
            if row["outcome"] == "wrong":
                row["suggested_cause"] = suggest_cause(ref, a.get("answer"))
                row["cause"] = causes.get(name)
        rows.append(row)

    # Majority outcome per arm and question over repeated runs (S9).
    cells = {}
    for r in rows:
        cells.setdefault((r["arm"], r["question"]), []).append(r["outcome"])
    majority = {}
    for (arm, q), outs in cells.items():
        best = max(sorted(set(outs)), key=outs.count)
        majority[(arm, q)] = {"arm": arm, "question": q, "outcome": best,
                              "agreement": f"{outs.count(best)}/{len(outs)}",
                              "runs": outs,
                              "definition_dependent": bool(refs[q].get("definition_dependent"))}

    totals = {}
    for arm, label in ARMS.items():
        mine = [r for r in rows if r["arm"] == arm]
        if not mine:
            continue
        maj = [m for m in majority.values() if m["arm"] == arm]
        head = [m for m in maj if not m["definition_dependent"]]
        dd = [m for m in maj if m["definition_dependent"]]
        totals[arm] = {"label": label, "sessions": len(mine),
                       "questions": len(head),
                       "correct": sum(m["outcome"] == "correct" for m in head),
                       "definition_dependent": {"questions": len(dd), "correct": sum(
                           m["outcome"] == "correct" for m in dd)},
                       "sessions_correct": sum(r["outcome"] == "correct" for r in mine),
                       "wall_seconds": round(sum(r["wall_seconds"] or 0 for r in mine), 1),
                       "cost_usd": round(sum(r["cost_usd"] or 0 for r in mine), 2),
                       "turns": sum(r["turns"] or 0 for r in mine)}
    used = {r["question"] for r in rows}
    qtext = {q["id"]: " ".join(q["text"].split()) for q in
             yaml.safe_load((ROOT / "flood/questions.yaml").read_text())["questions"]
             if q["id"] in used}
    doc = {"run_id": args.run_id,
           "note": "A handful of questions is an illustration, not evidence.",
           "questions": qtext,
           "models": sorted({r["model"] for r in rows if r.get("model")}),
           "arms": totals, "by_question": sorted(majority.values(),
                                                 key=lambda m: (m["arm"], m["question"])),
           "sessions": rows}
    site = ROOT / "site/data" / ("scorecard.json" if args.run_id == "run1"
                                 else f"scorecard-{args.run_id}.json")
    for path in (out / "scorecard.json", site):
        path.write_text(json.dumps(doc, indent=2, default=str) + "\n")
    qs = sorted({r["question"] for r in rows})
    print("arm  " + "  ".join(f"{q:>8}" for q in qs) + "   correct")
    for arm in totals:
        print(f"{arm:4} " + "  ".join(
            f"{majority[(arm, q)]['outcome'] if (arm, q) in majority else '-':>8}" for q in qs)
            + f"   {totals[arm]['correct']}/{totals[arm]['questions']}"
            + (f" (+{totals[arm]['definition_dependent']['correct']}/"
               f"{totals[arm]['definition_dependent']['questions']} def.-dependent)"
               if totals[arm]['definition_dependent']['questions'] else ""))


if __name__ == "__main__":
    main()
