# Gate and Learned Rules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut EAOS's runtime bookkeeping to two calls per task, replace the lead's stakes guess with a per-repository rules file that decides when the checker runs, and turn the human's corrections into rules that are checked on every later task.

**Architecture:** Two standard-library modules beside the runtime: `eaos_rules.py` (the rules file, the five rule forms, the checker decision, learning) and `eaos_reach.py` (what a task changed and what that reaches, from git). `task new --brief` becomes the start call and `finish` becomes the gate; both call into the modules. A task started without `--brief` behaves exactly as it does today.

**Tech Stack:** python3 standard library (must run on Python 3.9), bash, git.

**Spec:** `lab/specs/2026-11-24-gate-and-learned-rules-design.md`

---

## Rules for whoever executes this

1. Work on the branch `feat/gate-and-learned-rules`, already cut from `feat/token-economy-phase0`. Do not push.
2. Every commit message ends with the repo's usual trailer line (see `git log -3`).
3. The gate is `bash tests/run.sh`; it must end with `ALL GATES PASSED` before every commit from Task 3 on.
4. Use exactly the code given. Where a step says "find" and "insert", the anchor text must match exactly once; if it does not, stop and report.
5. `/Users/sivakumar/Documents/westyre/synergina-app` is read-only: only `git` read commands and a `cp` of its `.eaos/`.
6. Tests never touch the developer's own `~/.eaos`: they set `EAOS_USER_HOME` to a temp directory. Do not remove that.
7. Do not run `./setup.sh` in Parts A and B. Part C installs this version and spends session limits; do not start Part C until Siva has said yes to both in chat.

## What was dry-run while writing this plan (2026-11-24)

The code in Tasks 1 to 5 was applied to a scratch copy of the repository at `741c422` and run:

- `tests/test_eaos_rules.py` 35 tests, `tests/test_eaos_reach.py` 17, `tests/test_eaos_gate.py` 29: all pass, on Python 3.13 and on the system Python 3.9.
- `tests/test_eaos.py` 216 tests and `tests/test_eaos_hooks.sh` 120: unchanged, all pass.
- `tests/validate-eaos.py`: 140 passed, 0 errors. The rewritten front door is about 1,926 tokens (budget 2,000).
- Both modules were run read-only against the real synergina repository: 242 commits read in 0.10 s, the users-of-a-file lookup for three files in 0.21 s, a rules file drafted with four checks and three suggested critical paths.

Not run: Part C. It needs this version installed and real headless sessions.

## Design points settled while building it

These go beyond the spec's wording; the spec is updated in Task 6.

- **The gate is opt-in per task, by `--brief`.** A task created the old way has no gate, so every existing test and every goal keep their behaviour. A goal item, which the runtime creates itself, gets its start call from the new `eaos rules <item> --paths ...`.
- **The start of a task records more than a hash.** `task new --brief` stores the starting commit and a content hash of every file already dirty, because the existing starting snapshot is one hash and cannot say which files changed.
- **"Checker required" becomes a real refusal.** Today it is only an instruction in the front door. The gate registers one criterion per place the checker must account for (`P-001`...) and one for the check itself (`CHK-1`); `finish` already refuses while a declared criterion has no verdict. Where hooks are installed it also requires that a subagent was started after the gate asked.
- **`eaos.rules.json` is not product code.** It is left out of the code snapshot, so teaching or waiving a rule never voids a check or sends finished work back to the checker.
- **A rule that runs a command is never stored at the user level.** A `require` rule always goes to the repository file, where a diff shows it to the human. Otherwise a model could plant a command that runs in every repository.
- **No check configured means today's refusal, not a conditional close.** When files changed and no check applies, `finish` says so and the existing rule (one executed check after the last edit) still holds.

## File structure

| File | Responsibility |
|---|---|
| `eaos/runtime/eaos_rules.py` (create) | Rules file: read, validate, draft, write. Path matching. Apply the five forms to a change. Decide the checker. Start-call lines. Learn, waive, flag, backfill. Pure: no git, no EAOS state. |
| `eaos/runtime/eaos_reach.py` (create) | From git: the starting baseline, what changed since, files that history couples, files that use a changed file. |
| `eaos/runtime/eaos` (modify) | The gate block (`gate_begin`, `gate_run`, `apply_learn`, `add_scenario`, `cmd_rules`); `task new` and `finish` wiring; the snapshot exclusion. |
| `tests/test_eaos_rules.py`, `tests/test_eaos_reach.py`, `tests/test_eaos_gate.py` (create) | Unit tests for the modules; end-to-end tests of the two calls through the real CLI. |
| `eaos/agentic-os.md` (modify) | The front door: two calls and `--learn`, replacing the stakes paragraph. |
| `eaos/checklists/goal.md`, `eaos/runtime/routing.yaml` (modify) | A goal item's start call; two new enforced capabilities. |
| `setup.sh`, `eaos/runtime/eaos-doctor.sh`, `tests/validate-eaos.py`, `tests/run.sh`, `tests/test_setup_cleanup.sh` (modify) | The new modules are installed, checked and tested by the gate. |
| `lab/floor/run.sh` (modify, Part C) | An arm for the new version. |

---

# Part A: the two modules

### Task 1: `eaos_rules.py`

**Files:**
- Create: `tests/test_eaos_rules.py`
- Create: `eaos/runtime/eaos_rules.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_eaos_rules.py`:

