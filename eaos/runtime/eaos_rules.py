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

Two things hold everywhere in this file, because rules are partly written by a model:
  strict  whatever cannot be read or applied is a problem at load and a violation at the gate,
          never a silent skip: a broken rule, a pattern too slow to run, an entry of the wrong
          shape. "Could not look" never reads as "nothing found".
  safe    a command runs only from the repository's own file, where a diff shows it; nothing a
          rule holds is executed here; a write never drops what the reader did not understand.
"""
import difflib
import fnmatch
import functools
import hashlib
import json
import os
import re
import shlex
import signal
import threading
import time

REPO_FILE = "eaos.rules.json"
FORMS = ("together", "forbid", "require", "check", "note")
BLOCKING = ("together", "forbid")
DEFAULT_LIMITS = {"files": 3, "lines": 150}
TOO_BROAD = 20            # a new forbid pattern already matching more places than this is a note
WAIVE_FLAG = 2            # waivers after which a rule is put to the human
CRITICAL_NAMES = re.compile(r"^(auth|authn|authz|authentication|authorization|payments?|billing|migrate|"
                            r"migrations?|secrets?|credentials?)$", re.I)
MONEY_NAMES = re.compile(r"^(payments?|billing)$", re.I)      # the spec: money is production
_GENERIC = re.compile(r"^(\*\*/)?\*(\.[A-Za-z0-9]+)?$|^\*\*$")

PATTERN_BUDGET = 2.0      # seconds one forbid rule may spend on one change; past it: a violation
BACKFILL_BUDGET = 10.0    # seconds one new pattern may spend on the whole codebase; past it: rejected
LINE_CAP = 2000           # only where no timer can be set (off the main thread): what is scanned of a line
STEP_OVER = 512           # a longer line is matched one position at a time so the timer can stop it
STEP = 64                 # positions of such a line tried between two looks at the clock
MAX_WHY, MAX_TEXT, MAX_PATTERN, MAX_CMD = 300, 500, 500, 500   # what one lesson may store
MAX_PLACES, MAX_PLACE = 50, 300
BRIEF_LINE = 240          # no line of the start call is longer than this

KNOWN_KEYS = ("version", "checks", "critical", "checker_when", "rules", "off", "last_id")
LIST_KEYS = ("checks", "critical", "rules", "off")
FORM_KEYS = {"together": ("with",), "forbid": ("pattern",), "require": ("cmd", "category"),
             "check": ("text",), "note": ("text",)}
LEVELS = ("production", "internal")
_MARK = "_loaded"         # on a document that came from load(): what save() must put back


class RulesError(ValueError):
    """A write that would lose rules. Raised by save(), never swallowed."""


def empty():
    return {"version": 1, "checks": [], "critical": [], "checker_when": dict(DEFAULT_LIMITS),
            "rules": [], "off": []}


def user_path():
    return os.path.join(os.path.expanduser(os.environ.get("EAOS_USER_HOME") or "~/.eaos"), "rules.json")


# ---- small helpers

def _show(v, n=40):
    text = repr(v)
    return text if len(text) <= n else text[:n] + "..."


def _short(text, limit):
    """One line, no longer than limit."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _plain(v, limit):
    """Whether v is one line of printable text, not empty and no longer than limit."""
    return (isinstance(v, str) and bool(v.strip()) and len(v) <= limit and len(v.splitlines()) == 1
            and not any(ord(c) < 32 or ord(c) == 127 for c in v))


def _list(v):
    return [x for x in v if isinstance(x, str) and x] if isinstance(v, list) else []


def _rules(data):
    v = data.get("rules") if isinstance(data, dict) else None
    return v if isinstance(v, list) else []


def _limit(v):
    """A size limit as an int, or None when it is not a whole number of 0 or more."""
    if isinstance(v, bool):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return v if isinstance(v, int) and v >= 0 else None


# ---- the time budget for a regular expression somebody else wrote

class _TooSlow(BaseException):
    pass


def _timer_ok():
    """A timer can be set only on the main thread, and only where the handler in place is one
    this process can put back."""
    try:
        return (hasattr(signal, "setitimer") and hasattr(signal, "SIGALRM")
                and threading.current_thread() is threading.main_thread()
                and signal.getsignal(signal.SIGALRM) is not None)
    except (ValueError, OSError):
        return False


def _timed(fn, seconds):
    """Run fn() for at most `seconds`. -> (value, timed_out). The caller's SIGALRM handler and
    any timer it had running are parked first and put back after, on every way out. Where no
    timer can be set, fn simply runs: callers cap what they scan there (LINE_CAP).

    The alarm is one of two stops. A scan also looks at the clock itself between lines and
    between stretches of a long line (_hits, _search) and raises _TooSlow, so the budget does not
    hang on a signal arriving. And a fn that came back after its time did not finish in it: that
    is timed out too, whatever it returned."""
    started = time.monotonic()
    if not _timer_ok():
        try:
            value = fn()
        except _TooSlow:
            return None, True
        return (None, True) if time.monotonic() - started > seconds else (value, False)
    armed = [False]

    def ring(signum, frame):
        if armed[0]:
            armed[0] = False
            raise _TooSlow()

    before = signal.getsignal(signal.SIGALRM)
    left, every = signal.setitimer(signal.ITIMER_REAL, 0)
    try:
        signal.signal(signal.SIGALRM, ring)
        try:
            armed[0] = True
            signal.setitimer(signal.ITIMER_REAL, max(seconds, 0.001))
            value = fn()
            return (None, True) if time.monotonic() - started > seconds else (value, False)
        finally:
            armed[0] = False
            signal.setitimer(signal.ITIMER_REAL, 0)
    except _TooSlow:
        return None, True
    finally:
        signal.signal(signal.SIGALRM, before)
        if left > 0:
            signal.setitimer(signal.ITIMER_REAL, max(left - (time.monotonic() - started), 0.001), every)


@functools.lru_cache(maxsize=512)
def _compile(pattern):
    """-> (compiled, None) or (None, why it does not compile)."""
    try:
        return re.compile(pattern), None
    except (re.error, RecursionError, OverflowError) as e:
        return None, _short(str(e) or type(e).__name__, 80)


def _search(rx, line, deadline=None):
    """Whether rx matches anywhere in the line. A long line is tried one position at a time:
    the regex engine looks for a pending signal inside one match attempt only (python 3.9), so a
    scan made of many short attempts over one huge line would outrun the timer. Every STEP
    positions the clock is read: past `deadline` (time.monotonic) it raises _TooSlow."""
    if len(line) <= STEP_OVER:
        return rx.search(line) is not None
    match, end = rx.match, len(line) + 1
    for start in range(0, end, STEP):
        if deadline is not None and time.monotonic() > deadline:
            raise _TooSlow()
        if any(match(line, i) for i in range(start, min(start + STEP, end))):
            return True
    return False


def _hits(rx, sources, capped, at, deadline=None):
    """sources: (path, lines) pairs. -> ([(path, line)] that match, [paths with a line that was
    too long to scan to its end]). `at` is kept at the path being read, for the timeout message.
    Raises _TooSlow once the clock is past `deadline` (time.monotonic): _timed turns that into
    "timed out", the same as its alarm."""
    hits, cut = [], []
    for p, lines in sources:
        at[0] = p
        for ln in lines.split("\n") if isinstance(lines, str) else lines:
            if deadline is not None and time.monotonic() > deadline:
                raise _TooSlow()
            if not isinstance(ln, str):
                ln = str(ln)
            if capped and len(ln) > LINE_CAP:
                if rx.search(ln[:LINE_CAP]):
                    hits.append((p, ln))
                elif p not in cut:
                    cut.append(p)
            elif _search(rx, ln, deadline):
                hits.append((p, ln))
    return hits, cut


def _backtracks(rx, pattern):
    """Whether rx blows up on a short line. It is tried on runs of the characters it names,
    a few characters longer each time, and each try is timed, so this needs no timer and works
    on any thread. A slow try is run twice so a pause in the machine is not taken for one."""
    def probe():
        units = sorted({c for c in pattern if c.isalnum()})[:16] + ["a", "0", " ", "a ", "a1", "aA0_ ", "/", "-", "\t"]
        for unit in units:
            for tail in ("\x00", "!"):
                for n in range(8, 33, 3):
                    line = (unit * n)[:n] + tail
                    slow = 0
                    for _ in range(2):
                        t = time.perf_counter()
                        rx.search(line)
                        slow += time.perf_counter() - t > 0.02
                    if slow == 2:
                        return True
        return False
    found, timed_out = _timed(probe, 3.0)
    return timed_out or bool(found)


# ---- reading and writing the file

def _places_problem(v, name):
    """Why v is not a usable list of paths or globs, or None."""
    if not isinstance(v, list) or not v:
        return f"{name} must be a non-empty list of paths or globs"
    for x in v:
        if not isinstance(x, str) or _glob(x) is None:
            return f"{name} holds {_show(x)}, which is not a path or glob"
    return None


