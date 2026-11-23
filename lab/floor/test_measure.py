#!/usr/bin/env python3
"""Unit tests for lab/floor/measure.py. Run: python3 lab/floor/test_measure.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as M  # noqa: E402


def use(name, **inp):
    return {"type": "assistant", "message": {"id": "x", "content": [
        {"type": "tool_use", "name": name, "input": inp}]}}


def reply(mid, inp):
    return {"type": "assistant", "isSidechain": False, "message": {
        "id": mid, "model": "claude-sonnet-5", "usage": {
            "input_tokens": inp, "output_tokens": 0, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0}}}


class TestMeasure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run_dir = os.path.join(self.tmp.name, "run")
        os.makedirs(self.run_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def transcript(self, name, entries):
        p = os.path.join(self.tmp.name, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
        return p

    def test_suffixes_keep_at_least_three_components(self):
        self.assertEqual(M.suffixes("platform/src/lib/a/b.ts"),
                         ["platform/src/lib/a/b.ts", "src/lib/a/b.ts", "lib/a/b.ts"])
        self.assertEqual(M.suffixes("a/b.ts"), ["a/b.ts"])

    def test_a_file_tool_or_a_shell_command_counts_as_opening(self):
        t = self.transcript("s.jsonl", [
            use("Read", file_path=os.path.join(self.run_dir, "platform/src/lib/model.ts")),
            use("Edit", file_path="platform/src/app/page.tsx"),
            use("Bash", command="cd platform && sed -n '1,40p' src/server/services/dash.service.ts"),
            use("Read", file_path="/etc/hosts"),
        ])
        paths, shell = M.opened([t], self.run_dir)
        self.assertEqual(paths, {"platform/src/lib/model.ts", "platform/src/app/page.tsx"})
        reference = ["platform/src/lib/model.ts", "platform/src/app/page.tsx",
                     "platform/src/server/services/dash.service.ts",
                     "platform/src/app/(dashboard)/user/loading.tsx"]
        self.assertEqual(M.missed(reference, paths, shell),
                         ["platform/src/app/(dashboard)/user/loading.tsx"])

    def test_a_resumed_run_is_counted_once(self):
        a = self.transcript("p/s1.jsonl", [reply("m1", 10), reply("m2", 20)])
        b = self.transcript("p/s2.jsonl", [reply("m1", 10), reply("m2", 20), reply("m3", 5)])
        lead, units = M.session_records([a, b])
        self.assertEqual((lead["responses"], lead["in"], units), (3, 35, []))


if __name__ == "__main__":
    unittest.main()