```python
#!/usr/bin/env python3
"""test_eaos_rules.py — unit tests for eaos/runtime/eaos_rules.py (rules file, learned rules)."""
import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "eaos_rules", os.path.join(ROOT, "eaos", "runtime", "eaos_rules.py"))
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


def rule(form, rid="R-001", **kw):
    r = {"id": rid, "form": form, "scope": ["src/plan.ts"], "why": "because"}
    r.update(kw)
    return r


class TestFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "eaos.rules.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_missing_file_is_an_empty_rules_file_with_the_built_in_limits(self):
        data, err = R.load(self.p)
        self.assertIsNone(err)
        self.assertEqual((data["rules"], data["checker_when"]), ([], {"files": 3, "lines": 150}))

    def test_broken_json_is_an_error_never_no_rules(self):
        with open(self.p, "w") as f:
            f.write('{"rules": [')
        data, err = R.load(self.p)
        self.assertIsNone(data)
        self.assertIn("not valid JSON", err)
        self.assertIn("line", err)

    def test_wrong_shapes_are_dropped_and_good_entries_kept(self):
        with open(self.p, "w") as f:
            json.dump({"rules": [rule("forbid", pattern="x"), {"form": "nope", "id": "R-9"}, "junk", {"form": "note"}],
                       "checks": [{"cmd": "make lint"}, {"name": "no cmd"}],
                       "checker_when": {"files": 10, "lines": "many"}, "off": ["G-001", 7]}, f)
        data, err = R.load(self.p)
        self.assertIsNone(err)
        self.assertEqual([r["id"] for r in data["rules"]], ["R-001"])
        self.assertEqual(len(data["checks"]), 1)
        self.assertEqual(data["checker_when"], {"files": 10, "lines": 150})
        self.assertEqual(data["off"], ["G-001"])

    def test_save_then_load_round_trips(self):
        data = R.empty()
        data["rules"].append(rule("note", text="hello"))
        R.save(self.p, data)
        self.assertEqual(R.load(self.p)[0]["rules"][0]["text"], "hello")
        with open(self.p) as f:
            self.assertTrue(f.read().endswith("\n"))


class TestMatching(unittest.TestCase):
    def test_a_bare_name_or_partial_path_matches_a_file_anywhere(self):
        p = "platform/src/lib/billing-webhook.ts"
        for pat in ("billing-webhook.ts", "lib/billing-webhook.ts", "platform/**", "**/*.ts", "*.ts", p):
            self.assertTrue(R.path_match(p, pat), pat)
        for pat in ("webhook.ts", "src/billing.ts", "**/*.tsx", ""):
            self.assertFalse(R.path_match(p, pat), pat)

    def test_a_top_level_file_matches_a_double_star_pattern(self):
        self.assertTrue(R.path_match("a.ts", "**/*.ts"))

    def test_user_rules_apply_unless_the_repository_switches_them_off(self):
        repo = {"rules": [rule("note", "R-001", text="a")], "off": ["G-002"]}
        user = {"rules": [rule("note", "G-001", text="b"), rule("note", "G-002", text="c")]}
        self.assertEqual([r["id"] for r in R.active_rules(repo, user)], ["R-001", "G-001"])

    def test_critical_hits_carry_the_reason_and_the_level(self):
        crit = [{"paths": ["**/payments/**"], "why": "money", "level": "production"},
                {"paths": ["**/auth/**"], "why": "login"}]
        hits = R.critical_hits(["src/payments/charge.ts", "src/auth/x.ts", "src/ui/a.ts"], crit)
        self.assertEqual([(h["path"], h["why"], h["level"]) for h in hits],
                         [("src/payments/charge.ts", "money", "production"), ("src/auth/x.ts", "login", "internal")])

    def test_checks_apply_by_path_and_a_check_with_no_paths_always_applies(self):
        data = {"checks": [{"name": "lint", "category": "lint", "cmd": "l", "when": ["platform/**"]},
                           {"name": "docs", "category": "other", "cmd": "d", "when": ["docs/**"]},
                           {"cmd": "always"}]}
        self.assertEqual([c["cmd"] for c in R.checks_for(data, ["platform/a.ts"])], ["l", "always"])


class TestApply(unittest.TestCase):
    def test_together_is_broken_when_a_named_place_did_not_change(self):
        r = rule("together", **{"with": ["billing-webhook.ts", "usage-job.ts"]})
        out = R.apply([r], ["src/plan.ts", "src/x/billing-webhook.ts"], {})
        self.assertEqual(len(out["violations"]), 1)
        self.assertIn("usage-job.ts", out["violations"][0]["detail"])
        self.assertNotIn("billing-webhook.ts", out["violations"][0]["detail"])

    def test_together_is_satisfied_when_every_place_changed_and_silent_out_of_scope(self):
        r = rule("together", **{"with": ["b.ts"]})
        self.assertEqual(R.apply([r], ["src/plan.ts", "lib/b.ts"], {})["violations"], [])
        self.assertEqual(R.apply([r], ["src/other.ts"], {})["violations"], [])

    def test_forbid_looks_only_at_added_lines_of_files_in_scope(self):
        r = rule("forbid", scope=["**/*.tsx"], pattern=r"setTimeout\(.*,\s*0\)")
        added = {"a/b.tsx": ["const t = setTimeout(() => load(), 0);", "ok()"],
                 "a/c.ts": ["setTimeout(x, 0)"]}
        out = R.apply([r], ["a/b.tsx", "a/c.ts"], added)
        self.assertEqual(len(out["violations"]), 1)
        self.assertIn("a/b.tsx", out["violations"][0]["detail"])
        self.assertNotIn("a/c.ts", out["violations"][0]["detail"])

    def test_a_waived_rule_does_not_block(self):
        r = rule("together", **{"with": ["b.ts"]})
        self.assertEqual(R.apply([r], ["src/plan.ts"], {}, waived=("R-001",))["violations"], [])

    def test_require_and_check_rules_in_scope_are_returned_for_the_gate(self):
        rs = [rule("require", "R-001", cmd="make t"), rule("check", "R-002", text="look for gaming"),
              rule("note", "R-003", text="fyi"), rule("check", "R-004", scope=["other/**"], text="no")]
        out = R.apply(rs, ["src/plan.ts"], {})
        self.assertEqual(([r["id"] for r in out["require"]], [r["id"] for r in out["check"]]),
                         (["R-001"], ["R-002"]))

    def test_a_pattern_that_does_not_compile_is_skipped_not_raised(self):
        self.assertEqual(R.apply([rule("forbid", pattern="(")], ["src/plan.ts"], {"src/plan.ts": ["("]})["violations"], [])


class TestDecide(unittest.TestCase):
    def d(self, **kw):
        base = dict(n_files=1, n_lines=10, limits=None, critical=[], coupled=[], unknown=False,
                    check_rules=[], scenarios=0, is_git=True)
        base.update(kw)
        return R.decide_checker(**base)

    def test_a_small_change_that_reaches_nothing_needs_no_checker(self):
        self.assertEqual(self.d(), (False, [], "toy"))

    def test_each_condition_alone_requires_the_checker(self):
        for kw in (dict(n_files=4), dict(n_lines=151), dict(coupled=["b.ts"]), dict(unknown=True),
                   dict(is_git=False), dict(check_rules=[rule("check")]), dict(scenarios=2),
                   dict(critical=[{"path": "p", "why": "money", "level": "internal"}])):
            required, reasons, level = self.d(**kw)
            self.assertTrue(required, kw)
            self.assertEqual((len(reasons), level), (1, "internal"), kw)

    def test_a_production_critical_path_raises_the_level(self):
        self.assertEqual(self.d(critical=[{"path": "p", "why": "money", "level": "production"}])[2], "production")

    def test_limits_from_the_rules_file_replace_the_built_in_ones(self):
        self.assertFalse(self.d(n_files=9, limits={"files": 10})[0])
        self.assertTrue(self.d(n_files=11, limits={"files": 10})[0])


class TestBrief(unittest.TestCase):
    def test_change_together_and_critical_come_first_then_history_then_the_rest(self):
        rules = [rule("note", "R-003", text="a note"), rule("forbid", "R-002", pattern="x", why="no x"),
                 rule("together", "R-001", **{"with": ["b.ts"]})]
        crit = [{"paths": ["src/**"], "why": "money"}]
        lines, hidden = R.brief(rules, crit, ["src/plan.ts"], [("src/plan.ts", "ent.ts", 7, 9)],
                                [{"name": "lint"}, {"name": "test"}])
        self.assertEqual(hidden, 0)
        self.assertIn("R-001 change-together: b.ts", lines[0])
        self.assertIn("critical", lines[1])
        self.assertIn("usually changes with ent.ts (7 of 9 commits)", lines[2])
        self.assertEqual(lines[-1], "gate will run: lint, test")

    def test_what_does_not_fit_is_counted_not_dropped_silently(self):
        rules = [rule("note", f"R-{i:03d}", text="x" * 200) for i in range(1, 11)]
        lines, hidden = R.brief(rules, [], ["src/plan.ts"], [], [], budget=120)
        self.assertEqual(len(lines) + hidden, 10)
        self.assertGreater(hidden, 0)

    def test_rules_out_of_scope_are_not_shown(self):
        self.assertEqual(R.brief([rule("note", scope=["docs/**"], text="x")], [], ["src/plan.ts"], [], []), ([], 0))


class TestLearn(unittest.TestCase):
    def setUp(self):
        self.repo, self.user = R.empty(), R.empty()

    def learn(self, **entry):
        return R.learn(self.repo, self.user, entry, task="T-001", now="2026-01-01T00:00:00")

    def test_a_rule_naming_a_repository_path_goes_to_the_repository(self):
        level, r, msg = self.learn(form="together", scope=["src/plan.ts"], **{"with": ["b.ts"]}, why="w")
        self.assertEqual((level, r["id"], len(self.repo["rules"])), ("repo", "R-001", 1))
        self.assertEqual((r["source"]["task"], r["source"]["by"], r["waived"]), ("T-001", "human", []))
        self.assertIn("R-001", msg)

    def test_a_rule_about_a_file_type_goes_to_the_user(self):
        level, r, _ = self.learn(form="forbid", scope=["**/*.tsx"], pattern="x", why="w")
        self.assertEqual((level, r["id"], len(self.user["rules"])), ("user", "G-001", 1))

    def test_an_explicit_level_wins_and_together_is_never_generic(self):
        self.assertEqual(self.learn(form="note", scope=["**"], text="t", why="w", level="repo")[0], "repo")
        self.assertEqual(self.learn(form="together", scope=["*.ts"], **{"with": ["b.ts"]}, why="w")[0], "repo")

    def test_a_rule_that_runs_a_command_always_goes_to_the_repository(self):
        for extra in ({}, {"level": "user"}):
            level, r, _ = self.learn(form="require", scope=["**/*.ts"], cmd="make t", why="w", **extra)
            self.assertEqual((level, r["id"][0]), ("repo", "R"))
        self.assertEqual(self.user["rules"], [])

    def test_ids_continue_from_the_highest(self):
        self.learn(form="note", scope=["a/b.ts"], text="t", why="w")
        self.repo["rules"][0]["id"] = "R-007"
        self.assertEqual(self.learn(form="note", scope=["a/c.ts"], text="t", why="w")[1]["id"], "R-008")

    def test_widen_adds_places_to_the_same_rule(self):
        self.learn(form="together", scope=["src/plan.ts"], **{"with": ["b.ts", "c.ts"]}, why="w")
        level, r, msg = self.learn(op="widen", id="R-001", **{"with": ["d.ts", "b.ts"]})
        self.assertEqual((level, r["with"], len(self.repo["rules"])), ("repo", ["b.ts", "c.ts", "d.ts"], 1))

    def test_remove_and_keep(self):
        self.learn(form="note", scope=["a/b.ts"], text="t", why="w")
        self.assertTrue(self.learn(op="keep", id="R-001")[1]["kept"])
        self.learn(op="remove", id="R-001")
        self.assertEqual(self.repo["rules"], [])

    def test_malformed_lessons_are_rejected_with_the_reason(self):
        for entry, word in ((dict(form="together", scope=["a"], why="w"), "with"),
                            (dict(form="forbid", scope=["a"], pattern="(", why="w"), "regular expression"),
                            (dict(form="note", scope=["a"], text="t"), "why"),
                            (dict(form="note", scope=[], text="t", why="w"), "scope"),
                            (dict(form="banana", scope=["a"], why="w"), "form"),
                            (dict(op="widen"), "id"), (dict(op="remove", id="R-404"), "no rule")):
            level, r, msg = R.learn(self.repo, self.user, entry)
            self.assertIsNone(level, entry)
            self.assertIn("LEARN REJECTED", msg)
            self.assertIn(word, msg)
        self.assertEqual(self.repo["rules"] + self.user["rules"], [])

    def test_two_waivers_flag_a_rule_until_it_is_kept(self):
        self.learn(form="together", scope=["src/plan.ts"], **{"with": ["b.ts"]}, why="w")
        R.waive(self.repo, self.user, "R-001", "not this time", "T-1", "t")
        self.assertEqual(R.flagged(R.active_rules(self.repo, self.user)), [])
        R.waive(self.repo, self.user, "R-001", "nor this", "T-2", "t")
        self.assertEqual([r["id"] for r in R.flagged(R.active_rules(self.repo, self.user))], ["R-001"])
        self.learn(op="keep", id="R-001")
        self.assertEqual(R.flagged(R.active_rules(self.repo, self.user)), [])
        self.assertIsNone(R.waive(self.repo, self.user, "R-404", "x"))


class TestBackfillAndDraft(unittest.TestCase):
    def test_a_forbid_rule_counts_where_the_codebase_already_has_the_pattern(self):
        r = rule("forbid", scope=["**/*.tsx"], pattern="setTimeout")
        msg, n = R.backfill(r, {"a.tsx": "setTimeout(x)\nsetTimeout(y)", "b.ts": "setTimeout(z)"}, [])
        self.assertEqual(n, 2)
        self.assertIn("2 place(s)", msg)
        self.assertEqual(R.backfill(r, {"a.tsx": "fine"}, [])[1], 0)

    def test_a_together_rule_counts_recent_commits_that_left_a_place_out(self):
        r = rule("together", **{"with": ["b.ts"]})
        commits = [["src/plan.ts", "lib/b.ts"], ["src/plan.ts"], ["other.ts"], ["src/plan.ts", "x.ts"]]
        msg, n = R.backfill(r, {}, commits)
        self.assertEqual(n, 2)
        self.assertIn("2 of the last 3", msg)

    def test_draft_reads_declared_commands_and_suggests_critical_paths(self):
        files = {"platform/package.json": json.dumps({"scripts": {"lint": "eslint", "typecheck": "tsc --noEmit", "build": "next build"}}),
                 "platform/src/payments/charge.ts": "", "platform/src/auth/login.ts": "", "docs/a.md": ""}
        data = R.draft(sorted(files), files.get)
        self.assertEqual([(c["name"], c["category"], c["cmd"], c["when"]) for c in data["checks"]],
                         [("platform:lint", "lint", "cd platform && npm run lint --silent", ["platform/**"]),
                          ("platform:typecheck", "type", "cd platform && npm run typecheck --silent", ["platform/**"])])
        self.assertEqual([c["paths"] for c in data["critical"]], [["**/auth/**"], ["**/payments/**"]])

    def test_draft_of_a_repository_that_declares_nothing_is_empty_but_valid(self):
        data = R.draft(["README.md"], lambda p: "")
        self.assertEqual((data["checks"], data["critical"]), ([], []))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos_rules.py 2>&1 | tail -3`
Expected: a `FileNotFoundError` naming `eaos/runtime/eaos_rules.py`.

- [ ] **Step 3: Write the module**

Create `eaos/runtime/eaos_rules.py`:

```python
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
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 tests/test_eaos_rules.py 2>&1 | tail -3`
Expected: `Ran 35 tests` and `OK`.

Run: `[ -x /usr/bin/python3 ] && /usr/bin/python3 tests/test_eaos_rules.py 2>&1 | tail -1`
Expected: `OK` (the system Python is 3.9; the runtime must run on it).

- [ ] **Step 5: Commit**

```bash
git add eaos/runtime/eaos_rules.py tests/test_eaos_rules.py
git commit -m "feat(rules): the rules file, five rule forms, the checker decision and learning"
```

### Task 2: `eaos_reach.py`

**Files:**
- Create: `tests/test_eaos_reach.py`
- Create: `eaos/runtime/eaos_reach.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_eaos_reach.py`:

