#!/usr/bin/env python3
"""eaos_rules — the per-repository rules file and the rules learned from corrections.

Two files, one format: `eaos.rules.json` at the repository root (committed with the code) and
`~/.eaos/rules.json` for the user's rules across repositories. This module reads, validates,
drafts and writes them, applies the five rule forms to a change, and decides whether the
independent checker must run. It touches no git and no EAOS state: callers hand it paths, added
lines and commit lists. stdlib only; must run on Python 3.9.

Rule forms, strongest first. A lesson takes the strongest form that fits:
  together  changing `scope` means `with` must change too      script, on the changed file list
  forbid    `pattern` must not appear on an added line          script, on added lines
  require   `cmd` must run when `scope` changes                 script, by running it
  check     `text` is an instruction for the checker            the checker, when in scope
  note      `text` is shown before work starts                  nobody
"""
import fnmatch
import json
import os
import re

REPO_FILE = "eaos.rules.json"
FORMS = ("together", "forbid", "require", "check", "note")
BLOCKING = ("together", "forbid")
DEFAULT_LIMITS = {"files": 3, "lines": 150}
TOO_BROAD = 20            # a new forbid pattern already matching more places than this is a note
WAIVE_FLAG = 2            # waivers after which a rule is put to the human
CRITICAL_NAMES = re.compile(r"^(auth|authn|authz|payments?|billing|migrations?|secrets?|credentials?)$", re.I)
_GENERIC = re.compile(r"^(\*\*/)?\*(\.[A-Za-z0-9]+)?$|^\*\*$")


def empty():
    return {"version": 1, "checks": [], "critical": [], "checker_when": dict(DEFAULT_LIMITS),
            "rules": [], "off": []}


def user_path():
    return os.path.join(os.path.expanduser(os.environ.get("EAOS_USER_HOME") or "~/.eaos"), "rules.json")


def load(path):
    """-> (data, error). A missing file is an empty rules file; a broken one is an error that
    names the line, never a silent "no rules"."""
    if not os.path.isfile(path):
        return empty(), None
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except ValueError as e:
        return None, f"{path}: not valid JSON ({e})"
    except OSError as e:
        return None, f"{path}: unreadable ({e})"
    if not isinstance(raw, dict):
        return None, f"{path}: the top level must be an object"
    data = empty()
    for key in ("checks", "critical", "rules", "off"):
        if isinstance(raw.get(key), list):
            data[key] = [x for x in raw[key] if isinstance(x, (dict, str))]
    if isinstance(raw.get("checker_when"), dict):
        for k in DEFAULT_LIMITS:
            v = raw["checker_when"].get(k)
            if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                data["checker_when"][k] = v
    data["rules"] = [r for r in data["rules"] if isinstance(r, dict) and r.get("form") in FORMS
                     and isinstance(r.get("id"), str)]
    data["checks"] = [c for c in data["checks"] if isinstance(c, dict) and isinstance(c.get("cmd"), str)]
    data["critical"] = [c for c in data["critical"] if isinstance(c, dict)]
    data["off"] = [x for x in data["off"] if isinstance(x, str)]
    return data, None


def save(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=False)
        f.write("\n")
    os.replace(tmp, path)


def path_match(path, pattern):
    """Glob match that also lets a bare name or a partial path stand for a file anywhere:
    `billing-webhook.ts` and `lib/billing-webhook.ts` both match `src/lib/billing-webhook.ts`."""
    if not isinstance(path, str) or not isinstance(pattern, str) or not pattern:
        return False
    if fnmatch.fnmatch(path, pattern):
        return True
    if pattern.startswith("**/") and fnmatch.fnmatch(path, pattern[3:]):
        return True
    if "/" not in pattern:
        return fnmatch.fnmatch(os.path.basename(path), pattern)
    return fnmatch.fnmatch(path, "*/" + pattern)


def _list(v):
    return [x for x in v if isinstance(x, str) and x] if isinstance(v, list) else []


def in_scope(rule, paths):
    scope = _list(rule.get("scope"))
    return any(path_match(p, s) for p in paths for s in scope)


def active_rules(repo, user):
    """Repository rules, then the user's rules that the repository has not switched off."""
    off = set((repo or {}).get("off") or [])
    return list((repo or {}).get("rules") or []) + [r for r in (user or {}).get("rules") or []
                                                    if r.get("id") not in off]


