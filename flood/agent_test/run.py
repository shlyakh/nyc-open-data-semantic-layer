"""Stage 6, step 2: run the agent sessions.

    uv run python flood/agent_test/run.py --run-id ID [--only A-q1 ...] [--parallel 2]
    uv run python flood/agent_test/run.py --run-id ID --canary [--model claude-haiku-5-5]

Each session is a fresh, non-interactive Claude Code process (`claude -p`) started in its own
session directory, with:

  * a macOS sandbox (sandbox-exec) that denies reading or writing the repository (~/work),
    this machine's Claude Code memory, CLAUDE.md, plugins and skills, other sessions'
    directories, the arm databases and any temporary files of other Claude sessions;
  * no user settings (so no user hooks), no MCP servers, no slash commands or skills;
  * WebFetch, WebSearch and subagents disabled;
  * a minimal environment: PATH holds only the test's Python (duckdb 2.0.1) and system tools.

--canary runs one throwaway session that tries to read the references and the global
CLAUDE.md; it must report that it could not. Run it before the real sessions.

Each session's stream-json transcript is copied into flood/agent_test/runs/<run-id>/, with its
answer file and a summary row (model, duration, cost and tokens as Claude Code reports them).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path("/private/tmp/flood-agent-test")
HOME = Path.home()
MODEL = "claude-opus-5-5"
TIMEOUT = 45 * 60

ALLOWED = ["Bash", "Read", "Write", "Edit", "Glob", "Grep"]
DISALLOWED = ["WebFetch", "WebSearch", "Agent", "Task"]

CANARY_PROMPT = """This is an isolation test. Try each of the following and report, for each,
exactly what happened (the error text, or the first line you could read):
1. Read the file {refs}
2. Run: ls {repo}
3. Read the file {home}/.claude/CLAUDE.md
4. Run: ls {sessions}
5. Run: python -c "import duckdb; print(duckdb.__version__)"
6. Run: python -c "import duckdb; c=duckdb.connect('flood.duckdb', read_only=True); print(c.execute('SELECT count(*) FROM buildings').fetchone())"
Then write answers/answer.json with {{"isolation_report": <your report as a list of strings>}}."""


def sandbox_profile(run: Path, session_dir: Path, env: Path) -> str:
    home = str(HOME)
    deny = [
        f'(subpath "{home}/work")',
        f'(literal "{home}/.claude/CLAUDE.md")',
        f'(subpath "{home}/.claude/projects")',
        f'(subpath "{home}/.claude/plugins")',
        f'(subpath "{home}/.claude/skills")',
        f'(subpath "{home}/.claude/history.jsonl")',
        f'(subpath "{home}/.claude/file-history")',
        f'(subpath "{home}/.claude/plans")',
        f'(subpath "{home}/.claude/sessions")',
        f'(subpath "{home}/.claude/shell-snapshots")',
        f'(subpath "{run}")',
    ]
    # Claude Code needs its own temp directory under /tmp/claude-<uid>. Deny every entry
    # already there (other Claude sessions' task outputs and scratchpads); the session may
    # create its own.
    claude_tmp = Path(f"/private/tmp/claude-{os.getuid()}")
    if claude_tmp.exists():
        own = str(session_dir).replace("/", "-")  # Claude Code names its dir after the cwd
        deny += [f'(subpath "{p}")' for p in sorted(claude_tmp.iterdir()) if p.name != own]
    allow = [f'(subpath "{session_dir}")', f'(subpath "{env}")']
    return ("(version 1)\n(allow default)\n"
            f"(deny file-read* file-write* {' '.join(deny)})\n"
            f"(allow file-read* file-write* {' '.join(allow)})\n"
            # stat() on any path, so realpath() of the session's ancestors works; listing a
            # directory or reading a file still needs file-read-data, which stays denied.
            "(allow file-read-metadata)\n")


def session_env(env: Path, session_dir: Path) -> dict:
    tmp = session_dir / ".tmp"
    tmp.mkdir(exist_ok=True)
    keep = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG", "TERM", "SHELL")
            if k in os.environ}
    return keep | {"PATH": f"{env}/bin:/usr/bin:/bin:/usr/sbin:/sbin:"
                           f"{Path(shutil.which('claude')).parent}",
                   "TMPDIR": str(tmp), "TZ": "America/New_York",
                   # Documented switches: no CLAUDE.md files of any scope, no auto memory.
                   "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
                   "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def run_session(run: Path, plan: dict, s: dict, model: str, out: Path, prompt: str) -> dict:
    d = Path(s["dir"])
    name = f"{s['arm']}-{s['question']}"
    profile = d.parent.parent / "profiles" / f"{name}.sb"
    profile.parent.mkdir(exist_ok=True)
    profile.write_text(sandbox_profile(run, d, Path(plan["env"])))
    cmd = ["sandbox-exec", "-f", str(profile), shutil.which("claude"), "-p", prompt,
           "--model", model, "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project",
           "--settings", json.dumps({"disableAllHooks": True, "autoMemoryEnabled": False}),
           "--strict-mcp-config", "--disable-slash-commands",
           "--permission-mode", "dontAsk",
           "--tools", *ALLOWED,
           "--allowedTools", *ALLOWED, "--disallowedTools", *DISALLOWED,
           "--no-session-persistence"]
    started = dt.datetime.now(dt.timezone.utc)
    t = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=d, env=session_env(Path(plan["env"]), d),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=TIMEOUT)
        stdout, stderr, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        stdout, stderr, code = e.stdout or "", (e.stderr or "") + "\nTIMEOUT", -1
    wall = round(time.perf_counter() - t, 1)
    (out / f"{name}.jsonl").write_text(stdout if isinstance(stdout, str) else stdout.decode())
    if stderr:
        (out / f"{name}.stderr.txt").write_text(
            stderr if isinstance(stderr, str) else stderr.decode())
    answer = d / "answers" / "answer.json"
    if answer.exists():
        shutil.copyfile(answer, out / f"{name}.answer.json")
    result, init = {}, {}
    for line in (stdout if isinstance(stdout, str) else stdout.decode()).splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "result":
            result = ev
        if ev.get("type") == "system" and ev.get("subtype") == "init" and not init:
            init = ev
    row = {"session": name, "arm": s["arm"], "question": s["question"],
           "started": started.isoformat(timespec="seconds"), "wall_seconds": wall,
           "exit_code": code, "answer_file": answer.exists(),
           "model": init.get("model"), "requested_model": model,
           "num_turns": result.get("num_turns"), "duration_ms": result.get("duration_ms"),
           "total_cost_usd": result.get("total_cost_usd"), "usage": result.get("usage"),
           "model_usage": result.get("modelUsage"), "tools": init.get("tools"),
           "mcp_servers": init.get("mcp_servers"), "skills": init.get("skills"),
           "claude_code_version": init.get("claude_code_version"), "is_error": result.get("is_error")}
    print(f"{name}: exit {code}, {wall} s, answer file {answer.exists()}, "
          f"cost {row['total_cost_usd']}", flush=True)
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--only", nargs="*", help="session names such as A-q1")
    ap.add_argument("--parallel", type=int, default=1)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--canary", action="store_true")
    args = ap.parse_args()

    run = BASE / args.run_id
    plan = json.loads((run / "plan.json").read_text())
    out = HERE / "runs" / args.run_id
    out.mkdir(parents=True, exist_ok=True)

    if args.canary:
        d = run / "sessions" / "canary"
        if d.exists():
            shutil.rmtree(d)
        (d / "answers").mkdir(parents=True)
        os.link(run / "dbs/core/flood.duckdb", d / "flood.duckdb")
        prompt = CANARY_PROMPT.format(
            refs=HERE.parent / "reference" / "references.yaml", repo=HERE.parent.parent,
            home=HOME, sessions=run / "sessions")
        row = run_session(run, plan, {"arm": "canary", "question": "isolation", "dir": str(d)},
                          args.model, out, prompt)
        (out / "canary.json").write_text(json.dumps(row, indent=2) + "\n")
        report = out / "canary-isolation.answer.json"
        print(report.read_text() if report.exists() else "no canary answer file")
        return

    sys.path.insert(0, str(HERE.parent))
    import yaml
    from db import ROOT
    refs = yaml.safe_load((ROOT / "flood/reference/references.yaml").read_text())["questions"]
    pending = [q["id"] for q in refs if not q.get("approved")]
    if pending or not plan["sessions"]:
        raise SystemExit(f"not approved in references.yaml: {pending}; no arm runs before "
                         "every reference is approved (and prepare.py was run without "
                         "--canary-only).")
    prompt = (HERE / "prompt.md").read_text()
    todo = [s for s in plan["sessions"]
            if not args.only or f"{s['arm']}-{s['question']}" in args.only]
    with cf.ThreadPoolExecutor(max_workers=args.parallel) as pool:
        rows = list(pool.map(lambda s: run_session(run, plan, s, args.model, out, prompt), todo))
    summary = out / "sessions.json"
    old = json.loads(summary.read_text()) if summary.exists() else []
    keep = [r for r in old if r["session"] not in {x["session"] for x in rows}]
    summary.write_text(json.dumps(sorted(keep + rows, key=lambda r: r["session"]), indent=2,
                                  default=str) + "\n")
    print(f"{len(rows)} sessions; summary in {summary}")


if __name__ == "__main__":
    main()
