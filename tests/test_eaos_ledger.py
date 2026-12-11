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

    def test_first_id_is_the_id_of_the_first_counted_response(self):
        write(self.main, [entry("m0", inp=9, model="<synthetic>"), entry("m1", inp=1),
                          entry("m2", inp=2)])
        self.assertEqual(L.summarize(self.main)["first_id"], "m1")

    def test_a_later_entry_with_smaller_counters_does_not_lower_the_response(self):
        write(self.main, [entry("m1", inp=10, out=50), entry("m1", inp=3, out=9)])
        s = L.summarize(self.main)
        self.assertEqual((s["responses"], s["in"], s["out"]), (1, 10, 50))

    def test_malformed_shapes_never_raise_and_the_good_entries_still_count(self):
        bad_usage = entry("b1")
        bad_usage["message"]["usage"] = {"input_tokens": "12", "output_tokens": [1],
                                         "cache_read_input_tokens": {"a": 1},
                                         "cache_creation_input_tokens": float("nan")}
        null_usage = entry("b2")
        null_usage["message"]["usage"]["input_tokens"] = None
        list_id = entry("x")
        list_id["message"]["id"] = ["m"]
        num_uuid = entry("x")
        del num_uuid["message"]["id"]
        num_uuid["uuid"] = 5
        odd_model = entry("b3", inp=4)
        odd_model["message"]["model"] = ["claude"]
        write(self.main, [bad_usage, null_usage, list_id, num_uuid, odd_model, entry("m1", inp=7)])
        s = L.summarize(self.main)
        self.assertEqual((s["responses"], s["in"], s["out"], s["cache_read"], s["cache_create"]),
                         (4, 11, 0, 0, 0))
        self.assertEqual(s["model"], "claude-sonnet-5")
        self.assertEqual(L.summarize(self.main, unit=True)["responses"], 4)

    def test_a_model_that_is_not_a_string_is_unknown(self):
        e = entry("m1", inp=1)
        e["message"]["model"] = 7
        write(self.main, [e])
        self.assertEqual(L.summarize(self.main)["model"], "?")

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

    def test_every_record_carries_the_chat_which_is_the_leads_first_id(self):
        write(self.main, [entry("m1", inp=5), entry("m2", inp=5)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], {"agentType": "eaos-checker"})
        self.assertEqual([r["chat"] for r in L.collect(self.main)], ["m1", "m1"])

    def test_without_a_lead_the_chat_is_none(self):
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], {"agentType": "eaos-checker"})
        recs = L.collect(self.main)
        self.assertEqual([r["chat"] for r in recs], [None])

    def test_an_agent_type_that_is_not_a_string_is_a_plain_unit(self):
        write(self.main, [entry("m1", inp=5)])
        self.unit("agent-a1", [entry("u1", inp=7, side=True)], {"agentType": ["x"]})
        self.assertEqual(L.collect(self.main)[1]["role"], "unit")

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

    # ---- a resumed chat counts once

    def chat_put(self, name, entries, task, session, units=None):
        main = os.path.join(self.d, name + ".jsonl")
        write(main, entries)
        for uname, uents in (units or {}).items():
            p = os.path.join(self.d, name, "subagents", uname + ".jsonl")
            write(p, uents)
            with open(p[:-len(".jsonl")] + ".meta.json", "w", encoding="utf-8") as f:
                json.dump({"agentType": "eaos-builder"}, f)
        return L.append(self.ledger, L.collect(main), task, session, now="t")

    def test_a_resumed_chat_counts_once_on_the_same_task(self):
        m1, m2, m3 = entry("m1", inp=10), entry("m2", inp=20), entry("m3", inp=30)
        self.chat_put("s1", [m1, m2], "T-001", "s1")
        self.chat_put("s2", [m1, m2, m3], "T-001", "s2")
        t = self.totals("T-001")
        self.assertEqual((t["lead"]["responses"], t["lead"]["in"], t["records"]), (3, 60, 1))

    def test_a_resumed_chat_on_another_task_is_split_between_them(self):
        m1, m2, m3 = entry("m1", inp=10), entry("m2", inp=20), entry("m3", inp=30)
        self.chat_put("s1", [m1, m2], "T-001", "s1")
        self.chat_put("s2", [m1, m2, m3], "T-002", "s2")
        self.assertEqual((self.totals("T-001")["lead"]["responses"], self.totals("T-001")["lead"]["in"]),
                         (2, 30))
        self.assertEqual((self.totals("T-002")["lead"]["responses"], self.totals("T-002")["lead"]["in"]),
                         (1, 30))

    def test_two_unrelated_chats_on_one_task_both_count_in_full(self):
        self.chat_put("s1", [entry("a1", inp=10), entry("a2", inp=20)], "T-001", "s1")
        self.chat_put("s2", [entry("b1", inp=5)], "T-001", "s2")
        t = self.totals("T-001")
        self.assertEqual((t["lead"]["responses"], t["lead"]["in"], t["records"]), (3, 35, 2))

    def test_a_unit_is_counted_once_after_its_chat_is_resumed(self):
        m1, m2 = entry("m1", inp=1), entry("m2", inp=1)
        u1 = entry("u1", inp=7, side=True)
        self.chat_put("s1", [m1], "T-001", "s1", units={"agent-a1": [u1]})
        self.chat_put("s2", [m1, m2], "T-001", "s2", units={"agent-a1": [u1]})
        t = self.totals("T-001")
        self.assertEqual((t["units"]["in"], t["units"]["responses"]), (7, 1))

    def test_a_line_stores_session_and_chat_and_falls_back_to_the_session(self):
        self.chat_put("s1", [entry("m1", inp=1)], "T-001", "s1")
        L.append(self.ledger, [{"agent": "lead", "role": "lead", "chat": None, "in": 4, "out": 0,
                                "cache_read": 0, "cache_create": 0, "responses": 1}],
                 "T-003", "sx")
        rows = L.read_lines(self.ledger)
        self.assertEqual((rows[0]["session"], rows[0]["chat"]), ("s1", "m1"))
        self.assertEqual((rows[1]["session"], rows[1]["chat"]), ("sx", "sx"))

    def test_lines_carry_the_host_and_time_they_were_given(self):
        write(self.main, [entry("m1", inp=1)])
        L.append(self.ledger, L.collect(self.main), "T-001", "s1", host="codex", now="2026-02-03T04:05:06")
        row = L.read_lines(self.ledger)[0]
        self.assertEqual((row["host"], row["at"], row["measured"]), ("codex", "2026-02-03T04:05:06", True))

    def test_accepted_limit_returning_to_an_earlier_task_counts_only_the_latest_stretch(self):
        m = [entry("m1", inp=100), entry("m2", inp=30), entry("m3", inp=20)]
        self.chat_put("s1", m[:1], "T-001", "s1")
        self.chat_put("s1", m[:2], "T-002", "s1")
        self.chat_put("s1", m, "T-001", "s1")
        self.assertEqual(self.totals("T-001")["lead"]["in"], 20)
        self.assertEqual(self.totals("T-002")["lead"]["in"], 30)

    # ---- unreadable use is flagged

    def test_a_good_read_with_unchanged_numbers_after_an_unreadable_one_clears_the_flag(self):
        write(self.main, [entry("m1", inp=100)])
        self.assertEqual(self.put("T-001"), 1)
        L.append_unmeasured(self.ledger, "T-001", "s1")
        self.assertTrue(self.totals("T-001")["unmeasured"])
        self.assertEqual(self.put("T-001"), 1)
        t = self.totals("T-001")
        self.assertEqual((t["unmeasured"], t["lead"]["in"]), (False, 100))

    def test_use_that_cannot_be_split_is_flagged(self):
        L.append_unmeasured(self.ledger, "T-001", "s1")
        write(self.main, [entry("m1", inp=130)])
        self.put("T-002")
        self.assertEqual(L.read_lines(self.ledger)[-1].get("split"), "unknown")
        self.assertTrue(self.totals("T-002")["unmeasured"])
        self.assertEqual(self.totals("T-002")["lead"]["in"], 130)

    def test_the_unknown_split_flag_stays_while_the_task_keeps_growing(self):
        L.append_unmeasured(self.ledger, "T-001", "s1")
        write(self.main, [entry("m1", inp=130)])
        self.put("T-002")
        write(self.main, [entry("m1", inp=130), entry("m2", inp=5)])
        self.put("T-002")
        self.assertTrue(self.totals("T-002")["unmeasured"])

    def test_a_split_that_is_known_is_not_flagged(self):
        write(self.main, [entry("m1", inp=100)])
        self.put("T-001")
        write(self.main, [entry("m1", inp=100), entry("m2", inp=30)])
        self.put("T-002")
        self.assertNotIn("split", L.read_lines(self.ledger)[-1])
        self.assertFalse(self.totals("T-002")["unmeasured"])

    def test_unmeasured_for_the_same_session_under_another_task_writes_a_new_line(self):
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 1)
        self.assertEqual(L.append_unmeasured(self.ledger, "T-002", "s1"), 1)
        self.assertTrue(self.totals("T-002")["unmeasured"])

    # ---- the file

    def test_a_torn_last_line_does_not_swallow_the_next_line(self):
        with open(self.ledger, "w", encoding="utf-8") as f:
            f.write('{"half": ')
        write(self.main, [entry("m1", inp=5)])
        self.assertEqual(self.put("T-001"), 1)
        rows = L.read_lines(self.ledger)
        self.assertEqual([(r.get("task"), r.get("in")) for r in rows], [("T-001", 5)])

    def test_bad_rows_are_dropped_or_coerced_and_never_raise(self):
        good = {"task": "T-001", "session": "s1", "chat": "c", "agent": "lead", "role": "lead",
                "measured": True, "in": 5, "out": 0, "cache_read": 0, "cache_create": 0,
                "responses": 1}
        rows = [good,
                dict(good, task=["T-001"]), dict(good, session=3), dict(good, chat={"a": 1}),
                dict(good, agent=7),
                dict(good, session="s2", chat="d", **{"in": "9", "out": [1]}, base="oops"),
                dict(good, session="s3", chat="e", **{"in": float("nan")}, base={"in": "x"})]
        with open(self.ledger, "wb") as f:
            for r in rows:
                f.write(json.dumps(r).encode() + b"\n")
            f.write(b'{"task": "\xff\xfe"}\n')
        got = L.read_lines(self.ledger)
        self.assertEqual(len(got), 4)
        t = L.task_totals(got, "T-001")
        self.assertEqual((t["lead"]["in"], t["lead"]["responses"], t["records"]), (5, 3, 3))

    # ---- round two: the split between tasks

    def two(self, a, b):
        return [entry(i, inp=n) for i, n in a], [entry(i, inp=n) for i, n in b]

    def test_a_fork_returning_to_its_first_branch_counts_that_branch(self):
        s1a = [entry("a1", inp=100), entry("a2", inp=30)]
        s2 = [entry("a1", inp=100), entry("b1", inp=10)]
        s1b = s1a + [entry("a3", inp=5)]
        self.chat_put("s1", s1a, "T-A", "s1")
        self.chat_put("s2", s2, "T-B", "s2")
        self.chat_put("s1", s1b, "T-A", "s1")
        self.assertEqual(self.totals("T-A")["lead"]["in"], 135)
        tb = self.totals("T-B")
        self.assertEqual(tb["lead"]["in"], 0)
        self.assertTrue(tb["unmeasured"])

    def test_going_back_to_an_old_session_file_uses_that_sessions_own_line(self):
        self.chat_put("s1", [entry("x1", inp=100)], "T-A", "s1")
        self.chat_put("s2", [entry("x1", inp=100), entry("x2", inp=50)], "T-A", "s2")
        self.chat_put("s1", [entry("x1", inp=100), entry("x3", inp=5)], "T-C", "s1")
        self.assertEqual(self.totals("T-C")["lead"]["in"], 5)
        self.assertFalse(self.totals("T-C")["unmeasured"])

    def test_a_resume_with_no_line_of_its_own_continues_the_chats_line(self):
        self.chat_put("s1", [entry("x1", inp=214)], "T-A", "s1")
        self.chat_put("s2", [entry("x1", inp=214), entry("x2", inp=66)], "T-A", "s2")
        self.assertEqual(self.totals("T-A")["lead"]["in"], 280)
        self.chat_put("s3", [entry("y1", inp=100)], "T-A", "s3")
        self.chat_put("s3", [entry("y1", inp=100), entry("y2", inp=30)], "T-B", "s3")
        self.chat_put("s4", [entry("y1", inp=100), entry("y2", inp=30), entry("y3", inp=20)],
                      "T-B", "s4")
        self.assertEqual((self.totals("T-B")["lead"]["in"], self.totals("T-B")["unmeasured"]),
                         (50, False))

    def test_a_count_that_shrinks_on_a_task_change_is_clamped_and_flagged(self):
        self.chat_put("s1", [entry("a1", inp=300)], "T-A", "s1")
        self.chat_put("s2", [entry("a1", inp=100), entry("b1", inp=110)], "T-B", "s2")
        t = self.totals("T-B")
        self.assertEqual((t["lead"]["in"], t["unmeasured"]), (0, True))

    def test_the_unknown_flag_follows_a_task_change(self):
        self.chat_put("s1", [entry("a1", inp=300)], "T-A", "s1")
        self.chat_put("s2", [entry("a1", inp=100), entry("b1", inp=110)], "T-B", "s2")
        self.chat_put("s2", [entry("a1", inp=100), entry("b1", inp=110), entry("b2", inp=40)],
                      "T-C", "s2")
        self.assertTrue(self.totals("T-C")["unmeasured"])

    def test_an_unreadable_stretch_on_another_task_flags_the_next_good_read(self):
        write(self.main, [entry("m1", inp=100)])
        self.put("T-A")
        L.append_unmeasured(self.ledger, "T-B", "s1")
        write(self.main, [entry("m1", inp=100), entry("m2", inp=50)])
        self.put("T-C")
        self.assertTrue(self.totals("T-C")["unmeasured"])

    def test_an_unreadable_stretch_on_the_same_task_flags_a_good_read_on_the_next_task(self):
        write(self.main, [entry("m1", inp=100)])
        self.put("T-A")
        L.append_unmeasured(self.ledger, "T-A", "s1")
        write(self.main, [entry("m1", inp=100), entry("m2", inp=50)])
        self.put("T-B")
        self.assertTrue(self.totals("T-B")["unmeasured"])

    def test_a_negative_counter_counts_as_zero(self):
        write(self.main, [entry("m1", inp=-50, out=3)])
        s = L.summarize(self.main)
        self.assertEqual((s["in"], s["out"]), (0, 3))

    def test_usage_is_never_negative(self):
        row = {"in": 5, "out": 0, "cache_read": 0, "cache_create": 0, "responses": 1,
               "base": {"in": 50, "responses": 4}}
        self.assertEqual(L.usage(row)["in"], 0)
        self.assertEqual(L.usage(row)["responses"], 0)

    def test_a_row_whose_role_is_not_a_string_is_dropped(self):
        good = {"task": "T-001", "session": "s1", "agent": "lead", "role": "lead",
                "measured": True, "in": 5}
        with open(self.ledger, "w", encoding="utf-8") as f:
            f.write(json.dumps(good) + "\n" + json.dumps(dict(good, role=["x"], session="s2")) + "\n")
        rows = L.read_lines(self.ledger)
        self.assertEqual(len(rows), 1)
        self.assertEqual(L.task_totals(rows, "T-001")["lead"]["in"], 5)

    def test_with_two_sessions_on_a_task_one_unreadable_flags_it_until_that_one_is_read(self):
        s2main = os.path.join(self.d, "s2.jsonl")
        write(self.main, [entry("a1", inp=10)])
        write(s2main, [entry("b1", inp=20)])
        L.append(self.ledger, L.collect(self.main), "T-001", "s1")
        L.append_unmeasured(self.ledger, "T-001", "s2")
        self.assertTrue(self.totals("T-001")["unmeasured"])
        L.append(self.ledger, L.collect(s2main), "T-001", "s2")
        t = self.totals("T-001")
        self.assertEqual((t["unmeasured"], t["lead"]["in"]), (False, 30))

    def test_unmeasured_for_one_session_does_not_touch_another(self):
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 1)
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s2"), 1)
        self.assertEqual(L.append_unmeasured(self.ledger, "T-001", "s1"), 0)
        self.assertEqual([r["session"] for r in L.read_lines(self.ledger)], ["s1", "s2"])

    def test_the_split_flag_is_never_put_on_a_unit(self):
        self.chat_put("s1", [entry("a1", inp=300)], "T-A", "s1",
                      units={"agent-a1": [entry("u1", inp=50, side=True)]})
        L.append_unmeasured(self.ledger, "T-B", "s1")
        self.chat_put("s2", [entry("a1", inp=100), entry("b1", inp=110)], "T-C", "s2",
                      units={"agent-a1": [entry("u1", inp=10, side=True)]})
        for r in L.read_lines(self.ledger):
            if r.get("agent") != "lead":
                self.assertNotIn("split", r)

    def test_a_units_line_is_not_rewritten_when_the_lead_was_unreadable(self):
        units = {"agent-a1": [entry("u1", inp=7, side=True)]}
        self.chat_put("s1", [entry("m1", inp=1)], "T-001", "s1", units=units)
        L.append_unmeasured(self.ledger, "T-001", "s1")
        self.assertEqual(self.chat_put("s1", [entry("m1", inp=1)], "T-001", "s1", units=units), 1)
        self.assertEqual(len([r for r in L.read_lines(self.ledger) if r.get("agent") == "a1"]), 1)


