#!/usr/bin/env python3
"""eaos_reach — what a change is, and what it reaches.

Works out, from git and nothing else: which files a task changed since it began and which lines
it added; which files usually change with them in past commits; and which files use them. It is
the "look outward from the change" half of the gate. stdlib only; must run on Python 3.9.

The rule this module keeps: "could not look" is never reported as "nothing found". Every answer
carries its own way of saying so, and a caller that wants to be strict must read it:

  change()          "error" (stop: nothing else in the answer can be trusted), "outside" (changed
                    paths above or beside the directory it ran in) and "unread" (changed files
                    whose added lines are not known, or not all known)
  baseline()        "error" (what was already modified could not be listed)
  rearranged()      a reason of its own for whatever it could not compare
  recent_commits()  None (history could not be read; [] means it was read and is empty)
  users_of()        its second value, unknown
  tracked_text()    .partial and .skipped on the dict it returns

Every path it returns is relative to the directory it ran in, also when that is below the top of
the git repository; a path outside that directory starts with "../", except in change()'s
"outside", which is relative to the top of the repository.

What it cannot see: coupling by meaning that neither commit history nor an import records. Only
a rule the human teaches covers that (eaos_rules).
"""
import hashlib
import os
import re
import stat
import subprocess
import time

RULES_FILE = "eaos.rules.json"
STATE_DIR = ".eaos"
CONTEXT_FILE = "eaos.context.md"            # the person's facts: printed into briefs, never part of a change
EXCLUDE = (STATE_DIR + "/", RULES_FILE, CONTEXT_FILE)     # exactly these, in the directory it runs in
JS_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte")
PY_EXT = (".py", ".pyi")
KNOWN_EXT = JS_EXT + PY_EXT   # the only languages whose imports the name search can express
CODE_EXT = KNOWN_EXT + (".go", ".rb", ".java", ".kt", ".kts", ".rs", ".php", ".cs", ".swift",
                        ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".m", ".mm", ".scala", ".dart",
                        ".ex", ".exs", ".erl", ".lua", ".pl", ".pm", ".sh", ".bash", ".zsh",
                        ".fish", ".ps1")
MAX_COMMIT_FILES = 50     # a commit touching more than this is a sweep, not evidence of coupling
MIN_COMMITS = 5
MIN_RATIO = 0.6
MAX_USERS = 200           # a name used in more files than this says nothing about reach
MAX_NEW_BYTES = 1_000_000  # how much of a new, untracked file is read for its added lines
MAX_LINE = 2000           # a longer line is matched by name alone, not by pattern
MAX_TEXT_BYTES = 64 * 1024 * 1024   # the most tracked text tracked_text() holds at once
UNHASHED = "?"            # something is there, and it cannot be hashed: never equal to anything
MAX_HEADS = 50            # more local branches than this are kept as one hash, not by name
MAX_STASH = 500           # stash entries remembered from the start of a task


def _run(args, cwd=None, timeout=20):
    """(exit code, stdout) of a git command; (None, "") when git is absent or timed out.

    Output is decoded here, by hand: text mode would turn a lone carriage return into a line
    break, and bytes that are not UTF-8 must not raise. Paths are never octal-quoted, and the
    locale is C so that `git grep` compares bytes: in a UTF-8 locale it silently passes over a
    line that is not valid UTF-8.

    Reading must leave the repository as it was: another session may be staging or committing
    in it. GIT_OPTIONAL_LOCKS=0 keeps `git status` and its kind from taking the index lock, but
    `git diff` does not obey it: it refreshes the index and writes it back unless
    diff.autoRefreshIndex is off. With that off, `diff --name-only` names a file whose content
    is unchanged and only its time differs, so nothing here asks it what changed; `--numstat`
    and the patch compare content and stay exact."""
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=off", "-c", "diff.autoRefreshIndex=false",
                            *args], cwd=cwd or os.getcwd(),
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                           env=dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, r.stdout.decode("utf-8", "replace")


def git(*args, cwd=None, timeout=20):
    """stdout of a git command, or None when git is absent, fails or times out."""
    code, out = _run(args, cwd, timeout)
    return out if code == 0 else None


def text_at(rev, path, cwd=None, limit=MAX_NEW_BYTES):
    """The text of `path` (from the directory it runs in) at commit `rev`, or None when it was not
    there, is binary or larger than `limit`, or git could not say."""
    if not rev or not re.fullmatch(r"[0-9a-fA-F]{7,64}", str(rev)):
        return None
    out = git("show", f"{rev}:./{path}", cwd=cwd)
    if out is None or len(out) > limit or "\0" in out[:8000]:
        return None
    return out


# ---- files tied to others by convention
# A framework can tie a file to another by where it sits and what it is called: no import names
# it, and history may never have moved the two together. These are the conventions known here.
# Each one: what it is, how to tell that a directory or a file is under it, which file is tied,
# and why, in words a maker can act on. A repository's own ties belong in its rules file
# (`together`, `note`); this list is only what holds in any repository that uses the framework.
_SRC = r"(?:[cm]?[jt]sx?|vue|svelte)"
CONVENTIONS = (
    # a route directory of the Next.js app router: page.* is the page, loading.* its skeleton
    {"name": "loading state", "beside": re.compile(rf"^page\.{_SRC}$"), "tied": re.compile(rf"^loading\.{_SRC}$"),
     "why": "the loading skeleton of this route: it is drawn in the shape of the page, so a change to "
            "the page's layout belongs there too"},
    # Storybook: X.stories.* renders X with fixed props
    {"name": "stories", "stem": True, "tied": r"^{stem}\.stories\.(?:[cm]?[jt]sx?|mdx)$",
     "why": "the stories of {file}: they render it with fixed props, so changed props or variants "
            "belong there too"},
)
MAX_DIR_FILES = 400     # a directory with more entries than this is not read for conventions
_ENTRY = re.compile(rf"^(?:page|loading|layout|error|global-error|not-found|template|default|route)\.{_SRC}$")


