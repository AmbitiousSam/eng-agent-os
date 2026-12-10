#!/usr/bin/env python3
"""eaos_line: the line around a session. What goes out (ship: branch name, commit message, PR
text, the push grant) and what comes in (the queue; added by a later task). Pure: no .eaos, no
git, no printing. The runtime owns state, locks, git and words. stdlib only."""
import json
import os
import re

GRANT_FILE = "eaos.ship.json"     # {"allow": ["push", "pr"]}, read from the remote's default branch
SHIP_ACTIONS = ("push", "pr")
# The lean start of the Claude Code CLI: five tools, no MCP servers (lab/floor/run.sh, FLOOR_LEAN=1).
LEAN = ["--tools", "Task,Bash,Read,Edit,Write", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}']
STATUSES = ("queued", "running", "waiting", "done", "failed", "dropped")
_NOT_OWN = re.compile(r"^(CHK-1|P-\d+|R-B-\d+)$")


def slug(title, n=40):
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return s[:n].rstrip("-") or "work"


def branch_name(task_id, title):
    return "eaos/%s-%s" % (task_id, slug(title))


def ship_allowed(text):
    """-> (set of actions the grant file allows, code or None). text: the file as it is on the
    remote's default branch, or None when it is not there. Codes: absent, not-json, no-list,
    bad-list. "pr" needs a pushed branch, so it carries "push"."""
    if text is None:
        return set(), "absent"
    try:
        data = json.loads(text)
    except ValueError:
        return set(), "not-json"
    v = data.get("allow") if isinstance(data, dict) else None
    if v is None:
        return set(), "no-list"
    if not isinstance(v, list) or any(x not in SHIP_ACTIONS for x in v):
        return set(), "bad-list"
    return set(v) | ({"push"} if "pr" in v else set()), None


def parse_symref(text):
    """`git ls-remote --symref origin HEAD` -> (default branch, its commit), or (None, None)
    when either is missing. Never a guess: no "main" by default."""
    branch = sha = None
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "ref:" and parts[2] == "HEAD" and parts[1].startswith("refs/heads/"):
            branch = parts[1][len("refs/heads/"):]
        elif len(parts) == 2 and parts[1] == "HEAD" and re.fullmatch(r"[0-9a-f]{40,64}", parts[0]):
            sha = parts[0]
    return (branch, sha) if branch and sha else (None, None)


def _own(state):
    crit = state.get("criteria") or {}
    ids = [c for c in state.get("criteria_ids") or [] if not _NOT_OWN.match(c)]
    return ids or [c for c in crit if not _NOT_OWN.match(c)]      # a goal: its A-n and D-n


def _line(state, c):
    v = (state.get("criteria") or {}).get(c) or {}
    return (state.get("criteria_text") or {}).get(c) or c, v.get("verdict", "no verdict"), v.get("evidence")


def commit_message(state, verdict):
    subject = " ".join(str(state.get("title") or state["id"]).split())[:72]
    body = ["- %s [%s]" % _line(state, c)[:2] for c in _own(state)]
    return "\n".join([subject, ""] + body + ["", "EAOS-Task: %s (%s)" % (state["id"], verdict)])


def joint_message(pairs):
    """One commit for tasks that changed the same files: [(state, verdict)] -> the message, naming
    every task. With one task it is commit_message."""
    if len(pairs) == 1:
        return commit_message(*pairs[0])
    subject = "; ".join(" ".join(str(s.get("title") or s["id"]).split()) for s, _v in pairs)[:72]
    body = []
    for s, _v in pairs:
        body += ["%s:" % s["id"]] + ["- %s [%s]" % _line(s, c)[:2] for c in _own(s)]
    return "\n".join([subject, ""] + body + [""] + ["EAOS-Task: %s (%s)" % (s["id"], v) for s, v in pairs])


def units(changed):
    """Tasks that changed a file in common ship as one: {task: [paths]} -> lists of tasks, each in
    the order given, the lists in the order of their first task. A task alone is a list of one."""
    order = list(changed)
    head = {t: t for t in order}

    def top(t):
        while head[t] != t:
            t = head[t]
        return t
    first = {}
    for t in order:
        for p in changed[t] or ():
            if p in first:
                a, b = top(first[p]), top(t)
                if a != b:
                    head[max(a, b, key=order.index)] = min(a, b, key=order.index)
            else:
                first[p] = t
    out = {}
    for t in order:
        out.setdefault(top(t), []).append(t)
    return sorted(out.values(), key=lambda u: order.index(u[0]))


