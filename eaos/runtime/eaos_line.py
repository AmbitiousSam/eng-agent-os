#!/usr/bin/env python3
"""eaos_line: the line around a session. What goes out (ship: branch name, commit message, PR
text, the push grant) and what comes in (the queue; added by a later task). Pure: no .eaos, no
git, no printing. The runtime owns state, locks, git and words. stdlib only."""
import json
import re

GRANT_FILE = "eaos.ship.json"     # {"allow": ["push", "pr"]}, read from the remote's default branch
SHIP_ACTIONS = ("push", "pr")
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
        out += ["", "## Items"] + ["- %s %s [%s] serves %s" % (t, ti, v, ", ".join(sv) or "-")
                                   for t, ti, v, sv in items]
    out += ["", "## Checked"]
    chk = crit.get("CHK-1")
    out.append("- clean-context checker: %s" % chk.get("verdict") if chk else
               "- no checker ran on this change (under the repository's limits); the maker proved the criteria")
    out += ["- `%s`: exit %s" % (c.get("cmd"), c.get("exit")) for c in checks]
    out += ["", "## Changed (%d files)" % len(files)] + ["- %s" % f for f in files[:60]]
    if len(files) > 60:
        out.append("- and %d more" % (len(files) - 60))
    return "\n".join(out + ["", "---"] + list(closing) + ["EAOS %s, closed %s." % (state["id"], verdict)]) + "\n"