def framework_entry(path, cwd=None):
    """True for a file the framework finds by its name and place, and nothing imports by path: a
    Next.js route's page, loading, layout and the like, in a directory that holds a page or below
    an `app` directory. A search for files that name it finds only its namesakes (every other
    route has a loading file too), so the gate does not ask who uses it."""
    base = os.path.basename(path)
    if not _ENTRY.match(base):
        return False
    d = os.path.dirname(path)
    if "app" in d.split("/"):
        return True
    try:
        names = os.listdir(os.path.join(cwd or os.getcwd(), d) if d else (cwd or os.getcwd()))
    except OSError:
        return False
    return any(CONVENTIONS[0]["beside"].match(n) for n in names)


def tied_by_convention(files, cwd=None):
    """Files a known convention ties to `files` (paths from the directory this runs in) and
    that are not among them -> [(tied path, the file it is tied to, why)], each tied path once.
    Only the directory of each file is read. A directory that cannot be read ties nothing."""
    cwd = cwd or os.getcwd()
    given, out, seen, dirs = set(files), [], set(), {}
    for f in files:
        d = os.path.dirname(f)
        if d not in dirs:
            try:
                names = sorted(os.listdir(os.path.join(cwd, d) if d else cwd))
            except OSError:
                names = []
            dirs[d] = names if len(names) <= MAX_DIR_FILES else []
        names, base = dirs[d], os.path.basename(f)
        stem = base.split(".")[0]
        for c in CONVENTIONS:
            if c.get("stem"):
                if ".stories." in base or not stem:
                    continue
                tied = re.compile(c["tied"].replace("{stem}", re.escape(stem)))
            else:
                if not any(c["beside"].match(n) for n in names):
                    continue
                tied = c["tied"]
            for n in names:
                path = os.path.join(d, n) if d else n
                if tied.match(n) and path not in given and path not in seen \
                        and os.path.isfile(os.path.join(cwd, path)):
                    seen.add(path)
                    out.append((path, f, c["why"].replace("{file}", base)))
    return out


# ---- the work tree as a git tree, to say later what changed since
def worktree_tree(cwd=None):
    """The id of a git tree holding the work tree as it stands: tracked files as they are now and
    untracked files git does not ignore, without the runtime's own directory. Made with an index
    of its own, so the real index, HEAD and every file stay as they were; the only trace is
    unreferenced objects, which git clears in time. None outside a repository or on any failure."""
    cwd = cwd or os.getcwd()
    if not is_git(cwd):
        return None
    import tempfile
    fd, index = tempfile.mkstemp(prefix="eaos-index-")
    os.close(fd)
    os.remove(index)        # git wants to create it
    env = dict(os.environ, GIT_INDEX_FILE=index, GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    try:
        for args in (["add", "-A", "--", ".", f":(exclude){STATE_DIR}"], ["write-tree"]):
            r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=60, env=env)
            if r.returncode != 0:
                return None
        tree = r.stdout.decode("utf-8", "replace").strip()
        return tree if re.match(r"^[0-9a-f]{40,64}$", tree) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    finally:
        with_suffix = (index, index + ".lock")
        for path in with_suffix:
            try:
                os.remove(path)
            except OSError:
                pass


def changed_between(tree_a, tree_b, cwd=None):
    """Paths that differ between two trees made by worktree_tree, or None when that cannot be told."""
    if not tree_a or not tree_b:
        return None
    out = git("diff", "--name-only", "-z", tree_a, tree_b, cwd=cwd)
    return None if out is None else sorted(x for x in out.split("\0") if x)


def _where(cwd):
    """(top of the work tree, cwd below it as "dir/" or "") or None outside a work tree."""
    out = git("rev-parse", "--show-toplevel", "--show-prefix", cwd=cwd)
    parts = (out or "").split("\n")
    return (parts[0], parts[1]) if len(parts) >= 2 and parts[0] else None


def is_git(cwd=None):
    """True inside the work tree of a git repository (not inside its .git directory)."""
    return _where(cwd or os.getcwd()) is not None


def _rel(path, prefix):
    """A path relative to the top of the repository, made relative to the directory `prefix`."""
    if path.startswith(prefix):
        return path[len(prefix):]
    here, there = prefix.rstrip("/").split("/"), path.split("/")
    n = 0
    while n < len(here) and n < len(there) - 1 and here[n] == there[n]:
        n += 1
    return "../" * (len(here) - n) + "/".join(there[n:])


def _skip(path):
    """EAOS's own state directory and the one rules file, by exact name, where it runs. The
    runtime writes both itself; it watches the rules file by hash (file_hash)."""
    return path in (RULES_FILE, CONTEXT_FILE) or path == STATE_DIR or path.startswith(STATE_DIR + "/")


def _open_regular(full):
    """Open a regular file for reading, or raise OSError. Never follows a link, never waits on
    a pipe or a device."""
    fd = os.open(full, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def file_hash(path, cwd=None):
    """A content hash of one path, to tell whether it changed between two moments.

    -> sha256 hex of a regular file; "link:" + sha256 of the target string for a symbolic link
    (the file behind it is never opened); None when nothing is there; UNHASHED when something is
    there that cannot be read (a directory, a pipe, no permission). UNHASHED never counts as
    "the same as before"."""
    full = os.path.join(cwd or os.getcwd(), path)
    try:
        mode = os.lstat(full).st_mode
        if stat.S_ISLNK(mode):
            target = os.readlink(full).encode("utf-8", "surrogateescape")
            return "link:" + hashlib.sha256(target).hexdigest()
        h = hashlib.sha256()
        with _open_regular(full) as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError):
        return UNHASHED