def critical_hits(paths, critical):
    """[{"path", "why", "level"}] for every path inside a critical entry."""
    hits = []
    for entry in critical or []:
        for p in paths:
            if any(path_match(p, pat) for pat in _list(entry.get("paths"))):
                hits.append({"path": p, "why": str(entry.get("why") or "critical"),
                             "level": "production" if entry.get("level") == "production" else "internal"})
    return hits


def checks_for(data, changed):
    """The repository's own verify commands that apply to these changed paths."""
    out = []
    for c in (data or {}).get("checks") or []:
        when = _list(c.get("when"))
        if not when or any(path_match(p, w) for p in changed for w in when):
            out.append({"name": str(c.get("name") or c.get("category") or "check"),
                        "category": str(c.get("category") or "other"), "cmd": c["cmd"]})
    return out


def apply(rules, files, added, waived=()):
    """Apply learned rules to a change.

    files: changed paths. added: {path: [added line, ...]}. waived: rule ids waived for this run.
    -> {"violations": [{"rule", "detail"}], "require": [rule], "check": [rule]}
    """
    out = {"violations": [], "require": [], "check": []}
    for r in rules:
        if not in_scope(r, files):
            continue
        form = r["form"]
        if form == "together":
            missing = [w for w in _list(r.get("with")) if not any(path_match(p, w) for p in files)]
            if missing and r["id"] not in waived:
                out["violations"].append({"rule": r, "detail": "not changed: " + ", ".join(missing)})
        elif form == "forbid":
            try:
                rx = re.compile(str(r.get("pattern") or ""))
            except re.error:
                continue
            hits = [(p, ln.strip()[:100]) for p, lines in (added or {}).items()
                    if in_scope(r, [p]) for ln in lines if rx.search(ln[:2000])]
            if hits and r["id"] not in waived:
                shown = "; ".join(f"{p}: {t}" for p, t in hits[:3])
                more = f" (+{len(hits) - 3} more)" if len(hits) > 3 else ""
                out["violations"].append({"rule": r, "detail": shown + more})
        elif form == "require":
            out["require"].append(r)
        elif form == "check":
            out["check"].append(r)
    return out


def decide_checker(n_files, n_lines, limits, critical, coupled, unknown, check_rules, scenarios,
                   is_git):
    """-> (required, reasons, level). The rule decides, the same way every time.

    critical: critical_hits() over the changed files and everything they reach.
    coupled: files history says move with the change and that did not. unknown: reach could not
    be worked out. check_rules: learned rules in scope that need judgment.
    """
    reasons = []
    lim = dict(DEFAULT_LIMITS, **(limits or {}))
    if critical:
        whys = sorted({h["why"] for h in critical})
        reasons.append("critical path: " + ", ".join(whys[:3]))
    if n_files > lim["files"] or n_lines > lim["lines"]:
        reasons.append(f"size: {n_files} files, {n_lines} lines (limits {lim['files']} files, "
                       f"{lim['lines']} lines)")
    if coupled:
        reasons.append("history: usually changes with " + ", ".join(sorted(coupled)[:3]))
    if unknown or not is_git:
        reasons.append("reach could not be worked out" + ("" if is_git else " (not a git repository)"))
    if check_rules:
        reasons.append("learned rule needs judgment: " + ", ".join(r["id"] for r in check_rules[:3]))
    if scenarios:
        reasons.append(f"{scenarios} scenario(s) need a checker's verdict")
    level = "toy"
    if reasons:
        level = "production" if any(h["level"] == "production" for h in critical or []) else "internal"
    return bool(reasons), reasons, level


def est_tokens(text):
    return len(text) // 4 + 1