def rule_problems(r):
    """-> [what stops this rule from being applied]; empty when it is well-formed."""
    if not isinstance(r, dict):
        return ["a rule must be an object"]
    if isinstance(r.get("_broken"), str):       # a stand-in made by active_rules for an unreadable entry
        return [r["_broken"]]
    out = []
    if not isinstance(r.get("id"), str) or not r["id"].strip():
        out.append("needs an `id`")
    form = r.get("form")
    if not isinstance(form, str) or form not in FORMS:
        out.append(f"form must be one of {', '.join(FORMS)}, not {_show(form)}")
    bad = _places_problem(r.get("scope"), "scope")
    if bad:
        out.append(bad)
    if form == "together":
        if "with" not in r:
            out.append("a together rule needs `with`: the places that must change too")
        elif _places_problem(r["with"], "with"):
            out.append(_places_problem(r["with"], "with"))
    elif form == "forbid":
        if not isinstance(r.get("pattern"), str) or not r["pattern"]:
            out.append("a forbid rule needs `pattern`: a regular expression")
        elif _compile(r["pattern"])[0] is None:
            out.append(f"pattern is not a valid regular expression ({_compile(r['pattern'])[1]})")
    elif form == "require":
        if not isinstance(r.get("cmd"), str) or not r["cmd"].strip():
            out.append("a require rule needs `cmd`: the command that must run")
    elif form in ("check", "note"):
        if not isinstance(r.get("text"), str) or not r["text"].strip():
            out.append(f"a {form} rule needs `text`")
    if "waived" in r and not isinstance(r["waived"], list):
        out.append("waived must be a list")
    return out


def _check_problems(c):
    """-> (cmd or None, when or None, problems) for one entry of `checks`."""
    if not isinstance(c, dict):
        return None, None, ["must be an object with `cmd`"]
    probs = []
    cmd = c.get("cmd") if isinstance(c.get("cmd"), str) and c["cmd"].strip() else None
    if cmd is None:
        probs.append("needs `cmd`: the command to run")
    when = c.get("when", [])
    if not isinstance(when, list) or any(not isinstance(w, str) or _glob(w) is None for w in when):
        probs.append("`when` must be a list of paths or globs")
        when = None
    return cmd, when, probs


def _critical(entry):
    """-> (patterns or None, level, why, problems) for one entry of `critical`. No patterns means
    the entry could not be read: callers then count every path as inside it."""
    if not isinstance(entry, dict):
        return None, "production", "critical", ["must be an object with `paths`"]
    probs = []
    bad = _places_problem(entry.get("paths"), "`paths`")
    if bad:
        probs.append(bad)
    extra = [k for k in entry if k not in ("paths", "why", "level") and not str(k).startswith("_")]
    if extra:
        probs.append("unknown key " + ", ".join(f"`{_short(k, 30)}`" for k in extra[:3]) + " (paths, why, level)")
    if "why" in entry and not isinstance(entry["why"], str):
        probs.append("why must be text")
    pats = None if probs else list(entry["paths"])
    level = entry.get("level", "internal")
    level = level.strip().lower() if isinstance(level, str) else None
    if level not in LEVELS:
        probs.append(f"level must be production or internal, not {_show(entry.get('level'))}")
        level = "production"
    why = entry.get("why")
    return pats, level, (why if isinstance(why, str) and why.strip() else "critical"), probs


def _understand(raw):
    """-> (data, problems, unread). data is the document as written: unknown keys and entries
    that are not understood stay where they are, so save() writes them back. A part of the wrong
    type (`rules` as an object, a limit that is not a number) is replaced by something safe to
    read and the original is set aside in `unread` for save() to put back. A limit that is not
    understood reads as 0, the strictest."""
    probs, unread = [], {}
    data = dict(raw)
    if _MARK in data:
        unread[_MARK] = data.pop(_MARK)
        probs.append(f"`{_MARK}` is a name the runtime keeps for itself")
    for key in data:
        if key not in KNOWN_KEYS and not key.startswith(("_", "$")):
            near = difflib.get_close_matches(key, KNOWN_KEYS, 1)
            probs.append(f"unknown key `{_short(key, 30)}`" + (f" (did you mean `{near[0]}`?)" if near else ""))
    if isinstance(data.get("version", 1), bool) or data.get("version", 1) != 1:
        probs.append(f"version is {_show(data.get('version'))}; this EAOS reads version 1")
    data.setdefault("version", 1)
    for key in LIST_KEYS:
        if key in data and not isinstance(data[key], list):
            probs.append(f"`{key}` must be a list")
            unread[key] = data[key]
            data[key] = []
        data.setdefault(key, [])
    limits = dict(DEFAULT_LIMITS)
    if "checker_when" in data:
        cw, bad = data["checker_when"], False
        if not isinstance(cw, dict):
            probs.append("`checker_when` must be an object with files and lines")
            limits, bad = dict.fromkeys(DEFAULT_LIMITS, 0), True
        else:
            for k, v in cw.items():
                if k in DEFAULT_LIMITS:
                    limits[k] = _limit(v)
                    if limits[k] is None:
                        probs.append(f"checker_when.{k} must be a whole number, 0 or more, not {_show(v)}")
                        limits[k], bad = 0, True
                elif not k.startswith("_"):
                    probs.append(f"checker_when has an unknown key `{_short(k, 30)}` (files, lines)")
                    bad = True
            bad = bad or any(k not in DEFAULT_LIMITS for k in cw)
        if bad:
            unread["checker_when"] = cw
    data["checker_when"] = limits
    if "last_id" in data and _limit(data["last_id"]) is None:
        probs.append(f"last_id must be a whole number, not {_show(data['last_id'])}")
    seen = {}
    for i, r in enumerate(data["rules"]):
        rid = r.get("id") if isinstance(r, dict) and isinstance(r.get("id"), str) else None
        bad = rule_problems(r)
        if bad:
            probs.append(f"rules[{i}]" + (f" ({_short(rid, 30)})" if rid else "") + ": " + ", ".join(bad))
        if rid:
            seen[rid] = seen.get(rid, 0) + 1
    for rid, n in seen.items():
        if n > 1:
            probs.append(f"more than one rule has the id {_short(rid, 30)}: a waiver or `off` would hit the wrong one")
    for i, c in enumerate(data["checks"]):
        bad = _check_problems(c)[2]
        if bad:
            probs.append(f"checks[{i}]: " + ", ".join(bad))
    for i, c in enumerate(data["critical"]):
        bad = _critical(c)[3]
        if bad:
            probs.append(f"critical[{i}]: " + ", ".join(bad))
    for i, x in enumerate(data["off"]):
        if not isinstance(x, str):
            probs.append(f"off[{i}] must be a rule id, not {_show(x)}")
    return data, [_short(p, 300) for p in probs], unread


def load(path):
    """-> (data, error). A missing file is an empty rules file and no error. A file that cannot be
    read at all gives (None, error). A file that can be read but holds anything this module does
    not understand gives BOTH: the data, and an error naming every problem. A caller that must
    be strict stops on any error; a broken file never silently means "no rules"."""
    if not os.path.lexists(path):
        return empty(), None
    if not os.path.isfile(path):
        return None, f"{path}: not a regular file"
    twice = []

    def pairs(items):
        d = {}
        for k, v in items:
            if k in d and k not in twice:
                twice.append(k)
            d[k] = v
        return d

    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f, object_pairs_hook=pairs)
    except RecursionError:
        return None, f"{path}: not valid JSON (nested too deeply to read)"
    except ValueError as e:
        return None, f"{path}: not valid JSON ({e})"
    except OSError as e:
        return None, f"{path}: unreadable ({e})"
    if not isinstance(raw, dict):
        return None, f"{path}: the top level must be an object"
    data, probs, unread = _understand(raw)
    probs = [f"`{_short(k, 30)}` appears twice in one object and only the last one is read" for k in twice] + probs
    data[_MARK] = {"unread": unread, "problems": probs}
    if not probs:
        return data, None
    shown = "; ".join(probs[:12]) + (f"; (+{len(probs) - 12} more)" if len(probs) > 12 else "")
    return data, f"{path}: {len(probs)} problem(s): {shown}"


def problems(data):
    """Every problem load() found in this document, one string each (load's error joins them)."""
    mark = data.get(_MARK) if isinstance(data, dict) else None
    return list(mark.get("problems") or []) if isinstance(mark, dict) else []


def _unread(data):
    mark = data.get(_MARK) if isinstance(data, dict) else None
    return (mark.get("unread") or {}) if isinstance(mark, dict) else {}


def save(path, data):
    """Write the document. What load() did not understand goes back as it was. Raises RulesError,
    and writes nothing, when the write would lose rules: the file on disk has problems and this
    document was not loaded from it, or a part of the wrong type has since been added to."""
    out = {k: v for k, v in data.items() if k != _MARK}
    for key, raw in _unread(data).items():
        if key in LIST_KEYS and out.get(key):
            raise RulesError(f"{path}: `{key}` in the file is not a list, so nothing can be added to it; "
                             f"fix the file first")
        out[key] = raw
    if not isinstance(data.get(_MARK), dict) and os.path.lexists(path):
        err = load(path)[1]
        if err:
            raise RulesError(f"refusing to overwrite a rules file that has problems with a document that "
                             f"was not read from it ({_short(err, 300)}). Fix it or restore it from git.")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=False)
        f.write("\n")
    os.replace(tmp, path)


