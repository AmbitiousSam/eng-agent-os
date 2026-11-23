#!/usr/bin/env python3
"""measure.py — tokens, touches and files missed for one floor run.

Usage: measure.py <F1|F2|F3> <bare|eaos>

Reads the run's turn files from $FLOOR_ROOT/meta/<task>-<arm>/ (default ~/.eaos-floor), the
transcripts the host wrote for those sessions, and the reference file list from the holdout.
Prints JSON and saves it as measure.json in the same meta directory. Prints counts and file
paths only, never conversation content.
"""
import glob
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "eaos", "runtime"))
import eaos_ledger as L  # noqa: E402

OPEN_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit"}
SUMMED = L.FIELDS + ("responses", "total")


def tool_uses(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") if isinstance(d, dict) else None
            content = m.get("content") if isinstance(m, dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use" \
                        and isinstance(block.get("input"), dict):
                    yield block.get("name"), block["input"]


def unit_files(lead_transcripts):
    """One transcript per unit across all of a run's sessions, keyed by file name."""
    found = {}
    for t in lead_transcripts:
        pattern = os.path.join(L.units_dir(t), "**", "agent-*.jsonl")
        for p in sorted(glob.glob(pattern, recursive=True)):
            found.setdefault(os.path.basename(p), p)
    return [found[k] for k in sorted(found)]


def session_records(lead_transcripts):
    """(lead summary, unit summaries) for a run that may span several session files. A resumed
    session replays earlier history, so lead entries are merged and counted once per message id."""
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as merged:
        for t in lead_transcripts:
            with open(t, encoding="utf-8", errors="replace") as f:
                for line in f:
                    merged.write(line if line.endswith("\n") else line + "\n")
    try:
        lead = L.summarize(merged.name)
    finally:
        os.unlink(merged.name)
    units = [s for s in (L.summarize(p, unit=True) for p in unit_files(lead_transcripts)) if s]
    return lead, units


def repo_root(path):
    """Nearest ancestor directory holding a .git entry (file or directory), walking up from the
    file's directory, or from its nearest existing ancestor. None when there is none."""
    d = os.path.dirname(path)
    while d and not os.path.isdir(d) and d != os.path.dirname(d):
        d = os.path.dirname(d)
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def opened(transcripts, run_dir):
    """(paths named by a file tool, relative to the nearest git root, so a file in a worktree
    reads as the same file in the main copy; the list of shell commands)."""
    run_dir = os.path.realpath(run_dir)
    paths, commands = set(), []
    for t in transcripts:
        for name, inp in tool_uses(t):
            if name in OPEN_TOOLS:
                p = inp.get("file_path") or inp.get("notebook_path")
                if isinstance(p, str) and p:
                    ap = os.path.realpath(p if os.path.isabs(p) else os.path.join(run_dir, p))
                    root = repo_root(ap)
                    if root:
                        paths.add(os.path.relpath(ap, root))
            elif name == "Bash":
                commands.append(str(inp.get("command") or ""))
    return paths, commands


def suffixes(ref, least=3):
    parts = ref.split("/")
    return ["/".join(parts[i:]) for i in range(0, max(1, len(parts) - least + 1))]


def read_after_cd(ref, command):
    """One command that changes into the reference's directory (or a trailing part of it of at
    least two components) and names the file's own name as a whole token."""
    directory, _, base = ref.rpartition("/")
    parts = directory.split("/") if directory else []
    tails = ["/".join(parts[i:]) for i in range(0, len(parts) - 1)]
    if not base or not tails:
        return False
    named = re.search(r"(?:^|[\s'\"=(]|\./)" + re.escape(base) + r"(?![\w.\-])", command)
    if not named:
        return False
    for m in re.finditer(r"\bcd\s+(\S+)", command):
        target = m.group(1).strip("'\";&|").rstrip("/")
        if any(target == t or target.endswith("/" + t) for t in tails):
            return True
    return False


def missed(reference, paths, commands):
    """Reference files the run never opened by a file tool and never named in a shell command."""
    shell = "\n".join(commands)
    return [r for r in reference if r not in paths
            and not any(s in shell for s in suffixes(r))
            and not any(read_after_cd(r, c) for c in commands)]


def find_transcript(session):
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    hits = glob.glob(os.path.join(base, "projects", "*", session + ".jsonl"))
    return hits[0] if hits else None


def main(task, arm):
    root = os.environ.get("FLOOR_ROOT") or os.path.expanduser("~/.eaos-floor")
    hold = os.environ.get("FLOOR_HOLDOUT") or os.path.expanduser("~/.eaos-holdouts/floor")
    meta = os.path.join(root, "meta", f"{task}-{arm}")
    run_dir = os.path.join(root, "runs", f"{task}-{arm}")
    turns = sorted(glob.glob(os.path.join(meta, "turn-*.json")))
    with open(os.path.join(meta, "session"), encoding="utf-8") as f:
        sessions = [f.read().strip()]
    for t in turns:
        try:
            with open(t, encoding="utf-8") as f:
                sid = json.load(f).get("session_id")
        except (OSError, ValueError):
            sid = None
        if sid and sid not in sessions:
            sessions.append(sid)
    leads = [p for p in (find_transcript(s) for s in sessions) if p]
    if not leads:
        sys.exit(f"no transcript found for sessions {sessions}")
    lead, units = session_records(leads)
    if not lead:
        sys.exit("the run's transcript holds no model response")
    unit_sum = {k: sum(u[k] for u in units) for k in SUMMED}
    with open(os.path.join(hold, task, "reference-files.txt"), encoding="utf-8") as f:
        reference = [ln.strip() for ln in f if ln.strip()]
    paths, commands = opened(leads + unit_files(leads), run_dir)
    gone = missed(reference, paths, commands)
    failed = 0
    for t in turns:
        try:
            with open(t, encoding="utf-8") as f:
                failed += json.load(f).get("is_error") is True
        except (OSError, ValueError, AttributeError):
            pass
    out = {"task": task, "arm": arm, "sessions": sessions, "model": lead["model"],
           "touches": max(0, len(turns) - failed - 1), "failed_turns": failed,
           "lead": {k: lead[k] for k in SUMMED}, "units": unit_sum, "unit_count": len(units),
           "total_tokens": lead["total"] + unit_sum["total"],
           "ctx_start": lead["ctx_start"], "ctx_peak": lead["ctx_peak"],
           "reference_files": len(reference), "files_missed": gone}
    with open(os.path.join(meta, "measure.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=True)
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