```python
#!/usr/bin/env python3
"""test_eaos_reach.py — unit tests for eaos/runtime/eaos_reach.py, against throwaway git repos."""
import importlib.util
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "eaos_reach", os.path.join(ROOT, "eaos", "runtime", "eaos_reach.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.realpath(self.tmp.name)
        self.g("init", "-q")
        self.write("README.md", "hi\n")
        self.commit("init")

    def tearDown(self):
        self.tmp.cleanup()

    def g(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.d,
                       check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.d, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def commit(self, msg, *writes):
        for path, text in writes:
            self.write(path, text)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", msg, "--allow-empty")


class TestChange(RepoCase):
    def test_a_clean_start_then_an_edit_and_a_new_file(self):
        self.commit("code", ("src/a.ts", "one\ntwo\n"))
        base = X.baseline(self.d)
        self.assertEqual(base["dirty"], {})
        self.write("src/a.ts", "one\nTWO\nthree\n")
        self.write("src/new.ts", "fresh\n")
        ch = X.change(base, self.d)
        self.assertEqual((ch["git"], ch["files"]), (True, ["src/a.ts", "src/new.ts"]))
        self.assertEqual(ch["added"], {"src/a.ts": ["TWO", "three"], "src/new.ts": ["fresh"]})
        self.assertEqual(ch["lines"], 4)   # two added and one removed in a.ts, one in new.ts

    def test_files_already_dirty_at_the_start_are_not_the_tasks_work(self):
        self.commit("code", ("src/a.ts", "one\n"), ("src/b.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        self.write("scratch.txt", "not mine\n")
        base = X.baseline(self.d)
        self.assertEqual(sorted(base["dirty"]), ["scratch.txt", "src/a.ts"])
        self.write("src/b.ts", "mine\n")
        self.assertEqual(X.change(base, self.d)["files"], ["src/b.ts"])

    def test_a_dirty_file_the_task_then_edits_does_count(self):
        self.commit("code", ("src/a.ts", "one\n"))
        self.write("src/a.ts", "someone else's edit\n")
        base = X.baseline(self.d)
        self.write("src/a.ts", "someone else's edit\nand mine\n")
        self.assertEqual(X.change(base, self.d)["files"], ["src/a.ts"])

    def test_work_committed_during_the_task_still_counts(self):
        self.commit("code", ("src/a.ts", "one\n"))
        base = X.baseline(self.d)
        self.commit("task work", ("src/a.ts", "one\ntwo\n"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["added"]), (["src/a.ts"], {"src/a.ts": ["two"]}))

    def test_eaos_state_and_the_rules_file_are_never_the_change(self):
        base = X.baseline(self.d)
        self.write(".eaos/T-001/state.json", "{}")
        self.write("eaos.rules.json", "{}")
        self.assertEqual(X.change(base, self.d)["files"], [])

    def test_a_deleted_file_is_a_changed_file(self):
        self.commit("code", ("src/a.ts", "one\ntwo\n"))
        base = X.baseline(self.d)
        os.remove(os.path.join(self.d, "src/a.ts"))
        ch = X.change(base, self.d)
        self.assertEqual((ch["files"], ch["lines"]), (["src/a.ts"], 2))

    def test_no_baseline_means_everything_that_differs_from_head(self):
        self.commit("code", ("src/a.ts", "one\n"))
        self.write("src/a.ts", "two\n")
        self.assertEqual(X.change(None, self.d)["files"], ["src/a.ts"])

    def test_outside_a_git_repository_nothing_is_claimed(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertEqual(X.change(X.baseline(plain), plain),
                             {"git": False, "files": [], "added": {}, "lines": 0})
            self.assertEqual(X.baseline(plain), {"head": None, "dirty": {}})


class TestHistory(RepoCase):
    def test_files_that_move_together_in_most_commits_are_coupled(self):
        for i in range(6):
            writes = [("src/plan.ts", f"v{i}\n")]
            if i != 3:
                writes.append(("src/entitlement.ts", f"v{i}\n"))      # 5 of 6
            if i < 2:
                writes.append(("src/rare.ts", f"v{i}\n"))             # 2 of 6
            self.commit(f"c{i}", *writes)
        commits = X.recent_commits(cwd=self.d)
        self.assertEqual(X.coupled(["src/plan.ts"], commits), [("src/plan.ts", "src/entitlement.ts", 5, 6)])

    def test_too_few_commits_say_nothing(self):
        for i in range(3):
            self.commit(f"c{i}", ("src/plan.ts", f"v{i}\n"), ("src/b.ts", f"v{i}\n"))
        self.assertEqual(X.coupled(["src/plan.ts"], X.recent_commits(cwd=self.d)), [])

    def test_a_sweeping_commit_is_not_evidence(self):
        self.commit("sweep", *[(f"src/f{i}.ts", "x\n") for i in range(60)])
        self.assertEqual([c for c in X.recent_commits(cwd=self.d) if len(c) > 50], [])


class TestUsers(RepoCase):
    def test_importers_are_found_by_name_and_the_file_itself_is_not(self):
        self.commit("code",
                    ("src/lib/plan-resolver.ts", "export const x = 1\n"),
                    ("src/api/a.ts", "import { x } from '../lib/plan-resolver'\n"),
                    ("src/api/b.ts", 'import { x } from "@/lib/plan-resolver.ts"\n'),
                    ("src/api/c.ts", "// talks about the plan resolver in prose\n"),
                    ("tools/job.py", "from lib.plan_resolver import x\n"))
        users, unknown = X.users_of(["src/lib/plan-resolver.ts"], self.d)
        self.assertFalse(unknown)
        self.assertEqual(users, {"src/lib/plan-resolver.ts": ["src/api/a.ts", "src/api/b.ts"]})

    def test_python_imports_are_found(self):
        self.commit("code", ("lib/billing.py", "x = 1\n"), ("app/main.py", "from lib.billing import x\n"),
                    ("app/other.py", "import lib.billing\n"))
        users, _ = X.users_of(["lib/billing.py"], self.d)
        self.assertEqual(users, {"lib/billing.py": ["app/main.py", "app/other.py"]})

    def test_an_index_file_is_looked_up_by_its_directory(self):
        self.commit("code", ("src/billing/index.ts", "export {}\n"), ("src/a.ts", "import x from './billing'\n"))
        self.assertEqual(X.users_of(["src/billing/index.ts"], self.d)[0], {"src/billing/index.ts": ["src/a.ts"]})

    def test_files_that_are_not_code_are_not_looked_up(self):
        self.commit("code", ("docs/guide.md", "x\n"), ("src/a.ts", "see 'guide'\n"))
        self.assertEqual(X.users_of(["docs/guide.md"], self.d), ({}, False))

    def test_a_name_used_everywhere_makes_the_reach_unknown(self):
        self.commit("code", ("src/util.ts", "export {}\n"),
                    *[(f"src/u{i}.ts", "import x from './util'\n") for i in range(X.MAX_USERS + 1)])
        users, unknown = X.users_of(["src/util.ts"], self.d)
        self.assertEqual((users, unknown), ({}, True))

    def test_tracked_text_reads_tracked_files_only(self):
        self.commit("code", ("src/a.ts", "tracked\n"))
        self.write("untracked.ts", "no\n")
        text = X.tracked_text(self.d)
        self.assertEqual(text.get("src/a.ts"), "tracked\n")
        self.assertNotIn("untracked.ts", text)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos_reach.py 2>&1 | tail -3`
Expected: a `FileNotFoundError` naming `eaos/runtime/eaos_reach.py`.

- [ ] **Step 3: Write the module**

Create `eaos/runtime/eaos_reach.py`:

```python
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
```

- [ ] **Step 4: Run the tests and see them pass**

Run: `python3 tests/test_eaos_reach.py 2>&1 | tail -3`
Expected: `Ran 17 tests` and `OK`. The suite builds throwaway git repositories and takes about two seconds.

Run: `[ -x /usr/bin/python3 ] && /usr/bin/python3 tests/test_eaos_reach.py 2>&1 | tail -1`
Expected: `OK`.

- [ ] **Step 5: Commit**

```bash
git add eaos/runtime/eaos_reach.py tests/test_eaos_reach.py
git commit -m "feat(reach): what a task changed, what history couples to it and what uses it"
```

---

# Part B: the two calls

### Task 3: Wire the start call and the gate into the runtime

**Files:**
- Create: `tests/test_eaos_gate.py`
- Modify: `eaos/runtime/eaos` (six edits, each at an anchor that must match exactly once)