def brief(rules, critical, planned, history, checks, budget=1500, critical_paths=None):
    """Lines for the start call, most preventive first, cut to a token budget.

    history: [(planned file, other file, together, of)]. critical_paths: the planned paths plus
    what they reach, when the caller worked that out. -> (lines, hidden_count)
    """
    lines = []
    for r in rules:
        if r["form"] == "together" and in_scope(r, planned):
            lines.append((0, f"  rule {r['id']} change-together: {', '.join(_list(r.get('with')))}"))
    seen = set()
    for h in critical_hits(critical_paths or planned, critical):
        if h["why"] not in seen:
            seen.add(h["why"])
            lines.append((0, f"  critical: {h['path']} ({h['why']})"))
    for f, other, k, n in history or []:
        lines.append((1, f"  history: {os.path.basename(f)} usually changes with {other} ({k} of {n} commits)"))
    for r in rules:
        if not in_scope(r, planned):
            continue
        if r["form"] == "forbid":
            lines.append((2, f"  rule {r['id']} forbidden: {r.get('why') or r.get('pattern')}"))
        elif r["form"] in ("check", "note"):
            lines.append((2, f"  {'rule' if r['form'] == 'check' else 'note'} {r['id']}: {r.get('text')}"))
        elif r["form"] == "require":
            lines.append((2, f"  rule {r['id']} runs: {r.get('cmd')}"))
    lines.sort(key=lambda x: x[0])
    shown, used = [], 0
    for _, text in lines:
        cost = est_tokens(text)
        if used + cost > budget:
            break
        shown.append(text)
        used += cost
    if checks:
        shown.append("gate will run: " + ", ".join(c["name"] for c in checks))
    return shown, len(lines) - (len(shown) - (1 if checks else 0))


# ---- learning

def _next_id(data, prefix):
    nums = [int(m.group(1)) for r in data["rules"]
            for m in [re.match(rf"^{prefix}-(\d+)$", str(r.get("id")))] if m]
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def _generic(patterns):
    return bool(patterns) and all(_GENERIC.match(p) for p in patterns)


def validate(entry):
    """-> error string, or None when the entry is a well-formed lesson."""
    if not isinstance(entry, dict):
        return "a lesson must be a JSON object"
    op = entry.get("op", "add")
    if op not in ("add", "widen", "remove", "keep"):
        return f"unknown op '{op}' (add, widen, remove, keep)"
    if op != "add":
        return None if isinstance(entry.get("id"), str) and entry["id"] else f"op '{op}' needs the rule's id"
    form = entry.get("form")
    if form not in FORMS:
        return f"form must be one of {', '.join(FORMS)}"
    if not _list(entry.get("scope")):
        return "scope must be a non-empty list of paths or globs"
    if not isinstance(entry.get("why"), str) or not entry["why"].strip():
        return "why is required: one line on what this prevents"
    if form == "together" and not _list(entry.get("with")):
        return "a together rule needs `with`: the places that must change too"
    if form == "forbid":
        if not isinstance(entry.get("pattern"), str) or not entry["pattern"]:
            return "a forbid rule needs `pattern`: a regular expression"
        try:
            re.compile(entry["pattern"])
        except re.error as e:
            return f"pattern is not a valid regular expression ({e})"
    if form == "require" and (not isinstance(entry.get("cmd"), str) or not entry["cmd"].strip()):
        return "a require rule needs `cmd`: the command that must run"
    if form in ("check", "note") and (not isinstance(entry.get("text"), str) or not entry["text"].strip()):
        return f"a {form} rule needs `text`"
    return None


def learn(repo, user, entry, task="", now=""):
    """Add, widen, remove or keep a rule. -> (level, rule, message); level is "repo", "user" or
    None when nothing changed (the message then says why). Mutates `repo` or `user` in place."""
    err = validate(entry)
    if err:
        return None, None, f"LEARN REJECTED: {err}"
    op = entry.get("op", "add")
    if op != "add":
        for level, data in (("repo", repo), ("user", user)):
            for r in data["rules"]:
                if r.get("id") != entry["id"]:
                    continue
                if op == "remove":
                    data["rules"].remove(r)
                    return level, r, f"LEARNED: removed {r['id']}"
                if op == "keep":
                    r["kept"] = True
                    return level, r, f"LEARNED: {r['id']} kept"
                for key in ("scope", "with"):
                    r[key] = _list(r.get(key)) + [x for x in _list(entry.get(key)) if x not in _list(r.get(key))]
                if not r["with"] and r["form"] != "together":
                    r.pop("with")
                return level, r, f"LEARNED: widened {r['id']}"
        return None, None, f"LEARN REJECTED: no rule {entry['id']}"
    want = entry.get("level")
    if want not in ("repo", "user"):
        generic = _generic(_list(entry["scope"])) and entry["form"] != "together"
        want = "user" if generic else "repo"
    if entry["form"] == "require":
        want = "repo"     # it runs a command: it must sit where a diff shows it to the human
    data = user if want == "user" else repo
    rule = {"id": _next_id(data, "G" if want == "user" else "R"), "form": entry["form"],
            "scope": _list(entry["scope"])}
    for key in ("with", "pattern", "cmd", "category", "text"):
        if entry.get(key):
            rule[key] = _list(entry[key]) if key == "with" else entry[key]
    rule["why"] = entry["why"].strip()
    rule["source"] = {"at": now, "task": task, "by": "checker" if entry.get("by") == "checker" else "human"}
    rule["waived"] = []
    data["rules"].append(rule)
    return want, rule, f"LEARNED: {rule['id']} ({rule['form']}, {want})"