def _same(was, key, full):
    """True only when `key` was hashed at the start and hashes the same now."""
    if key not in was:
        return False
    now = file_hash(full)
    return now == was[key] and now != UNHASHED


def _commit(rev, top):
    return (git("rev-parse", "--verify", "--quiet", rev + "^{commit}", cwd=top) or "").strip() or None


def _empty_tree(top):
    return (git("hash-object", "-t", "tree", os.devnull, cwd=top) or "").strip() or None


def _untracked(top):
    out = git("ls-files", "--others", "--exclude-standard", "-z", cwd=top)
    return None if out is None else [p for p in out.split("\0") if p]


def _refs(top):
    """(the branch checked out, or "" on a detached HEAD; {local branch: tip}; the tip of the
    stash, or None when it is empty), or None when git could not list them. One git call, two
    when no branch with a commit is checked out."""
    out = git("for-each-ref", "--format=%(HEAD)%00%(refname)%00%(objectname)", "refs/heads", "refs/stash", cwd=top)
    if out is None:
        return None
    branch, heads, stash = "", {}, None
    for rec in out.split("\n"):
        star, _, rest = rec.partition("\0")
        name, _, sha = rest.partition("\0")
        if name == "refs/stash":
            stash = sha
        elif name.startswith("refs/heads/"):
            heads[name[len("refs/heads/"):]] = sha
            if star == "*":
                branch = name[len("refs/heads/"):]
    if not branch:      # a detached HEAD, or a branch that has no commit yet
        branch = (git("symbolic-ref", "--short", "-q", "HEAD", cwd=top) or "").strip()
    return branch, heads, stash


def _heads_mark(heads):
    """The tips of the other local branches, to compare later: by name while they are few."""
    if len(heads) <= MAX_HEADS:
        return dict(heads)
    return hashlib.sha256(repr(sorted(heads.items())).encode("utf-8", "replace")).hexdigest()


def _exclude_hash(top):
    """A hash of the repository's own ignore file, .git/info/exclude: None when there is none."""
    dot = os.path.join(top, ".git")
    if os.path.isdir(dot) and not any(k in os.environ for k in ("GIT_DIR", "GIT_COMMON_DIR")):
        path = os.path.join(dot, "info", "exclude")
    else:               # a linked work tree or a submodule: git knows where its files are
        out = git("rev-parse", "--git-path", "info/exclude", cwd=top)
        if not out:
            return UNHASHED
        path = os.path.join(top, out.rstrip("\n"))
    return file_hash(path)


def _standing(top):
    """Where the work tree stands besides what its files hold, for rearranged() to compare:
    {"branch", "heads", "stash", "exclude"}. The first three are None when git could not say."""
    out = {"branch": None, "heads": None, "stash": None, "exclude": _exclude_hash(top)}
    refs = _refs(top)
    if refs is not None:
        branch, heads, tip = refs
        heads.pop(branch, None)
        entries = []
        if tip is not None:
            listed = git("stash", "list", "--format=%H", cwd=top)
            entries = None if listed is None else listed.split()[:MAX_STASH]
        out.update(branch=branch, heads=_heads_mark(heads), stash=entries)
    return out


def _same_as_commit(top, against, paths):
    """The paths among these that hold in the work tree exactly what the commit `against` holds.

    With the index not refreshed, `git diff --numstat` prints "-\\t-" for a binary file whose
    time differs from the index without comparing it: a copied or restored work tree would give
    every font and image as changed. Each such path is compared here by content (the hash git
    would store for it, clean filters applied) and by file mode. Anything that cannot be
    compared (git failing, a missing file, a link, a submodule) is not in the answer, and so
    stays a change."""
    paths = [p for p in paths if os.path.isfile(os.path.join(top, p))
             and not os.path.islink(os.path.join(top, p))]
    same = set()
    if not paths:
        return same
    modes = git("config", "--type=bool", "--get", "core.fileMode", cwd=top)
    modes = (modes or "true").strip() != "false"          # unset: git compares modes
    for i in range(0, len(paths), 100):
        part = paths[i:i + 100]
        tree = git("ls-tree", "-z", against, "--", *part, cwd=top, timeout=60)
        hashes = git("hash-object", "--", *part, cwd=top, timeout=60)
        if tree is None or hashes is None:
            continue
        hashes = hashes.split("\n")[:len(part)]
        if len(hashes) != len(part):
            continue
        held = {}
        for rec in tree.split("\0"):
            meta, tab, path = rec.partition("\t")
            meta = meta.split()
            if tab and len(meta) == 3 and meta[1] == "blob":
                held[path] = (meta[0], meta[2])
        for path, sha in zip(part, hashes):
            mode, was = held.get(path, (None, None))
            if was is None or was != sha.strip() or mode not in ("100644", "100755"):
                continue
            try:
                runs = bool(os.stat(os.path.join(top, path)).st_mode & 0o100)
            except OSError:
                continue
            if not modes or runs == (mode == "100755"):
                same.add(path)
    return same


