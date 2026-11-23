#!/usr/bin/env python3
"""Read the two probe sessions and print one line per host fact.

Usage: host_probe_report.py <probe-dir> <session-1> <session-2>
Prints token counts, model ids, tool names and the probe's own fixed words. No other content.
"""
import glob
import json
import os
import subprocess
import sys


def entries(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                yield d


def transcript(session):
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    hits = glob.glob(os.path.join(base, "projects", "*", session + ".jsonl"))
    return hits[0] if hits else None


def first_context(path):
    for d in entries(path):
        m = d.get("message") if isinstance(d.get("message"), dict) else None
        if d.get("type") == "assistant" and m and isinstance(m.get("usage"), dict):
            u = m["usage"]
            n = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) \
                + (u.get("cache_creation_input_tokens") or 0)
            if n:
                return n, m.get("model")
    return 0, None


def result_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return str(json.load(f).get("result", ""))
    except (OSError, ValueError):
        return ""


def main(probe_dir, sid1, sid2):
    t1 = transcript(sid1)
    if not t1:
        sys.exit(f"no transcript for session {sid1}: the headless run did not start")
    lead_ctx, lead_model = first_context(t1)
    unit_files = sorted(glob.glob(os.path.join(os.path.splitext(t1)[0], "**", "agent-*.jsonl"),
                                  recursive=True))
    units = []
    for p in unit_files:
        meta = {}
        try:
            with open(p[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        ctx, model = first_context(p)
        units.append({"path": os.path.relpath(p, os.path.dirname(t1)), "depth": meta.get("spawnDepth"),
                      "type": meta.get("agentType"), "model": model, "ctx_start": ctx})
    tools, agent_result_keys = set(), set()
    for d in entries(t1):
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        for block in m.get("content") if isinstance(m.get("content"), list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools.add(block.get("name"))
        r = d.get("toolUseResult")
        if isinstance(r, dict) and "agentId" in r:
            agent_result_keys |= set(r)
    status = subprocess.run([sys.executable, os.path.expanduser("~/.claude/eaos/bin/eaos"), "status"],
                            cwd=probe_dir, capture_output=True, text=True).stdout
    spawns = next((ln for ln in status.splitlines() if ln.startswith("Spawns:")), "Spawns: (no task)")
    out1 = result_text(os.path.join(probe_dir, "turn1.json"))
    out2 = result_text(os.path.join(probe_dir, "turn2.json"))
    t2 = transcript(sid2)
    expanded = bool(t2) and any(
        "# EAOS" in json.dumps((d.get("message") or {}).get("content", ""))
        for d in entries(t2) if d.get("type") == "user")

    print(f"P1 nested spawn       : units={len(units)} depths={[u['depth'] for u in units]} "
          f"-> {'YES' if any((u['depth'] or 0) >= 2 for u in units) or len(units) >= 2 else 'NO'}")
    print(f"P2 hooks inside units : {spawns}  (2 = hooks fire for the nested spawn, 1 = only the main chat's)")
    print(f"P3 per-spawn model    : lead={lead_model} units={[u['model'] for u in units]}")
    print(f"P4 continue a unit    : SendMessage used={'SendMessage' in tools}; "
          f"FOLLOWUP line={[ln for ln in out1.splitlines() if ln.startswith('FOLLOWUP=')]}")
    print(f"P5 starting context   : lead={lead_ctx} units={[u['ctx_start'] for u in units]}")
    print(f"P6 Agent result fields: {sorted(agent_result_keys)}")
    print(f"P7 slash command in -p: front door expanded={expanded}")
    try:
        with open(os.path.join(probe_dir, "turn2.json"), encoding="utf-8") as f:
            resumed_sid = json.load(f).get("session_id")
    except (OSError, ValueError):
        resumed_sid = None
    print(f"P8 resume in -p       : second turn repeated the first answer's last line DONE={'DONE' in out2}; "
          f"kept the session id={resumed_sid == sid1}")
    print(f"unit transcript paths : {[u['path'] for u in units]}")
    print(f"result.json keys      : {sorted(json.load(open(os.path.join(probe_dir, 'turn1.json'))).keys())}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
