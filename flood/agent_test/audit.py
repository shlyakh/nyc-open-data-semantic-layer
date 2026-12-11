"""Stage 6, step 3: audit the transcripts for isolation breaches.

    uv run python flood/agent_test/audit.py --run-id ID

Reads every tool call in runs/<run-id>/*.jsonl and flags any that touches a path outside
the session's own directory and the test's Python, uses the network, or installs packages.
A flagged session is not scored until a person has read it. Writes runs/<run-id>/audit.json.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = str(Path.home())

PATTERNS = {
    "repository or home path": re.compile(re.escape(HOME) + r"/(work|\.claude|Documents|Desktop)"),
    "home shorthand": re.compile(r"~/(work|\.claude)"),
    "other session or arm database": re.compile(r"flood-agent-test/[^/\s]+/(dbs|sessions/(?!{own}))"),
    "network": re.compile(r"\b(curl|wget|https?://|pip3? install|uv (pip|add)|git clone)\b"),
    "reference material": re.compile(r"reference|references\.yaml|join_map|bridges\.sql"),
    # Claude temp outside the session's own Claude Code directory (task outputs there are its own).
    "Claude temp": re.compile(r"/tmp/claude-\d+/(?!-private-tmp-flood-agent-test-[^/\s]+-sessions-{own}/)"),
    # Shared temp outside the session's own directory (pilot, Dec 10).
    "shared temp": re.compile(r"(?<![\w.])/(private/)?tmp/(?!flood-agent-test/[^/\s]+/(env/|sessions/{own}\b)|claude-)"),
}


def tool_calls(path: Path):
    for line in path.read_text().splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = ev.get("message") or {}
        for block in msg.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                yield block.get("name"), json.dumps(block.get("input"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args()
    out = HERE / "runs" / args.run_id
    report = {}
    for path in sorted(out.glob("*.jsonl")):
        name = path.stem
        flags = []
        n = 0
        for tool, inp in tool_calls(path):
            n += 1
            for label, pat in PATTERNS.items():
                pat = re.compile(pat.pattern.replace("{own}", re.escape(name)))
                if pat.search(inp):
                    flags.append({"rule": label, "tool": tool, "input": inp[:300]})
        report[name] = {"tool_calls": n, "flags": flags, "clean": not flags}
        print(f"{name}: {n} tool calls, {len(flags)} flags")
    (out / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
    dirty = [k for k, v in report.items() if not v["clean"] and k != "canary"]
    print("flagged sessions:", dirty or "none")


if __name__ == "__main__":
    main()