def baseline(cwd=None):
    """What the workspace looked like when the task began: the commit, and a content hash of
    every path that was already modified or untracked, so their state is not taken for the
    task's own work.

    -> {"head": sha or None, "dirty": {path: hash}, "outside": {path from the top: hash},
        "git": bool, "error": None or what failed}
    "head" is None outside a git repository ("git" False) and in a repository with no commit yet
    ("git" True). "outside" is the same as "dirty" for paths that are not below the directory it
    ran in. With "error" set the hashes are missing, and change() will take everything that
    differs from the starting commit for the task's work: more to check, never less.

    Inside a repository it also holds where the work tree stood, for rearranged(): "branch" (""
    on a detached HEAD), "heads" (the tips of the other local branches, or one hash of them when
    there are many), "stash" (the entries it held) and "exclude" (a hash of .git/info/exclude)."""
    cwd = cwd or os.getcwd()
    out = {"head": None, "dirty": {}, "outside": {}, "git": False, "error": None}
    where = _where(cwd)
    if where is None:
        return out
    top, prefix = where
    out["git"] = True
    out["head"] = _commit("HEAD", top)
    out.update(_standing(top))
    against = out["head"] or _empty_tree(top)
    # --numstat, never --name-only: with the index not refreshed, --name-only names every file
    # whose time differs from the index (all of them in a copied or restored work tree), and
    # each would be taken for a path modified before the task. --numstat compares content.
    stat = None if against is None else git("diff", "--numstat", "-z", *_DIFF, against, "--", cwd=top,
                                            timeout=60)
    others = _untracked(top)
    if stat is None or others is None:
        out["error"] = "git could not list what was already modified or untracked here"
        return out
    names, uncompared = set(), []
    for rec in stat.split("\0"):
        if rec:
            a, d, path = (rec.split("\t", 2) + ["", ""])[:3]
            if not path:
                out["error"] = "git diff --numstat printed something that could not be read"
                return out
            names.add(path)
            if "-" in (a, d):
                uncompared.append(path)
    names -= _same_as_commit(top, against, uncompared)
    for t in sorted(names | set(others)):
        if not t.startswith(prefix):
            out["outside"][t] = file_hash(os.path.join(top, t))
        elif not _skip(t[len(prefix):]):
            out["dirty"][t[len(prefix):]] = file_hash(os.path.join(top, t))
    return out


def _listed(items, n=3):
    items = list(items)
    return ", ".join(items[:n]) + (f", +{len(items) - n} more" if len(items) > n else "")


# What an ignore file may hide without hiding anybody's work: what tools write (2026-12-07; a
# new repository adds a .gitignore for these, and that alone sent every such task to the checker).
BUILD_OUTPUT_DIRS = {"__pycache__", "node_modules", ".eaos", "dist", "build", ".venv", "venv",
                     "coverage", ".next", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
                     ".cache", ".turbo", "out", "target", ".idea", ".vscode", "htmlcov"}
BUILD_OUTPUT_FILES = re.compile(r"(?:\.pyc|\.pyo|\.log|\.db|\.db-wal|\.db-shm|\.db-journal|"
                                r"\.sqlite3?|\.coverage|\.DS_Store|\.tsbuildinfo|\.swp)$|^\.DS_Store$|^\.coverage$")


def ignored_work(top):
    """Untracked paths git ignores now that are not tool output: work an ignore rule may hide.
    [] when everything ignored is tool output; None when git could not say (never "nothing")."""
    out = git("ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory", cwd=top)
    if out is None:
        return None
    left = []
    for p in (x for x in out.split("\0") if x):
        parts = [q for q in p.rstrip("/").split("/") if q]
        if any(q in BUILD_OUTPUT_DIRS for q in parts) or (parts and BUILD_OUTPUT_FILES.search(parts[-1])):
            continue
        left.append(p.rstrip("/"))
    return sorted(left)


def rearranged(base, changed=(), cwd=None):
    """What says the work tree was rearranged since baseline(). The task's work may then sit
    where change() does not look: on another branch, in the stash, behind an ignore rule.

    -> [reason, ...], empty when nothing says so. changed: the paths change() found (files and
    outside), to see ignore files among them.

    A reason is given when: another branch is checked out; a local branch other than the one
    the task started on has a tip that no branch had at the start and that is not the tip of the
    task's own branch (work committed aside, and the branch switched back); the stash holds an entry it did not hold; .git/info/exclude is not
    what it was; a .gitignore is among the changed paths. Commits on the branch the task started
    on are its work in plain sight, and no reason. What could not be compared (git failing, a
    baseline with nothing recorded) is a reason too.

    It does not see: a commit made and then dropped from every branch; a new .gitignore that
    ignores itself; the user's global ignore file; a tracked file git was told to skip
    (skip-worktree, assume-unchanged)."""
    cwd = cwd or os.getcwd()
    where = _where(cwd)
    base = base if isinstance(base, dict) else None
    if where is None or (base is not None and not base.get("git", base.get("head") is not None)):
        return []
    top, base, reasons, blind = where[0], base or {}, [], []
    refs = _refs(top)
    if refs is None or any(base.get(k) is None for k in ("branch", "heads", "stash")):
        blind += ["the branch", "the stash"]
    else:
        (branch, heads, tip), was = refs, base["branch"]
        if branch != was:
            reasons.append(f"the branch changed during the task ({was or 'detached HEAD'} -> "
                           f"{branch or 'detached HEAD'})")
        own = heads.pop(was, None)      # the tip of the task's own branch: work in plain sight
        mark = _heads_mark(heads)
        if isinstance(mark, dict) and isinstance(base["heads"], dict):
            known = set(base["heads"].values()) | set(base["stash"]) | {base.get("head"), own}
            moved = sorted(n for n, sha in mark.items()
                           if n != branch and base["heads"].get(n) != sha and sha not in known)
            if moved:
                reasons.append(f"another branch moved during the task ({_listed(moved)})")
        elif mark != base["heads"]:
            reasons.append("another branch moved during the task")
        if tip is not None and tip not in base["stash"]:
            reasons.append("the stash holds an entry made during the task")
    now = _exclude_hash(top)
    if "exclude" not in base or UNHASHED in (base["exclude"], now):
        blind.append(".git/info/exclude")
    elif now != base["exclude"]:
        reasons.append(".git/info/exclude changed during the task")
    ignores = [p for p in changed if os.path.basename(p) == ".gitignore"]
    if ignores:
        hidden = ignored_work(top)
        if hidden is None:
            reasons.append(f"an ignore file changed during the task ({_listed(ignores)}) and what it "
                           f"hides could not be listed")
        elif hidden:
            reasons.append(f"an ignore file changed during the task ({_listed(ignores)}) and hides "
                           f"{_listed(hidden)}")
    if blind:
        reasons.append((", ".join(blind[:-1]) + " and " + blind[-1] if len(blind) > 1 else blind[0])
                       + " could not be compared with the start of the task")
    return reasons


