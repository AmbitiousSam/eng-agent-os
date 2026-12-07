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


if __name__ == "__main__":
    unittest.main()
