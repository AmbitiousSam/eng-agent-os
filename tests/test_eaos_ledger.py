#!/usr/bin/env python3
"""test_eaos_ledger.py — unit tests for eaos/runtime/eaos_ledger.py (token ledger, measure only)."""
import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "eaos_ledger", os.path.join(ROOT, "eaos", "runtime", "eaos_ledger.py"))
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "ledger", "goal-run", "session.jsonl")


def entry(mid, inp=0, out=0, cr=0, cc=0, model="claude-sonnet-5", side=False,
          ts="2026-01-01T00:00:00Z"):
    return {"type": "assistant", "isSidechain": side, "timestamp": ts,
            "message": {"id": mid, "model": model,
                        "usage": {"input_tokens": inp, "output_tokens": out,
                                  "cache_read_input_tokens": cr,
                                  "cache_creation_input_tokens": cc}}}


def write(path, entries):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for e in entries:
            f.write((e if isinstance(e, str) else json.dumps(e)) + "\n")


class LedgerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.main = os.path.join(self.d, "s1.jsonl")
        self.ledger = os.path.join(self.d, "ledger.jsonl")

    def tearDown(self):
        self.tmp.cleanup()


class TestSummarize(LedgerCase):
    def test_a_response_written_as_several_entries_counts_once(self):
        write(self.main, [entry("m1", inp=10, out=5, cr=100, cc=5),
                          entry("m1", inp=10, out=50, cr=100, cc=5)])
        s = L.summarize(self.main)
        self.assertEqual((s["responses"], s["in"], s["out"]), (1, 10, 50))

    def test_context_at_start_and_peak(self):
        write(self.main, [entry("m1", inp=10, cr=100, cc=5),
                          entry("m2", inp=20, cr=170000, cc=80),
                          entry("m3", inp=5, cr=900, cc=0)])
        s = L.summarize(self.main)
        self.assertEqual((s["ctx_start"], s["ctx_peak"]), (115, 170100))

    def test_total_is_the_sum_of_the_four_counters(self):
        write(self.main, [entry("m1", inp=1, out=2, cr=3, cc=4), entry("m2", inp=10, out=20, cr=30, cc=40)])
        s = L.summarize(self.main)
        self.assertEqual((s["in"], s["out"], s["cache_read"], s["cache_create"], s["total"]),
                         (11, 22, 33, 44, 110))

    def test_broken_lines_other_entries_and_synthetic_models_are_ignored(self):
        write(self.main, ["not json", {"type": "user", "message": {"content": "hi"}},
                          entry("m0", inp=999, model="<synthetic>"),
                          entry("m1", inp=7, out=1)])
        s = L.summarize(self.main)
        self.assertEqual((s["responses"], s["in"], s["model"]), (1, 7, "claude-sonnet-5"))

    def test_a_lead_transcript_skips_sidechain_entries_and_a_unit_transcript_keeps_them(self):
        write(self.main, [entry("m1", inp=1), entry("u1", inp=100, side=True)])
        self.assertEqual(L.summarize(self.main)["in"], 1)
        self.assertEqual(L.summarize(self.main, unit=True)["in"], 101)

    def test_no_model_response_is_none_not_zero(self):
        write(self.main, [{"type": "user", "message": {"content": "hi"}}])
        self.assertIsNone(L.summarize(self.main))

    def test_role_names(self):
        self.assertEqual([L.role_of(a) for a in ("eaos-builder", "eaos-reader", "eaos-checker",
                                                  "eaos-foreman", "Explore", None)],
                         ["builder", "reader", "checker", "foreman", "Explore", "unit"])