_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _unquote(s):
    """A path git printed in double quotes with C escapes, as the path."""
    body, out, i = s[1:max(s.rfind('"'), 1)], bytearray(), 0
    while i < len(body):
        c, nxt = body[i], body[i + 1:i + 2]
        if c == "\\" and nxt in _ESCAPES:
            out.append(_ESCAPES[nxt])
            i += 2
        elif c == "\\" and re.match(r"[0-3][0-7]{2}", body[i + 1:i + 4]):
            out.append(int(body[i + 1:i + 4], 8))
            i += 4
        else:
            out += c.encode("utf-8", "replace")
            i += 1
    return out.decode("utf-8", "replace")


def _header_path(rest):
    """The path on a `--- ` or `+++ ` line without its a/ or b/; None for /dev/null."""
    if rest.startswith('"'):
        rest = _unquote(rest)
    elif rest.endswith("\t"):       # git puts a tab after a name that holds a space
        rest = rest[:-1]
    if rest == "/dev/null":
        return None
    return rest[2:] if rest[:2] in ("a/", "b/") else None


_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")


def _added_lines(patch):
    """{path: [added line, ...]} from the output of the `git diff -U0` that change() runs.

    Lines end at "\\n" and nowhere else. Inside a hunk the counts on its `@@` line decide what
    each line is, so an added line that looks like a header is still an added line. A `+++`
    line names a file only straight after the `---` line of a file header."""
    added, cur, minus, old, new, bucket = {}, None, False, 0, 0, None
    for ln in patch.split("\n"):
        if old or new:
            c = ln[:1]
            if c == "+" and new:
                new -= 1
                bucket.append(ln[1:-1] if ln.endswith("\r") else ln[1:])
                continue
            if c == "-" and old:
                old -= 1
                continue
            if c == "\\":
                continue
            if c in (" ", "") and old and new:
                old, new = old - 1, new - 1
                continue
            old = new = 0           # not what the counts promised: the caller's cross-check sees it
        if ln.startswith("diff --git "):
            cur, minus = None, False
        elif ln.startswith("--- "):
            cur, minus = _header_path(ln[4:]), True
        elif ln.startswith("+++ ") and minus:
            cur, minus = _header_path(ln[4:]) or cur, False
        elif ln.startswith("@@ ") and cur is not None and not minus:
            m = _HUNK.match(ln)
            if m:
                old, new = (1 if g is None else int(g) for g in m.groups())
                bucket = added.setdefault(cur, [])
    return added


def _new_file_lines(full):
    """The lines of a file git does not track yet -> (lines or None, why it is not all known)."""
    try:
        mode = os.lstat(full).st_mode
        if stat.S_ISLNK(mode):
            return [os.readlink(full)], None
        if stat.S_ISDIR(mode):
            return None, "a directory git does not look into (a repository inside this one)"
        with _open_regular(full) as f:
            data = f.read(MAX_NEW_BYTES + 1)
    except (OSError, ValueError):
        return None, "could not be read"
    if b"\0" in data[:8000]:
        return None, "binary: there are no lines to read"
    why = None
    if len(data) > MAX_NEW_BYTES:
        data, why = data[:MAX_NEW_BYTES], f"larger than {MAX_NEW_BYTES} bytes: only the start was read"
    lines = data.decode("utf-8", "replace").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [ln[:-1] if ln.endswith("\r") else ln for ln in lines], why


_DIFF = ("--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")


