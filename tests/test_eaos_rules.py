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