def waive(repo, user, rule_id, reason, task="", now=""):
    """Record a waiver. -> the rule, or None when no such rule."""
    for data in (repo, user):
        for r in data["rules"]:
            if r.get("id") == rule_id:
                r.setdefault("waived", []).append({"at": now, "task": task, "reason": reason})
                return r
    return None


def flagged(rules):
    """Rules waived often enough that the human should keep or remove them."""
    return [r for r in rules if len(r.get("waived") or []) >= WAIVE_FLAG and not r.get("kept")]


def backfill(rule, files_text, commits):
    """How the codebase and recent history already stand against a new or widened rule.

    files_text: {path: text} of tracked files. commits: [[paths], ...], newest first.
    -> (one-line message, count). The count lets the caller demote a too-broad forbid rule.
    """
    if rule["form"] == "forbid":
        try:
            rx = re.compile(rule["pattern"])
        except re.error:
            return "pattern does not compile", 0
        n = sum(1 for p, text in files_text.items() if in_scope(rule, [p])
                for ln in text.splitlines() if rx.search(ln))
        return (f"already present at {n} place(s) in the codebase" if n else "the codebase is clean of it"), n
    if rule["form"] == "together":
        touched = [c for c in commits if in_scope(rule, c)]
        broke = [c for c in touched
                 if not all(any(path_match(p, w) for p in c) for w in _list(rule.get("with")))]
        if not touched:
            return "no recent commit touched its scope", 0
        return f"{len(broke)} of the last {len(touched)} commits that touched it left a place out", len(broke)
    return "recorded", 0


def draft(tracked, read):
    """A first rules file from what the repository already declares. No model tokens.

    tracked: tracked file paths. read: callable(path) -> text or None.
    """
    data = empty()
    for pkg in sorted(p for p in tracked if os.path.basename(p) == "package.json" and p.count("/") <= 1
                      and "node_modules" not in p):
        try:
            scripts = (json.loads(read(pkg) or "{}").get("scripts") or {})
        except ValueError:
            continue
        d = os.path.dirname(pkg)
        cd, when = (f"cd {d} && " if d else ""), ([f"{d}/**"] if d else [])
        for names, cat in ((("lint",), "lint"), (("typecheck", "type-check", "tsc"), "type"), (("test",), "test")):
            for n in names:
                if isinstance(scripts.get(n), str):
                    data["checks"].append({"name": n if not d else f"{d}:{n}", "category": cat,
                                           "cmd": f"{cd}npm run {n} --silent", "when": when})
                    break
        if not isinstance(scripts.get("test"), str):
            runner = next((r for r in ("vitest", "jest") for p in tracked
                           if os.path.dirname(p) == d and os.path.basename(p).startswith(r + ".config.")), None)
            if runner:
                data["checks"].append({"name": runner if not d else f"{d}:{runner}", "category": "test",
                                       "cmd": f"{cd}npx {runner} run" if runner == "vitest" else f"{cd}npx jest",
                                       "when": when})
    if "pyproject.toml" in tracked and any(p.startswith("tests/") for p in tracked):
        data["checks"].append({"name": "pytest", "category": "test", "cmd": "python3 -m pytest -q", "when": []})
    mk = read("Makefile") if "Makefile" in tracked else None
    if mk and re.search(r"(?m)^test:", mk) and not any(c["category"] == "test" for c in data["checks"]):
        data["checks"].append({"name": "make test", "category": "test", "cmd": "make test", "when": []})
    names = sorted({part for p in tracked for part in p.split("/")[:-1] if CRITICAL_NAMES.match(part)})
    for n in names:
        data["critical"].append({"paths": [f"**/{n}/**"], "why": f"{n} (suggested from the directory name)"})
    return data
