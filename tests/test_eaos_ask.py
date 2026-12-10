#!/usr/bin/env python3
"""Tests for eaos_ask: the asker's own words, read from a host transcript."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "eaos", "runtime"))
import eaos_ask as A  # noqa: E402


def user(text, pid, **more):
    return dict({"type": "user", "promptId": pid, "message": {"role": "user", "content": text}}, **more)


class AskCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "chat.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def chat(self, *lines):
        with open(self.path, "w", encoding="utf-8") as f:
            for ln in lines:
                f.write((ln if isinstance(ln, str) else json.dumps(ln)) + "\n")
        return A.prompts(self.path)

    def texts(self, *lines):
        return [p["text"] for p in self.chat(*lines)]


class TestPrompts(AskCase):
    def test_what_the_person_typed_is_kept_word_for_word(self):
        self.assertEqual(self.texts(user("Fix the  login page,\nplease.", "p1")), ["Fix the  login page,\nplease."])

    def test_the_hosts_own_lines_are_not_prompts(self):
        got = self.texts(
            user("the real one", "p1"),
            user("# EAOS\n\nTask: the real one", "p1", isMeta=True),
            user("<task-notification>\n<task-id>a</task-id>", "p2", origin={"kind": "task-notification"}),
            user("<system-reminder>\nnoise\n</system-reminder>", "p3"),
            user([{"type": "tool_result", "tool_use_id": "t", "content": "ok"}], "p4"),
            user("a unit talking", "p5", isSidechain=True),
            user("summary of before", "p6", isCompactSummary=True),
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello"}]}},
            "not json at all")
        self.assertEqual(got, ["the real one"])

    def test_a_prompt_the_host_marks_as_human_is_kept(self):
        self.assertEqual(self.texts(user("typed in the app", "p1", origin={"kind": "human"})), ["typed in the app"])

    def test_a_slash_command_gives_the_words_after_it(self):
        cmd = ("<command-message>agentic-os</command-message>\n<command-name>/agentic-os</command-name>\n"
               "<command-args>Reorganise the dashboard.\nIt must work on mobile.</command-args>")
        self.assertEqual(self.texts(user(cmd, "p1")), ["Reorganise the dashboard.\nIt must work on mobile."])

    def test_a_command_with_no_words_asks_for_nothing(self):
        cmd = "<command-name>/clear</command-name>\n<command-message>clear</command-message>\n<command-args></command-args>"
        self.assertEqual(self.texts(user(cmd, "p1"), user("then this", "p2")), ["then this"])

    def test_text_blocks_are_joined_and_host_blocks_among_them_dropped(self):
        blocks = [{"type": "text", "text": "do this"}, {"type": "text", "text": "<system-reminder>x</system-reminder>"},
                  {"type": "image", "source": {}}, {"type": "text", "text": "and that"}]
        self.assertEqual(self.texts(user(blocks, "p1")), ["do this\nand that"])

    def test_a_prompt_written_twice_is_one_prompt(self):
        self.assertEqual(self.texts(user("once", "p1"), user("once", "p1"), user("next", "p2")), ["once", "next"])

    def test_a_transcript_that_cannot_be_read_is_not_an_empty_chat(self):
        self.assertIsNone(A.prompts(os.path.join(self.tmp.name, "missing.jsonl")))
        self.assertEqual(self.chat(), [])


class TestAsk(AskCase):
    def test_the_ask_is_the_last_prompt(self):
        long = "Reorganise the user dashboard around three things: next, job search and recent activity."
        got = A.ask_of(self.chat(user("an earlier matter entirely, long enough to stand alone as a request", "p1"),
                                 user(long, "p2")))
        self.assertEqual((got["id"], got["text"], got["before"]), ("p2", long, []))

    def test_a_short_ask_carries_the_prompts_before_it(self):
        got = A.ask_of(self.chat(user("zero", "p0"), user("can the report open with what I asked?", "p1"),
                                 user("and show the cost", "p2"), user("yes, do it", "p3")))
        self.assertEqual(got["text"], "yes, do it")
        self.assertEqual(got["before"], ["can the report open with what I asked?", "and show the cost"])

    def test_a_pasted_log_is_cut_and_says_by_how_much(self):
        got = A.ask_of(self.chat(user("x" * 4000, "p1")))
        self.assertEqual(len(got["text"].split(" ... ")[0]), A.ASK_MAX)
        self.assertTrue(got["text"].endswith("(+2500 characters)"))

    def test_no_prompt_no_ask(self):
        self.assertIsNone(A.ask_of([]))
        self.assertIsNone(A.ask_of(None))


class TestFollowups(AskCase):
    def test_prompts_after_the_ask_are_the_times_the_person_came_back(self):
        found = self.chat(user("the ask, which is long enough to stand on its own two feet here", "p1"),
                          user("<task-notification>done</task-notification>", "n1", origin={"kind": "task-notification"}),
                          user("you missed the skeleton", "p2"), user("and run the tests", "p3"))
        self.assertEqual(A.followups(found, "p1"), ["you missed the skeleton", "and run the tests"])
        self.assertEqual(A.followups(found, "p3"), [])

    def test_an_ask_that_is_no_longer_there_gives_no_count(self):
        found = self.chat(user("something else", "p9"))
        self.assertIsNone(A.followups(found, "p1"))
        self.assertIsNone(A.followups(None, "p1"))


class TestSentByTheRunner(AskCase):
    def test_what_eaos_run_sent_is_told_from_what_the_person_typed(self):
        self.assertEqual(A.read_back("/agentic-os next"), {"/agentic-os next", "next"})   # as typed, or as its words
        self.assertEqual(A.read_back("Continue."), {"Continue."})
        self.assertEqual(A.read_back("/agentic-os"), {"/agentic-os"})
        self.assertEqual(A.read_back(""), set())
        later = ["Continue.", "also fix the header", "Answer: blue", "Continue.", "next"]
        sent = [("/agentic-os fix it", False), ("Continue.", False), ("Answer: blue", True), ("/agentic-os next", False)]
        # each sent prompt accounts for one prompt only: the second "Continue." was typed
        self.assertEqual(A.split_sent(later, sent), (["also fix the header", "Continue."], 3, 1))
        self.assertEqual(A.split_sent(later, []), (later, 0, 0))
        self.assertEqual(A.split_sent([], sent), ([], 0, 0))


if __name__ == "__main__":
    unittest.main()