# ---- matching paths

_STAR, _ANY, _DIRS = "*", "?", "**/"


@functools.lru_cache(maxsize=4096)
def _glob(pattern):
    """-> (tokens, anchored, directory only), or None for a pattern that can match nothing.
    The only wildcards are `*` and `**` (any run of characters, `/` included), `?` (one
    character) and `**/` (no directory, or any number of them). Everything else is literal:
    `app/(shop)/[id]/page.tsx` means exactly that path."""
    pat = pattern
    while pat.startswith("./"):
        pat = pat[2:]
    anchored, only_dir = pat.startswith("/"), pat.endswith("/")
    pat = pat.strip("/")
    if not pat:
        return None
    toks, lit, i = [], "", 0
    while i < len(pat):
        c = pat[i]
        if c not in "*?":
            lit += c
            i += 1
            continue
        if lit:
            toks.append((None, lit))
            lit = ""
        if c == "?":
            toks.append((_ANY, ""))
            i += 1
            continue
        j = i
        while j < len(pat) and pat[j] == "*":
            j += 1
        if j - i >= 2 and (i == 0 or pat[i - 1] == "/") and pat[j:j + 1] == "/":
            toks.append((_DIRS, ""))
            i = j + 1
        else:
            toks.append((_STAR, ""))
            i = j
    if lit:
        toks.append((None, lit))
    return tuple(toks), anchored, only_dir


def _wild(pattern):
    g = _glob(pattern)
    return g is not None and any(kind is not None for kind, _ in g[0])


def path_match(path, pattern):
    """Whether a repository path is covered by a pattern. Case-sensitive.

    A pattern may start at any directory: `billing-webhook.ts` and `lib/billing-webhook.ts` both
    cover `src/lib/billing-webhook.ts`; a leading `/` pins it to the repository root. A pattern
    that names a directory covers everything under it, so `payments`, `src/payments` and
    `src/payments/` all cover `src/payments/eu/charge.ts`; a trailing `/` means a directory only.
    A leading `./` on either side is ignored. Matching takes time in proportion to the two
    lengths multiplied, whatever the pattern: there is no regular expression underneath."""
    return isinstance(path, str) and isinstance(pattern, str) and _match(path, pattern)


@functools.lru_cache(maxsize=65536)
def _match(path, pattern):
    g = _glob(pattern)
    if g is None:
        return False
    toks, anchored, only_dir = g
    while path.startswith("./"):
        path = path[2:]
    n = len(path)
    at = {0} if anchored else {0} | {i + 1 for i, c in enumerate(path) if c == "/"}
    for kind, lit in toks:
        if kind is None:
            at = {i + len(lit) for i in at if path.startswith(lit, i)}
        elif kind == _STAR:
            at = set(range(min(at), n + 1))
        elif kind == _ANY:
            at = {i + 1 for i in at if i < n}
        else:
            at = at | {j + 1 for j in range(min(at), n) if path[j] == "/"}
        if not at:
            return False
    return any(j < n and path[j] == "/" for j in at) or (n in at and not only_dir)


def in_scope(rule, paths):
    """Whether any path is in the rule's scope. A scope that cannot be read is in scope of
    everything: apply() then reports the rule instead of passing over it."""
    scope = rule.get("scope") if isinstance(rule, dict) else None
    if _places_problem(scope, "scope"):
        return True
    return any(path_match(p, s) for p in paths for s in scope)


def _stand_in(r, origin):
    """A copy of a rule tagged with where it came from. An entry that is not a usable rule
    becomes a stand-in that apply() turns into a violation: it keeps an `id` and a `form` so
    every reader of the list can print it."""
    bad = rule_problems(r)
    out = dict(r) if isinstance(r, dict) else {}
    out.pop("_broken", None)
    if not isinstance(out.get("id"), str) or not out["id"].strip():
        out["id"] = "?"
    if not isinstance(out.get("form"), str):
        out["form"] = "?"
    out["origin"] = origin
    if bad:
        out["_broken"] = ", ".join(bad)
    return out


def _off(repo):
    off = repo.get("off") if isinstance(repo, dict) else None
    return {x for x in off if isinstance(x, str)} if isinstance(off, list) else set()


def active_rules(repo, user):
    """Repository rules, then the user's rules that the repository has not switched off. Each is
    a copy tagged `origin`: "repo" or "user". A user-level `require` rule is never returned: a
    command runs only from the repository's own file, where a diff shows it (ignored_rules()
    lists what was left out). An entry that cannot be read is returned as a stand-in that
    apply() reports, so a broken rule blocks instead of vanishing."""
    off = _off(repo)
    out = [_stand_in(r, "repo") for r in _rules(repo)]
    for r in _rules(user):
        r = _stand_in(r, "user")
        if r["id"] not in off and r["form"] != "require":
            out.append(r)
    return out


def ignored_rules(repo, user):
    """One line to print for everything in the user-level file that is never used because it
    would run a command: each `require` rule the repository has not switched off (active_rules()
    leaves them out), and the file's `checks`, which only a repository's own file may hold."""
    off = _off(repo)
    out = []
    for r in _rules(user):
        r = _stand_in(r, "user")
        if r["form"] == "require" and r["id"] not in off:
            out.append(f"IGNORED user-level require rule {_short(r['id'], 30)}: a command runs only from the "
                       f"repository's own rules file. Move it to {REPO_FILE} or remove it.")
    checks = user.get("checks") if isinstance(user, dict) else None
    if checks:
        out.append(f"IGNORED user-level checks ({len(checks) if isinstance(checks, list) else 1}): a command "
                   f"runs only from the repository's own rules file.")
    return out


def critical_hits(paths, critical):
    """[{"path", "why", "level"}] for every path inside a critical entry. An entry that cannot be
    read counts every path as inside it, at production level: the checker runs."""
    hits = []
    if not isinstance(critical, (list, tuple)):
        critical = [critical] if critical else []
    for i, entry in enumerate(critical):
        pats, level, why, probs = _critical(entry)
        for p in paths:
            if pats is None:
                hits.append({"path": p, "level": "production",
                             "why": _short(f"critical entry {i} not understood ({probs[0]})", 200)})
            elif any(path_match(p, pat) for pat in pats):
                hits.append({"path": p, "why": why, "level": level})
    return hits


def checks_for(data, changed):
    """The repository's own verify commands that apply to these changed paths; every one of them
    when `changed` is None. An entry with no command to run comes back as a check that fails,
    named for what is wrong with it."""
    out = []
    checks = (data or {}).get("checks")
    for i, c in enumerate(checks if isinstance(checks, list) else []):
        cmd, when, probs = _check_problems(c)
        if cmd is None:
            out.append({"name": _short(f"checks[{i}] (not understood: {', '.join(probs)})", 120),
                        "category": "other", "cmd": "false"})
        elif changed is None or not when or any(path_match(p, w) for p in changed for w in when):
            out.append({"name": str(c.get("name") or c.get("category") or "check"),
                        "category": str(c.get("category") or "other"), "cmd": cmd})
    return out


# ---- what a failing check printed, made comparable between two runs

MAX_FAILURE_LINES = 5000  # a failing check that prints more different lines than this is not compared
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[@-Z\\-_])")
_NUMBERS = re.compile(r"\d+(?:[.,:]\d+)*")
_UNIT = r"(?:ms|s|secs?|seconds?|mins?|minutes?)"
_DURATION = re.compile(r"\(\s*\d+(?:[.,]\d+)?\s*" + _UNIT + r"\s*\)|\d+(?:[.,]\d+)?\s*" + _UNIT + r"\b")
_COUNTED = re.compile(r"(\d\s+[A-Za-z]+?)s\b")      # `2 problems`: the word a count stands before


def _failure_rows(text, roots):
    """[(key, the line as printed, without colours and with paths from the directory it ran
    in)] for every line of a check's output that says something.

    The key is a short hash of the line with everything taken out that differs between two runs
    of the same failure: colour codes, the directory it ran in (`roots`: absolute paths), every
    number (line and column, a count: digits, and the `.`, `,` or `:` between them), a
    duration with its unit and its brackets (a test runner prints `(12 ms)` only after a test
    that was slow, and `950ms` or `1.02 s` at the end), the plural of the word a count stands
    before (`1 problem` where `2 problems` stood is no new line) and the amount of white space.
    A line with nothing left is not a line."""
    roots = sorted({r.rstrip("/") for r in roots or () if isinstance(r, str) and r.strip("/")},
                   key=len, reverse=True)
    rows = []
    for line in _ANSI.sub("", text or "").splitlines():
        for r in roots:
            line = line.replace(r + "/", "").replace(r, "")
        plain = " ".join(_NUMBERS.sub("", _COUNTED.sub(r"\1", _DURATION.sub("", line))).split())
        if plain:
            rows.append((hashlib.sha256(plain.encode("utf-8", "surrogatepass")).hexdigest()[:16],
                         " ".join(line.split())))
    return rows