def entry1h(mid, h1=0, speed=None, geo=None, **kw):
    e = entry(mid, **kw)
    e["message"]["usage"]["cache_creation"] = {"ephemeral_1h_input_tokens": h1,
                                               "ephemeral_5m_input_tokens": kw.get("cc", 0) - h1}
    if speed:
        e["message"]["usage"]["speed"] = speed
    if geo:
        e["message"]["usage"]["inference_geo"] = geo
    return e


PRICES = {"claude-opus-5-5": {"in": 4, "out": 20, "read": 0.2, "write_5m": 5, "write_1h": 8},
          "claude-sonnet-5-5": {"in": 2, "out": 10, "read": 0.1, "write_5m": 2.5, "write_1h": 4},
          "claude-haiku-5-5": {"in": 0.1, "out": 0.5, "read": 0.01, "write_5m": 0.125, "write_1h": 0.2,
                               "up_to": 100000},
          "claude-opus-4": {"in": 15, "out": 75, "read": 1.5, "write_5m": 18.75, "write_1h": 30}}


def line(task, agent, role, model, inp=0, out=0, cr=0, cc=0, h1=0, responses=1, **more):
    return dict({"task": task, "session": "s1", "chat": "c1", "agent": agent, "role": role, "model": model,
                 "measured": True, "in": inp, "out": out, "cache_read": cr, "cache_create": cc, "cache_1h": h1,
                 "responses": responses, "models": {model: responses}, "ctx_peak": 1000}, **more)


