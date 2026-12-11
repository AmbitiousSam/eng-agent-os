#!/usr/bin/env python3
"""Writing that names a change, the records a close keeps, and `eaos retro`."""
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eaos", "runtime"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_eaos_gate import EAOS, GateCase, runtime  # noqa: E402
import eaos_retro as M  # noqa: E402

ROUTING = os.path.join(ROOT, "tests", "fixtures", "routing.yaml")


class RetroCase(GateCase):
    def setUp(self):
        super().setUp()
        self.env["EAOS_ROUTING"] = ROUTING
        self.env["EAOS_BROWSER"] = ""
        self.env.pop("EAOS_QUEUE_ID", None)

    def put_state(self, tid, state):
        with open(os.path.join(self.cwd, ".eaos", tid, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)

    def episodes(self):
        with open(os.path.join(self.cwd, ".eaos", "runs.jsonl")) as f:
            return [json.loads(ln) for ln in f if ln.strip()]


class TestWritingThatNamesAChange(RetroCase):
    def test_living_writing_is_named_at_the_start_and_said_once_when_left(self):
        m = runtime()
        commits = [["README.md", "src/a.ts"], ["README.md"], ["notes/2026-11-02.md"]]
        self.assertEqual(m._living_writing(["README.md", "notes/2026-11-02.md"], commits),
                         (["README.md"], ["notes/2026-11-02.md"]))
        self.assertEqual(m._living_writing(["README.md"], None), (None, ["README.md"]))   # no history: not "none"

        says = "The value lives in `src/lonely.ts` (import it from './lonely').\n"
        self.write("README.md", "# App\n" + says)
        self.write("notes/2026-11-02.md", "Session note. " + says)
        self.commit("docs")
        self.write("README.md", "# App\n\nMore.\n" + says)
        self.commit("the readme is kept current")

        out = self.start(paths="src/lonely.ts")
        line = [ln for ln in out.splitlines() if "writing that names these paths" in ln]
        self.assertEqual(len(line), 1, out)
        self.assertIn("README.md", line[0])
        self.assertNotIn("notes/2026-11-02.md", line[0])
        self.assertIn("1 older note", line[0])

        self.write("src/lonely.ts", "export const alone = 2\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        left = [ln for ln in out.splitlines() if "was not changed" in ln]
        self.assertEqual(len(left), 1, out)
        self.assertIn("README.md", left[0])
        self.assertNotIn("notes/", left[0])
        self.assertEqual(self.state()["gate"]["docs_left"], ["README.md"])
        rc, out, err = self.finish("--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([ln for ln in out.splitlines() if "was not changed" in ln], [])   # said once

    def test_writing_that_names_a_shell_script_or_a_go_file_is_named_too(self):
        # Their imports are not searched for, so code that uses them stays unknown; writing names
        # them by path all the same, and the name search finds it as it does for a .ts file.
        self.write("scripts/deploy.sh", "#!/bin/sh\necho deploy\n")
        self.write("tools/build.go", "package main\n")
        says = "Ship with `scripts/deploy.sh`; build with `go run tools/build.go`.\n"
        self.write("README.md", "# App\n" + says)
        self.write("notes/2026-11-02.md", "Session note. " + says)
        self.commit("docs")
        self.write("README.md", "# App\n\nMore.\n" + says)
        self.commit("the readme is kept current")
        for path in ("scripts/deploy.sh", "tools/build.go"):        # T-001, then T-002
            with self.subTest(path=path):
                out = self.start(paths=path)
                line = [ln for ln in out.splitlines() if "writing that names these paths" in ln]
                self.assertEqual(len(line), 1, out)
                self.assertNotIn("could not be searched", line[0])
                self.assertIn("README.md", line[0])
                self.assertIn("1 older note", line[0])

        self.write("tools/build.go", "package main\n// changed\n")
        rc, out, err = self.finish("--verdict", self.OK, tid="T-002")
        self.assertEqual(rc, 1, out + err)      # what uses a Go file is unknown: the checker looks
        self.assertIn("README.md (names build.go; not changed, may be out of date)",
                      " ".join(self.places(out)), out)


class TestWhatACatchIs(unittest.TestCase):
    def test_a_catch_keeps_what_kind_of_thing_refused_it(self):
        m = runtime()
        self.assertEqual([m._kind_of(c) for c in ("AC-1", "P-003", "S-002", "CHK-1", "R-B-001", "A-2", "D-1", "x")],
                         ["criterion", "place", "scenario", "checker's own check", "risk", "acceptance", "decision",
                          "other"])
        st = {}
        m.note_caught(st, "gate", "lint failed", kinds=["check lint", "rule R-002 (forbid)"])
        m.note_caught(st, "gate", "lint failed", kinds=["check lint"])           # the same thing twice is one catch
        m.note_caught(st, "checker", "AC-1 (it loops)")
        self.assertEqual(len(st["caught"]), 2)
        self.assertEqual(st["caught"][0]["kinds"], ["check lint", "rule R-002 (forbid)"])
        self.assertNotIn("kinds", st["caught"][1])                               # old callers still work
        self.assertIsNone(m._followups({}))
        self.assertIsNone(m._followups({"ask": {"id": "p1", "transcript": "/no/such/file"}}))


def ep(task, pos, closed="2026-12-01T10:00:00", **more):
    return dict({"task": task, "closed": closed, "verdict": "verified", "pos": pos, "first": pos}, **more)


class TestRetroPure(unittest.TestCase):
    def test_repeated_runs_on_unchanged_code_are_counted_since_the_mark(self):
        repeats = [{"at": "2026-12-04T10:00:00", "cmd": "npm test", "n": 2},
                   {"at": "2026-12-06T10:00:00", "cmd": "npm test", "n": 2},
                   {"at": "2026-12-06T10:01:00", "cmd": "npm test", "n": 3},
                   {"at": "2026-12-06T10:02:00", "cmd": "npm run lint", "n": 2}, "not a row", {"cmd": "x"}]
        tasks = [{"id": "T-001", "ep": ep("T-001", 0), "caught": [], "gate": None, "cost": None},
                 {"id": "T-002", "ep": ep("T-002", 1), "caught": [], "gate": None, "cost": None}]
        s = M.summarize(tasks, [], {"count": 1, "at": "2026-12-05T00:00:00"}, 2, repeats=repeats)
        self.assertEqual(s["repeats"], {"runs": 3, "cmds": {"npm test": 2, "npm run lint": 1}})
        text = "\n".join(M.lines(s, "E"))
        self.assertIn("repeated runs on unchanged code: 3 (npm test 2, npm run lint 1)", text)
        s = M.summarize(tasks, [], None, 2, repeats=repeats)                       # no mark: all of them
        self.assertEqual(s["repeats"]["runs"], 4)
        quiet = "\n".join(M.lines(M.summarize(tasks, [], None, 2)))
        self.assertNotIn("repeated runs", quiet)                                   # none recorded: nothing said

    def test_finish_check_refusals_are_grouped_under_their_kind(self):
        kind = runtime().FINISH_CHECK_KIND
        tasks = [{"id": "T-001", "ep": ep("T-001", 0), "caught": [
                     {"by": "gate", "what": "a", "kinds": [kind]},
                     {"by": "gate", "what": "b", "kinds": ["check lint", kind]}], "gate": None, "cost": None},
                 {"id": "T-002", "ep": ep("T-002", 1), "caught": [{"by": "gate", "what": "c", "kinds": [kind]}],
                  "gate": None, "cost": None}]
        s = M.summarize(tasks, [], None, 2)
        self.assertEqual(s["caught"]["kinds"]["gate"], {kind: 3, "check lint": 1})
        text = "\n".join(M.lines(s, "E"))
        self.assertIn(f"gate 3: {kind} 3, check lint 1", text)
        self.assertNotIn("kind not kept", text)

    def test_the_window_is_a_count_of_good_lines_and_an_amended_close_is_not_new(self):
        raw = [json.dumps({"task": "T-001", "closed": "2026-12-01T10:00:00", "close_revision": 1}), "{not json", "",
               json.dumps({"task": "T-002", "closed": "yesterday"}), json.dumps(["a list"]),
               json.dumps({"task": "T-002", "closed": "2026-12-02T10:00:00", "prompts": 1}),
               json.dumps({"task": "T-001", "closed": "2026-12-03T10:00:00", "close_revision": 2, "prompts": 2})]
        eps, skipped = M.episodes(raw)
        self.assertEqual(([e["task"] for e in eps], skipped), (["T-001", "T-002", "T-001"], 3))
        last = M.latest(eps)
        self.assertEqual((last["T-001"]["first"], last["T-001"]["close_revision"]), (0, 2))
        self.assertEqual(sorted(M.window(eps, None)[0]), ["T-001", "T-002"])
        self.assertEqual(sorted(M.window(eps, {"count": 1})[0]), ["T-002"])      # T-001's amend is not a new close
        self.assertEqual(sorted(M.window(eps, {"count": 3})[0]), [])
        for bad in ({"count": 99}, {"count": -1}, {"count": True}, {"count": "2"}, {}, "x"):
            self.assertEqual(len(M.window(eps, bad)[0]), 2, bad)                 # a mark that cannot be right is no mark
        self.assertEqual(M.due(eps, None), 2)
        self.assertEqual(M.due(eps[:1], None), 0)                                # a close by an older build is not counted

    def test_numbers_are_said_only_over_what_was_recorded(self):
        gate = {"on": True, "rules_seen": ["R-001"], "docs_left": ["README.md"], "checker": {"required": True}}
        tasks = [
            {"id": "T-001", "ep": ep("T-001", 0, prompts=1, ask_id="a1"), "caught": [], "gate": gate,
             "cost": {"total": 1000000, "lead_responses": 10, "exact": True}},
            {"id": "T-002", "ep": ep("T-002", 1, prompts=3, ask_id="a2", criteria={"AC-1": {"verdict": "manual_confirmation_required"}}),
             "caught": [{"by": "gate", "what": "x", "kinds": ["check lint", "rule R-002 (forbid)"]}, {"by": "checker", "what": "y"}],
             "gate": dict(gate, docs_left=None), "cost": {"total": 3000000, "lead_responses": 30, "exact": True},
             "no_look": 1, "lead_edits_refused": 2},
            {"id": "T-003", "ep": ep("T-003", 2, prompts=3, ask_id="a2"), "caught": None, "gate": None, "cost": None},
            {"id": "T-004", "ep": ep("T-004", 3, verdict="partial", abandoned=True), "caught": [],
             "gate": dict(gate, docs_left=[], checker={"required": False}),       # gated, no checker was needed
             "cost": {"total": 90000000, "lead_responses": 900, "exact": False}},   # part of its run unmeasured
            {"id": "T-005", "ep": None}, {"id": "T-006", "ep": None, "unread": True}]
        rules = [{"id": "R-002", "form": "forbid", "source": {"at": "2026-11-01T00:00:00"},
                  "waived": [{"task": "T-002", "reason": "generated file"}, {"task": "T-004", "reason": "test only"}]},
                 {"id": "R-003", "form": "note"}]
        s = M.summarize(tasks, rules, None, 4, skipped=1, queue=[{"status": "waiting", "wait": "lock"}],
                        problems=["the ledger could not be read"])
        self.assertEqual((s["tasks"], s["all"], s["every"]), (4, 4, True))
        self.assertEqual(s["prompts"], {"asks": 2, "typed": 4, "one": 1, "most": (3, "T-003"), "uncounted": ["T-004"],
                                        "run": 0, "answers": 0})
        self.assertEqual(s["caught"]["unrecorded"], ["T-003"])
        self.assertEqual(s["rules"][0]["refused"], 1)
        text = "\n".join(M.lines(s, "E"))
        for said in ("RETRO: 4 task(s) closed (every task here", "3 verified", "1 abandoned",
                     "1 criteria left for a person", "could have shown: 1 verdict", "prompts: 4 typed for 2 ask(s), 1 of them",
                     "not counted for 1 task(s)", "refused before the person saw it: 2 time(s) in 1 task(s); not recorded for 1",
                     "  gate 1: check lint 1, rule R-002 (forbid) 1", "  checker 1: kind not kept 1",
                     "lead edits past the allowance: 2 (T-002)", "checker: asked for on 2 of 3 gated task(s)",
                     "rule R-002 (forbid), since it was learned: waived 2 time(s), refused 1", "E learn '{\"op\":\"keep\",\"id\":\"R-002\"}'",
                     "1 rule(s) carry no date", "writing left by fewer than 3 task(s) each, where no checker looked: 1","could not be looked at for 1 task(s)",
                     "cost: median 2.00M tokens and 20 lead response(s) a task (2 measured); nothing earlier",
                     "not measured for 2 task(s)", "queue: 1 lock", "open: 1 task(s): T-005", "could not read: T-006",
                     "1 line(s) of runs.jsonl", "could not look: the ledger could not be read"):
            self.assertIn(said, text)

        old = [{"id": f"T-1{n:02d}", "ep": ep(f"T-1{n:02d}", n), "caught": None, "gate": None, "cost": None} for n in range(3)]
        text = "\n".join(M.lines(M.summarize(old, [], None, 3)))
        self.assertIn("prompts: not counted for any of the 3 task(s)", text)     # never "0 prompts"
        self.assertIn("cost: not measured for any", text)
        self.assertIn("refused before the person saw it: not recorded for any of the 3 task(s)", text)
        self.assertNotIn("0 time(s)", text)                                      # never "0 refusals" over no record
        s = M.summarize(old, [], {"count": 3, "at": "2026-12-05T00:00:00"}, 3)
        self.assertEqual(M.lines(s)[0], "RETRO: no task has closed since the last retro (2026-12-05T00:00:00); 3 closed in all")
        self.assertEqual(M.lines(M.summarize([], [], None, 0)), ["RETRO: no task has closed here yet"])

        many = [{"id": f"T-{n:03d}", "ep": ep(f"T-{n:03d}", n, closed="2026-12-02T10:00:00"),
                 "caught": [], "gate": {"on": True, "rules_seen": []},
                 "cost": {"total": (1000000 if n < 10 else 2000000), "lead_responses": 10}} for n in range(20)]
        s = M.summarize(many, [{"id": "R-009", "form": "together", "source": {"at": "2026-12-01T00:00:00"}}],
                        {"count": 10, "at": "x"}, 20)
        text = "\n".join(M.lines(s))
        self.assertIn("rule R-009 (together): in scope of none of the 20 gated task(s)", text)
        self.assertIn("the 10 before: 1.00M and 10: up 2.0 times", text)

    def test_writing_is_listed_once_three_tasks_left_it_and_the_note_lesson_comes_first(self):
        def task(n, left):
            return {"id": f"T-00{n}", "ep": ep(f"T-00{n}", n), "caught": [],
                    "gate": {"on": True, "rules_seen": [], "docs_left": left}}
        tasks = [task(1, ["README.md", "docs/api.md"]), task(2, ["README.md", "docs/api.md"]),
                 task(3, ["README.md", "HOOKS.md"]), task(4, ["README.md"])]
        text = [l for l in M.lines(M.summarize(tasks, [], None, 4), "E") if "writing" in l]
        self.assertEqual(len(text), 1, text)
        line = text[0]
        self.assertIn("README.md 4 task(s)", line)
        self.assertNotIn("docs/api.md", line)                                    # left by two tasks: counted, not named
        self.assertNotIn("HOOKS.md", line)
        self.assertIn("2 more left by fewer than 3 task(s)", line)
        lesson = line.index("E learn '{\"form\":\"note\"")
        self.assertLess(lesson, line.index("README.md 4 task(s)"))               # the lesson is printed first
        self.assertIn("\"text\":\"README.md names this: read it when this changes\"", line)

        few = [task(1, ["README.md"]), task(2, ["README.md"])]
        text = "\n".join(M.lines(M.summarize(few, [], None, 2), "E"))
        self.assertNotIn("form\":\"note", text)                                  # under three tasks: no lesson
        self.assertIn("writing left by fewer than 3 task(s) each, where no checker looked: 1", text)

    def test_a_rules_counts_are_over_one_window_the_tasks_that_recorded_the_rules_in_scope(self):
        # T-001..T-003 closed by an older build: no rules_seen, but each was refused by R-002 and
        # waived it. T-004 and T-005 recorded the rules in scope. The last retro came after T-004.
        old = [{"id": f"T-00{n}", "ep": ep(f"T-00{n}", n - 1, closed=f"2026-12-0{n}T10:00:00"),
                "caught": [{"by": "gate", "what": "x", "kinds": ["rule R-002 (forbid)"]}], "gate": {"on": True}}
               for n in (1, 2, 3)]
        new = [{"id": "T-004", "ep": ep("T-004", 3, closed="2026-12-04T10:00:00"),
                "caught": [{"by": "gate", "what": "y", "kinds": ["rule R-002 (forbid)"]}],
                "gate": {"on": True, "rules_seen": ["R-002"]}},
               {"id": "T-005", "ep": ep("T-005", 4, closed="2026-12-05T10:00:00"), "caught": [],
                "gate": {"on": True, "rules_seen": ["R-002"]}}]
        rules = [{"id": "R-002", "form": "forbid", "source": {"at": "2026-11-01T00:00:00"},
                  "waived": [{"task": t, "reason": "generated file"} for t in ("T-001", "T-002", "T-003", "T-005")]}]
        # T-006 closed after recording began, without the gate (no start call): not "before that".
        late = [{"id": "T-006", "ep": ep("T-006", 5, closed="2026-12-06T10:00:00"), "caught": [], "gate": None}]
        s = M.summarize(old + new + late, rules, {"count": 4, "at": "2026-12-04T12:00:00"}, 6)
        r = s["rules"][0]
        self.assertEqual((r["in_scope"], r["chances"], r["refused"], r["waived"]), (2, 2, 1, 1))
        self.assertEqual((r["waived_all"], s["rules_outside"], s["rules_ungated"]), (4, 3, 1))
        text = "\n".join(M.lines(s, "E"))
        # the rule line spans every task since the rule was learned, not the retro's window, and says so
        self.assertIn("rule R-002 (forbid), since it was learned: waived 1 time(s), refused 1, in scope of 2 of 2 "
                      "task(s)", text)
        self.assertIn("(4 waivers in all)", text)
        self.assertIn("rules: counted over the 2 closed task(s) that recorded the rules in scope; not counted: "
                      "3 closed by an older build, 1 closed without the gate", text)

    def test_the_note_lesson_is_a_command_that_pastes_whatever_the_path(self):
        import shlex
        def task(n):
            return {"id": f"T-00{n}", "ep": ep(f"T-00{n}", n), "caught": [],
                    "gate": {"on": True, "rules_seen": [], "docs_left": ["docs/what's \"new\"\\.md"]}}
        line = [l for l in M.lines(M.summarize([task(1), task(2), task(3)], [], None, 3), "E") if "writing" in l][0]
        cmd = line[line.index("E learn "):line.index(". Left: ")]
        argv = shlex.split(cmd)
        self.assertEqual(argv[:2], ["E", "learn"])
        self.assertEqual(json.loads(argv[2])["text"], "docs/what's \"new\"\\.md names this: read it when this changes")

    def test_the_checker_share_is_said_only_over_tasks_measured_whole(self):
        def cost(total, checker, exact=True):
            return {"total": total, "lead_responses": 5, "exact": exact, "checker": checker}
        caught = [{"by": "checker", "what": "a"}, {"by": "checker", "what": "b"}, {"by": "gate", "what": "c"}]
        tasks = [
            {"id": "T-001", "ep": ep("T-001", 0), "caught": caught, "cost": cost(2000000, 500000)},
            {"id": "T-002", "ep": ep("T-002", 1), "caught": [], "cost": cost(1000000, 250000)},
            {"id": "T-003", "ep": ep("T-003", 2), "caught": [], "cost": cost(1000000, 0)},           # no checker ran
            {"id": "T-004", "ep": ep("T-004", 3), "caught": None, "cost": cost(9000000, 9000000, exact=False)},
            {"id": "T-005", "ep": ep("T-005", 4), "caught": [], "cost": {"total": 1000000, "lead_responses": 5}},
            {"id": "T-006", "ep": ep("T-006", 5), "caught": None, "cost": None}]
        s = M.summarize(tasks, [], None, 6)
        self.assertEqual(s["checker_share"], {"measured": 3, "unmeasured": 3, "checker": 750000, "total": 4000000,
                                              "ran": 2, "refused": 2, "refused_in": 1, "refusals_unrecorded": 0})
        text = "\n".join(M.lines(s))
        self.assertIn("checker share of tokens: 19% (750k of 4.00M over 3 measured task(s)); a checker chat ran on 2 "
                      "of them and failed work 2 time(s) in 1 of those; not measured for 3 task(s)", text)

        tasks[1]["caught"] = None                                                  # its refusals were not kept
        text = "\n".join(M.lines(M.summarize(tasks, [], None, 6)))
        self.assertIn("failed work 2 time(s) in 1 of those; its refusals not recorded for 1 task(s)", text)
        tasks[0]["caught"] = None
        text = "\n".join(M.lines(M.summarize(tasks, [], None, 6)))
        self.assertIn("ran on 2 of them and its refusals were not recorded", text)
        self.assertNotIn("failed work 0", text)                                    # never "0 refusals" over no record

        text = "\n".join(M.lines(M.summarize(tasks[2:3], [], None, 1)))
        self.assertIn("checker share of tokens: no checker chat was measured in the 1 measured task(s)", text)
        text = "\n".join(M.lines(M.summarize(tasks[3:], [], None, 3)))
        self.assertNotIn("checker share", text)                                    # nothing measured whole: no number

    def test_dollars_priced_with_the_cache_beside_the_tokens(self):
        def cost(total, usd=None, why=(), exact=True, roles=None, models=None, read=900, inp=1000):
            return {"total": total, "lead_responses": 5, "exact": exact, "checker": 0,
                    "usd": {"usd": usd, "why": list(why), "by_role": roles or {}, "by_model": models or {},
                            "read": read, "input": inp}}
        tasks = [
            {"id": "T-001", "ep": ep("T-001", 0, queue="Q-001"), "cost": cost(1000000, 1.0, roles={"lead": 0.6, "checker": 0.3, "builder": 0.1},
                                                          models={"claude-opus-5-5": 0.9, "claude-sonnet-5-5": 0.1})},
            {"id": "T-002", "ep": ep("T-002", 1), "queue": "Q-001", "cost": cost(1000000, 3.0, roles={"lead": 3.0},
                                                          models={"claude-opus-5-5": 3.0}, read=500, inp=1000)},
            {"id": "T-003", "ep": ep("T-003", 2), "cost": cost(1000000, None, why=["claude-x-9 has no price in routing.yaml"],
                                                       read=0, inp=1000)},
            {"id": "T-004", "ep": ep("T-004", 3), "cost": cost(9000000, 9.0, exact=False)},   # part measured
            {"id": "T-005", "ep": ep("T-005", 4), "cost": None}]
        queue = [{"id": "Q-001", "status": "done", "sessions": [{"cost": 2.5}, {"cost": 1.25}]},
                 {"id": "Q-002", "status": "done", "sessions": [{"cost": 1.0}]}]
        s = M.summarize(tasks, [], None, 5, queue=queue)
        d = s["dollars"]
        self.assertEqual((d["priced"], d["not_priced"], d["median"], d["sum"]), (2, 3, 2.0, 4.0))
        self.assertEqual(d["roles"], {"lead": 3.6, "checker": 0.3, "other": 0.1})
        self.assertEqual(d["why"], {"claude-x-9 has no price in routing.yaml": 1,
                                    "part of the run was not measured": 1, "no ledger lines": 1})
        self.assertEqual((d["read"], d["input"]), (1400, 3000))      # hit rate over tasks measured whole
        self.assertEqual(d["host"], {"items": 1, "host": 3.75, "ours": 4.0, "unpriced": 0})
        text = "\n".join(M.lines(s))
        self.assertIn("cost in dollars, priced with the cache: median $2.00 a task, $4.00 in all over 2 priced "
                      "task(s); lead $3.60, checker $0.30, other units $0.10; by model: claude-opus-5-5 $3.90, "
                      "claude-sonnet-5-5 $0.10; not priced for 3 task(s): claude-x-9 has no price in routing.yaml "
                      "(1); no ledger lines (1); part of the run was not measured (1)", text)
        self.assertIn("cache hit rate: 47% of input tokens were cache reads (3 task(s) measured whole)", text)
        self.assertIn("host's own figure (total_cost_usd, its estimate) for 1 queue item(s): $3.75; "
                      "priced here for the same tasks: $4.00", text)
        at = [i for i, l in enumerate(M.lines(s)) if l.startswith(("cost in dollars", "cost: median"))]
        self.assertEqual(len(at), 2)
        self.assertLess(at[0], at[1])                                 # dollars come before the token line

        for t in tasks[:2]:
            t["cost"]["usd"]["usd"] = None
            t["cost"]["usd"]["why"] = ["claude-x-9 has no price in routing.yaml"]
        text = "\n".join(M.lines(M.summarize(tasks, [], None, 5, queue=queue)))
        self.assertIn("cost in dollars: not priced for any of the 5 task(s): claude-x-9 has no price in "
                      "routing.yaml (3)", text)
        self.assertNotIn("$0.00", text)                                # not priced is never zero
        self.assertIn("for 1 queue item(s): $3.75; not priced here for the same tasks", text)

    def test_prompts_eaos_run_sent_are_not_counted_as_typed(self):
        tasks = [   # one queued goal ask: its goal and items are one ask, whatever chat each was opened in
            {"id": "T-001", "ep": ep("T-001", 0, prompts=1, ask_id="g1", queue="Q-001", prompts_run=0, answers_run=0)},
            {"id": "T-002", "ep": ep("T-002", 1, prompts=2, ask_id="i1", queue="Q-001", prompts_run=3, answers_run=1)},
            {"id": "T-003", "ep": ep("T-003", 2, prompts=1, ask_id="i2", queue="Q-001", prompts_run=1, answers_run=0)},
            {"id": "T-004", "ep": ep("T-004", 3, prompts=2, ask_id="a1")},                     # typed in a chat
            {"id": "T-005", "ep": ep("T-005", 4, prompts=1, ask_id="a2", queue="Q-002", prompts_run=True,
                                     answers_run=-4)}]                                       # nonsense is not a count
        s = M.summarize(tasks, [], None, 5)
        p = s["prompts"]
        self.assertEqual((p["asks"], p["typed"], p["one"], p["run"], p["answers"]), (3, 5, 1, 3, 1))
        text = "\n".join(M.lines(s, "E"))
        self.assertIn("prompts: 5 typed for 3 ask(s), 1 of them took one prompt", text)
        self.assertIn("; 3 more sent by E run, not counted as typed (1 of them carried the person's answer)", text)
        text = "\n".join(M.lines(M.summarize(tasks[3:4], [], None, 1), "E"))
        self.assertNotIn("sent by E run", text)                                    # said only when the runner sent any


class TestRetroVerb(RetroCase):
    def new(self, title, path):
        rc, out, err = self.eaos("task", "new", title, "--brief", "--paths", path, "--criterion", "AC-1: it works")
        self.assertEqual(rc, 0, out + err)
        return re.search(r"^T-\d+$", out, re.M).group(0)

    def test_the_records_are_read_back_and_the_answer_needs_no_task(self):
        rc, out, err = self.eaos("retro")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("RETRO: no task has closed here yet", out)

        a = self.new("first", "src/lonely.ts")
        self.write("src/lonely.ts", "export const alone = 2\n")
        self.eaos("verify", a, "--criterion", "AC-1", "--verdict", "failed", "--evidence", "ran it: it printed 1")
        self.assertEqual(self.state(a)["caught"][-1]["kinds"], ["criterion"])
        self.assertEqual(self.eaos("finish", a, "--verdict", self.OK)[0], 0)
        first = self.episodes()[-1]
        self.assertEqual((first["prompts"], first["ask_id"], first["abandoned"]), (None, None, False))
        self.assertIsInstance(self.state(a)["gate"]["rules_seen"], list)

        b = self.new("second", "src/other.ts")
        chat = os.path.join(os.path.realpath(self.tmp.name), "chat.jsonl")
        with open(chat, "w") as f:
            for pid, text in (("p1", "change the other value"), ("p2", "no, to 2")):
                f.write(json.dumps({"type": "user", "uuid": pid, "message": {"content": text}}) + "\n")
        st = self.state(b)
        st["ask"] = {"id": "p1", "text": "change the other value", "before": [], "transcript": chat, "session": "s1"}
        self.put_state(b, st)
        self.write("src/other.ts", "export const other = 2\n")
        self.assertEqual(self.eaos("finish", b, "--verdict", self.OK)[0], 0)
        second = self.episodes()[-1]
        self.assertEqual((second["prompts"], second["ask_id"]), (2, "p1"))

        c = self.new("third", "src/plan.ts")
        self.assertEqual(self.eaos("episode", "close", c, "--abandon", "--reason", "not needed")[0], 0)
        self.assertTrue(self.episodes()[-1]["abandoned"])

        rc, out, err = self.eaos("retro", "--json")
        self.assertEqual(rc, 0, out + err)
        s = json.loads(out)
        self.assertEqual((s["tasks"], s["prompts"]["typed"], s["prompts"]["uncounted"]), (3, 2, [a, c]))
        mark = os.path.join(self.cwd, ".eaos", "retro.json")
        self.assertFalse(os.path.exists(mark))                            # --json and --all never move the mark
        rc, out, err = self.eaos("retro")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("RETRO: 3 task(s) closed (every task here", out)
        self.assertIn("prompts: 2 typed for 1 ask(s)", out)
        self.assertIn("not counted for 2 task(s)", out)
        self.assertIn("1 abandoned", out)
        self.assertIn("  checker 1: criterion 1", out.replace("lead 1:", "checker 1:").replace("maker 1:", "checker 1:").replace("verdict 1:", "checker 1:"))
        with open(mark) as f:
            self.assertEqual(json.load(f)["count"], 3)
        self.assertIn("RETRO: no task has closed since the last retro", self.eaos("retro")[1])
        self.assertIn("RETRO: 3 task(s) closed (every task here", self.eaos("retro", "--all")[1])

        rc, out, err = self.eaos("learn", '{"form":"note","scope":["src/**"],"text":"README.md names this: read it",'
                                          '"why":"the readme drifted twice"}')
        self.assertEqual(rc, 0, out + err)
        rid = re.search(r"R-\d+", out).group(0)
        self.assertEqual(self.eaos("learn", "not json")[0], 1)
        d = self.new("fourth", "src/user.ts")                             # a gated task is open now
        rc, out, err = self.eaos("learn", json.dumps({"op": "remove", "id": rid}))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("REFUSED", out)
        self.assertIn(d, out)
        self.assertEqual(self.eaos("learn", json.dumps({"op": "keep", "id": rid}))[0], 0)

        with open(os.path.join(self.cwd, ".eaos", "runs.jsonl"), "a") as f:
            for n in range(10):
                f.write(json.dumps({"task": f"T-9{n:02d}", "closed": "2026-12-06T10:00:00", "close_revision": 1,
                                    "verdict": "verified", "prompts": 1}) + "\n")
        out = self.eaos("init")[1]
        self.assertIn("retro due: 10 task(s) closed since the last one", out)
        self.assertIn(" retro", out)

    def test_a_weakening_refused_at_finish_is_grouped_under_its_kind(self):
        a = self.new("suppressed", "src/lonely.ts")
        self.write("src/lonely.ts", "export const alone = 1\n// eslint-disable-next-line\nconsole.log(alone)\n")
        self.assertEqual(self.eaos("finish", a, "--verdict", self.OK)[0], 1)
        rc, out, err = self.eaos("finish", a, "--verdict", self.OK, "--waive", "W-lint-suppressed=prints on purpose")
        self.assertEqual(rc, 0, out + err)
        rc, out, err = self.eaos("retro")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("gate 1: weakened lint-suppressed 1", out)

    def test_the_checker_tokens_come_from_the_ledger_by_role(self):
        a = self.new("checked", "src/checked.ts")
        self.write("src/checked.ts", "export const checked = 2\n")
        self.assertEqual(self.eaos("finish", a, "--verdict", self.OK)[0], 0)
        st = self.state(a)
        st["caught"] = [{"by": "checker", "what": "it printed 1"}]
        self.put_state(a, st)
        rows = [{"task": a, "session": "s1", "chat": "c1", "agent": "lead", "role": "lead", "measured": True,
                 "in": 100, "out": 100, "cache_read": 600, "cache_create": 0, "responses": 4},
                {"task": a, "session": "s1", "chat": "c1", "agent": "k1", "role": "checker", "measured": True,
                 "in": 50, "out": 50, "cache_read": 100, "cache_create": 0, "responses": 2},
                {"task": a, "session": "s1", "chat": "c1", "agent": "b1", "role": "builder", "measured": True,
                 "in": 0, "out": 0, "cache_read": 0, "cache_create": 0, "responses": 1}]
        with open(os.path.join(self.cwd, ".eaos", "ledger.jsonl"), "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
        rc, out, err = self.eaos("retro", "--json")
        self.assertEqual(rc, 0, out + err)
        k = json.loads(out)["checker_share"]
        self.assertEqual((k["checker"], k["total"], k["ran"], k["refused"]), (200, 1000, 1, 1))
        out = self.eaos("retro", "--all")[1]
        self.assertIn("checker share of tokens: 20% (200 of 1k over 1 measured task(s)); a checker chat ran on 1 of "
                      "them and failed work 1 time(s) in 1 of those", out)

    def test_retro_prices_the_ledger_from_the_routing_table(self):
        a = self.new("priced", "src/priced.ts")
        self.write("src/priced.ts", "export const priced = 2\n")
        self.assertEqual(self.eaos("finish", a, "--verdict", self.OK)[0], 0)
        routing = os.path.join(self.tmp.name, "routing.yaml")
        with open(ROUTING) as f, open(routing, "w") as g:
            g.write(f.read() + "prices:\n  source: https://platform.claude.com/docs/en/about-claude/pricing\n"
                    "  as_of: \"2026-12-11\"\n"
                    "  claude-opus-5-5: {in: 4, out: 20, read: 0.20, write_5m: 5, write_1h: 8}\n")
        self.env["EAOS_ROUTING"] = routing
        rows = [{"task": a, "session": "s1", "chat": "c1", "agent": "lead", "role": "lead", "measured": True,
                 "model": "claude-opus-5-5", "models": {"claude-opus-5-5": 4}, "in": 0, "out": 100000,
                 "cache_read": 1000000, "cache_create": 100000, "cache_1h": 100000, "responses": 4},
                {"task": a, "session": "s1", "chat": "c1", "agent": "k1", "role": "checker", "measured": True,
                 "model": "claude-opus-5-5", "models": {"claude-opus-5-5": 2}, "in": 0, "out": 50000,
                 "cache_read": 0, "cache_create": 0, "cache_1h": 0, "responses": 2}]
        with open(os.path.join(self.cwd, ".eaos", "ledger.jsonl"), "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
        rc, out, err = self.eaos("retro", "--all")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("cost in dollars, priced with the cache: median $4.00 a task, $4.00 in all over 1 priced "
                      "task(s); lead $3.00, checker $1.00", out)
        self.assertIn("cache hit rate: 91% of input tokens were cache reads", out)

        rows[1]["model"], rows[1]["models"] = "claude-unknown-1", {"claude-unknown-1": 2}
        with open(os.path.join(self.cwd, ".eaos", "ledger.jsonl"), "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
        out = self.eaos("retro", "--all")[1]
        self.assertIn("cost in dollars: not priced for any of the 1 task(s): claude-unknown-1 has no price in "
                      "routing.yaml (1)", out)

    def test_prompts_eaos_run_sent_are_kept_apart_from_the_persons(self):
        a = self.new("queued", "src/queued.ts")
        qdir = os.path.join(self.cwd, ".eaos", "queue")
        os.makedirs(qdir, exist_ok=True)
        with open(os.path.join(qdir, "Q-001.json"), "w") as f:
            json.dump({"id": "Q-001", "ask": "fix the queued value", "status": "running", "sessions": [
                {"sid": "s1", "kind": "ask", "prompt": "/agentic-os fix the queued value"},
                {"sid": "s1", "kind": "answer", "prompt": "Answer: use 2"},
                {"sid": "s1", "kind": "answer"}]}, f)                  # kept by an older runner: "Continue."
        chat = os.path.join(os.path.realpath(self.tmp.name), "queued.jsonl")
        with open(chat, "w") as f:
            for pid, text in (("p1", "<command-name>/agentic-os</command-name><command-args>fix the queued value"
                                     "</command-args>"),
                              ("p2", "Answer: use 2"), ("p3", "Continue."), ("p4", "and keep the old name")):
                f.write(json.dumps({"type": "user", "uuid": pid, "message": {"content": text}}) + "\n")
        st = self.state(a)
        st["queue"] = "Q-001"
        st["ask"] = {"id": "p1", "text": "fix the queued value", "before": [], "transcript": chat, "session": "s1"}
        self.put_state(a, st)
        self.write("src/queued.ts", "export const queued = 2\n")
        rc, out, err = self.eaos("finish", a, "--verdict", self.OK)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("2 prompts: the ask and 1 follow-up; eaos run sent 2 more, 1 of them carrying your answer.", out)
        last = self.episodes()[-1]
        self.assertEqual((last["prompts"], last["prompts_run"], last["answers_run"], last["queue"]), (2, 2, 1, "Q-001"))
        rc, out, err = self.eaos("retro")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("prompts: 2 typed for 1 ask(s)", out)
        self.assertIn("2 more sent by ", out)
        self.assertIn(" run, not counted as typed (1 of them carried the person's answer)", out)

        b = self.new("typed", "src/typed.ts")             # a task the runner did not start: every prompt is typed
        st = self.state(b)
        st["ask"] = {"id": "p1", "text": "fix the queued value", "before": [], "transcript": chat, "session": "s1"}
        self.put_state(b, st)
        self.write("src/typed.ts", "export const typed = 2\n")
        self.assertEqual(self.eaos("finish", b, "--verdict", self.OK)[0], 0)
        last = self.episodes()[-1]
        self.assertEqual((last["prompts"], last["prompts_run"], last["queue"]), (4, 0, None))


if __name__ == "__main__":
    unittest.main()