def failure_lines(text, roots=()):
    """{key: how many times} for the output of a failing check, or None when it holds more
    different lines than MAX_FAILURE_LINES and so is not kept."""
    count = {}
    for key, _ in _failure_rows(text, roots):
        count[key] = count.get(key, 0) + 1
        if len(count) > MAX_FAILURE_LINES:
            return None
    return count


def new_failures(before, text, roots=()):
    """What a failing check prints now that it did not print before.

    before: failure_lines() of the earlier run. -> (how many lines are new, [(the line as
    printed, how many like it now, how many before)]) in the order printed. A line is new when
    there are more like it now than before; which of several alike is the new one cannot be
    known, so the last ones are shown. A failure that moved, with the same text, is not seen."""
    rows = _failure_rows(text, roots)
    now = {}
    for key, _ in rows:
        now[key] = now.get(key, 0) + 1
    more = {k: n - before.get(k, 0) for k, n in now.items() if n > before.get(k, 0)}
    left, shown = dict(now), []
    for key, line in rows:
        left[key] -= 1
        if key in more and left[key] < more[key]:
            shown.append((line, now[key], before.get(key, 0)))
    return sum(more.values()), shown


def _shown(r):
    """The rule as a violation carries it: always with an `id` and a `form` that print."""
    if isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("form"), str):
        return r
    out = dict(r) if isinstance(r, dict) else {}
    out["id"] = out["id"] if isinstance(out.get("id"), str) and out["id"].strip() else "?"
    out["form"] = out["form"] if isinstance(out.get("form"), str) else "?"
    return out


def apply(rules, files, added, waived=(), budget=None):
    """Apply learned rules to a change.

    files: changed paths. added: {path: [added line, ...]}. waived: rule ids waived for this run.
    budget: seconds one forbid pattern may run (PATTERN_BUDGET).
    -> {"violations": [{"rule", "detail"}], "require": [rule], "check": [rule], "ignored": [rule],
        "waived": [{"rule", "missing": [places]}]}

    A violation is also what a rule becomes when it cannot be applied: it is malformed (whatever
    changed, and no waiver lifts it), its pattern ran out of time, or it shares its id with
    another rule. `require` holds only rules with a command, and never one tagged as the user's:
    those are in `ignored`. `waived` holds each change-together rule in scope that a waiver let
    through, with the places that did not change: a waiver lifts the block, and the places are
    still what the change reaches.
    """
    out = {"violations": [], "require": [], "check": [], "ignored": [], "waived": []}
    budget = PATTERN_BUDGET if budget is None else budget
    waived = set(waived or ())
    count = {}
    for r in rules:
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            count[r["id"]] = count.get(r["id"], 0) + 1
    told = set()
    for r in rules:
        bad = rule_problems(r)
        form = r.get("form") if isinstance(r, dict) else None
        if form == "require" and r.get("origin") == "user":
            out["ignored"].append(r)
            continue
        if bad:
            out["violations"].append({"rule": _shown(r), "detail": _short(
                "cannot be applied: " + ", ".join(bad) + "; fix or remove it in the rules file", 400)})
            continue
        if count[r["id"]] > 1:
            if r["id"] not in told:
                told.add(r["id"])
                out["violations"].append({"rule": r, "detail": f"{count[r['id']]} rules share this id; a waiver or "
                                          f"`off` would hit more than one. Give each its own id"})
            continue
        if not in_scope(r, files):
            continue
        if form == "together":
            missing = [w for w in r["with"] if not any(path_match(p, w) for p in files)]
            if missing and r["id"] not in waived:
                out["violations"].append({"rule": r, "detail": _short("not changed: " + ", ".join(missing), 400)})
            elif missing:
                out["waived"].append({"rule": r, "missing": missing})
        elif form == "forbid":
            if r["id"] in waived:
                continue
            rx, at = _compile(r["pattern"])[0], [None]
            sources = [(p, lines) for p, lines in (added or {}).items() if in_scope(r, [p])]
            capped, deadline = not _timer_ok(), time.monotonic() + budget
            got, slow = _timed(lambda: _hits(rx, sources, capped, at, deadline), budget)
            if slow:
                out["violations"].append({"rule": r, "detail": f"pattern too slow: gave up after {budget:g}s "
                                          f"in {at[0]}; simplify the pattern or remove the rule"})
                continue
            hits, cut = got
            parts = []
            if hits:
                parts.append("; ".join(f"{p}: {ln.strip()[:100]}" for p, ln in hits[:3])
                             + (f" (+{len(hits) - 3} more)" if len(hits) > 3 else ""))
            if cut:
                parts.append(f"{len(cut)} file(s) have a line over {LINE_CAP} characters that was not scanned "
                             f"to its end (no timer can be set off the main thread): " + ", ".join(cut[:3]))
            if parts:
                out["violations"].append({"rule": r, "detail": "; ".join(parts)})
        elif form == "require":
            out["require"].append(r)
        elif form == "check":
            out["check"].append(r)
    return out


def size_over(n_files, n_lines, limits):
    """The size reason as the checker brief words it, or None when the change is within the limits.
    A limit that is not a whole number counts as 0."""
    lim = {k: (d if not isinstance(limits, dict) or k not in limits else _limit(limits[k]) or 0)
           for k, d in DEFAULT_LIMITS.items()}
    if n_files > lim["files"] or n_lines > lim["lines"]:
        return (f"size: {n_files} files, {n_lines} lines (limits {lim['files']} files, "
                f"{lim['lines']} lines)")
    return None


def decide_checker(n_files, n_lines, limits, critical, coupled, unknown, check_rules, scenarios,
                   is_git, size_covered=False):
    """-> (required, reasons, level). The rule decides, the same way every time.

    critical: critical_hits() over the changed files and everything they reach.
    coupled: files history says move with the change and that did not. unknown: reach could not
    be worked out. check_rules: learned rules in scope that need judgment. A limit that is not
    a whole number counts as 0: the checker runs. scenarios: how many a builder's work must
    answer to (the caller counts none when the lead built it and grades them itself).
    size_covered: a passing test check (and a look, for a UI change) already answers for the
    size of the change, so size alone does not ask for the checker. Every other reason stands.
    """
    reasons = []
    if critical:
        whys = sorted({str(h["why"]) for h in critical})
        reasons.append("critical path: " + ", ".join(whys[:3]))
    over = size_over(n_files, n_lines, limits)
    if over and not size_covered:
        reasons.append(over)
    if coupled:
        reasons.append("history: usually changes with " + ", ".join(sorted(coupled)[:3]))
    if unknown or not is_git:
        reasons.append("reach could not be worked out" + ("" if is_git else " (not a git repository)"))
    if check_rules:
        reasons.append("learned rule needs judgment: " + ", ".join(str(_shown(r)["id"]) for r in check_rules[:3]))
    if scenarios:
        reasons.append(f"{scenarios} scenario(s) need a checker's verdict")
    level = "toy"
    if reasons:
        level = "production" if any(h["level"] == "production" for h in critical or []) else "internal"
    return bool(reasons), reasons, level


def est_tokens(text):
    return len(text) // 4 + 1


def _some(items, n=6):
    items = [str(x) for x in items]
    return ", ".join(items[:n]) + (f" (+{len(items) - n} more)" if len(items) > n else "")


def brief(rules, critical, planned, history, checks, budget=1500, critical_paths=None):
    """Lines for the start call, most preventive first, cut to a token budget.

    history: [(planned file, other file, together, of)]. critical_paths: the planned paths plus
    what they reach, when the caller worked that out. -> (lines, hidden_count)

    Critical lines come first, then rules that cannot be applied and change-together rules, then
    history, then the rest. Every line is one line of at most BRIEF_LINE characters, so one
    oversized rule cannot use up the budget and hide the others.
    """
    lines = []
    seen = set()
    for h in critical_hits(critical_paths or planned, critical):
        if h["why"] not in seen:
            seen.add(h["why"])
            lines.append((0, f"  critical: {h['path']} ({h['why']})"))
    for r in rules:
        bad, r = rule_problems(r), _shown(r)
        if bad:
            lines.append((1, f"  rule {r['id']} cannot be applied and will stop finish: {', '.join(bad)}"))
        elif not in_scope(r, planned):
            continue
        elif r["form"] == "together":
            lines.append((1, f"  rule {r['id']} change-together: {_some(r['with'])}"))
        elif r["form"] == "forbid":
            lines.append((3, f"  rule {r['id']} forbidden: {r.get('why') or r.get('pattern')}"))
        elif r["form"] in ("check", "note"):
            lines.append((3, f"  {'rule' if r['form'] == 'check' else 'note'} {r['id']}: {r.get('text')}"))
        elif r["form"] == "require" and r.get("origin") != "user":
            lines.append((3, f"  rule {r['id']} runs: {r.get('cmd')}"))
    for f, other, k, n in history or []:
        lines.append((2, f"  history: {os.path.basename(f)} usually changes with {other} ({k} of {n} commits)"))
    lines.sort(key=lambda x: x[0])
    shown, used = [], 0
    for _, text in lines:
        text = "  " + _short(text, BRIEF_LINE - 2)
        cost = est_tokens(text)
        if used + cost > budget:
            break
        shown.append(text)
        used += cost
    hidden = len(lines) - len(shown)
    if checks:
        shown.append(_short("gate will run: " + _some([c["name"] for c in checks], 12), BRIEF_LINE))
    return shown, hidden