class TestCollect(LedgerCase):
    def unit(self, name, entries, meta=None, sub="s1/subagents"):
        p = os.path.join(self.d, sub, name + ".jsonl")
        write(p, entries)
        if meta is not None:
            with open(p[:-len(".jsonl")] + ".meta.json", "w", encoding="utf-8") as f:
                json.dump(meta, f)

    def test_lead_first_then_units_with_their_roles(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)],
                  {"agentType": "eaos-checker", "spawnDepth": 1, "toolUseId": "toolu_1",
                   "description": "Check"})
        self.unit("agent-b2", [entry("u2", inp=9, side=True)])
        recs = L.collect(self.main)
        self.assertEqual([(r["agent"], r["role"], r["in"]) for r in recs],
                         [("lead", "lead", 5), ("a1", "checker", 7), ("b2", "unit", 9)])
        self.assertEqual((recs[1]["depth"], recs[1]["tool_use_id"]), (1, "toolu_1"))

    def test_a_unit_started_by_a_unit_is_found(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-c3", [entry("u3", inp=2, side=True)],
                  {"agentType": "eaos-reader", "spawnDepth": 2},
                  sub="s1/subagents/agent-a1/subagents")
        self.assertEqual([(r["agent"], r.get("depth")) for r in L.collect(self.main)],
                         [("lead", None), ("c3", 2)])

    def test_a_unit_with_no_model_response_is_left_out(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-a1", [{"type": "user", "isSidechain": True}])
        self.assertEqual(len(L.collect(self.main)), 1)

    def test_a_missing_lead_transcript_gives_no_records(self):
        self.assertEqual(L.collect(os.path.join(self.d, "gone.jsonl")), [])


class TestRealRun(unittest.TestCase):
    """The first real goal (synergina session 05025071, 2026-09-19). These numbers were computed
    from the raw transcripts on 2026-11-23, before this module existed."""

    def test_goal_run_numbers(self):
        recs = L.collect(FIXTURE)
        lead, units = recs[0], recs[1:]
        self.assertEqual((lead["agent"], lead["responses"], lead["ctx_start"], lead["ctx_peak"]),
                         ("lead", 66, 75914, 176858))
        self.assertEqual((lead["in"], lead["out"], lead["cache_read"], lead["cache_create"]),
                         (136, 40865, 8381154, 254101))
        self.assertEqual(lead["total"], 8676256)
        self.assertEqual(len(units), 13)
        roles = {}
        for u in units:
            roles[u["role"]] = roles.get(u["role"], 0) + 1
        self.assertEqual(roles, {"builder": 6, "checker": 4, "reader": 3})
        self.assertEqual(sum(u["responses"] for u in units), 189)
        self.assertEqual((sum(u["in"] for u in units), sum(u["out"] for u in units)), (380, 175613))
        self.assertEqual((sum(u["cache_read"] for u in units),
                          sum(u["cache_create"] for u in units)), (6170554, 586681))
        self.assertEqual(sum(u["total"] for u in units), 6933228)


class TestLedgerFile(LedgerCase):
    def unit(self, name, entries, agent_type):
        p = os.path.join(self.d, "s1", "subagents", name + ".jsonl")
        write(p, entries)
        with open(p[:-len(".jsonl")] + ".meta.json", "w", encoding="utf-8") as f:
            json.dump({"agentType": agent_type, "spawnDepth": 1}, f)

    def put(self, task):
        return L.append(self.ledger, L.collect(self.main), task, "s1", now="2026-01-01T00:00:00")

    def totals(self, task):
        return L.task_totals(L.read_lines(self.ledger), task)

    def test_one_line_per_record_then_nothing_until_the_numbers_change(self):
        write(self.main, [entry("m1", inp=5, out=1)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], "eaos-builder")
        self.assertEqual(self.put("T-001"), 2)
        self.assertEqual(self.put("T-001"), 0)
        write(self.main, [entry("m1", inp=5, out=1), entry("m2", inp=6, out=2)])
        self.assertEqual(self.put("T-001"), 1)
        t = self.totals("T-001")
        self.assertEqual((t["lead"]["responses"], t["lead"]["in"], t["units"]["in"], t["records"]),
                         (2, 11, 7, 2))

    def test_a_chat_that_moves_to_a_second_task_is_split_between_them(self):
        write(self.main, [entry("m1", inp=100, out=10)])
        self.put("T-001")
        write(self.main, [entry("m1", inp=100, out=10), entry("m2", inp=30, out=3)])
        self.put("T-002")
        write(self.main, [entry("m1", inp=100, out=10), entry("m2", inp=30, out=3),
                          entry("m3", inp=4, out=1)])
        self.put("T-002")
        self.assertEqual(self.totals("T-001")["lead"]["in"], 100)
        self.assertEqual((self.totals("T-002")["lead"]["in"], self.totals("T-002")["lead"]["responses"]),
                         (34, 2))

    def test_a_finished_unit_stays_with_the_task_it_ran_under(self):
        write(self.main, [entry("m1", inp=1)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], "eaos-builder")
        self.put("T-001")
        write(self.main, [entry("m1", inp=1), entry("m2", inp=1)])
        self.put("T-002")
        self.assertEqual((self.totals("T-001")["units"]["in"], self.totals("T-002")["units"]["in"]),
                         (7, 0))

    def test_totals_by_role_and_overall(self):
        write(self.main, [entry("m1", inp=1, out=2, cr=3, cc=4)])
        self.unit("agent-a1", [entry("u1", inp=10, side=True)], "eaos-builder")
        self.unit("agent-b2", [entry("u2", out=20, side=True)], "eaos-checker")
        self.put("T-001")
        t = self.totals("T-001")
        self.assertEqual((t["by_role"]["lead"]["cache_read"], t["by_role"]["builder"]["in"],
                          t["by_role"]["checker"]["out"]), (3, 10, 20))
        self.assertEqual((t["total"], t["units"]["responses"], t["unmeasured"]), (40, 2, False))

    def test_unmeasured_is_written_once_and_marks_the_total_as_a_lower_bound(self):
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 1)
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 0)
        t = self.totals("T-001")
        self.assertEqual((t["unmeasured"], t["records"], t["total"]), (True, 0, 0))

    def test_a_later_good_read_of_the_same_chat_clears_unmeasured(self):
        L.append_unmeasured(self.ledger, "T-001", "s1")
        write(self.main, [entry("m1", inp=5)])
        self.put("T-001")
        t = self.totals("T-001")
        self.assertEqual((t["unmeasured"], t["lead"]["in"]), (False, 5))

    def test_a_missing_or_damaged_ledger_reads_as_empty(self):
        self.assertEqual(L.read_lines(self.ledger), [])
        with open(self.ledger, "w", encoding="utf-8") as f:
            f.write("not json\n[1, 2]\n")
        self.assertEqual(L.read_lines(self.ledger), [])
        self.assertEqual(self.totals("T-001")["total"], 0)


if __name__ == "__main__":
    unittest.main()