def pr_body(state, verdict, asked, closing, checks, files, items=()):
    """asked: the asker's words (lines); closing: the report's closing lines; checks: check
    records; items: rows of a goal as (task, title, verdict, serves)."""
    crit = state.get("criteria") or {}
    out = list(asked[:1]) + ["", "## What you get"]
    for c in _own(state):
        text, v, ev = _line(state, c)
        out.append("- %s: **%s**%s" % (text, v, " (%s)" % " ".join(str(ev).split())[:300] if ev else ""))
    manual = [c for c, v in crit.items() if (v or {}).get("verdict") == "manual_confirmation_required"]
    if manual:
        out += ["", "## Needs a person before merge"]
        out += ["- %s: %s" % (c, crit[c].get("evidence")) for c in manual]
    if items:
        out += ["", "## Items"] + ["- %s %s [%s]%s" % (t, ti, v, "" if sv is None else " serves %s" % (", ".join(sv) or "-"))
                                   for t, ti, v, sv in items]
    out += ["", "## Checked"]
    chk = crit.get("CHK-1")
    goal = state.get("goal")
    if isinstance(goal, dict):      # a goal's acceptance lines are graded by a clean-context checker (goal accept)
        graded = [(crit.get(x) or {}).get("verdict") or "no verdict"
                  for x in list(goal.get("acceptance") or []) + list(goal.get("decisions") or [])]
        tally = {}
        for v in graded:
            tally[v] = tally.get(v, 0) + 1
        out.append("- acceptance graded by a clean-context checker (`goal accept`), by execution against the whole"
                   + (": " + ", ".join("%d %s" % (n, v) for v, n in sorted(tally.items())) if tally else ""))
    else:
        out.append("- clean-context checker: %s" % chk.get("verdict") if chk else
                   "- no checker ran on this change (under the repository's limits); the maker proved the criteria")
    out += ["- `%s`: exit %s" % (c.get("cmd"), c.get("exit")) for c in checks]
    out += ["", "## Changed (%d files)" % len(files)] + ["- %s" % f for f in files[:60]]
    if len(files) > 60:
        out.append("- and %d more" % (len(files) - 60))
    return "\n".join(out + ["", "---"] + list(closing) + ["EAOS %s, closed %s." % (state["id"], verdict)]) + "\n"


# ---------- the queue

def queue_dir(eaos_dir):
    return os.path.join(eaos_dir, "queue")


def entries(qdir):
    """Every ask, oldest first, read from disk. A file that cannot be read is an ask that failed:
    it is listed, never skipped."""
    out = []
    for name in sorted(os.listdir(qdir)) if os.path.isdir(qdir) else []:
        if not re.match(r"^Q-\d+\.json$", name):
            continue
        try:
            with open(os.path.join(qdir, name), encoding="utf-8") as f:
                e = json.load(f)
            if not isinstance(e, dict):
                raise ValueError(name)
        except (OSError, ValueError):
            e = {"status": "failed", "note": "its file could not be read", "ask": "",
                 "unreadable": os.path.join(qdir, name)}      # a stand-in: never written back over the file
        e["id"] = name[:-5]
        out.append(e)
    return sorted(out, key=lambda e: int(e["id"][2:]))


def next_id(qdir):
    return "Q-%03d" % (max([int(e["id"][2:]) for e in entries(qdir)] or [0]) + 1)


def host_argv(host, prompt, sid, resume, model=None, permission_mode=None, lean=True):
    """The command line of one headless session. A permission mode is passed only when the
    person typed one: EAOS never chooses how much a session may do without asking."""
    argv = [host, "-p", prompt, "--resume" if resume else "--session-id", sid, "--output-format", "json"]
    if model:
        argv += ["--model", model]
    if permission_mode:
        argv += ["--permission-mode", permission_mode]
    return argv + (LEAN if lean else [])


def read_turn(path):
    """The host's result object, or None when the file holds none ("could not look")."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and "is_error" in d else None


def turn_problem(turn, rc, minutes):
    """-> (kind, note) for a turn that did not end as a turn, else None. kind: failed | permission."""
    if turn is None and rc is None:
        return "failed", "no result after %g minutes; the session was stopped" % minutes
    if turn is None:
        return "failed", "the host printed no result (exit %s)" % rc
    if turn.get("is_error") is True:
        return "failed", "the host reported %s (api status %s)" % (turn.get("subtype"), turn.get("api_error_status"))
    denied = turn.get("permission_denials") or []
    if denied:
        names = ", ".join(str(d.get("tool_name") or "?") if isinstance(d, dict) else "?" for d in denied[:8])
        return "permission", "the host refused %d tool call(s) for permission: %s" % (len(denied), names)
    return None