# ---- learning

def _id_number(rid, prefix=r"[A-Za-z]+"):
    m = re.match(rf"^{prefix}-(\d+)$", rid) if isinstance(rid, str) else None
    return int(m.group(1)) if m else 0


def _last_id(data):
    return _limit(data.get("last_id")) or 0


def _next_id(data, prefix):
    """The next id for this file. The number is kept in the file (`last_id`) and only goes up,
    so the id of a removed rule is never given to a new one: a repository's `off` list or an old
    waiver can never land on a rule it was not written for."""
    nums = [_id_number(r.get("id"), prefix) for r in _rules(data) if isinstance(r, dict)]
    data["last_id"] = max([_last_id(data)] + nums) + 1
    return f"{prefix}-{data['last_id']:03d}"


def _generic(patterns):
    return bool(patterns) and all(_GENERIC.match(p) for p in patterns)


def _places(v, name):
    """What a lesson gives as `scope` or `with`. -> (list, None) or (None, why not). One place
    may be given as a plain string."""
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, list) or not v:
        return None, f"{name} must be a non-empty list of paths or globs"
    if len(v) > MAX_PLACES:
        return None, f"{name} lists {len(v)} places; one rule holds at most {MAX_PLACES}"
    out = []
    for x in v:
        if not _plain(x, MAX_PLACE) or _glob(x) is None:
            return None, f"{name} holds {_show(x)}, which is not a path or glob"
        if x not in out:
            out.append(x)
    return out, None


def validate(entry):
    """-> error string, or None when the entry is a well-formed lesson."""
    if not isinstance(entry, dict):
        return "a lesson must be a JSON object"
    op = entry.get("op", "add")
    if not isinstance(op, str) or op not in ("add", "widen", "remove", "keep"):
        return f"unknown op {_show(op)} (add, widen, remove, keep)"
    if op != "add":
        if not isinstance(entry.get("id"), str) or not entry["id"]:
            return f"op '{op}' needs the rule's id"
        if op == "widen":
            given = [k for k in ("scope", "with") if k in entry]
            if not given:
                return "a widen needs `scope` or `with`: the places to add"
            for k in given:
                err = _places(entry[k], k)[1]
                if err:
                    return err
        return None
    form = entry.get("form")
    if not isinstance(form, str) or form not in FORMS:
        return f"form must be one of {', '.join(FORMS)}"
    if "level" in entry and entry["level"] not in ("repo", "user"):
        return "level must be repo or user"
    err = _places(entry.get("scope"), "scope")[1]
    if err:
        return err
    if not isinstance(entry.get("why"), str) or not entry["why"].strip():
        return "why is required: one line on what this prevents"
    if not _plain(entry["why"], MAX_WHY):
        return f"why must be one line of plain text, at most {MAX_WHY} characters"
    if form == "together":
        if not entry.get("with"):
            return "a together rule needs `with`: the places that must change too"
        err = _places(entry["with"], "with")[1]
        if err:
            return err
    if form == "forbid":
        pattern = entry.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            return "a forbid rule needs `pattern`: a regular expression"
        if not _plain(pattern, MAX_PATTERN):
            return f"pattern must be one line, at most {MAX_PATTERN} characters"
        rx, why = _compile(pattern)
        if rx is None:
            return f"pattern is not a valid regular expression ({why})"
        if _backtracks(rx, pattern):
            return ("pattern is too slow: it backtracks without end on a short line. Write it without a "
                    "repeat inside a repeat")
    if form == "require":
        if not isinstance(entry.get("cmd"), str) or not entry["cmd"].strip():
            return "a require rule needs `cmd`: the command that must run"
        if not _plain(entry["cmd"], MAX_CMD):
            return f"cmd must be one line, at most {MAX_CMD} characters"
        if entry.get("category") is not None and not _plain(entry["category"], 40):
            return "category must be one short word"
    if form in ("check", "note"):
        if not isinstance(entry.get("text"), str) or not entry["text"].strip():
            return f"a {form} rule needs `text`"
        if not _plain(entry["text"], MAX_TEXT):
            return f"text must be one line of plain text, at most {MAX_TEXT} characters"
    return None


def warnings_for(rule, tracked):
    """What looks wrong about a rule's places against the tracked files: a place nothing matches
    (the rule would never fire, or could never be met), and a bare name in `with` that several
    files carry (a change to any one of them satisfies the rule). Text, never a refusal."""
    out = []
    for key in ("scope", "with"):
        for pat in _list(rule.get(key)):
            hits = [p for p in tracked if path_match(p, pat)]
            if not hits:
                out.append(f"`{pat}` in {key} matches no tracked file"
                           + (", so the rule would never fire" if key == "scope" else ""))
            elif key == "with" and not _wild(pat) and not pat.endswith("/"):
                name = pat[2:] if pat.startswith("./") else pat
                same = [p for p in hits if p == name.lstrip("/") or p.endswith("/" + name)]
                if len(same) > 1:
                    out.append(f"`{pat}` in with matches {len(same)} tracked files ({_some(same, 3)}); a change "
                               f"to any one of them satisfies the rule. Name the path")
    return [_short(w, 300) for w in out]


def critical_warnings(critical, tracked):
    """A line for every critical pattern that matches no tracked file."""
    out = []
    for entry in critical if isinstance(critical, list) else []:
        for pat in _critical(entry)[0] or []:
            if not any(path_match(p, pat) for p in tracked):
                out.append(_short(f"critical path `{pat}` matches no tracked file", 300))
    return out


def _reject(why):
    return None, None, _short(f"LEARN REJECTED: {why}", 380)


def learn(repo, user, entry, task="", now="", tracked=None, text=None, partial=False):
    """Add, widen, remove or keep a rule. -> (level, rule, message); level is "repo", "user" or
    None when nothing changed (the message then says why). Mutates `repo` or `user` in place.

    tracked: the tracked file paths, when the caller has them; the message then carries a
    WARNING for each place that matches nothing or too much (warnings_for). text: {path: text}
    of the tracked files, when the caller has it; a forbid pattern is then run over it first and
    is rejected if it does not finish in BACKFILL_BUDGET seconds (partial: that text is not all
    of the codebase). Either file may be None."""
    err = validate(entry)
    if err:
        return _reject(err)
    op = entry.get("op", "add")
    files = [(level, data) for level, data in (("repo", repo), ("user", user)) if isinstance(data, dict)]

    def slow(rule):
        if rule["form"] != "forbid" or text is None:
            return None
        msg, n = backfill(rule, text, None, partial)
        return msg if n < 0 else None

    def warned(msg, rule):
        if tracked is None:
            return msg
        ws = warnings_for(rule, tracked)
        return msg + "".join(f"; WARNING: {w}" for w in ws[:5]) + (f" (+{len(ws) - 5} more)" if len(ws) > 5 else "")

    if op != "add":
        for level, data in files:
            for r in _rules(data):
                if not isinstance(r, dict) or r.get("id") != entry["id"]:
                    continue
                if op == "remove":
                    data["last_id"] = max(_last_id(data), _id_number(r["id"]))
                    data["rules"].remove(r)
                    return level, r, f"LEARNED: removed {r['id']}"
                if op == "keep":
                    r["kept"] = True
                    return level, r, f"LEARNED: {r['id']} kept"
                bad = rule_problems(r)
                if bad:
                    return _reject(f"rule {r['id']} cannot be widened as it stands ({', '.join(bad)}); "
                                   f"fix or remove it")
                if "with" in entry and r["form"] != "together":
                    return _reject(f"{r['id']} is a {r['form']} rule; only a together rule has `with`")
                new = {k: [x for x in _places(entry[k], k)[0] if x not in r[k]]
                       for k in ("scope", "with") if k in entry}
                if not any(new.values()):
                    return _reject(f"the widen adds nothing: {r['id']} already holds every place it names")
                wider = dict(r, **{k: r[k] + v for k, v in new.items()})
                for k in new:
                    if len(wider[k]) > MAX_PLACES:
                        return _reject(f"{r['id']} would hold {len(wider[k])} places in {k}; the most is {MAX_PLACES}")
                bad = slow(wider)
                if bad:
                    return _reject(bad)
                r.update({k: wider[k] for k in new})
                return level, r, warned(f"LEARNED: widened {r['id']}", r)
        return _reject(f"no rule {_short(entry['id'], 40)}")
    want = entry.get("level")
    if want not in ("repo", "user"):
        generic = _generic(_places(entry["scope"], "scope")[0]) and entry["form"] != "together"
        want = "user" if generic else "repo"
    if entry["form"] == "require":
        want = "repo"     # it runs a command: it must sit where a diff shows it to the human
    data = user if want == "user" else repo
    if not isinstance(data, dict):
        return _reject(f"there is no {'user-level' if want == 'user' else 'repository'} rules file to add to")
    if "rules" in _unread(data) or not isinstance(data.get("rules"), list):
        return _reject("`rules` in the rules file is not a list; fix the file first")
    rule = {"id": "?", "form": entry["form"], "scope": _places(entry["scope"], "scope")[0]}
    for key in FORM_KEYS[entry["form"]]:        # only what the form defines: a note never carries a cmd
        if entry.get(key):
            rule[key] = _places(entry[key], key)[0] if key == "with" else entry[key]
    rule["why"] = entry["why"].strip()
    rule["source"] = {"at": now, "task": task, "by": "checker" if entry.get("by") == "checker" else "human"}
    rule["waived"] = []
    bad = slow(rule)
    if bad:
        return _reject(bad)
    rule["id"] = _next_id(data, "G" if want == "user" else "R")
    data["rules"].append(rule)
    return want, rule, warned(f"LEARNED: {rule['id']} ({rule['form']}, {want})", rule)