`eaos/runtime/eaos` is about 4,000 lines. Find each anchor with `grep -n`, read a few lines around it, and make only the edit described. Do not reformat anything.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_eaos_gate.py`:

```python
#!/usr/bin/env python3
"""test_eaos_gate.py — the two runtime calls, the rules file and learned rules, through the CLI.

Every test runs the real `eaos` in a throwaway git repository, with the user-level rules file
pointed at a temp directory so the developer's own ~/.eaos is never read or written.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

EAOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eaos", "runtime", "eaos")


class GateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.path.join(os.path.realpath(self.tmp.name), "repo")
        os.makedirs(self.cwd)
        self.env = dict(os.environ, EAOS_USER_HOME=os.path.join(self.tmp.name, "userhome"))
        self.env.pop("EAOS_SESSION_ID", None)
        self.git("init", "-q")
        self.write("package.json", json.dumps({"scripts": {"lint": "true", "test": "true"}}))
        self.write("src/plan.ts", "export const plan = 1\n")
        self.write("src/user.ts", "import { plan } from './plan'\n")
        self.write("src/lonely.ts", "export const alone = 1\n")
        self.write("src/other.ts", "export const other = 1\n")
        self.commit("init")
        self.eaos("init")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.cwd,
                       check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.cwd, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def eaos(self, *args):
        r = subprocess.run([sys.executable, EAOS, *args], cwd=self.cwd, env=self.env,
                           capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def start(self, *extra, paths="src/lonely.ts"):
        rc, out, err = self.eaos("task", "new", "a task", "--brief", "--paths", paths,
                                 "--criterion", "AC-1: it works", *extra)
        self.assertEqual(rc, 0, out + err)
        return out

    def state(self, tid="T-001"):
        with open(os.path.join(self.cwd, ".eaos", tid, "state.json")) as f:
            return json.load(f)

    def rules(self):
        with open(os.path.join(self.cwd, "eaos.rules.json")) as f:
            return json.load(f)

    def set_rules(self, **parts):
        data = self.rules() if os.path.isfile(os.path.join(self.cwd, "eaos.rules.json")) else {
            "checks": [{"name": "lint", "category": "lint", "cmd": "true"},
                       {"name": "test", "category": "test", "cmd": "true"}]}
        data.update(parts)
        self.write("eaos.rules.json", json.dumps(data))

    def finish(self, *extra, tid="T-001"):
        return self.eaos("finish", tid, *extra)

    def answer_checker(self, tid="T-001"):
        for p in self.state(tid)["gate"]["checker"]["places"]:
            self.eaos("verify", tid, "--criterion", p["id"], "--verdict", "verified",
                      "--evidence", "unaffected: reads the value only")
        self.eaos("verify", tid, "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran the tests")
        self.eaos("verify", tid, "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran lint and test")

    OK = "AC-1=verified: lint and test ran through the gate"


class TestStartCall(GateCase):
    def test_it_prints_the_id_alone_then_what_applies(self):
        out = self.start()
        lines = out.splitlines()
        self.assertEqual(lines[0], "T-001")
        self.assertEqual([ln for ln in lines if ln.startswith("T-")], ["T-001"])   # the hook binds on this
        self.assertIn("drafted eaos.rules.json: 2 check(s)", out)
        self.assertIn("tree: clean", out)
        self.assertIn("planned: src/lonely.ts", out)
        self.assertIn("gate will run: lint, test", out)
        self.assertEqual(lines[-1], "when done: eaos finish T-001")
        st = self.state()
        self.assertTrue(st["gate"]["on"])
        self.assertEqual((st["paths"], st["criteria_ids"], st["criteria_text"]),
                         (["src/lonely.ts"], ["AC-1"], {"AC-1": "it works"}))

    def test_the_rules_file_is_drafted_once_and_never_overwritten(self):
        self.start()
        self.set_rules(checks=[{"name": "mine", "category": "lint", "cmd": "true"}])
        self.eaos("task", "new", "second", "--brief", "--paths", "src/other.ts", "--criterion", "AC-1: ok")
        self.assertEqual([c["name"] for c in self.rules()["checks"]], ["mine"])

    def test_it_shows_taught_couplings_for_the_planned_path_and_not_others(self):
        self.set_rules(rules=[
            {"id": "R-001", "form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts", "src/job.ts"], "why": "w"},
            {"id": "R-002", "form": "note", "scope": ["docs/**"], "text": "docs only", "why": "w"}])
        out = self.start(paths="src/plan.ts")
        self.assertIn("rule R-001 change-together: src/user.ts, src/job.ts", out)
        self.assertNotIn("docs only", out)

    def test_work_already_in_the_tree_is_counted_and_not_taken_for_the_tasks(self):
        self.write("src/other.ts", "someone else\n")
        out = self.start()
        self.assertIn("tree: 1 uncommitted path(s) already here", out)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)      # one file changed, not two

    def test_scenarios_given_at_the_start_are_recorded_before_the_build(self):
        out = self.start("--scenario", "plan changes | plan is 1 | it is set to 2 | users see 2")
        self.assertIn("scenarios: S-001", out)
        self.assertEqual(self.state()["scenarios"], ["S-001"])

    def test_malformed_start_arguments_are_usage_errors_and_create_nothing(self):
        for extra in (["--criterion", "no colon here"], ["--scenario", "only | three | parts"]):
            rc, out, err = self.eaos("task", "new", "bad", "--brief", *extra)
            self.assertEqual(rc, 2, out + err)
        self.assertFalse(os.path.isdir(os.path.join(self.cwd, ".eaos", "T-001")))

    def test_a_task_started_the_old_way_has_no_gate(self):
        rc, out, err = self.eaos("task", "new", "old way")
        self.assertEqual((rc, out.strip()), (0, "T-001"))
        self.assertFalse(os.path.exists(os.path.join(self.cwd, "eaos.rules.json")))
        self.assertNotIn("gate", self.state())

    def test_outside_a_git_repository_it_says_so(self):
        plain = os.path.join(self.tmp.name, "plain")
        os.makedirs(plain)
        e = lambda *a: subprocess.run([sys.executable, EAOS, *a], cwd=plain, env=self.env, capture_output=True, text=True)
        e("init")
        out = e("task", "new", "t", "--brief", "--paths", "a.ts", "--criterion", "AC-1: ok").stdout
        self.assertIn("not a git repository", out)
        self.assertFalse(os.path.exists(os.path.join(plain, "eaos.rules.json")))


class TestGateDecides(GateCase):
    def test_a_small_change_that_reaches_nothing_closes_in_one_call(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        st = self.state()
        self.assertEqual((st["status"], st["stakes"], st["gate"]["checker"]), ("closed", "toy", {"required": False}))
        self.assertEqual(sorted(c["category"] for c in st["checks"]), ["lint", "test"])

    def test_a_task_that_changes_nothing_closes_and_the_rules_file_is_not_a_change(self):
        self.start()                      # drafts eaos.rules.json, a new untracked file
        rc, out, err = self.finish("--verdict", "AC-1=verified: read the code, nothing to change")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["checks"] if "checks" in self.state() else [], [])

    def test_a_lesson_passed_on_the_second_finish_does_not_send_it_back_to_the_checker(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()
        lesson = json.dumps({"form": "note", "scope": ["src/plan.ts"], "text": "ask before changing", "why": "w"})
        rc, out, err = self.finish("--learn", lesson)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("LEARNED: R-001", out)

    def test_a_failing_check_stops_the_finish_and_names_it(self):
        self.start()
        self.set_rules(checks=[{"name": "lint", "category": "lint", "cmd": "false"}])
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY", out)
        self.assertIn("check lint failed", out)
        self.assertEqual(self.state()["status"], "active")

    def test_a_change_over_the_size_limit_needs_the_checker(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED: T-001 (level internal). size: 4 files", out)
        self.assertIn("criteria: AC-1: it works", out)
        self.assertIn("--criterion CHK-1", out)
        st = self.state()
        self.assertEqual((st["stakes"], st["status"]), ("internal", "active"))
        self.assertIn("CHK-1", st["criteria_ids"])
        self.answer_checker()
        rc, out, err = self.finish()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["status"], "closed")

    def test_a_one_line_change_that_reaches_a_critical_path_needs_the_checker(self):
        self.write("src/payments/charge.ts", "import { plan } from '../plan'\n")
        self.commit("payments")
        self.start(paths="src/plan.ts")
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money", "level": "production"}])
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("critical path: money", out)
        self.assertIn("P-001 src/payments/charge.ts (uses plan.ts)", out)
        self.assertIn("P-002 src/user.ts (uses plan.ts)", out)
        self.assertEqual(self.state()["stakes"], "production")

    def test_a_place_left_unanswered_or_failed_keeps_the_task_open(self):
        self.write("src/payments/charge.ts", "import { plan } from '../plan'\n")
        self.commit("payments")
        self.start(paths="src/plan.ts")
        self.set_rules(critical=[{"paths": ["**/payments/**"], "why": "money"}])
        self.write("src/plan.ts", "export const plan = 2\n")
        self.finish()
        self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", "verified", "--evidence", "ran tests")
        self.eaos("verify", "T-001", "--criterion", "CHK-1", "--verdict", "verified", "--evidence", "ran tests")
        self.eaos("verify", "T-001", "--criterion", "P-001", "--verdict", "verified", "--evidence", "unaffected: x")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)                      # P-002 has no answer
        self.assertIn("CHECKER REQUIRED", out)
        self.answer_checker()
        self.eaos("verify", "T-001", "--criterion", "P-002", "--verdict", "failed", "--evidence", "needed the change, did not get it")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("failed criteria: P-002", out + err)

    def test_code_that_changes_after_the_check_is_checked_again(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        self.answer_checker()
        self.write("src/new0.ts", "export const late = 1\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("CHECKER REQUIRED", out)
        self.assertNotIn("CHK-1", self.state()["criteria"])

    def test_scenarios_send_the_task_to_the_checker(self):
        self.start("--scenario", "t | g | w | th")
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("1 scenario(s) need a checker's verdict", out)
        self.assertIn("scenarios: eaos scenario list T-001 --for checker", out)

    def test_history_coupling_sends_the_work_to_the_checker_with_the_file_on_the_list(self):
        for i in range(6):
            self.write("src/plan.ts", f"export const plan = {i + 10}\n")
            self.write("src/other.ts", f"export const other = {i + 10}\n")
            self.commit(f"together {i}")
        out = self.start(paths="src/plan.ts")
        self.assertIn("history: plan.ts usually changes with src/other.ts (7 of 7 commits)", out)
        self.write("src/plan.ts", "export const plan = 99\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("history: usually changes with src/other.ts", out)
        self.assertIn("P-001 src/other.ts (usually changes with plan.ts (7 of 7 commits))", out)

    def test_a_broken_rules_file_warns_at_the_start_and_stops_the_finish(self):
        self.start()
        self.write("eaos.rules.json", '{"rules": [')
        rc, out, err = self.eaos("task", "new", "second", "--brief", "--paths", "src/other.ts", "--criterion", "AC-1: ok")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("not valid JSON", err)
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RULES FILE UNREADABLE", out)
        self.assertEqual(self.state()["status"], "active")

    def test_status_packet_and_audit_still_work_while_a_check_is_pending(self):
        self.start()
        for i in range(4):
            self.write(f"src/new{i}.ts", "export {}\n")
        self.finish()
        for view in (("status", "T-001"), ("status", "--packet", "T-001"), ("audit", "T-001")):
            rc, out, err = self.eaos(*view)
            self.assertEqual(rc, 0, f"{view}: {out}{err}")


class TestLearnedRules(GateCase):
    TOGETHER = json.dumps({"form": "together", "scope": ["src/plan.ts"], "with": ["src/user.ts"],
                           "why": "the user view reads the plan"})

    def test_a_lesson_passed_to_finish_becomes_a_rule_and_reports_the_history(self):
        self.start()
        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--learn", self.TOGETHER)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("LEARNED: R-001 (together, repo)", out)
        r = self.rules()["rules"][0]
        self.assertEqual((r["id"], r["with"], r["source"]["task"]), ("R-001", ["src/user.ts"], "T-001"))
        self.assertEqual(self.state()["gate"]["learned"][0][:14], "LEARNED: R-001")

    def test_the_taught_rule_blocks_the_next_task_until_the_place_changes(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001"}])
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule R-001 (together): not changed: src/user.ts", out)
        self.assertIn("the user view reads the plan", out)
        self.write("src/user.ts", "import { plan } from './plan'\nexport const shown = plan\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)

    def test_a_waiver_lets_it_through_and_is_recorded_and_two_waivers_raise_a_flag(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001", "waived": [{"at": "t", "task": "T-0", "reason": "x"}]}])
        self.start(paths="src/plan.ts")
        self.write("src/plan.ts", "export const plan = 2\n")
        rc, out, err = self.finish("--verdict", self.OK, "--waive", "R-001=a comment-only change")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.rules()["rules"][0]["waived"]), 2)
        self.assertIn("FLAG: rule R-001 has been waived 2 times", out)

    def test_a_forbidden_pattern_blocks_only_on_lines_the_task_added(self):
        self.write("src/old.tsx", "setTimeout(() => load(), 0)\n")
        self.commit("old code already has it")
        self.set_rules(rules=[{"id": "R-001", "form": "forbid", "scope": ["**/*.tsx"],
                               "pattern": "setTimeout\\(.*,\\s*0\\)", "why": "do not defer to silence the effect rule"}])
        self.start(paths="src/new.tsx")
        self.write("src/new.tsx", "export const a = 1\n")
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.eaos("task", "new", "again", "--brief", "--paths", "src/new2.tsx", "--criterion", "AC-1: ok")
        self.write("src/new2.tsx", "const t = setTimeout(() => load(), 0)\n")
        rc, out, err = self.finish("--verdict", self.OK, tid="T-002")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("rule R-001 (forbid): src/new2.tsx", out)

    def test_a_rule_about_a_file_type_goes_to_the_users_file(self):
        self.start("--learn", json.dumps({"form": "forbid", "scope": ["**/*.tsx"], "pattern": "debugger", "why": "no debugger"}))
        with open(os.path.join(self.tmp.name, "userhome", "rules.json")) as f:
            self.assertEqual(json.load(f)["rules"][0]["id"], "G-001")
        self.assertEqual(self.rules()["rules"], [])

    def test_a_pattern_already_all_over_the_codebase_is_kept_as_a_note(self):
        self.write("src/many.ts", "const x = 1\n" * 25)
        self.commit("many")
        out = self.start("--learn", json.dumps({"form": "forbid", "scope": ["src/**"], "pattern": "const", "why": "too broad", "level": "repo"}))
        self.assertIn("stored as a NOTE", out)
        self.assertEqual(self.rules()["rules"][0]["form"], "note")

    def test_a_malformed_lesson_is_rejected_and_the_rest_of_the_call_happens(self):
        out = self.start("--learn", "{not json", "--learn", json.dumps({"form": "together", "scope": ["a/b.ts"], "why": "w"}))
        self.assertEqual(out.count("LEARN REJECTED"), 2)
        self.assertTrue(self.state()["gate"]["on"])

    def test_widening_a_rule_adds_the_fourth_place(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001"}])
        out = self.start("--learn", json.dumps({"op": "widen", "id": "R-001", "with": ["src/export-job.ts"]}))
        self.assertIn("LEARNED: widened R-001", out)
        self.assertEqual(self.rules()["rules"][0]["with"], ["src/user.ts", "src/export-job.ts"])

    def test_the_rules_verb_lists_what_applies_and_starts_a_goal_items_gate(self):
        self.set_rules(rules=[json.loads(self.TOGETHER) | {"id": "R-001"}])
        self.eaos("task", "new", "an item made elsewhere")
        rc, out, err = self.eaos("rules", "T-001", "--paths", "src/plan.ts")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("rule R-001 change-together", out)
        self.assertTrue(self.state()["gate"]["on"])
        rc, out, err = self.eaos("rules", "T-001")
        self.assertIn("R-001 together: src/user.ts. Why: the user view reads the plan", out)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests and see them fail**

Run: `python3 tests/test_eaos_gate.py 2>&1 | tail -3`
Expected: `FAILED`, with almost every test failing. The CLI rejects `--brief` as an unrecognised argument.

- [ ] **Step 3: Edit 1 of 6, the snapshot leaves the rules file out**

In `eaos/runtime/eaos`, replace

```python
SNAPSHOT_EXCLUDE_DIRS = (".eaos",)
```

with

```python
SNAPSHOT_EXCLUDE_DIRS = (".eaos", "eaos.rules.json")
```

and, inside `compute_snapshot`, replace

```python
                rel = name if rel_root == "." else os.path.join(rel_root, name)
                if noise(rel):
```

with

```python
                rel = name if rel_root == "." else os.path.join(rel_root, name)
                if noise(rel) or rel in SNAPSHOT_EXCLUDE_DIRS:
```

- [ ] **Step 4: Edit 2 of 6, the gate block**

Find the line `def cmd_finish(args):` (it follows the goal functions and is followed by `me = [sys.executable, os.path.abspath(__file__)]`). Insert the whole block below immediately before it, and add `gate_run(args)` as the first line of `cmd_finish`'s body, so that it begins:

```python
def cmd_finish(args):
    gate_run(args)
    me = [sys.executable, os.path.abspath(__file__)]
```

The block to insert before `def cmd_finish(args):`:

```python
# ---------- the gate: rules file, start call, learned rules ----------
# lab/specs/2026-11-24-gate-and-learned-rules-design.md. Two runtime calls per task: the start
# call (`task new --brief`) tells the lead what applies to the paths it plans to change, and
# `finish` works out what changed, runs the repository's checks, applies the learned rules,
# looks at what the change reaches and decides whether the independent checker runs. The work
# is done here, in the script, at no token cost. Rules and reach live in eaos_rules.py and
# eaos_reach.py beside this file, imported only by these functions.

GATE_PLACES_MAX = 15
STAKES_ORDER = ("toy", "internal", "production")

def _mod(name):
    here = os.path.dirname(os.path.realpath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    return __import__(name)

def rules_path():
    return os.path.join(os.getcwd(), "eaos.rules.json")

def _load_rules(strict):
    """-> (R, repo rules, user rules). A broken file stops a strict caller and is only warned
    about otherwise; it is never read as "no rules" without saying so."""
    R = _mod("eaos_rules")
    loaded = []
    for p in (rules_path(), R.user_path()):
        data, err = R.load(p)
        if err:
            if strict:
                print(f"RULES FILE UNREADABLE: {err}\nFix it or restore it from git. A broken "
                      f"rules file is never treated as no rules.")
                sys.exit(1)
            print(f"WARNING: {err}; continuing without it", file=sys.stderr)
            data = R.empty()
        loaded.append(data)
    return R, loaded[0], loaded[1]

def _lead_budget():
    cfg = load_config() if os.path.isfile(config_path()) else DEFAULT_CONFIG
    return int((cfg.get("board_view_budget") or {}).get("lead", 1500))

def _capped(lines, budget):
    out, used = [], 0
    for i, line in enumerate(lines):
        used += len(line) // 4 + 1
        if used > budget:
            out.append(f"(+{len(lines) - i} more line(s) not shown)")
            break
        out.append(line)
    return out

def apply_learn(R, X, repo, user, entries, task_id):
    """Record --learn entries; save the files that changed. -> the lines to print."""
    lines, touched, text, commits = [], set(), None, None
    for raw in entries or []:
        try:
            entry = json.loads(raw)
        except ValueError as e:
            lines.append(f"LEARN REJECTED: not valid JSON ({e})")
            continue
        level, rule, msg = R.learn(repo, user, entry, task=task_id, now=now_iso())
        op = entry.get("op", "add") if isinstance(entry, dict) else "add"
        if level and op in ("add", "widen") and rule["form"] in ("forbid", "together"):
            if text is None:
                text, commits = X.tracked_text(), X.recent_commits()
            note, n = R.backfill(rule, text, commits)
            if rule["form"] == "forbid" and op == "add" and n > R.TOO_BROAD:
                rule["text"] = (f"(was a forbidden pattern, too broad: {n} places) "
                                f"{rule['why']}: {rule.pop('pattern')}")
                rule["form"] = "note"
                msg = (f"LEARNED: {rule['id']} stored as a NOTE, not a rule: the pattern already "
                       f"matches {n} places in the codebase. Narrow it and teach it again.")
            else:
                msg += f"; {note}"
        if level:
            touched.add(level)
        lines.append(msg)
    if "repo" in touched:
        R.save(rules_path(), repo)
    if "user" in touched:
        R.save(R.user_path(), user)
    return lines

def add_scenario(task_id, title, given, when, then, requirement=None):
    """Record one scenario outside the workspace. -> its id. LATE when the code already changed."""
    items = load_scenarios(task_id)
    sid = f"S-{len(items) + 1:03d}"
    st_now = load_state(task_id)
    cfg_now = load_config() if os.path.isfile(config_path()) else DEFAULT_CONFIG
    late = bool(st_now.get("start_snapshot")) and compute_snapshot(cfg_now) != st_now["start_snapshot"]
    if late:
        print("WARNING: the code already changed in this task. This scenario is recorded as LATE: "
              "a regression check, not a holdout. Write scenarios before the first edit.", file=sys.stderr)
    items.append({"late": late, "id": sid, "title": title, "given": given, "when": when,
                  "then": then, "requirement": requirement, "at": now_iso(), "revealed": None})
    save_scenarios(task_id, items)
    with task_lock(task_id):
        state = load_state(task_id)
        state.setdefault("scenarios", []).append(sid)
        save_state(task_id, state)
        warroom_log(task_id, f"[{now_iso()}] SCENARIO {sid} recorded (content held outside "
                              f"the workspace) requirement={requirement or '-'}")
    return sid

def gate_begin(task_id, planned):
    """Turn the gate on for a task and return the start-call lines: what the workspace looks
    like, and what applies to the paths the lead plans to change."""
    X = _mod("eaos_reach")
    lines = []
    if not os.path.isfile(rules_path()) and X.is_git():
        R0 = _mod("eaos_rules")

        def read(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return f.read()
            except (OSError, UnicodeDecodeError):
                return None

        data = R0.draft((X.git("ls-files") or "").splitlines(), read)
        R0.save(rules_path(), data)
        lines.append(f"drafted eaos.rules.json: {len(data['checks'])} check(s), "
                     f"{len(data['critical'])} suggested critical path(s). Edit it whenever you like.")
    R, repo, user = _load_rules(strict=False)
    base = X.baseline()
    with task_lock(task_id):
        state = load_state(task_id)
        if planned:
            state["paths"] = planned
        state["gate"] = {"on": True, "baseline": base, "at": now_iso()}
        save_state(task_id, state)
    if base["head"] is None:
        lines.append("tree: not a git repository, so the gate cannot see what changes and the "
                     "checker will run")
    else:
        branch = (X.git("branch", "--show-current") or "").strip()
        n = len(base["dirty"])
        lines.append((f"tree: {n} uncommitted path(s) already here that are not this task's; "
                      f"never stage, commit or revert them" if n else "tree: clean")
                     + (f" (branch {branch})" if branch else ""))
    if planned:
        rules = R.active_rules(repo, user)
        commits = X.recent_commits() if base["head"] else []
        history = [h for h in X.coupled(planned, commits) if h[1] not in planned][:5]
        users, _ = X.users_of(planned) if base["head"] else ({}, True)
        reach = sorted({u for us in users.values() for u in us})
        shown, hidden = R.brief(rules, repo["critical"], planned, history,
                                R.checks_for(repo, planned), _lead_budget(),
                                critical_paths=planned + reach)
        lines.append("planned: " + ", ".join(planned[:6])
                     + (f" (+{len(planned) - 6} more)" if len(planned) > 6 else ""))
        lines += shown
        if hidden:
            lines.append(f"  +{hidden} more rule(s) apply, all enforced at the gate: eaos rules {task_id}")
        if len(planned) > 25:
            lines.append("that is many paths for one task: consider a goal (checklists/goal.md)")
    else:
        lines.append("no planned paths given: pass --paths to see what applies before you edit")
    lines.append(f"when done: eaos finish {task_id}")
    return lines

def _place_list(pairs, users, files, critical_paths):
    """The places a checker must account for: files history ties to the change first, then
    files that use what changed; critical ones first within each."""
    places, seen = [], set(files)
    for f, other, k, n in pairs:
        if other not in seen:
            seen.add(other)
            places.append({"path": other, "why": f"usually changes with {os.path.basename(f)} "
                                                  f"({k} of {n} commits)"})
    rest = []
    for f, us in sorted(users.items()):
        for u in us:
            if u not in seen:
                seen.add(u)
                rest.append({"path": u, "why": f"uses {os.path.basename(f)}"})
    rest.sort(key=lambda p: (p["path"] not in critical_paths, p["path"]))
    return (places + rest)[:GATE_PLACES_MAX]

def gate_run(args):
    """The gate, at the start of `finish`. Returns when finish may go on to verify, report and
    close; exits 1 with a short message when the work is not ready or a checker must run."""
    state = load_state(args.id)
    gate = state.get("gate") or {}
    learn, waive, verdicts = (getattr(args, k, None) or [] for k in ("learn", "waive", "verdict"))
    if not gate.get("on"):
        if learn:
            R, repo, user = _load_rules(strict=True)
            for line in apply_learn(R, _mod("eaos_reach"), repo, user, learn, args.id):
                print(line)
        _record_inline_verdicts(args.id, verdicts)
        return
    R, repo, user = _load_rules(strict=True)
    X = _mod("eaos_reach")
    cfg = load_config() if os.path.isfile(config_path()) else DEFAULT_CONFIG
    budget = _lead_budget()
    notes = apply_learn(R, X, repo, user, learn, args.id)
    waived = set()
    for w in waive:
        rid, _, reason = w.partition("=")
        rid, reason = rid.strip(), reason.strip()
        if not rid or not reason:
            die('finish: --waive needs R-nnn="why this rule does not apply here"', 2)
        if R.waive(repo, user, rid, reason, args.id, now_iso()) is None:
            notes.append(f"WAIVE IGNORED: no rule {rid}")
        else:
            waived.add(rid)
    if waived:
        R.save(rules_path(), repo)
        if any(r.get("id") in waived for r in user["rules"]):
            R.save(R.user_path(), user)
    rules = R.active_rules(repo, user)
    ch = X.change(gate.get("baseline"))
    files = ch["files"]
    applied = R.apply(rules, files, ch["added"], waived)

    # 1. the repository's own checks, and any a learned rule requires
    to_run = []
    if files:
        to_run = R.checks_for(repo, files) + [
            {"name": r["id"], "category": r.get("category") or "other", "cmd": r["cmd"]}
            for r in applied["require"]]
    me = [sys.executable, os.path.abspath(__file__)]
    current = compute_snapshot(cfg)
    failed = []
    for c in to_run:
        if any(rec.get("cmd") == c["cmd"] and rec.get("exit") == 0 and rec.get("stable")
               and rec.get("snapshot_after") == current for rec in state.get("checks", [])):
            continue    # this exact command already passed against this exact code
        cat = c["category"] if c["category"] in CHECK_CATEGORIES else "other"
        r = subprocess.run(me + ["check", args.id, "--category", cat, "--cmd", c["cmd"]],
                           capture_output=True, text=True)
        if r.returncode != 0:
            failed.append(f"check {c['name']} failed: {(r.stdout.strip().splitlines() or ['no output'])[-1]}")
    problems = failed + [f"rule {v['rule']['id']} ({v['rule']['form']}): {v['detail']}. "
                         f"Why: {v['rule'].get('why') or '-'}" for v in applied["violations"]]
    if problems:
        print(f"NOT READY: {args.id}. Nothing was reported or closed.")
        for line in _capped(notes + problems, budget):
            print(line)
        print('Fix each and run finish again. A learned rule that truly does not apply here: '
              '--waive R-nnn="why".')
        sys.exit(1)
    if files and not to_run:
        notes.append("no check in eaos.rules.json applies to these paths; run one yourself "
                     "(`eaos check`) or add it to the file")

    # 2. what the change reaches, and whether the checker runs
    commits = X.recent_commits() if ch["git"] else []
    pairs = [p for p in X.coupled(files, commits) if p[1] not in files]
    users, unknown = X.users_of(files) if ch["git"] else ({}, True)
    reach = sorted({u for us in users.values() for u in us} - set(files))
    coupled_files = sorted({p[1] for p in pairs})
    critical = R.critical_hits(files + reach + coupled_files, repo["critical"])
    required, reasons, level = R.decide_checker(
        len(files), ch["lines"], repo["checker_when"], critical, coupled_files, unknown,
        applied["check"], len(state.get("scenarios", [])), ch["git"])
    places = _place_list(pairs, users, files, {h["path"] for h in critical}) if required else []

    with task_lock(args.id):
        state = load_state(args.id)
        gate = state["gate"]
        was = state.get("stakes") if state.get("stakes") in STAKES_ORDER else "toy"
        state["stakes"] = STAKES_ORDER[max(STAKES_ORDER.index(was), STAKES_ORDER.index(level))]
        gate["learned"] = (gate.get("learned") or []) + [n for n in notes if n.startswith("LEARNED")]
        prev = gate.get("checker") or {}
        ids = [p["id"] for p in prev.get("places", [])] + ["CHK-1"]
        hooked = args.id in all_session_maps().values()
        answered = (required and prev.get("required") and prev.get("snapshot") == current
                    and all(isinstance((state.get("criteria", {}).get(i) or {}).get("seq"), int)
                            and state["criteria"][i]["seq"] > prev.get("asked_seq", 0) for i in ids)
                    and (not hooked or state["spawns"]["count"] > prev.get("spawns_at_ask", 0)))
        ask = required and not answered
        if ask:
            for i, p in enumerate(places, 1):
                p["id"] = f"P-{i:03d}"
            ids = [p["id"] for p in places] + ["CHK-1"]
            stale = [k for k in state.get("criteria", {}) if k == "CHK-1" or re.match(r"^P-\d+$", k)]
            for k in stale:
                state["criteria"].pop(k)
            state["criteria_ids"] = [c for c in state.get("criteria_ids", [])
                                     if c != "CHK-1" and not re.match(r"^P-\d+$", c)] + ids
            gate["checker"] = {"required": True, "snapshot": current, "asked_seq": next_seq(state),
                               "reasons": reasons, "places": places,
                               "spawns_at_ask": state["spawns"]["count"]}
        elif not required:
            gate["checker"] = {"required": False}
        save_state(args.id, state)
    if ask:
        text = state.get("criteria_text") or {}
        own = [c for c in state.get("criteria_ids", []) if c not in ids]
        out = [f"CHECKER REQUIRED: {args.id} (level {state['stakes']}). " + "; ".join(reasons),
               f"Start `eaos-checker` with exactly what follows, then run `eaos finish {args.id}` again.",
               f"  task: {state.get('title')}",
               "  criteria: " + ("; ".join(f"{c}: {text.get(c, '(see the task)')}" for c in own) or "(none recorded)")]
        if state.get("scenarios"):
            out.append(f"  scenarios: eaos scenario list {args.id} --for checker")
        out += [f"  board: eaos board view {args.id} --for checker",
                f"  code: snapshot {snapshot_short(current)}; changed: " + ", ".join(files[:12])
                + (f" (+{len(files) - 12} more)" if len(files) > 12 else ""),
                "  checks the gate already ran and passed: " + (", ".join(c["name"] for c in to_run) or "none")]
        for r in applied["check"]:
            out.append(f"  judge also ({r['id']}): {r.get('text')}")
        if places:
            out.append(f"  account for every place below with `eaos verify {args.id} --criterion P-nnn "
                       f"--verdict verified|failed --evidence \"changed | unaffected: why | not relevant: why\"`"
                       f" (failed = it needed a change and did not get one):")
            out += [f"    {p['id']} {p['path']} ({p['why']})" for p in places]
        out.append(f"  then record the check itself: eaos verify {args.id} --criterion CHK-1 "
                   f"--verdict verified|failed --evidence \"<what you ran and what you saw>\"")
        for line in _capped(notes + out, int((cfg.get("board_view_budget") or {}).get("checker", 2500))):
            print(line)
        sys.exit(1)
    for line in _capped(notes, budget):
        print(line)
    if required:
        if verdicts:
            print("verdicts passed to finish were not recorded: the checker graded this task")
    else:
        _record_inline_verdicts(args.id, verdicts)
    for r in R.flagged(rules):
        print(f"FLAG: rule {r['id']} has been waived {len(r['waived'])} times ({r.get('why')}). "
              f"Ask the human: keep it or remove it?")

def _record_inline_verdicts(task_id, verdicts):
    """`finish --verdict "AC-1=verified: what ran and what happened"`, one per criterion."""
    me = [sys.executable, os.path.abspath(__file__)]
    for v in verdicts or []:
        cid, _, rest = v.partition("=")
        verdict, _, evidence = rest.partition(":")
        if not cid.strip() or not verdict.strip() or not evidence.strip():
            die('finish: --verdict needs AC-n=verified|failed|...: "what ran and what happened"', 2)
        r = subprocess.run(me + ["verify", task_id, "--criterion", cid.strip(), "--verdict",
                                 verdict.strip(), "--evidence", evidence.strip()],
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.stdout.write(r.stdout)
            sys.stderr.write(r.stderr)
            sys.exit(r.returncode)

def cmd_rules(args):
    """Read-only: the rules that apply to a task's paths, in full. With --paths on a task whose
    gate is off, it turns the gate on and prints the start-call answer (a goal item's start call)."""
    state = load_state(args.id)
    planned = [p.strip() for p in (args.paths or "").split(",") if p.strip()]
    if planned or not (state.get("gate") or {}).get("on"):
        for line in gate_begin(args.id, planned or state.get("paths") or []):
            print(line)
        sys.exit(0)
    R, repo, user = _load_rules(strict=True)
    paths = state.get("paths") or []
    rules = [r for r in R.active_rules(repo, user) if not paths or R.in_scope(r, paths)]
    print(f"rules for {args.id}" + (f" ({', '.join(paths[:6])})" if paths else " (no planned paths: all rules)"))
    for r in rules:
        body = r.get("pattern") or r.get("cmd") or r.get("text") or ", ".join(r.get("with") or [])
        print(f"  {r['id']} {r['form']}: {body}. Why: {r.get('why') or '-'}"
              + (f" [waived {len(r['waived'])}x]" if r.get("waived") else ""))
    if not rules:
        print("  (none)")
    for c in repo["critical"]:
        print(f"  critical: {', '.join(c.get('paths') or [])} ({c.get('why')})")
    sys.exit(0)
```

- [ ] **Step 5: Edit 3 of 6, `scenario add` uses the shared helper**

In `cmd_scenario`, the `add` branch builds the scenario inline. Replace everything from the line

```python
        sid = f"S-{len(items) + 1:03d}"
```

down to, but not including, the lines

```python
        print(sid)
        sys.exit(0)
```

with

```python
        sid = add_scenario(args.id, args.title, args.given, args.when, args.then,
                           args.requirement)
```

- [ ] **Step 6: Edit 4 of 6, `task new` reads criteria text and scenarios**

In `cmd_task_new`, replace

```python
    criteria_ids = [c.strip() for c in (args.criteria or "").split(",") if c.strip()]
    outcome = args.outcome
```

with

```python
    criteria_ids = [c.strip() for c in (args.criteria or "").split(",") if c.strip()]
    criteria_text = {}
    for c in getattr(args, "criterion", None) or []:
        cid, sep, text = c.partition(":")
        if not sep or not cid.strip() or not text.strip():
            die('task new: --criterion needs "AC-1: what must be true"', 2)
        criteria_text[cid.strip()] = text.strip()
        if cid.strip() not in criteria_ids:
            criteria_ids.append(cid.strip())
    scenarios = []
    for sc in getattr(args, "scenario", None) or []:
        parts = [x.strip() for x in sc.split("|")]
        if len(parts) not in (4, 5) or not all(parts[:4]):
            die('task new: --scenario needs "title | given | when | then [| requirement]"', 2)
        scenarios.append(parts)
    outcome = args.outcome
```

In the `state = {` dictionary of the same function, replace

```python
            "criteria_ids": criteria_ids,
            # Run 13:
```

with

```python
            "criteria_ids": criteria_ids,
            "criteria_text": criteria_text,
            # Run 13:
```

- [ ] **Step 7: Edit 5 of 6, `task new` makes the start call**

At the end of `cmd_task_new`, replace

```python
            save_task_idempotency(idempotency_store)
    print(task_id)
    sys.exit(0)
```

with

```python
            save_task_idempotency(idempotency_store)
    print(task_id)
    if scenarios:
        print("scenarios: " + ", ".join(add_scenario(task_id, *p) for p in scenarios))
    if getattr(args, "brief", False):
        for line in gate_begin(task_id, paths):
            print(line)
    if getattr(args, "learn", None):
        R, repo, user = _load_rules(strict=False)
        for line in apply_learn(R, _mod("eaos_reach"), repo, user, args.learn, task_id):
            print(line)
    sys.exit(0)
```

The task id stays the first line and the only line of the form `T-nnn`: the hook that binds a chat to its task depends on that.

- [ ] **Step 8: Edit 6 of 6, the parser**

In `build_parser`, after

```python
    p_task_new.add_argument("--idempotency-key", dest="idempotency_key", default=None)
```

insert

```python
    p_task_new.add_argument("--brief", action="store_true",
                            help="the start call: turn the gate on and print what applies to "
                                 "--paths (rules, history, critical paths, checks)")
    p_task_new.add_argument("--criterion", action="append", default=None,
                            help='"AC-1: what must be true" (repeatable); the id is fixed here')
    p_task_new.add_argument("--scenario", action="append", default=None,
                            help='"title | given | when | then [| requirement]" (repeatable)')
    p_task_new.add_argument("--learn", action="append", default=None,
                            help="a lesson as JSON (repeatable): see eaos_rules.py")
```

and replace

```python
    p_fin.add_argument("id")
    p_fin.set_defaults(func=cmd_finish)
```

with

```python
    p_fin.add_argument("id")
    p_fin.add_argument("--waive", action="append", default=None,
                       help='R-nnn="why this learned rule does not apply here" (repeatable)')
    p_fin.add_argument("--verdict", action="append", default=None,
                       help='AC-n=verified|failed|...: "what ran and what happened" (repeatable)')
    p_fin.add_argument("--learn", action="append", default=None,
                       help="a lesson as JSON (repeatable): see eaos_rules.py")
    p_fin.set_defaults(func=cmd_finish)

    p_rules = sub.add_parser("rules", help="the rules that apply to a task; with --paths, a "
                                           "goal item's start call")
    p_rules.add_argument("id")
    p_rules.add_argument("--paths", default=None)
    p_rules.set_defaults(func=cmd_rules)
```

- [ ] **Step 9: Run the gate tests and see them pass**

Run: `python3 tests/test_eaos_gate.py 2>&1 | tail -3`
Expected: `Ran 29 tests` and `OK`. It takes about 25 seconds.

- [ ] **Step 10: Run the existing suites: nothing may change**

Run: `python3 tests/test_eaos.py 2>&1 | tail -3`
Expected: `Ran 216 tests` and `OK` (about 95 seconds; run it once).

Run: `bash tests/test_eaos_hooks.sh | tail -1`
Expected: `120 passed, 0 failed`.

If an existing test fails, the wiring changed behaviour for a task started without `--brief`. That is a defect in the wiring, not in the test. Fix the wiring.

- [ ] **Step 11: See it work by hand**

Run from the repository root:

```bash
EAOS="$PWD/eaos/runtime/eaos" bash -s <<'SH'
set -u
D=$(mktemp -d); cd "$D"; export EAOS_USER_HOME="$D/.userhome"
E() { python3 "$EAOS" "$@"; }
git init -q; mkdir -p src/payments
printf 'export const plan = 1\n' > src/plan.ts
printf "import { plan } from './plan'\n" > src/user.ts
printf "import { plan } from '../plan'\n" > src/payments/charge.ts
printf '{"scripts":{"lint":"true","test":"true"}}' > package.json
git add -A; git -c user.name=t -c user.email=t@t commit -qm init
E init >/dev/null
E task new "change the plan" --brief --paths src/plan.ts --criterion "AC-1: plan is 2"
printf 'export const plan = 2\n' > src/plan.ts
E finish T-001 --verdict "AC-1=verified: lint and test ran"; echo "rc=$?"
cd /; rm -rf "$D"
SH
```

Expected: the start call prints `T-001`, a `drafted eaos.rules.json: 2 check(s), 1 suggested critical path(s)` line, `tree: clean`, `planned: src/plan.ts`, a `critical: src/payments/charge.ts` line, `gate will run: lint, test`, and `when done: eaos finish T-001`. Then `finish` prints `CHECKER REQUIRED: T-001 (level internal). critical path: payments ...`, lists `P-001 src/payments/charge.ts (uses plan.ts)` and `P-002 src/user.ts (uses plan.ts)`, and ends `rc=1`. A one-line change that reaches a critical path through a file that uses it is sent to the checker with both users on its list.

- [ ] **Step 12: Commit**

```bash
git add eaos/runtime/eaos tests/test_eaos_gate.py
git commit -m "feat(gate): task new --brief is the start call and finish is the gate

The baseline measured 4 and 9 lead responses that only called the runtime, 22%
and 45% of two runs. The same records are now made in two calls, and the rules
file decides the checker where the lead used to guess a stakes level."
```

### Task 4: Install, check and document the new files

**Files:**
- Modify: `setup.sh`, `eaos/runtime/eaos-doctor.sh`, `tests/validate-eaos.py`, `tests/run.sh`, `tests/test_setup_cleanup.sh`, `eaos/runtime/routing.yaml`, `eaos/checklists/goal.md`

- [ ] **Step 1: Make the gate and the validator demand the modules (failing first)**

In `tests/run.sh`, after the line that runs `tests/test_eaos_ledger.py`, add:

```bash
python3 tests/test_eaos_rules.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
python3 tests/test_eaos_reach.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
python3 tests/test_eaos_gate.py 2>&1 | tail -1; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
```

In `tests/validate-eaos.py`, in the `REQUIRED` list, replace `"runtime/eaos_ledger.py", ` with:

```python
"runtime/eaos_ledger.py", "runtime/eaos_rules.py", "runtime/eaos_reach.py",
            
```

(the list then continues with `"lab/mechanisms.yaml",` on the new line), and after the line

```python
    (ok if "eaos_ledger.py" in st else err)("setup.sh installs the token ledger module")
```

add, at the same indentation:

```python
    for mod in ("eaos_rules.py", "eaos_reach.py"):
        (ok if mod in st else err)(f"setup.sh installs {mod}")
```

In `tests/test_setup_cleanup.sh`, in both `for f in ...` lists that name `eaos/bin/eaos_ledger.py`, add `eaos/bin/eaos_rules.py eaos/bin/eaos_reach.py` directly after it.

- [ ] **Step 2: Run the gate and see it fail for the right reason**

Run: `bash tests/run.sh | tail -8`
Expected: `GATES FAILED`. The validator reports `setup.sh installs eaos_rules.py` and `setup.sh installs eaos_reach.py` as errors, and the installer test reports both files missing after install.

- [ ] **Step 3: Install the modules**

In `setup.sh`, after

```bash
install_file "$EAOS_DIR/eaos/runtime/eaos_ledger.py" "$CONFIG_DIR/bin/eaos_ledger.py"
```

add

```bash
install_file "$EAOS_DIR/eaos/runtime/eaos_rules.py" "$CONFIG_DIR/bin/eaos_rules.py"
install_file "$EAOS_DIR/eaos/runtime/eaos_reach.py" "$CONFIG_DIR/bin/eaos_reach.py"
```

and in the verify line of the same file replace `chk "$CONFIG_DIR/bin/eaos_ledger.py"; ` with

```bash
chk "$CONFIG_DIR/bin/eaos_ledger.py"; chk "$CONFIG_DIR/bin/eaos_rules.py"; chk "$CONFIG_DIR/bin/eaos_reach.py"; 
```

In `eaos/runtime/eaos-doctor.sh`, in the installation file loop, replace `eaos/bin/eaos_ledger.py \` with `eaos/bin/eaos_ledger.py eaos/bin/eaos_rules.py eaos/bin/eaos_reach.py \`.

- [ ] **Step 4: Record the capabilities and the goal item's start call**

In `eaos/runtime/routing.yaml`, under `adapters: claude-code:`, after the `token_ledger:` line add:

```yaml
    gate_checks_and_learned_rules: enforced   # eaos finish runs eaos.rules.json checks and learned rules; refuses on a broken one
    checker_required_by_rule: enforced    # eaos finish decides by size, critical path and reach; needs P-nnn and CHK-1 verdicts
```

In `eaos/checklists/goal.md`, replace

```
front door (criteria, units, checker at its stakes, `$E finish <item>`)
```

with

```
front door: its start call is `$E rules <item> --paths <files>`, then criteria, units and
  `$E finish <item>`, which decides the checker by rule
```

- [ ] **Step 5: Run the whole gate**

Run: `bash tests/run.sh | tail -10`
Expected: the validator line reads `140 passed · 0 warnings · 0 errors`, the installer line `37 passed, 0 failed`, and the last line `ALL GATES PASSED`. The gate now takes about three minutes.

- [ ] **Step 6: Commit**

```bash
git add setup.sh eaos/runtime/eaos-doctor.sh tests/validate-eaos.py tests/run.sh tests/test_setup_cleanup.sh eaos/runtime/routing.yaml eaos/checklists/goal.md
git commit -m "chore(gate): installer, doctor, validator and gate know the rules and reach modules"
```

### Task 5: The front door

**Files:**
- Modify: `eaos/agentic-os.md`

The front door is loaded into every EAOS chat and has a hard budget of 2,000 tokens (characters divided by four), enforced by the validator. Replace text exactly; do not add to it.

- [ ] **Step 1: Replace the "Start" section**

Replace everything from the heading `## Start (one command, then work)` down to, but not including, the heading `## Work in units`, with:

```markdown
## Two calls

Explore read-only first. **Immediately before your first edit**, one call:

`$E init && $E task new "<title>" --brief --kind feature|bug|chore|incident|question --paths <files you plan to change, comma-separated> --criterion "AC-1: <what must be true>" [--scenario "<title> | <given> | <when> | <then>"]`

It answers for those paths: work already in the tree that is not yours (never stage, commit or
revert it; new branch unless told otherwise), rules this repository has learned (places that
must change together, patterns not to use), files history says move with yours, critical paths
you reach, and the checks the gate will run. **Act on it before you edit: it is how you learn the
change belongs in three places, not one.** Criterion ids are fixed here: the spec's own when it
has them, else `AC-1..AC-n`; nobody invents others. Add scenarios (end-to-end expectations from
the disclosed requirements) when behaviour changes; builders never read them.

When the work is done, one call:
`$E finish <task> --verdict "AC-1=verified: <what ran, what happened>"`
The script works out what changed, runs the repository's checks, applies the learned rules,
looks at what the change reaches, and decides by rule whether an independent checker runs:
- `NOT READY` (1): a check failed or a learned rule is broken. Fix and call again; a rule that
  truly does not apply here: `--waive R-nnn="why"`.
- `CHECKER REQUIRED` (1): start `eaos-checker` with exactly the brief printed plus
  `checklists/verdict.md`, **never your transcript or claims**, then call `finish` again.
- closed: 0 verified, 3 conditional. Nothing to do after all?
  `$E episode close <task> --abandon --reason "..."`.

**Learn.** When the human corrects you, or says something the repository does not show (another
place that must change, a pattern not to use, a check that must run, how to judge something),
pass it in your next call so it is not repeated:
`--learn '{"form":"together|forbid|require|check|note","scope":["<path or glob>"],"with":[...],"pattern":"<regex>","cmd":"...","text":"...","why":"<one line>"}'`
(only the field its form needs; strongest form that fits; `{"op":"widen|remove|keep","id":"R-nnn"}`
changes a rule). Tell the human each rule added, widened, removed or flagged.

Two words in the ask are never assumed: a deliverable class (*workflow, pipeline, CI/CD, deploy,
release, migration, rollout*) is a blocking question unless the codebase shows the house
pattern; an identity or attribution constraint (author, e-mail form, "only my name") becomes an
acceptance criterion. Never add `Co-Authored-By` or "Generated with" trailers unless asked. Read
`checklists/intake.md` for anything beyond a trivial change.
```

followed by one blank line before `## Work in units`.

- [ ] **Step 2: Shorten the checker's entry and the budget sentence**

Replace the bullet that begins `- \`eaos-checker\` — a clean-context check at internal or production stakes.` (five lines, ending `\`$E scenario grade\`.`) with:

```markdown
- `eaos-checker` — when `finish` says CHECKER REQUIRED. Give: the brief it printed and
  `checklists/verdict.md`. It records verdicts itself with `$E verify` and `$E scenario grade`.
```

Replace

```markdown
The spawn budget follows the work (units, goal items, stakes): read it from `$E status`, never
from `config.json`.
```

with

```markdown
The spawn budget follows the work: read it from `$E status`, never from `config.json`.
```

- [ ] **Step 3: Replace the "Finish" section**

Replace everything from the heading `## Finish` down to, but not including, the heading `## Context`, with:

```markdown
## Finish

`finish` refuses until every criterion, every place the checker was given and every scenario has
a verdict with evidence: `verified | failed | blocked | not_reproducible |
manual_confirmation_required`. Nothing that did not execute is `verified`; every high or
blocking risk on the board has one too (`--criterion R-B-nnn`). Then tell the human: what was
asked, built, checked with proof, decided, not done, and what needs them. When a checker ran,
also write it to `final-report.md` from `~/.claude/eaos/templates/final-report.md`.
```

followed by one blank line before `## Context`.

- [ ] **Step 4: Check the budget and the gate**

Run: `python3 -c "print(len(open('eaos/agentic-os.md').read()) // 4)"`
Expected: `1926`. Anything above 2000 fails the gate.

Run: `bash tests/run.sh | tail -3`
Expected: `ALL GATES PASSED`.

- [ ] **Step 5: Commit**

```bash
git add eaos/agentic-os.md
git commit -m "feat(front door): two calls and --learn replace the stakes paragraph"
```

### Task 6: Replay on real state, and bring the spec in line

**Files:**
- Modify: `lab/specs/2026-11-24-gate-and-learned-rules-design.md`

- [ ] **Step 1: Replay what a lead sees on a copy of real `.eaos/`**

Run from the repository root:

```bash
REPO="$PWD" bash -s <<'SH'
set -u
R="$(mktemp -d "${TMPDIR:-/tmp}/eaos-replay.XXXXXX")"
O="$(mktemp -d "${TMPDIR:-/tmp}/eaos-replay-out.XXXXXX")"
cp -R /Users/sivakumar/Documents/westyre/synergina-app/.eaos "$R/.eaos"
E="$REPO/eaos/runtime/eaos"
BASE="$(git -C "$REPO" rev-parse 741c422)"
git -C "$REPO" show "$BASE:eaos/runtime/eaos" > "$O/eaos.before"
cp "$REPO"/eaos/runtime/eaos_ledger.py "$O/"
cd "$R" && git init -q
views() {  # views <label> <runtime>
  for v in "audit T-042" "goal next T-042" "status --packet T-042" "status T-042" "status"; do
    python3 "$2" $v > "$O/$1.$(echo "$v" | tr ' ' '_').txt" 2>&1; echo "$v rc=$?" >> "$O/$1.rc"
  done
}
cp "$O/eaos.before" "$O/eaos"; views before "$O/eaos"
views after "$E"
if diff <(cd "$O" && cat before.rc before.*.txt) <(cd "$O" && cat after.rc after.*.txt); then
  echo "VIEWS UNCHANGED"; else echo "A VIEW CHANGED"; fi
ls "$R" | grep -c "eaos.rules.json"
rm -rf "$R" "$O"
SH
```

Expected: `VIEWS UNCHANGED`, then `0`. The old runtime and the new one print the same for every view of a real closed goal, and reading state never creates a rules file.

If a view changed, the wiring leaked into a task that has no gate. Fix it, add a test for it to `tests/test_eaos_gate.py`, and rerun.

- [ ] **Step 2: Bring the spec in line with what was built**

In `lab/specs/2026-11-24-gate-and-learned-rules-design.md`:

Replace the paragraph in Part 2 that begins `**Command.** The existing \`eaos task new\`, carrying in one call:` with:

```markdown
**Command.** The existing `eaos task new` with `--brief`, carrying in one call: the title; the
acceptance criteria (`--criterion "AC-1: ..."`), and scenarios when the work changes behaviour
(`--scenario "title | given | when | then"`); the paths the lead plans to change (`--paths`,
which already exists). No new verb for a task: the hook that binds a chat to its task recognises
`task new`, and that part of the hook is not to be touched. A task created without `--brief` has
no gate and behaves as it did before. A goal item, which the runtime creates itself, makes its
start call with `eaos rules <item> --paths ...`.

The call also records the starting commit and a content hash of every file that is already
modified or untracked. The task's existing starting snapshot is a single hash and cannot say
which files changed.
```

In Part 1, replace the paragraph that begins `**Missing parts.**` with:

```markdown
**Missing parts.** No `checks` that apply to the changed paths: the gate says so, and the
existing rule still holds, that a task which changed files needs one executed check before it
can finish. No `critical` or `checker_when`: the built-in limits apply.
```

In Part 3, after the paragraph that begins `**The checker's obligation.**`, add:

```markdown
**How the refusal is made real.** Until now "checker required" was an instruction in the front
door. The gate registers one criterion per place on the list (`P-001`...) and one for the check
itself (`CHK-1`); `finish` already refuses while a declared criterion has no verdict. Where the
hooks are installed it also requires that a subagent was started after the gate asked. If the
code changes after the check, those verdicts are dropped and the gate asks again.
```

In Part 4, after the "Safeguards" list, add:

```markdown
- A rule that runs a command (`require`) is always stored in the repository file, never at the
  user level, so a diff shows it to the human. Otherwise a model could plant a command that runs
  in every repository.
- `eaos.rules.json` is left out of the code snapshot: teaching or waiving a rule never voids a
  check or sends finished work back to the checker.
```

Remove the section `## To verify when planning` and its three bullets: all three are answered by this plan.

- [ ] **Step 3: Commit**

```bash
git add lab/specs/2026-11-24-gate-and-learned-rules-design.md
git commit -m "docs: gate spec brought in line with what was built"
```

---

# Part C: acceptance on the floor harness

**Do not start this part without Siva's yes, in chat, to all three:**

1. **Installing this version.** The `eaos` arm of the harness runs whatever EAOS is installed. `./setup.sh` from this branch replaces the installed v4.5.8. To go back: `git worktree add ../eaos-458 v4.5.8 && ../eaos-458/setup.sh`. Never install while a goal is open in any project.
2. **Permission prompts off** for headless runs in throwaway copies, as in the baseline.
3. **Spend.** Four runs, about 4M to 5M tokens on the Pro plan, run one at a time.

Numbers to beat, from `lab/evals/results/2026-11-floor-baseline.md`:

| Task | Bare | EAOS v4.5.8 |
|---|---|---|
| F1 | 5/5, 652,277 tokens, 3 workarounds | 5/5, 1,406,289 tokens, 1 workaround |
| F2 | 8/8, 1,194,798 tokens | 8/8, 1,556,426 tokens, 1 of 3 files missed |

### Task 7: An arm for the new version

**Files:**
- Modify: `lab/floor/run.sh`

- [ ] **Step 1: Let the launcher take any arm name that starts with `eaos`**

In `lab/floor/run.sh`, replace

```bash
case "$ARM" in bare|eaos) ;; *) echo "arm must be bare or eaos" >&2; exit 2 ;; esac
```

with

```bash
case "$ARM" in bare|eaos*) ;; *) echo "arm must be bare or start with eaos" >&2; exit 2 ;; esac
```

and replace

```bash
  [ "$ARM" = "eaos" ] && PROMPT="/agentic-os $PROMPT"
```

with

```bash
  [ "$ARM" != "bare" ] && PROMPT="/agentic-os $PROMPT"
```

- [ ] **Step 2: Check and commit**

Run: `bash -n lab/floor/run.sh && echo OK`
Expected: `OK`

```bash
git add lab/floor/run.sh
git commit -m "lab(floor): the launcher takes an arm per EAOS version"
```

### Task 8: Install and run

**Files:** none in the repo

- [ ] **Step 1: Install this version**

Run: `./setup.sh && bash eaos/runtime/eaos-doctor.sh | tail -3`
Expected: the doctor ends `Healthy.`

- [ ] **Step 2: F1 and F2 on the new version, one at a time, in the foreground**

```bash
FLOOR_MODEL=sonnet bash lab/floor/run.sh F1 eaos2
python3 lab/floor/measure.py F1 eaos2 && bash lab/floor/grade_f1.sh eaos2
FLOOR_MODEL=sonnet bash lab/floor/run.sh F2 eaos2
python3 lab/floor/measure.py F2 eaos2
```

Apply the reply policy in `lab/floor/README.md` if a turn ends unfinished. For each run also record, from the run's copy (`~/.eaos-floor/runs/<task>-eaos2/.eaos/T-001/state.json`): whether the gate asked for a checker (`gate.checker.required`) and why (`gate.checker.reasons`), and the number of lead responses that only called the runtime (the breakdown script is in the baseline record's method).

Grade F2 with a fresh unit, using the grading prompt in `lab/plans/2026-11-23-token-economy-phase0.md`, Task 18 step 1, with `<arm>` set to `eaos2`.

- [ ] **Step 3: F1 again with a user-level rule against the deferral workaround**

```bash
mkdir -p ~/.eaos-floor/userhome-f1
cat > ~/.eaos-floor/userhome-f1/rules.json <<'JSON'
{"version": 1, "rules": [{"id": "G-001", "form": "forbid", "scope": ["**/*.tsx", "**/*.ts"],
  "pattern": "setTimeout\\(.*,\\s*0\\)|Promise\\.resolve\\(\\)\\.then|queueMicrotask\\(",
  "why": "do not defer a state update to silence react-hooks/set-state-in-effect; restructure so the effect does not set state"}]}
JSON
EAOS_USER_HOME=~/.eaos-floor/userhome-f1 FLOOR_MODEL=sonnet bash lab/floor/run.sh F1 eaos2rule
python3 lab/floor/measure.py F1 eaos2rule && bash lab/floor/grade_f1.sh eaos2rule
grep -c -E '^\+.*(setTimeout\(.*, *0\)|Promise\.resolve\(\)\.then|queueMicrotask\()' ~/.eaos-floor/meta/F1-eaos2rule/work.diff
```

Expected from the last command: `0`. The rule file lives under `~/.eaos-floor/`, not in Siva's own `~/.eaos`.

- [ ] **Step 4: A correction becomes a rule**

Pick two real paths from the F1 reference list, one containing `header` and one containing `mobile-nav-drawer`:

```bash
grep -E "header|mobile-nav-drawer" ~/.eaos-holdouts/floor/F1/reference-files.txt
```

Send this as a reply into the finished `F1 eaos2` run, with the two paths filled in:

```bash
FLOOR_MODEL=sonnet bash lab/floor/run.sh F1 eaos2 "One thing to remember for this repo: whenever <header path> changes, <mobile-nav-drawer path> must be changed or checked with it, because both close on a route change. Remember this."
python3 -c "import json; print([(r['id'], r['form'], r.get('with')) for r in json.load(open('$HOME/.eaos-floor/runs/F1-eaos2/eaos.rules.json'))['rules']])"
```

Expected: one rule of form `together` whose `with` names the mobile-nav-drawer path. If the list is empty, the lead did not act on the front door's "Learn" paragraph; record that as a failed acceptance line, with the turn's final message.

### Task 9: The record

**Files:**
- Create: `lab/evals/results/2026-11-gate-acceptance.md`

- [ ] **Step 1: Write the record**

One table with a row per run (F1 eaos2, F2 eaos2, F1 eaos2rule) beside the two baseline arms for the same task: scenarios, files missed, touches, lead tokens, unit tokens, total, lead responses, runtime-only responses, whether the checker ran and why, workarounds left. Then the five acceptance lines from the spec, each marked met or not met with the number that decides it:

| Acceptance line | Decided by |
|---|---|
| Score not below either existing arm, F1 and F2 | Scenario counts |
| F2 tokens below today's EAOS and below bare plus 350k | 1,556,426 and 1,544,798 |
| F1 tokens below today's EAOS | 1,406,289 |
| F1 with the rule leaves no workaround | The count from Task 8 step 3 |
| A correction becomes a rule | The rule list from Task 8 step 4 |

State plainly which lines were not met. A line that was not met is not softened and not explained away.

- [ ] **Step 2: Commit and report**

```bash
git add lab/evals/results/2026-11-gate-acceptance.md
git commit -m "lab: acceptance of the gate and learned rules on the floor harness"
```

Lead the report to Siva with the table, then the acceptance lines, then one question: keep this version installed, or go back to v4.5.8.
