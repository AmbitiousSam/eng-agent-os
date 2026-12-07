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
                  "waived": [{"reason": "generated file"}, {"reason": "test only"}]},
                 {"id": "R-003", "form": "note"}]
        s = M.summarize(tasks, rules, None, 4, skipped=1, queue=[{"status": "waiting", "wait": "lock"}],
                        problems=["the ledger could not be read"])
        self.assertEqual((s["tasks"], s["all"], s["every"]), (4, 4, True))
        self.assertEqual(s["prompts"], {"asks": 2, "typed": 4, "one": 1, "most": (3, "T-003"), "uncounted": ["T-004"]})
        self.assertEqual(s["caught"]["unrecorded"], ["T-003"])
        self.assertEqual(s["rules"][0]["refused"], 1)
        text = "\n".join(M.lines(s, "E"))
        for said in ("RETRO: 4 task(s) closed (every task here", "3 verified", "1 abandoned",
                     "1 criteria left for a person", "could have shown: 1 verdict", "prompts: 4 typed for 2 ask(s), 1 of them",
                     "not counted for 1 task(s)", "refused before the person saw it: 2 time(s) in 1 task(s); not recorded for 1",
                     "  gate 1: check lint 1, rule R-002 (forbid) 1", "  checker 1: kind not kept 1",
                     "lead edits past the allowance: 2 (T-002)", "checker: asked for on 2 of 3 gated task(s)",
                     "rule R-002 (forbid): waived 2 time(s), refused 1", "E learn '{\"op\":\"keep\",\"id\":\"R-002\"}'",
                     "1 rule(s) carry no date", "README.md 1 task(s)", "could not be looked at for 1 task(s)",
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


if __name__ == "__main__":
    unittest.main()