def change(base, cwd=None):
    """What changed since `base` (from baseline(); None means "against HEAD").

    -> {"git": bool, "files": [paths], "added": {path: [lines]}, "lines": added + removed,
        "error": None or str, "outside": [paths from the top], "unread": {path: why}}

    "error": git could not say what changed (a command failed or timed out, the index is
      corrupt, the starting commit is gone). "files" is then empty and means nothing: stop.
    "outside": paths changed in this git repository that are not below the directory it ran
      in. They are not in "files" and no rule saw them: reach unknown.
    "unread": files in "files" whose added lines are missing or incomplete in "added" (binary,
      too large, unreadable, a repository inside this one, or a diff that did not account for
      every line git counted). A rule that reads added lines has not seen them.

    A file already dirty at the start counts only if its content changed since; its whole
    difference from the starting commit is then attributed to the task (the starting content was
    not kept), which errs toward checking more. A renamed file is its old path, deleted, and its
    new path, added. A baseline with no commit (taken outside git, or before the first commit)
    is compared against the empty tree: everything present counts, less what it hashed.
    """
    cwd = cwd or os.getcwd()
    out = {"git": False, "files": [], "added": {}, "lines": 0, "outside": [], "unread": {}, "error": None}
    where = _where(cwd)
    if where is None:
        return out
    top, prefix = where
    out["git"] = True

    def stop(why):
        return dict(out, files=[], added={}, lines=0, outside=[], unread={}, error=why)

    head = (base or {}).get("head")
    if head:
        if not re.fullmatch(r"[0-9a-fA-F]{7,64}", str(head)) or _commit(str(head), top) is None:
            return stop(f"the commit this task started from ({str(head)[:12]}) is not in this "
                        f"repository, so what the task changed cannot be worked out")
        against = str(head)
    else:
        against = (None if base else _commit("HEAD", top)) or _empty_tree(top)
        if against is None:
            return stop("git could not name a commit to compare against")

    stat_out = git("diff", "--numstat", "-z", *_DIFF, against, "--", cwd=top, timeout=60)
    if stat_out is None:
        return stop("git diff failed or timed out, so what changed is not known")
    counts = {}
    for rec in stat_out.split("\0"):
        if rec:
            a, d, path = (rec.split("\t", 2) + ["", ""])[:3]
            if not path or not all(x == "-" or x.isdigit() for x in (a, d)):
                return stop("git diff --numstat printed something that could not be read")
            counts[path] = None if "-" in (a, d) else (int(a), int(d))
    for path in _same_as_commit(top, against, [p for p, c in counts.items() if c is None]):
        del counts[path]        # a binary file git did not compare, and that is what it was
    others = _untracked(top)
    if others is None:
        return stop("git could not list untracked files, so new files are not known")
    others = set(others)

    # Also every path that was dirty at the start: one the task put back or removed no longer
    # differs from the starting commit, and it is still something the task changed.
    was, was_out = ((base or {}).get(k) or {} for k in ("dirty", "outside"))
    mine = []                                   # (path from cwd, path from the top)
    for t in sorted(set(counts) | others | {prefix + rel for rel in was} | set(was_out)):
        full = os.path.join(top, t)
        if not t.startswith(prefix):
            if not _same(was_out, t, full):
                out["outside"].append(t)
        elif not _skip(t[len(prefix):]) and not _same(was, t[len(prefix):], full):
            mine.append((t[len(prefix):], t))
    out["files"] = [rel for rel, _ in mine]

    patch = {}
    if any(t in counts and t not in others for _, t in mine):
        text = git("diff", "-U0", *_DIFF, "--src-prefix=a/", "--dst-prefix=b/",
                   "--inter-hunk-context=0", "--submodule=short", against, "--", cwd=top, timeout=60)
        if text is None:
            return stop("git diff failed or timed out, so the added lines are not known")
        patch = _added_lines(text)
    for rel, t in mine:
        if t in others:
            body, why = _new_file_lines(os.path.join(top, t))
            if counts.get(t):
                out["lines"] += counts[t][1]    # it was tracked at the start: those lines went
        elif t not in counts:
            body, why = None, None              # put back to the starting commit, or removed
        elif counts[t] is None:
            body, why = None, "binary: git shows no lines for it"
        else:
            body, (a, d) = patch.get(t) or [], counts[t]
            out["lines"] += d
            why = None if len(body) == a else (f"its diff could not be read: {len(body)} of {a} "
                                               f"added line(s) seen")
        if why:
            out["unread"][rel] = why
        if body:
            out["added"][rel] = body
            out["lines"] += len(body)
    return out


def recent_commits(n=300, cwd=None):
    """[[paths], ...] for the last n commits, newest first, or None when history cannot be read
    (not a repository, no commit yet, git failed or timed out). None is not "no history": a
    caller must say that coupling is unknown. Sweeping commits are left out.

    A file renamed in one of these commits carries its history with it: paths in older commits
    are given under the name the file has now."""
    cwd = cwd or os.getcwd()
    where = _where(cwd)
    if where is None:
        return None
    top, prefix = where
    out = git("log", f"-n{int(n)}", "--name-status", "-M", "-z", "--format=%x01", "--no-color",
              "--no-show-signature", "--diff-merges=off", cwd=top, timeout=30)
    if out is None:
        return None
    toks, i, raw, now = out.split("\0"), 0, [], {}
    while i < len(toks):
        t = toks[i].lstrip("\n")
        i += 1
        if t == "\x01":
            raw.append([])
        elif t and raw:
            if t[0] in "RC" and i + 1 < len(toks):
                old, new = toks[i], toks[i + 1]
                i += 2
                raw[-1].append(now.get(new, new))
                if t[0] == "R":
                    now[old] = now.get(new, new)
            elif i < len(toks):
                raw[-1].append(now.get(toks[i], toks[i]))
                i += 1
        elif t:
            return None             # not the shape that was asked for
    commits = []
    for c in raw:
        paths = [p for p in (_rel(t, prefix) for t in dict.fromkeys(c)) if not _skip(p)]
        if paths and len(paths) <= MAX_COMMIT_FILES:
            commits.append(paths)
    return commits


def coupled(files, commits):
    """Files that history says move with a changed file.

    -> [(changed file, other file, commits together, commits touching the changed file)],
    strongest first. Only pairs seen together in at least MIN_RATIO of at least MIN_COMMITS.
    `commits` is what recent_commits() returned; None (history unreadable) gives [] here, and
    it is the caller, holding the None, that must report coupling as unknown.
    """
    out = []
    for f in files:
        mine = [c for c in commits or [] if f in c]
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


# The same pattern text is given to `git grep -E` and to Python's re, so it uses only what both
# read alike: a real tab and carriage return, no backslash classes, no POSIX classes.
_Q, _NQ, _W, _NW, _SP = "['\"`]", "[^'\"`]", "[A-Za-z0-9_]", "[^A-Za-z0-9_]", "[ \t]"
_DOTTED = "([A-Za-z0-9_.]*\\.)?"
_PATTERNS = {
    # the name as the last segment of a quoted path, with any extensions: './lib/name.js'
    "quoted": _Q + "(" + _NQ + "*/)?%s(\\.[A-Za-z0-9]+)*([?#]" + _NQ + "*)?" + _Q,
    # the same for a one-character name, which must follow a slash to mean anything
    "quoted1": _Q + _NQ + "*/%s(\\.[A-Za-z0-9]+)*([?#]" + _NQ + "*)?" + _Q,
    # a whole file name as the last segment of a quoted path: './config.json'
    "path": _Q + "(" + _NQ + "*/)?%s([?#]" + _NQ + "*)?" + _Q,
    # straight after from / import, dotted or not: `from lib.name import x`, `import name`
    "direct": "(^|" + _NW + ")(from|import)" + _SP + "+" + _DOTTED + "%s(" + _NW + "|$)",
    # Python: later in an import list: `from lib import util, name`
    "pylist": "(^|" + _NW + ")import" + _SP + ".*[,(]" + _SP + "*" + _DOTTED + "%s(" + _NW + "|$)",
    # Python: alone on a line of a parenthesised import list: `    name,`
    "pyline": "^" + _SP + "*%s(" + _SP + "+as" + _SP + "+" + _W + "+)?" + _SP + "*,?" + _SP + "*(#.*)?\r?$",
}
_PY_ONLY = ("pylist", "pyline")     # these count only when the file that matches is Python
_QUOTED = ("quoted", "quoted1", "path")
WRITING_EXT = (".md", ".markdown", ".txt", ".rst", ".adoc")    # as the runtime's WRITING
_BATCH = 40                         # changed files per `git grep`