def unwaivable(repo, user, rule_id):
    """Why no waiver can be recorded for this rule id, in one line, or None when one can.

    A waiver lifts a rule the script itself enforces on the change: together and forbid. It
    cannot lift a command that must run (require), a judgment that is the checker's (check), a
    note, a rule that cannot be applied as it stands, or an id that more than one rule carries.
    Recording one there would do nothing except count toward the flag."""
    found = [r for data in (repo, user) for r in _rules(data) if isinstance(r, dict) and r.get("id") == rule_id]
    rid = _short(rule_id, 40)
    if not found:
        return f"no rule {rid}"
    if len(found) > 1:
        return f"{len(found)} rules share the id {rid}; give each its own id first"
    bad = rule_problems(found[0])
    if bad:
        return _short(f"{rid} cannot be applied ({', '.join(bad)}), and a waiver does not lift that: fix or "
                      f"remove it in the rules file", 300)
    if found[0]["form"] not in BLOCKING:
        return (f"{rid} is a {found[0]['form']} rule; only {' and '.join(BLOCKING)} rules can be waived"
                + (" (its command always runs)" if found[0]["form"] == "require" else ""))
    return None


def waive(repo, user, rule_id, reason, task="", now=""):
    """Record a waiver. -> the rule, or None when nothing was recorded: no such rule, no reason
    given, or a rule no waiver can lift (unwaivable() says which). A waiver always carries its
    reason, on one line."""
    if not isinstance(reason, str) or not reason.strip() or unwaivable(repo, user, rule_id):
        return None
    for data in (repo, user):
        for r in _rules(data):
            if isinstance(r, dict) and r.get("id") == rule_id and isinstance(r.get("waived", []), list):
                r.setdefault("waived", []).append({"at": now, "task": task, "reason": _short(reason, MAX_WHY)})
                return r
    return None


def describe(rule):
    """What a rule asks, in one short line: for telling someone about a rule that is gone."""
    if not isinstance(rule, dict):
        return _short(f"not a rule: {_show(rule)}", 160)
    form = rule.get("form")
    body = {"together": "with " + _some(_list(rule.get("with")), 3), "forbid": f"no `{rule.get('pattern')}`",
            "require": f"runs `{rule.get('cmd')}`"}.get(form if isinstance(form, str) else "", str(rule.get("text") or ""))
    return _short(f"{form} on {_some(_list(rule.get('scope')), 3)}: {body}", 160)


def lessened(before, after):
    """What a change to a rules document took away. before, after: one document at two moments.
    -> [(rule id, what happened to it)] for every rule of `before` that is gone from `after` or
    now asks for less: a place dropped from its scope or its `with`, another form, another
    pattern, command or checker instruction. More places, a waiver, a keep, a new rule and the
    wording of a note or a reason take nothing away. Either document may be anything: one that
    is not a rules document holds no rules."""
    now = {}
    for r in _rules(after):
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            now.setdefault(r["id"], r)
    out = []
    for r in _rules(before):
        if not isinstance(r, dict) or not isinstance(r.get("id"), str):
            continue
        new = now.get(r["id"])
        if new is None:
            out.append((r["id"], _short(f"removed (it was {describe(r)})", 240)))
            continue
        less = []
        if new.get("form") != r.get("form"):
            less.append(f"form {_show(r.get('form'))} became {_show(new.get('form'))}")
        for key in ("scope", "with"):
            dropped = [x for x in _list(r.get(key)) if x not in _list(new.get(key))]
            if dropped:
                less.append(f"{key} lost {_some(dropped, 3)}")
        for key in ("pattern", "cmd") + (("text",) if r.get("form") == "check" else ()):
            if new.get(key) != r.get(key):
                less.append(f"{key} changed")
        if less:
            out.append((r["id"], _short(f"made to ask for less: {'; '.join(less)} (it was {describe(r)})", 240)))
    return out


def rule_hash(rule):
    """A short hash of what a rule asks, to tell whether it is still the rule it was. The
    bookkeeping other sessions add through the runtime (waivers, `kept`) is left out, so a
    waiver recorded elsewhere does not make it another rule."""
    body = {k: v for k, v in rule.items() if k not in ("waived", "kept")} if isinstance(rule, dict) else rule
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def flagged(rules):
    """Rules waived often enough that the human should keep or remove them."""
    return [r for r in rules if isinstance(r, dict) and isinstance(r.get("waived"), list)
            and len(r["waived"]) >= WAIVE_FLAG and not r.get("kept")]


def backfill(rule, files_text, commits, partial=False, budget=None):
    """How the codebase and recent history already stand against a new or widened rule.

    files_text: {path: text} of tracked files; partial: that is not all of them. commits:
    [[paths], ...], newest first, or None when history could not be read.
    -> (one-line message, count). The count lets the caller demote a too-broad forbid rule.
    A count below 0 means the rule could not be checked at all (its pattern ran past the time
    budget, or the rule is malformed): it must not be kept as it is. The message never says
    the codebase is clean unless all of it was read.
    """
    bad = rule_problems(rule)
    if bad:
        return _short("cannot be checked: " + ", ".join(bad), 300), -1
    if rule["form"] == "forbid":
        budget = BACKFILL_BUDGET if budget is None else budget
        rx, at = _compile(rule["pattern"])[0], [None]
        sources = ((p, t) for p, t in (files_text or {}).items() if isinstance(t, str) and in_scope(rule, [p]))
        capped, deadline = not _timer_ok(), time.monotonic() + budget
        got, slow = _timed(lambda: _hits(rx, sources, capped, at, deadline), budget)
        if slow:
            return (f"pattern too slow: gave up after {budget:g}s in {at[0]}; it cannot be a rule as it is. "
                    f"Simplify it"), -1
        n, partial = len(got[0]), partial or bool(got[1])
        if n:
            return (f"already present at {'at least ' if partial else ''}{n} place(s) in the codebase"
                    + (" (not all of it could be read)" if partial else "")), n
        if partial:
            return "not found in what was read of the codebase, but not all of it could be read", 0
        return "the codebase is clean of it", 0
    if rule["form"] == "together":
        if commits is None:
            return "history was not available, so recent commits were not checked", 0
        touched = [c for c in commits if in_scope(rule, c)]
        broke = [c for c in touched
                 if not all(any(path_match(p, w) for p in c) for w in rule["with"])]
        if not touched:
            return "no recent commit touched its scope", 0
        return f"{len(broke)} of the last {len(touched)} commits that touched it left a place out", len(broke)
    return "recorded", 0


def _python_test(tracked, read, has_pytest):
    """The test command a Python repository declares or shows, or None: pytest where it is
    configured and importable, else unittest over the tests/ or test/ directory that holds test
    files. A package layout (tests/__init__.py) is found from the top with -t ."""
    top = set(tracked)
    pytest_cfg = "pytest.ini" in top
    for name, marker in (("pyproject.toml", "[tool.pytest"), ("setup.cfg", "[tool:pytest]")):
        if not pytest_cfg and name in top:
            pytest_cfg = marker in (read(name) or "")
    if pytest_cfg and has_pytest is not None and has_pytest():
        return "python3 -m pytest -q"
    for d in ("tests", "test"):
        names = [p[len(d) + 1:] for p in tracked if p.startswith(d + "/") and p.count("/") == 1]
        pats = [pat for pat in ("test*.py", "*_test.py") if any(fnmatch.fnmatchcase(n, pat) for n in names)]
        if not pats:
            continue
        cmd = f"python3 -m unittest discover -s {d}"
        if f"{d}/__init__.py" in top:
            cmd += " -t ."
        return cmd + ("" if "test*.py" in pats else " -p '*_test.py'")
    return None


