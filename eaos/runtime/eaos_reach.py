#!/usr/bin/env python3
"""eaos_reach — what a change is, and what it reaches.

Works out, from git and nothing else: which files a task changed since it began and which lines
it added; which files usually change with them in past commits; and which files use them. It is
the "look outward from the change" half of the gate. stdlib only; must run on Python 3.9.

What it cannot see: coupling by meaning that neither commit history nor an import records. Only
a rule the human teaches covers that (eaos_rules).
"""
import hashlib
import os
import re
import subprocess

EXCLUDE = (".eaos/", "eaos.rules.json")
CODE_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".rb", ".java", ".kt",
            ".rs", ".php", ".cs", ".swift", ".vue", ".svelte")
MAX_COMMIT_FILES = 50     # a commit touching more than this is a sweep, not evidence of coupling
MIN_COMMITS = 5
MIN_RATIO = 0.6
MAX_USERS = 200           # a name used in more files than this says nothing about reach


def git(*args, cwd=None, timeout=20):
    """stdout of a git command, or None when git is absent, fails or times out."""
    try:
        r = subprocess.run(["git", *args], cwd=cwd or os.getcwd(), capture_output=True,
                           text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def is_git(cwd=None):
    return git("rev-parse", "--is-inside-work-tree", cwd=cwd) is not None


def _skip(path):
    return any(path == e.rstrip("/") or path.startswith(e) for e in EXCLUDE)


def _sha(path, cwd):
    try:
        with open(os.path.join(cwd, path), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _dirty(cwd, base="HEAD"):
    names = set()
    for out in (git("diff", "--name-only", base, cwd=cwd),
                git("ls-files", "--others", "--exclude-standard", cwd=cwd)):
        names.update(p for p in (out or "").splitlines() if p and not _skip(p))
    return sorted(names)


def baseline(cwd=None):
    """What the workspace looked like when the task began: the commit, and a content hash of
    every file that was already modified or untracked, so their state is not taken for the
    task's own work. -> {"head": sha or None, "dirty": {path: sha256 or None}}"""
    cwd = cwd or os.getcwd()
    head = git("rev-parse", "HEAD", cwd=cwd)
    if head is None:
        return {"head": None, "dirty": {}}
    return {"head": head.strip(), "dirty": {p: _sha(p, cwd) for p in _dirty(cwd)}}


def change(base, cwd=None):
    """What changed since `base` (from baseline(); None means "against HEAD").

    -> {"git": bool, "files": [paths], "added": {path: [lines]}, "lines": added + removed}
    A file already dirty at the start counts only if its content changed since; its whole
    difference from the starting commit is then attributed to the task (the starting content was
    not kept), which errs toward checking more.
    """
    cwd = cwd or os.getcwd()
    if not is_git(cwd):
        return {"git": False, "files": [], "added": {}, "lines": 0}
    head = (base or {}).get("head") or "HEAD"
    if git("cat-file", "-e", head + "^{commit}", cwd=cwd) is None:
        head = "HEAD"
    was = (base or {}).get("dirty") or {}
    files = [p for p in _dirty(cwd, head) if not (p in was and was[p] == _sha(p, cwd))]
    tracked = set((git("ls-files", cwd=cwd) or "").splitlines())
    added, lines = {}, 0
    in_tree = [p for p in files if p in tracked]
    if in_tree:
        cur = None
        for ln in (git("diff", "-U0", head, "--", *in_tree, cwd=cwd, timeout=60) or "").splitlines():
            if ln.startswith("+++ "):
                cur = ln[6:] if ln.startswith("+++ b/") else None
            elif ln.startswith("--- "):
                continue
            elif ln.startswith("+") and cur:
                added.setdefault(cur, []).append(ln[1:])
                lines += 1
            elif ln.startswith("-"):
                lines += 1
    for p in files:
        if p in tracked:
            continue
        try:
            with open(os.path.join(cwd, p), encoding="utf-8") as f:
                body = f.read(1_000_000).splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        added[p] = body
        lines += len(body)
    return {"git": True, "files": files, "added": added, "lines": lines}


def recent_commits(n=300, cwd=None):
    """[[paths], ...] for the last n commits, newest first. Sweeping commits are left out."""
    out = git("log", f"-n{n}", "--name-only", "--pretty=format:%x00", cwd=cwd, timeout=30)
    commits = []
    for block in (out or "").split("\x00"):
        paths = [p for p in block.splitlines() if p and not _skip(p)]
        if paths and len(paths) <= MAX_COMMIT_FILES:
            commits.append(paths)
    return commits


def coupled(files, commits):
    """Files that history says move with a changed file.

    -> [(changed file, other file, commits together, commits touching the changed file)],
    strongest first. Only pairs seen together in at least MIN_RATIO of at least MIN_COMMITS.
    """
    out = []
    for f in files:
        mine = [c for c in commits if f in c]
        if len(mine) < MIN_COMMITS:
            continue
        seen = {}
        for c in mine:
            for other in c:
                if other != f:
                    seen[other] = seen.get(other, 0) + 1
        for other, k in seen.items():
            if k / len(mine) >= MIN_RATIO:
                out.append((f, other, k, len(mine)))
    out.sort(key=lambda t: (-t[2] / t[3], -t[2], t[1]))
    return out


def _stem(path):
    base = os.path.basename(path)
    stem = base.split(".")[0]
    return os.path.basename(os.path.dirname(path)) if stem == "index" else stem


def users_of(files, cwd=None, timeout=10):
    """Files that refer to a changed code file by name, found without a parser.

    Looks for the file's name as the last segment of a quoted path (JS/TS style imports) or
    after `import` / `from` (Python style). -> ({changed file: [user paths]}, unknown) where
    unknown is True when a lookup failed, timed out, or a name is too common to mean anything.
    This is a name search: it misses dynamic and indirect use, and can match an unrelated file
    of the same name.
    """
    cwd = cwd or os.getcwd()
    users, unknown = {}, False
    for f in files:
        if not f.endswith(CODE_EXT):
            continue
        stem = _stem(f)
        if not re.match(r"^[A-Za-z0-9_.-]{2,}$", stem):
            continue
        s = re.escape(stem)
        pattern = (rf"""['"]([^'"]*/)?{s}(\.[A-Za-z]+)?['"]"""
                   rf"""|(from|import)[[:space:]]+([A-Za-z0-9_.]*\.)?{s}([^A-Za-z0-9_]|$)""")
        try:
            r = subprocess.run(["git", "grep", "-l", "-I", "-E", "-e", pattern],
                               cwd=cwd, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            unknown = True
            continue
        if r.returncode not in (0, 1):
            unknown = True
            continue
        hits = [p for p in r.stdout.splitlines() if p and p != f and not _skip(p)]
        if len(hits) > MAX_USERS:
            unknown = True
            continue
        if hits:
            users[f] = hits
    return users, unknown


def tracked_text(cwd=None, limit=5000, max_bytes=400_000):
    """{path: text} of tracked text files, for checking a new rule against the codebase."""
    cwd = cwd or os.getcwd()
    out = {}
    for p in (git("ls-files", cwd=cwd) or "").splitlines()[:limit]:
        if _skip(p):
            continue
        try:
            full = os.path.join(cwd, p)
            if os.path.getsize(full) > max_bytes:
                continue
            with open(full, encoding="utf-8") as f:
                out[p] = f.read()
        except (OSError, UnicodeDecodeError):
            continue
    return out