def _ere(name):
    return re.sub(r"([.\[()*+?{|^$\\])", r"\\\1", name)


def _search_plan(f, cwd):
    """How to look for the users of one changed path -> (name, [pattern kinds], known).

    name is None when the path cannot be searched for at all. known is False when a search can
    be made but cannot be trusted to find the users: a language whose imports do not name the
    file, a script with no extension, or a path that cannot be read to tell."""
    norm = os.path.normpath(f)
    base = os.path.basename(norm)
    ext = os.path.splitext(base)[1]
    ext = ext.lower()
    if ext in CODE_EXT:
        name = _stem(base)
        if base in ("__init__.py", "mod.rs") or name == "index":
            name = os.path.basename(os.path.dirname(norm))
        kinds = ["quoted" if len(name) > 1 else "quoted1", "direct"]
        kinds += list(_PY_ONLY) if ext in PY_EXT else []
        known = ext in KNOWN_EXT
    else:
        name, kinds, known = base, ["path"], True
        if not ext:                 # no extension: a script is code, and so is what cannot be read
            try:
                with _open_regular(os.path.join(cwd, norm)) as fh:
                    known = fh.read(2) != b"#!"
            except (OSError, ValueError):
                known = False
    if not name or name in (".", "..") or re.search("['\"`\\\\\x00-\x1f\x7f]", name):
        return None, [], False
    return name, kinds, known


def _stem(base):
    """A code file's name without its extension, and without the .d of a JS/TS declaration file."""
    root, ext = os.path.splitext(base)
    return root[:-2] if ext.lower() in JS_EXT and root.endswith(".d") else root


def _dirs_named(quoted):
    """The directories a quoted path names before its last segment, and whether it is given from
    the file system's root or a home (/..., ~/...), without the quotes, a query or fragment, a
    leading ./ or ../, or a root alias (@/, ~/, $lib/): '`./platform/src/a.ts`' -> ([platform, src], False).
    The path is the last word between the quotes: prose before it ("Why? see a/b.ts") is not part of it."""
    words = quoted[1:-1].split()
    word = re.split("[?#]", words[-1], maxsplit=1)[0] if words else ""
    absolute = word.startswith("/") or word == "~" or word.startswith("~/")
    segs = [x for x in word.split("/") if x]
    while segs and (segs[0] in (".", "..") or segs[0][:1] in "@~$#"):
        segs = segs[1:]
    return segs[:-1], absolute


def _agrees(named, absolute, dirs):
    """True when the directories writing names before a file's name are that file's: one ends the
    other. A bare name agrees with any file; a path given from elsewhere (/home/me/app/src) agrees
    with src/ when it ends with it. A file at the top has no directories to end a relative path,
    so `platform/package.json` does not name ./package.json, but /home/me/repo/package.json does."""
    if len(named) <= len(dirs):
        return dirs[len(dirs) - len(named):] == named
    return (bool(dirs) or absolute) and named[len(named) - len(dirs):] == dirs


def _direct_agrees(line, m, dirs):
    """For a `direct` match in writing: True when it reads as an import, not as English, and its
    packages agree with the file's directories. `from a.b.name import x` names a/b/name; `from a.b
    import name` names a/b/name; `import a.name` names a/name. "comes from route to" names nothing."""
    named = [x for x in (m.group(3) or "").split(".") if x]
    if m.group(2) == "from":
        if not re.match("[ \t]+import([ \t(]|$)", line[m.end() - len(m.group(4)):]):
            return False
    else:
        before = re.search("(^|[^A-Za-z0-9_])from[ \t]+([A-Za-z0-9_.]+)[ \t]+$", line[:m.start(2)])
        if before:
            named = [x for x in before.group(2).split(".") if x] + named
    return _agrees(named, False, dirs)


def _names_it(k, rx, line, dirs, prose, py):
    """True when one pattern kind finds the changed file named in this line. In writing whose
    file's directories are known, the directories named with it must agree with the file's."""
    if k in _PY_ONLY and not py:
        return False
    if not prose or dirs is None:
        return rx.search(line) is not None
    if k in _QUOTED:
        return any(_agrees(*_dirs_named(m.group(0)), dirs) for m in rx.finditer(line))
    if k == "direct":
        return any(_direct_agrees(line, m, dirs) for m in rx.finditer(line))
    return rx.search(line) is not None