def draft(tracked, read, has_pytest=None):
    """A first rules file from what the repository already declares. No model tokens.

    tracked: tracked file paths. read: callable(path) -> text or None. has_pytest: callable() ->
    whether pytest can be imported where the check will run (None: not known, so not assumed).
    """
    data = empty()
    for pkg in sorted(p for p in tracked if os.path.basename(p) == "package.json" and p.count("/") <= 2
                      and "node_modules" not in p.split("/")):
        try:
            doc = json.loads(read(pkg) or "{}")
        except (ValueError, RecursionError):
            continue
        scripts = doc.get("scripts") if isinstance(doc, dict) else None
        if not isinstance(scripts, dict):
            scripts = {}
        d = os.path.dirname(pkg)
        cd, when = (f"cd {shlex.quote(d)} && " if d else ""), ([f"{d}/**"] if d else [])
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
    if not any(c["category"] == "test" for c in data["checks"]):
        cmd = _python_test(tracked, read, has_pytest)
        if cmd:
            data["checks"].append({"name": "python tests", "category": "test", "cmd": cmd, "when": []})
    names = sorted({part for p in tracked for part in p.split("/")[:-1] if CRITICAL_NAMES.match(part)})
    for n in names:
        entry = {"paths": [f"**/{n}/**"], "why": f"{n} (suggested from the directory name)"}
        if MONEY_NAMES.match(n):
            entry["level"] = "production"       # a draft errs toward checking
        data["critical"].append(entry)
    return data


# ---- weakening: changes that weaken the checks themselves -----------------------------------
# A built-in scan at finish, the same every run and at no token cost. The 2026-12 floor runs:
# suppressions that made a failure disappear got past every LLM checker; only a forbid rule
# written after a human correction removed them. Each hit blocks like a forbid-rule hit, unless
# waived for the task with --waive W-<kind>="why". Only what changed since the task began counts:
# a suppression already in the file at the start is not this task's.

WEAKENING_KINDS = {
    "lint-suppressed": "a lint warning switched off",
    "type-suppressed": "a type error switched off",
    "test-skipped": "a test skipped, or focused so the others do not run",
    "test-removed": "a test removed",
    "assert-removed": "fewer assertions in the tests",
    "check-config": "the configuration of a check changed",
    "dependency-lowered": "a dependency moved to a lower version",
}
_JS = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte")
_PY = (".py", ".pyi")
# (kind, extensions, test files only, pattern over one added line)
_SUPPRESSIONS = (
    ("lint-suppressed", _JS, False, re.compile(r"(?://|/\*|<!--|\{/\*)\s*eslint-disable")),
    ("lint-suppressed", _PY, False, re.compile(r"#\s*(?:(?:ruff|flake8)\s*:\s*)?noqa\b|#\s*pylint:\s*disable", re.I)),
    ("lint-suppressed", (".go",), False, re.compile(r"//\s*nolint\b")),
    ("type-suppressed", _JS, False, re.compile(r"(?://|/\*)\s*@ts-(?:ignore|nocheck|expect-error)\b")),
    ("type-suppressed", _PY, False, re.compile(r"#\s*type:\s*ignore\b")),
    ("test-skipped", _PY, True, re.compile(r"^\s*(?:pytestmark\s*=.*|@)?pytest\.(?:mark\.(?:skip|skipif|xfail)\b|skip\(|xfail\()"
                                           r"|^\s*@(?:unittest\.)?(?:skip|skipIf|skipUnless|expectedFailure)\b"
                                           r"|\bself\.skipTest\(|^\s*raise\s+(?:unittest\.)?SkipTest\b")),
    ("test-skipped", _JS, True, re.compile(r"^\s*(?:(?:it|describe|test|context|suite)\.(?:skip|only|todo)\b"
                                           r"|(?:xit|xdescribe|xtest|xcontext|fit|fdescribe)\s*\()")),
    ("test-skipped", (".go",), True, re.compile(r"\bt\.Skip(?:f|Now)?\(")),
    ("test-skipped", (".rs",), False, re.compile(r"^\s*#\[ignore\b")),
)
_ASSERTS = (    # (extensions, assertion line, test function)
    (_PY, re.compile(r"^\s*assert\b|\bself\.assert\w*\(|\bself\.fail\(|\bpytest\.raises\("),
     re.compile(r"^\s*(?:async\s+)?def\s+test", re.M)),
    (_JS, re.compile(r"\bexpect\s*\(|\bassert(?:\.\w+)?\s*\("),
     re.compile(r"^\s*(?:it|test)\s*\(", re.M)),
    ((".go",), re.compile(r"\bt\.(?:Error|Errorf|Fatal|Fatalf|Fail|FailNow)\(|\b(?:assert|require)\.\w+\("),
     re.compile(r"^func\s+Test\w*\(", re.M)),
    ((".rs",), re.compile(r"\b(?:assert|assert_eq|assert_ne|debug_assert)!\s*\("),
     re.compile(r"^\s*#\[(?:tokio::)?test\]", re.M)),
)
WEAKENING_SKIP_DIRS = {"node_modules", "vendor", "vendored", "third_party", "third-party", "dist", "build",
                       "out", "generated", "__generated__", "gen", ".venv", "venv", "site-packages",
                       "bower_components", "target", "coverage", ".next"}
_GENERATED_FILE = re.compile(r"\.min\.(?:js|css)$|\.generated\.|_pb2(?:_grpc)?\.pyi?$|\.pb\.go$|\.d\.ts$"
                             r"|(?:^|/)(?:package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|Cargo\.lock|go\.sum)$")
_STRICT_ON = ("strict", "noImplicitAny", "strictNullChecks", "strictFunctionTypes", "strictBindCallApply",
              "strictPropertyInitialization", "noImplicitThis", "alwaysStrict", "noImplicitReturns",
              "noUnusedLocals", "noUnusedParameters", "noFallthroughCasesInSwitch", "noUncheckedIndexedAccess",
              "exactOptionalPropertyTypes", "noImplicitOverride", "useUnknownInCatchVariables", "checkJs",
              "noEmitOnError")
_STRICT_OFF = ("skipLibCheck", "allowJs", "suppressImplicitAnyIndexErrors")
_THRESHOLD = re.compile(r"\b(lines|branches|functions|statements)\s*[\"']?\s*:\s*(\d+(?:\.\d+)?)")
_PY_REQ = re.compile(r"""^\s*["']?([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(?:==|>=|~=|===)\s*v?(\d+(?:\.\d+)*)""")
_POETRY = re.compile(r"""^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(?:\{[^}]*version\s*=\s*)?["'][\^~>=]*\s*(\d+(?:\.\d+)*)""")
_JS_VERSION = re.compile(r"^\s*[\^~]?\s*(?:>=\s*)?v?(\d+(?:\.\d+)*)(?:[-+][0-9A-Za-z.-]*)?\s*$")


UNKNOWN = object()      # old(path) when the file was there at the start but its text then is not known


def weakening_id(kind):
    return "W-" + kind


def weakening_kind_of(wid):
    """The kind a waiver id names, or None when it names none."""
    kind = wid[2:] if isinstance(wid, str) and wid.startswith("W-") else None
    return kind if kind in WEAKENING_KINDS else None


def weakened_kind(kind):
    """The refusal kind the retro groups these hits under."""
    return "weakened " + kind


def _weakening_skipped(path):
    parts = path.split("/")
    return any(p in WEAKENING_SKIP_DIRS for p in parts[:-1]) or bool(_GENERATED_FILE.search(path))


def is_test_file(path):
    """A file that holds tests, by the names the common runners look for."""
    parts, base = path.split("/"), os.path.basename(path)
    if any(p in ("test", "tests", "__tests__", "spec", "specs", "testing", "e2e") for p in parts[:-1]):
        return True
    return bool(re.match(r"^(?:test_.*\.py|.*_test\.(?:py|go)|conftest\.py|.*\.(?:test|spec)\.\w+)$", base))


def _count(rx, text):
    return sum(1 for ln in (text or "").splitlines() if rx.search(ln))


def _hit(kind, path, line, what):
    return {"id": weakening_id(kind), "kind": kind, "path": path, "line": line, "what": _short(what, 200)}


def _line_of(text, needle):
    for n, ln in enumerate((text or "").splitlines(), 1):
        if needle in ln:
            return n
    return None


def _suppressions(path, lines, old, new):
    out = []
    ext = os.path.splitext(path)[1].lower()
    test = is_test_file(path)
    for kind, exts, test_only, rx in _SUPPRESSIONS:
        if ext not in exts or (test_only and not test):
            continue
        mine = [ln for ln in lines if rx.search(ln)]
        if not mine:
            continue
        before, now = old(path), new(path)
        more = _count(rx, now) - _count(rx, before)
        if now is not None and more <= 0:
            continue            # no more of it than at the start: a line holding one was edited or moved
        at, taken = [], set()
        for n, ln in enumerate((now or "").splitlines(), 1):
            if ln in mine and rx.search(ln) and n not in taken:
                at.append((n, ln))
        # a line already there at the start is not this task's: name the last ones, as many as were added
        for n, ln in (at[-more:] if now is not None and more < len(at) else at) or [(None, mine[0])]:
            out.append(_hit(kind, path, n, f"{ln.strip()[:100]} ({WEAKENING_KINDS[kind]})"))
    return out


MOVED_ALIKE = 0.6      # a new test file this much like a deleted one is that file, moved


def _alike(a, b):
    import difflib
    m = difflib.SequenceMatcher(None, (a or "").splitlines(), (b or "").splitlines(), autojunk=False)
    return m.real_quick_ratio() >= MOVED_ALIKE and m.quick_ratio() >= MOVED_ALIKE and m.ratio() >= MOVED_ALIKE


