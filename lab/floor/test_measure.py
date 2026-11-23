#!/usr/bin/env python3
"""Unit tests for lab/floor/measure.py. Run: python3 lab/floor/test_measure.py"""
import contextlib
import io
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
        paths, commands = M.opened([t], self.run_dir)
        self.assertIn(os.path.join(self.run_dir, "platform/src/app/page.tsx"), paths)
        reference = ["platform/src/lib/model.ts", "platform/src/app/page.tsx",
                     "platform/src/server/services/dash.service.ts",
                     "platform/src/app/(dashboard)/user/loading.tsx"]
        self.assertEqual(M.missed(reference, paths, commands, self.run_dir),
                         ["platform/src/app/(dashboard)/user/loading.tsx"])

    def test_a_path_must_lie_under_the_run_directory_and_end_with_the_reference(self):
        ref = ["platform/src/a.ts"]
        base = os.path.dirname(self.run_dir)
        cases = {
            "main copy": os.path.join(self.run_dir, "platform/src/a.ts"),
            "removed nested worktree": os.path.join(self.run_dir, ".claude/worktrees/gone/platform/src/a.ts"),
            "sibling sharing the prefix": self.run_dir + "-wt1/platform/src/a.ts",
            "symlinked run dir": os.path.realpath(self.run_dir) + "/platform/src/a.ts",
        }
        for label, p in cases.items():
            t = self.transcript(label.replace(" ", "_") + ".jsonl", [use("Edit", file_path=p)])
            paths, commands = M.opened([t], self.run_dir)
            self.assertEqual(M.missed(ref, paths, commands, self.run_dir), [], label)
        for label, p in {"unrelated repo": os.path.join(base, "other/platform/src/a.ts"),
                         "other file": os.path.join(self.run_dir, "platform/src/b.ts"),
                         "suffix without slash": os.path.join(self.run_dir, "platform/src/xa.ts")}.items():
            t = self.transcript(label.replace(" ", "_") + ".jsonl", [use("Read", file_path=p)])
            paths, commands = M.opened([t], self.run_dir)
            self.assertEqual(M.missed(ref, paths, commands, self.run_dir), ref, label)
        t = self.transcript("rel.jsonl", [use("Read", file_path="platform/src/a.ts")])
        paths, commands = M.opened([t], self.run_dir)
        self.assertEqual(M.missed(ref, paths, commands, self.run_dir), [])

    def test_cd_then_a_relative_name_counts_as_reading(self):
        ref = ["platform/src/lib/a/b.ts", "platform/src/lib/a/c.ts", "platform/src/x/y/b.ts"]
        commands = ["cd platform/src/lib/a && cat b.ts", "cd /w/other && cat c.ts",
                    "cd src/lib/a; cat ./c.tsx", "ls"]
        self.assertEqual(M.missed(ref, set(), commands, self.run_dir), ["platform/src/lib/a/c.ts", "platform/src/x/y/b.ts"])
        self.assertEqual(M.missed(ref[:1], set(), ["cd a && cat b.ts"], self.run_dir), ref[:1])
        self.assertEqual(M.missed(ref[:1], set(), ["cd lib/a && cat sub-b.ts"], self.run_dir), ref[:1])
        self.assertEqual(M.missed(ref[:1], set(), ["cd lib/a && cat b.ts"], self.run_dir), [])

    def test_a_failed_turn_is_not_a_touch(self):
        root = os.path.join(self.tmp.name, "floor")
        meta = os.path.join(root, "meta", "F1-bare")
        os.makedirs(meta)
        os.makedirs(os.path.join(root, "runs", "F1-bare"))
        hold = os.path.join(self.tmp.name, "hold", "F1")
        os.makedirs(hold)
        with open(os.path.join(hold, "reference-files.txt"), "w") as f:
            f.write("platform/src/a.ts\n")
        cfg = os.path.join(self.tmp.name, "cfg")
        t = os.path.join(cfg, "projects", "p", "s1.jsonl")
        os.makedirs(os.path.dirname(t))
        with open(t, "w") as f:
            f.write(json.dumps(reply("m1", 10)) + "\n")
        with open(os.path.join(meta, "session"), "w") as f:
            f.write("s1")
        for i, err in enumerate([False, True, False, False], 1):
            with open(os.path.join(meta, f"turn-{i}.json"), "w") as f:
                json.dump({"session_id": "s1", "is_error": err}, f)
        env = {k: os.environ.get(k) for k in ("FLOOR_ROOT", "FLOOR_HOLDOUT", "CLAUDE_CONFIG_DIR")}
        os.environ.update(FLOOR_ROOT=root, FLOOR_HOLDOUT=os.path.join(self.tmp.name, "hold"),
                          CLAUDE_CONFIG_DIR=cfg)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                M.main("F1", "bare")
        finally:
            for k, v in env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        with open(os.path.join(meta, "measure.json")) as f:
            out = json.load(f)
        self.assertEqual((out["touches"], out["failed_turns"]), (2, 1))

    def test_a_resumed_run_is_counted_once(self):
        a = self.transcript("p/s1.jsonl", [reply("m1", 10), reply("m2", 20)])
        b = self.transcript("p/s2.jsonl", [reply("m1", 10), reply("m2", 20), reply("m3", 5)])
        lead, units = M.session_records([a, b])
        self.assertEqual((lead["responses"], lead["in"], units), (3, 35, []))


if __name__ == "__main__":
    unittest.main()
