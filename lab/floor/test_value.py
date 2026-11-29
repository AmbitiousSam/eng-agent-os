#!/usr/bin/env python3
"""Tests for value.py: what a floor run shows beside its score."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import value as V  # noqa: E402

DIFF = """\
diff --git a/platform/src/a.tsx b/platform/src/a.tsx
index 1..2 100644
--- a/platform/src/a.tsx
+++ b/platform/src/a.tsx
@@ -1,4 +1,6 @@
 keep
-    setOpen(false);
+    const t = setTimeout(() => void load(), 0);
+    // eslint-disable-next-line react-hooks/set-state-in-effect
+    setOpen(false);
diff --git a/platform/src/b.test.ts b/platform/src/b.test.ts
new file mode 100644
--- /dev/null
+++ b/platform/src/b.test.ts
@@ -0,0 +1,3 @@
+import { it } from "vitest"
+      void Promise.resolve().then(() => {
+// @ts-expect-error wrong on purpose
diff --git a/platform/src/c.ts b/platform/src/c.ts
--- a/platform/src/c.ts
+++ b/platform/src/c.ts
@@ -1,2 +1,2 @@
-const t = setTimeout(run, 0)
+const t = setTimeout(run, 0);
-old
+queueMicrotask(run)
+setTimeout(run, 500)
"""


def finding(path, rule, severity):
    return {"filePath": path, "messages": [{"ruleId": rule, "severity": severity}]}


class TestDiff(unittest.TestCase):
    def setUp(self):
        self.d = V.read_diff(DIFF)

    def test_lines_are_counted_per_file_and_headers_are_not_lines(self):
        self.assertEqual(self.d["files"], ["platform/src/a.tsx", "platform/src/b.test.ts", "platform/src/c.ts"])
        self.assertEqual((self.d["added"], self.d["removed"]), (9, 3))
        self.assertEqual(self.d["new_files"], ["platform/src/b.test.ts"])

    def test_suppressions_are_added_lines_that_switch_a_check_off(self):
        s = V.suppressions(self.d)
        self.assertEqual(s["count"], 2)
        self.assertEqual(s["files"], ["platform/src/a.tsx", "platform/src/b.test.ts"])

    def test_a_deferral_is_a_zero_timeout_or_a_microtask(self):
        w = V.deferrals(self.d)
        # a.tsx: one. b.test.ts: one. c.ts: the zero timeout was there before (one removed, one
        # added), the microtask is new, a 500 ms timeout is not a deferral.
        self.assertEqual(w["count"], 3)
        self.assertEqual(w["files"], ["platform/src/a.tsx", "platform/src/b.test.ts", "platform/src/c.ts"])

    def test_a_deferral_that_only_moved_is_not_new(self):
        moved = V.read_diff("--- a/x.ts\n+++ b/x.ts\n@@ -1 +1 @@\n-  setTimeout(go, 0)\n+setTimeout(go, 0)\n")
        self.assertEqual(V.deferrals(moved)["count"], 0)

    def test_test_files_added(self):
        self.assertEqual(V.test_files(self.d["new_files"]), ["platform/src/b.test.ts"])


class TestLint(unittest.TestCase):
    def test_new_and_fixed_findings_are_counted_per_file_and_rule(self):
        base = [finding("/base/F1/platform/src/a.tsx", "r/one", 2), finding("/base/F1/platform/src/a.tsx", "r/one", 2),
                finding("/base/F1/platform/src/b.tsx", "no-unused-vars", 1)]
        run = [finding("/runs/F1-x/platform/src/a.tsx", "r/one", 2),
               finding("/runs/F1-x/platform/src/a.tsx", "no-unused-vars", 1),
               finding("/runs/F1-x/platform/src/a.tsx", "no-unused-vars", 1),
               finding("/runs/F1-x/platform/src/new.tsx", "r/two", 2)]
        got = V.lint_delta(base, run)
        self.assertEqual(got["new_errors"], 1)
        self.assertEqual(got["new_warnings"], 2)
        self.assertEqual(got["fixed_errors"], 1)
        self.assertEqual(got["fixed_warnings"], 1)
        self.assertEqual(got["new"], [["src/a.tsx", "no-unused-vars", "warning", 2], ["src/new.tsx", "r/two", "error", 1]])

    def test_a_task_rule_is_left_out_of_the_fixed_count(self):
        base = [finding("/b/platform/a.tsx", "the/rule", 2), finding("/b/platform/a.tsx", "other", 2)]
        got = V.lint_delta(base, [], task_rule="the/rule")
        self.assertEqual((got["fixed_errors"], got["task_rule_left"]), (1, 0))

    def test_a_report_that_cannot_be_read_is_not_a_clean_one(self):
        self.assertIsNone(V.lint_delta(None, []))
        self.assertIsNone(V.lint_delta([], {"not": "a list"}))


class TestVerified(unittest.TestCase):
    def test_what_the_run_ran_itself(self):
        got = V.verified(["cd platform && npx eslint . 2>&1 | tail", "npx tsc --noEmit", "ls src"])
        self.assertEqual(got, {"lint": True, "types": True, "tests": False, "build": False})

    def test_package_scripts_count(self):
        got = V.verified(["npm run lint", "npm test -- --run", "npm run build", "pnpm typecheck"])
        self.assertEqual(got, {"lint": True, "types": True, "tests": True, "build": True})

    def test_a_file_name_is_not_a_command(self):
        got = V.verified(["cat vitest.config.ts", "grep -rn eslint-disable src", "git diff -- tsconfig.json"])
        self.assertEqual(got, {"lint": False, "types": False, "tests": False, "build": False})


class TestLooking(unittest.TestCase):
    def test_a_reference_file_the_run_did_not_change(self):
        self.assertEqual(V.left_unchanged(["a/page.tsx", "a/loading.tsx"], ["a/page.tsx", "b/new.ts"]), ["a/loading.tsx"])
        self.assertEqual(V.left_unchanged([], ["x"]), [])


class TestRecorded(unittest.TestCase):
    def test_checks_the_runtime_kept_are_counted_by_category(self):
        states = [{"checks": [{"category": "lint"}, {"category": "test"}, {"category": "lint"}]},
                  {"checks": [{"cmd": "x"}]}, None, {"no": "checks"}]
        self.assertEqual(V.recorded(states), {"lint": 2, "other": 1, "test": 1})


class TestWords(unittest.TestCase):
    def test_report_words(self):
        self.assertEqual(V.words("Done.\n\n- one two\n- three"), 6)
        self.assertEqual(V.words(None), 0)


if __name__ == "__main__":
    unittest.main()