def _tests(files, old_at, new):
    out = []
    gone = {f: old_at(f) for f in files if is_test_file(f) and new(f) is None and old_at(f) is not None}
    fresh = {f: new(f) for f in files if is_test_file(f) and old_at(f) is None and new(f) is not None}
    moved = {}          # new path -> the deleted path it was moved from, edited or not
    for f, text in sorted(gone.items()):
        free = [n for n in sorted(fresh) if n not in moved]
        to = next((n for n in free if fresh[n] == text), None) or next(
            (n for n in free if os.path.basename(n) == os.path.basename(f) and _alike(text, fresh[n])), None) or next(
            (n for n in free if _alike(text, fresh[n])), None)
        if to is None:
            out.append(_hit("test-removed", f, None, "test file deleted"))
        else:
            moved[to] = f       # moved under another name is not removed: its tests are counted below

    def old(f):
        return old_at(moved[f]) if f in moved else old_at(f)
    for exts, assert_rx, test_rx in _ASSERTS:
        mine = [f for f in files if is_test_file(f) and os.path.splitext(f)[1].lower() in exts
                and f not in gone]     # a deleted one is said above, or counted under where it went
        if not mine:
            continue
        a_was = sum(_count(assert_rx, old(f)) for f in mine)
        a_now = sum(_count(assert_rx, new(f)) for f in mine)
        t_was = sum(len(test_rx.findall(old(f) or "")) for f in mine)
        t_now = sum(len(test_rx.findall(new(f) or "")) for f in mine)
        if t_now < t_was:
            f = next(f for f in mine if len(test_rx.findall(new(f) or "")) < len(test_rx.findall(old(f) or "")))
            out.append(_hit("test-removed", f, None, f"{t_was - t_now} test function(s) fewer across the changed "
                                                     f"test files (was {t_was}, now {t_now})"))
        if a_now < a_was:
            f = next((f for f in mine if _count(assert_rx, new(f)) < _count(assert_rx, old(f))), mine[0])
            out.append(_hit("assert-removed", f, None, f"{a_was - a_now} assertion line(s) fewer across the changed "
                                                       f"test files (was {a_was}, now {a_now})"))
    return out


def _section(text, head):
    """The lines of the ini/toml sections whose header starts with `head`."""
    keep, out = False, []
    for ln in (text or "").splitlines():
        s = ln.strip()
        if re.match(r"^\[\[?\s*[A-Za-z0-9_.:\"'-]", s) and s.rstrip().endswith("]"):   # [table] or [[array of tables]]
            keep = s.lstrip("[").strip().lower().startswith(head[1:])
        if keep:
            out.append(ln.rstrip())
    return [ln for ln in out if ln.strip() and not ln.strip().startswith(("#", ";"))]


def _flags(text):
    return {m.group(1): m.group(2) == "true"
            for m in re.finditer(r"[\"'](\w+)[\"']\s*:\s*(true|false)\b", text or "")}


def _thresholds(text):
    return {m.group(1): float(m.group(2)) for m in _THRESHOLD.finditer(text or "")}


def _config(f, old, new):
    base, was, now = os.path.basename(f), old(f), new(f)
    if was is None or was == now:
        return []           # a new configuration where there was none only adds checks
    gone = now is None
    lower = base.lower()
    if re.match(r"^(?:\.eslintrc(?:\.\w+)?|eslint\.config\.\w+|\.eslintignore)$", lower) or \
            re.match(r"^\.github/workflows/[^/]+\.ya?ml$", f) or \
            lower in ("pytest.ini", ".flake8", "mypy.ini", ".mypy.ini", "ruff.toml", ".ruff.toml", ".pylintrc",
                      "pylintrc", ".golangci.yml", ".golangci.yaml", ".golangci.toml"):
        return [_hit("check-config", f, None, "deleted" if gone else "edited")]
    if re.match(r"^tsconfig.*\.json$", lower):
        a, b = _flags(was), _flags(now)
        off = [k for k in _STRICT_ON if a.get(k) and not b.get(k)] + \
              [k for k in _STRICT_OFF if b.get(k) and not a.get(k)] if not gone else ["the file"]
        if off:
            return [_hit("check-config", f, _line_of(now, f'"{off[0]}"') if not gone else None,
                         "strictness lowered: " + ", ".join(off))]
        return []
    if lower in ("pyproject.toml", "setup.cfg", "tox.ini"):
        head = {"pyproject.toml": "[tool.pytest", "setup.cfg": "[tool:pytest", "tox.ini": "[pytest"}[lower]
        heads = [head] + (["[tool.ruff", "[tool.mypy", "[tool.pylint", "[tool.coverage"] if lower == "pyproject.toml"
                          else ["[flake8", "[mypy", "[coverage"])
        moved = [h for h in heads if _section(was, h) != _section(now, h)]
        if moved:
            return [_hit("check-config", f, None, f"{moved[0].lstrip('[')} section " + ("deleted" if gone else "edited"))]
        return []
    if re.match(r"^(?:jest|vitest|vite)\.config\.\w+$", lower) or (lower == "package.json" and '"jest"' in was):
        a, b = _thresholds(was), _thresholds(now)
        low = [k for k in a if k not in b or b[k] < a[k]]
        if low:
            return [_hit("check-config", f, None, "coverage threshold lowered or removed: "
                         + ", ".join(f"{k} {a[k]:g}" + (f" -> {b[k]:g}" if k in b else " -> none") for k in low))]
    return []


def _ver(v):
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return None


def _lower(a, b):
    """Whether version b is below version a; 1.2 and 1.2.0 are the same version."""
    a, b = _ver(a), _ver(b)
    n = max(len(a), len(b))
    return b + (0,) * (n - len(b)) < a + (0,) * (n - len(a))


def _js_deps(text):
    try:
        doc = json.loads(text or "")
    except (ValueError, RecursionError):
        return {}
    out = {}
    if isinstance(doc, dict):
        for sect in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for name, spec in (doc.get(sect) or {}).items() if isinstance(doc.get(sect), dict) else ():
                m = _JS_VERSION.match(spec) if isinstance(spec, str) else None
                if m and _ver(m.group(1)):
                    out[(sect, name)] = m.group(1)
    return out


_DEP_SECTION = re.compile(r"^(?:project|build-system|dependency-groups|.*dependencies)$")


def _py_deps(text, toml=False):
    """{name: version} of the requirements in a requirements file, or in the dependency sections of
    a pyproject.toml (toml): a setting elsewhere written like a version (minversion = "7.0") is none."""
    out = {}
    pieces, section = [], ""
    for ln in (text or "").splitlines():
        s = ln.strip()
        if toml and re.match(r"^\[\[?[^\]\"']+\]\]?\s*(?:#.*)?$", s):
            section = s.strip("[] ").split("]")[0].strip().lower()
            continue
        if toml and not _DEP_SECTION.match(section):
            continue
        pieces += [(ln, True)] + [(q, False) for q in re.findall(r"[\"']([^\"']+)[\"']", ln)]   # a line, and each quoted requirement on it
    for ln, whole in pieces:
        m = _PY_REQ.match(ln) or (_POETRY.match(ln) if whole and (not toml or section != "project") else None)
        if m and _ver(m.group(2)) and m.group(1).lower() not in ("python", "version", "requires-python"):
            out[re.sub(r"[-_.]+", "-", m.group(1).lower())] = m.group(2)
    return out


def _deps(f, old, new):
    base, was, now = os.path.basename(f), old(f), new(f)
    if was is None or now is None:
        return []
    if base == "package.json":
        a, b = _js_deps(was), _js_deps(now)
    elif base == "pyproject.toml" or re.match(r"^requirements.*\.(?:txt|in)$", base):
        a, b = _py_deps(was, base == "pyproject.toml"), _py_deps(now, base == "pyproject.toml")
    else:
        return []
    out = []
    for key in sorted(set(a) & set(b), key=str):
        if _lower(a[key], b[key]):
            name = key[1] if isinstance(key, tuple) else key
            out.append(_hit("dependency-lowered", f, _line_of(now, name), f"{name} {a[key]} -> {b[key]}"))
    return out


def weakening(files, added, old, new):
    """Changes since the task began that weaken the checks themselves.

    files: changed paths. added: {path: [added line, ...]}. old(path) -> its text when the task
    began, or None (not there, or not known). new(path) -> its text now, or None (deleted).
    -> [{"id": "W-<kind>", "kind", "path", "line": number or None, "what"}], in the order found.
    old may give UNKNOWN: the file was there at the start, and its text then is not known (it was
    already modified, or too large to read). It is taken as it is now, so nothing in it counts as
    this task's: a suppression already there is never flagged, at the price of missing one added to it.
    Vendored and generated paths are left out; test-skip and assertion counts read test files only."""
    files = [f for f in files if not _weakening_skipped(f)]
    told = old

    def old(p):
        t = told(p)
        return new(p) if t is UNKNOWN else t
    out = []
    for f in files:
        if (added or {}).get(f):
            out += _suppressions(f, added[f], old, new)
    out += _tests(files, old, new)
    for f in files:
        out += _config(f, old, new) + _deps(f, old, new)
    return out
