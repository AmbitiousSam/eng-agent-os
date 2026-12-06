#!/usr/bin/env python3
"""eaos see: the browser module alone (no repository), then the verb and what cites it."""
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eaos", "runtime"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import eaos_see as S  # noqa: E402

FAKE = os.path.join(ROOT, "tests", "fixtures", "fake_browser.py")


def fake_browser(folder):
    """An executable that runs the fake browser with this python."""
    path = os.path.join(folder, "fake-browser")
    with open(path, "w") as f:
        f.write(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class TestModule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.realpath(self.tmp.name)
        self.browser = fake_browser(self.dir)
        self.addCleanup(os.environ.pop, "FAKE_BROWSER", None)

    def look(self, mode, steps=(), widths=(375, 1280), seconds=3):
        os.environ["FAKE_BROWSER"] = mode
        out = tempfile.mkdtemp(dir=self.dir)
        return S.look(self.browser, "http://localhost:3999/login", list(widths),
                      [S.parse_step(s) for s in steps], seconds, out), out

    def test_steps_hosts_and_the_browser_that_is_found(self):
        self.assertEqual(S.parse_step("click #go"), ("click", "#go", None))
        self.assertEqual(S.parse_step("type input[name=q] := a := b"), ("type", "input[name=q]", "a := b"))
        self.assertEqual(S.parse_step("wait Welcome back"), ("wait", "Welcome back", None))
        for bad in ("", "press Enter", "type #a", "click"):
            with self.assertRaises(ValueError):
                S.parse_step(bad)
        self.assertTrue(all(S.local_host(h) for h in ("localhost", "127.0.0.1", "::1", "app.localhost")))
        self.assertFalse(any(S.local_host(h) for h in ("example.com", "localhost.example.com", "", None)))
        self.assertEqual(S.find_browser({"EAOS_BROWSER": self.browser}), self.browser)
        self.assertIsNone(S.find_browser({"EAOS_BROWSER": ""}))
        self.assertIsNone(S.find_browser({"EAOS_BROWSER": os.path.join(self.dir, "none")}))

    def test_a_look_records_what_the_page_showed(self):
        got, out = self.look("ok", ["click #go", "type #email := a@b.c", "wait Sign in"])
        self.assertEqual(got["browser"], "FakeChrome/1.0")
        phone, desk = got["views"]
        self.assertEqual((phone["status"], phone["failed"], phone["asserted"]), (200, None, 1))
        self.assertEqual((phone["scroll_width"], desk["scroll_width"]), (415, 1280))
        self.assertEqual(desk["asserted"], 0)                       # steps run at the first width only
        self.assertIn("Sign in", phone["text"])
        self.assertEqual(sorted(os.listdir(out)), ["1280.png", "1280.txt", "375.png", "375.txt"])

    def test_what_went_wrong_on_the_page_is_a_finding(self):
        v = self.look("missing-text", ["wait Welcome back"], widths=(375,), seconds=1)[0]["views"][0]
        self.assertIn("step 1 (wait Welcome back): the text never appeared", v["failed"])
        self.assertEqual(v["asserted"], 0)
        self.assertIn("png", v)                                     # the picture is still taken
        v = self.look("eval-throws", ["click ]["], widths=(375,))[0]["views"][0]
        self.assertIn("SyntaxError", v["failed"])
        v = self.look("away", ["click a.out", "wait Sign in"], widths=(375,))[0]["views"][0]
        self.assertIn("left this machine", v["failed"])
        self.assertEqual(v["asserted"], 0)                          # the step after it never ran
        v = self.look("dialog", ["click #delete", "wait Sign in"], widths=(375,))[0]["views"][0]
        self.assertEqual((v["failed"], v["asserted"]), (None, 1))
        self.assertEqual(v["dialogs"], ["confirm: Are you sure?"])
        v = self.look("exception", widths=(375,))[0]["views"][0]
        self.assertEqual(v["exceptions"], ["TypeError: x is not a function"])
        v = self.look("console", widths=(375,))[0]["views"][0]
        self.assertEqual(v["errors"], ["boom"])
        self.assertEqual(self.look("http500", widths=(375,))[0]["views"][0]["status"], 500)
        self.assertIsNone(self.look("no-status", widths=(375,))[0]["views"][0]["status"])
        self.assertEqual(self.look("no-context-once", ["wait Sign in"], widths=(375,))[0]["views"][0]["asserted"], 1)

    def test_could_not_look_is_raised_never_returned_as_nothing(self):
        with self.assertRaises(S.CouldNotLook) as c:
            self.look("refused")
        self.assertIn("ERR_CONNECTION_REFUSED", str(c.exception))
        with self.assertRaises(S.CouldNotLook) as c:
            self.look("silent", seconds=1)
        self.assertIn("did not answer", str(c.exception))
        with self.assertRaises(S.CouldNotLook):
            S.look(os.path.join(self.dir, "no-such-browser"), "http://localhost:1/", [375], [], 1, self.dir)
        with self.assertRaises(S.CouldNotLook) as c:
            os.environ["FAKE_BROWSER"] = "ok"
            S.look(self.browser, "http://localhost:1/", [375], [], 1, self.dir, deadline=time.time() - 1)
        self.assertIn("in all", str(c.exception))

    def test_one_look_at_a_time_and_the_server_is_never_someone_elses(self):
        lock = os.path.join(self.dir, "see.lock")
        first = S.claim(lock)
        self.assertIsNotNone(first)
        r = subprocess.run([sys.executable, "-c",
                            "import sys; sys.path.insert(0, sys.argv[1]); import eaos_see as S; "
                            "print(S.claim(sys.argv[2]) is None, S.holder(sys.argv[2]))",
                            os.path.join(ROOT, "eaos", "runtime"), lock], capture_output=True, text=True)
        self.assertTrue(r.stdout.startswith(f"True pid {os.getpid()}"), r.stdout + r.stderr)
        first.close()
        again = S.claim(lock)
        self.assertIsNotNone(again)                                 # a closed holder leaves nothing behind
        again.close()

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        log = os.path.join(self.dir, "server.log")
        with self.assertRaises(S.CouldNotLook) as c:
            S.serve("sleep 30", f"http://127.0.0.1:{port}/", self.dir, log, 2)
        self.assertIn("already answers", str(c.exception))
        sock.close()
        with self.assertRaises(S.CouldNotLook) as c:
            S.serve("echo no such script; exit 3", f"http://127.0.0.1:{port}/", self.dir, log, 5)
        self.assertIn("ended (exit 3)", str(c.exception))
        with self.assertRaises(S.CouldNotLook) as c:
            S.serve("sleep 30", f"http://127.0.0.1:{port}/", self.dir, log, 1)
        self.assertIn("did not answer in 1s", str(c.exception))

    def test_the_watch_ends_what_was_started_when_the_caller_dies(self):
        code = ("import subprocess, sys, time; sys.path.insert(0, sys.argv[1]); import eaos_see as S\n"
                "w = S.Watch()\n"
                "p = subprocess.Popen(['sleep', '60'], start_new_session=True)\n"
                "w.pgid(p.pid)\n"
                "print(p.pid, flush=True)\n"
                "time.sleep(60)\n")
        caller = subprocess.Popen([sys.executable, "-c", code, os.path.join(ROOT, "eaos", "runtime")],
                                  stdout=subprocess.PIPE, text=True)
        pid = int(caller.stdout.readline())
        caller.kill()                                               # SIGKILL: no handler of its own runs
        caller.wait()
        end = time.time() + 8
        alive = True
        while alive and time.time() < end:
            try:
                os.kill(pid, 0)
                time.sleep(0.2)
            except OSError:
                alive = False
        if alive:
            os.kill(pid, signal.SIGKILL)
        self.assertFalse(alive, "what the dead caller had started was still running")

        w = S.Watch()
        p = subprocess.Popen(["sleep", "5"], start_new_session=True)
        w.pgid(p.pid)
        w.done()                                                    # a clean end kills nothing
        self.assertIsNone(p.poll())
        S.stop(p)
        self.assertIsNotNone(p.poll())


if __name__ == "__main__":
    unittest.main()