class TestPrices(LedgerCase):
    def test_summarize_keeps_the_1h_cache_writes_the_models_and_dearer_responses(self):
        write(self.main, [entry1h("m1", h1=80, cc=100, model="claude-opus-5-5"),
                          entry1h("m1", h1=90, cc=100, model="claude-opus-5-5"),
                          entry1h("m2", h1=5, cc=10, model="claude-sonnet-5-5", speed="fast"),
                          entry1h("m3", model="claude-opus-5-5", geo="us"),
                          entry("m4", cc=7, model="claude-opus-5-5")])
        s = L.summarize(self.main)
        self.assertEqual((s["cache_create"], s["cache_1h"]), (117, 95))
        self.assertEqual(s["models"], {"claude-opus-5-5": 3, "claude-sonnet-5-5": 1})
        self.assertEqual(s["dear"], 2)                        # fast mode and US-only inference cost more

    def test_a_model_id_finds_its_price_and_never_a_guess(self):
        self.assertEqual(L.price_of(PRICES, "claude-opus-5-5")["in"], 4)
        self.assertEqual(L.price_of(PRICES, "claude-opus-5-5[1m]")["in"], 4)
        self.assertEqual(L.price_of(PRICES, "claude-opus-4-20250514")["in"], 15)
        self.assertIsNone(L.price_of(PRICES, "claude-opus-4-8"))          # not opus 4's price
        self.assertIsNone(L.price_of(PRICES, "claude-opus-5-50"))
        for unknown in ("claude-x-9", "?", None, 7, ""):
            self.assertIsNone(L.price_of(PRICES, unknown))

    def test_dollars_by_role_and_model_and_the_cache_hit_rate(self):
        rows = [line("T-1", "lead", "lead", "claude-opus-5-5", inp=1000000, out=100000, cr=10000000,
                     cc=1000000, h1=1000000),
                line("T-1", "k1", "checker", "claude-sonnet-5-5", out=100000, cr=1000000, cc=200000),
                line("T-1", "b1", "builder", "claude-sonnet-5-5", out=200000)]
        c = L.task_cost(rows, "T-1", PRICES)
        self.assertAlmostEqual(c["usd"], 19.6)
        self.assertEqual(c["why"], [])
        self.assertEqual({k: round(v, 6) for k, v in c["by_role"].items()},
                         {"lead": 16.0, "checker": 1.6, "builder": 2.0})
        self.assertEqual({k: round(v, 6) for k, v in c["by_model"].items()},
                         {"claude-opus-5-5": 16.0, "claude-sonnet-5-5": 3.6})
        self.assertEqual((c["read"], c["input"]), (11000000, 13200000))
        self.assertAlmostEqual(c["hit"], 11 / 13.2)

    def test_what_cannot_be_priced_is_said_and_never_counted_as_zero(self):
        cases = [
            (line("T-1", "lead", "lead", "claude-x-9", inp=10), "claude-x-9 has no price"),
            (dict(line("T-1", "lead", "lead", "claude-opus-5-5", cc=10), cache_1h=None), "1h"),
            (dict(line("T-1", "lead", "lead", "claude-opus-5-5"), models={"claude-opus-5-5": 2,
                                                                       "claude-sonnet-5-5": 1}), "more than one model"),
            (dict(line("T-1", "lead", "lead", "claude-haiku-5-5", inp=10), ctx_peak=150000), "100000"),
            (dict(line("T-1", "lead", "lead", "claude-opus-5-5", inp=10), dear=1), "fast mode"),
        ]
        for row, said in cases:
            if row.get("cache_1h") is None:
                row.pop("cache_1h", None)
            c = L.task_cost([row, line("T-1", "b1", "builder", "claude-sonnet-5-5", out=100000)], "T-1", PRICES)
            self.assertIsNone(c["usd"], said)
            self.assertTrue(any(said in w for w in c["why"]), (said, c["why"]))
        ok = dict(line("T-1", "lead", "lead", "claude-haiku-5-5", out=1000000), ctx_peak=90000)
        self.assertAlmostEqual(L.task_cost([ok], "T-1", PRICES)["usd"], 0.5)
        old = line("T-1", "lead", "lead", "claude-opus-5-5", out=1000000)
        del old["cache_1h"], old["models"]                       # an older line, with no cache write to split
        self.assertAlmostEqual(L.task_cost([old], "T-1", PRICES)["usd"], 20.0)
        self.assertEqual(L.task_cost([], "T-1", PRICES)["usd"], None)

    def test_a_chat_split_between_tasks_prices_each_tasks_own_part(self):
        main = os.path.join(self.d, "s1.jsonl")
        write(main, [entry1h("m1", h1=1000000, cc=1000000, model="claude-opus-5-5")])
        L.append(self.ledger, L.collect(main), "T-1", "s1", now="t")
        write(main, [entry1h("m1", h1=1000000, cc=1000000, model="claude-opus-5-5"),
                     entry1h("m2", h1=0, cc=1000000, model="claude-opus-5-5")])
        L.append(self.ledger, L.collect(main), "T-2", "s1", now="t")
        rows = L.read_lines(self.ledger)
        self.assertAlmostEqual(L.task_cost(rows, "T-1", PRICES)["usd"], 8.0)
        self.assertAlmostEqual(L.task_cost(rows, "T-2", PRICES)["usd"], 5.0)

    def test_cache_writes_a_response_did_not_split_are_not_priced_as_5m(self):
        write(self.main, [entry1h("m1", h1=60, cc=100, model="claude-opus-5-5"),
                          entry("m2", cc=40, model="claude-opus-5-5")])      # no cache_creation object
        s = L.summarize(self.main)
        self.assertEqual((s["cache_create"], s["cache_1h"], s["cache_unsplit"]), (140, 60, 40))
        row = line("T-1", "lead", "lead", "claude-opus-5-5", cc=140, h1=60, cache_unsplit=40)
        c = L.task_cost([row], "T-1", PRICES)
        self.assertIsNone(c["usd"])
        self.assertTrue(any("1h" in w and "5m" in w for w in c["why"]), c["why"])
        # what this task's part of the chat holds is what counts: the unsplit writes were before it
        row = dict(line("T-2", "lead", "lead", "claude-opus-5-5", cc=1000000, h1=1000000, cache_unsplit=40),
                   base={"in": 0, "out": 0, "cache_read": 0, "cache_create": 0, "cache_1h": 0, "cache_unsplit": 40,
                         "responses": 0})
        self.assertAlmostEqual(L.task_cost([row], "T-2", PRICES)["usd"], 8.0)

    def test_a_dated_id_with_a_1m_suffix_finds_its_price(self):
        self.assertEqual(L.price_of(PRICES, "claude-opus-4-20250514[1m]")["in"], 15)
        self.assertIsNone(L.price_of(PRICES, "claude-opus-4-8[1m]"))

    def test_a_split_from_an_older_line_without_the_1h_count_is_not_priced(self):
        rows = [dict(line("T-1", "lead", "lead", "claude-opus-5-5", cc=100), task="T-1"),
                dict(line("T-2", "lead", "lead", "claude-opus-5-5", cc=300, h1=300),
                     base={"in": 0, "out": 0, "cache_read": 0, "cache_create": 100, "responses": 1})]
        del rows[0]["cache_1h"]
        c = L.task_cost(rows, "T-2", PRICES)
        self.assertIsNone(c["usd"])
        self.assertTrue(any("1h" in w for w in c["why"]), c["why"])


if __name__ == "__main__":
    unittest.main()