def users_of(files, cwd=None, timeout=10, writing=False):
    """Files that refer to a changed file by name, found without a parser.

    -> ({changed file: [user paths]}, unknown)

    A JS/TS or Python file is looked for by its name without extension (its directory for
    index.*, __init__.py and mod.rs): as the last segment of a quoted path, in '', "" or ``, or
    in a from / import statement. Any other file that is not code (json, css, an image) is
    looked for by its whole name as the last segment of a quoted path. Untracked files are
    searched too.

    unknown is True when the answer cannot be trusted to hold every user: a changed file in a
    language whose imports this search cannot express (anything in CODE_EXT outside KNOWN_EXT,
    and a script with no extension), a name that cannot be searched for or is used in more than
    MAX_USERS files, a failed lookup, or the time budget `timeout` (seconds, for the whole
    call) running out. What was found is still returned. This is a name search: it misses
    dynamic and indirect use, and can match an unrelated file of the same name.

    writing=True asks only after the writing among the users: a changed file's language then
    does not make the answer unknown, since a README names deploy.sh or build.go by its path as
    it names a .ts file. Such a file is then looked for by its whole name, as a quoted path:
    writing that names main.ts or `main` does not name main.go. Every other reason still does.

    Writing (WRITING_EXT) that names a file by a path with directories names this file only if
    those directories end its own path, or its path ends them: `resume/refine/route.test.ts`
    does not name webhooks/razorpay/route.test.ts. In writing, from / import names a file only
    as an import does (`from a.b import name`), with packages that agree the same way: "comes
    from route to" names nothing. Code is not held to that: an import's directories can be an
    alias's (@/, $lib, a bundler's renamed directory), not the file's.
    """
    cwd = cwd or os.getcwd()
    users, unknown, plans = {}, False, []
    for f in files:
        name, kinds, known = _search_plan(f, cwd)
        if writing and not known and name is not None:     # its stem's characters were already checked
            name, kinds, known = os.path.basename(os.path.normpath(f)), ["path"], True
        unknown = unknown or not known
        if name is not None:
            plans.append((f, os.path.normpath(f), name,
                          [(k, re.compile(_PATTERNS[k] % _ere(name))) for k in kinds]))
    if not plans:
        return users, unknown
    where = _where(cwd)
    if where is None:
        return users, True
    top, prefix = where
    # each changed file's directories from the top, up to the segment its name is looked for as
    dirs = {}
    for f, norm, name, _ in plans:
        segs = os.path.normpath(os.path.join(prefix, norm)).replace(os.sep, "/").split("/")
        # as _search_plan names it: index.ts, index.d.ts, __init__.py and mod.rs by their directory
        by_dir = (segs[-1] in ("__init__.py", "mod.rs")
                  or (os.path.splitext(segs[-1])[1].lower() in CODE_EXT and _stem(segs[-1]) == "index")) \
            and len(segs) > 1 and name == segs[-2]
        dirs[f] = None if ".." in segs else segs[:-2] if by_dir else segs[:-1]
    deadline = time.monotonic() + timeout
    for start in range(0, len(plans), _BATCH):
        batch = plans[start:start + _BATCH]
        left = deadline - time.monotonic()
        if left <= 0:
            return users, True
        by_kind = {}
        for _, _, name, regs in batch:
            for k, _ in regs:
                by_kind.setdefault(k, []).append(_ere(name))
        # one pattern for the whole batch: git grep is several times slower given several -e
        joined = "|".join("(" + _PATTERNS[k] % ("(" + "|".join(dict.fromkeys(names)) + ")") + ")"
                          for k, names in by_kind.items())
        code, out = _run(["grep", "--untracked", "-I", "-z", "-E", "--no-color", "--no-line-number",
                          "--no-column", "-e", joined], top, left)
        if code not in (0, 1):
            unknown = True
            continue
        hits = {f: set() for f, _, _, _ in batch}
        for rec in out.split("\n"):
            path, sep, line = rec.partition("\0")
            if not sep:
                continue
            path = _rel(path, prefix)
            py = path.endswith(PY_EXT)
            prose = path.lower().endswith(WRITING_EXT)
            for f, norm, name, regs in batch:
                if name in line and path != norm and path not in hits[f] and (
                        len(line) > MAX_LINE
                        or any(_names_it(k, rx, line, dirs[f], prose, py) for k, rx in regs)):
                    hits[f].add(path)
        for f, found in hits.items():
            found = sorted(p for p in found if not _skip(p))
            if len(found) > MAX_USERS:
                unknown = True
            elif found:
                users[f] = found
    return users, unknown


class Text(dict):
    """{path: text}, and whether that is everything: `partial` is True when some tracked text
    was not read, and `skipped` names what was left out."""
    partial = False
    skipped = ()


def tracked_text(cwd=None, limit=5000, max_bytes=400_000, max_total=MAX_TEXT_BYTES):
    """{path: text} of tracked text files, for checking a new rule against the codebase.

    The dict has two attributes. `partial` is True when the read was not complete: more than
    `limit` files, a file over `max_bytes`, more than `max_total` bytes of text in all, a file
    that could not be read, or git failing. `skipped` lists what was left out. Nothing may be
    called clean on a partial read. Binary files, symbolic links and files deleted from the work
    tree are not text of the codebase and are left out without making it partial.

    No more than `max_total` bytes are ever held. The text file that would pass it is not kept,
    and neither it nor any regular file after it is read: each is in `skipped` by name."""
    cwd = cwd or os.getcwd()
    out = Text()
    out.skipped = []
    listed = git("ls-files", "-z", cwd=cwd)
    if listed is None:
        out.partial, out.skipped = True, ["(git could not list the tracked files)"]
        return out
    names = [p for p in listed.split("\0") if p and not _skip(p)]
    if len(names) > limit:
        out.partial = True
        out.skipped.append(f"({len(names) - limit} file(s) beyond the first {limit})")
    held, full = 0, False
    for p in names[:limit]:
        full_path = os.path.join(cwd, p)
        try:
            st = os.lstat(full_path)
            if not stat.S_ISREG(st.st_mode):
                continue
            if full or st.st_size > max_bytes:
                out.partial = True
                out.skipped.append(p)
                continue
            with _open_regular(full_path) as f:
                data = f.read(max_bytes + 1)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError):
            out.partial = True
            out.skipped.append(p)
            continue
        if b"\0" in data[:8000]:
            continue
        if len(data) > max_bytes or held + len(data) > max_total:
            full = full or held + len(data) > max_total
            out.partial = True
            out.skipped.append(p)
            continue
        held += len(data)
        out[p] = data.decode("utf-8", "replace")
    return out
