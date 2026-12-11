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


from test_eaos_gate import EAOS, GateCase, runtime  # noqa: E402

ROUTING = os.path.join(ROOT, "tests", "fixtures", "routing.yaml")
PAGE = "<!doctype html><title>t</title><h1>Sign in</h1><input id=email><button id=go>Go</button>\n"


class SeeCase(GateCase):
    def setUp(self):
        super().setUp()
        self.env["EAOS_ROUTING"] = ROUTING
        self.env["EAOS_BROWSER"] = fake_browser(os.path.realpath(self.tmp.name))
        self.env.pop("EAOS_QUEUE_ID", None)
        self.write("site/index.html", PAGE)
        self.commit("a page")

    def see(self, *args, mode="ok"):
        self.env["FAKE_BROWSER"] = mode
        return self.eaos("see", "T-001", *args)

    def ref(self, out):
        m = re.search(r"\b(\d{4}-see)\b", out)
        self.assertTrue(m, out)
        return m.group(1)

    def last(self):
        return self.state()["checks"][-1]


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


class TestSeeVerb(SeeCase):
    def test_a_look_is_recorded_against_the_code_and_says_what_it_could_not_do(self):
        self.start(paths="site/index.html")
        outside = os.path.join(os.path.realpath(self.tmp.name), "outside.html")
        with open(outside, "w") as f:
            f.write(PAGE)
        many = [x for n in range(21) for x in ("--step", f"wait {n}")]
        for bad in ([], ["--file", "site/index.html", "--url", "http://localhost:1/"],
                    ["--url", "http://example.com/"], ["--url", "ftp://localhost/x"], ["--file", outside],
                    ["--file", "site/index.html", "--serve", "true"], ["--file", "site/index.html", "--widths", "100"],
                    ["--file", "site/index.html", "--step", "press Enter"], ["--file", "site/index.html", *many]):
            rc, out, err = self.see(*bad)
            self.assertEqual(rc, 2, f"{bad}: {out}{err}")
            self.assertIn("see:", err)
        self.assertEqual(self.state().get("checks", []), [])              # a usage error records nothing
        self.assertFalse(os.path.isdir(os.path.join(self.cwd, ".eaos", "T-001", "see")))

        rc, out, err = self.see("--file", "site/index.html", "--widths", "375,1280", "--step", "click #go",
                                "--step", "type #email := secret@x.y", "--step", "wait Sign in")
        self.assertEqual(rc, 0, out + err)
        ref = self.ref(out)
        self.assertIn("375x812: local file", out)
        self.assertIn("wider than the screen: yes (415 > 375)", out)
        self.assertIn("as data", out)
        self.assertIn("    | Sign in", out)
        self.assertIn(f"--check {ref}", out)
        rec = self.last()
        self.assertEqual((rec["category"], rec["exit"], rec["stable"], rec["unavailable"]), ("see", 0, True, False))
        self.assertEqual((rec["see"]["asserted"], rec["see"]["served_by"]), (1, "file"))
        self.assertIn("type #email := <10 characters>", rec["see"]["steps"])
        with open(os.path.join(self.cwd, ".eaos", "T-001", "state.json")) as f:
            self.assertNotIn("secret@x.y", f.read())                      # what was typed is never kept
        self.assertEqual(sorted(os.listdir(os.path.join(self.cwd, rec["see"]["dir"]))),
                         ["1280.png", "1280.txt", "375.png", "375.txt", "see.log"])

        rc, out, err = self.see("--file", "site/index.html")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("cannot be cited", out)                              # it asserted nothing
        self.assertEqual(self.last()["see"]["asserted"], 0)

        # out of range is clamped, said in one line, and the look goes on (a refusal cost a whole response)
        rc, out, err = self.see("--file", "site/index.html", "--timeout", "99", "--wait", "500")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("--timeout 99 is outside 1 to 30, used 30", out)
        self.assertIn("--wait 500 is outside 1 to 80, used 80", out)
        rc, out, err = self.see("--file", "site/index.html", "--timeout", "0")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("--timeout 0 is outside 1 to 30, used 1", out)
        self.assertEqual(len([ln for ln in out.splitlines() if "is outside" in ln]), 1, out)
        rc, out, err = self.see("--file", "site/index.html", "--again")
        self.assertNotIn("is outside", out)                                # in range: nothing said

        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Welcome back", "--timeout", "1",
                                mode="missing-text")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("SEE FAILED", out)
        self.assertEqual(self.last()["exit"], 1)
        rc, out, err = self.see("--url", "http://localhost:3999/x", mode="http500")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("HTTP 500", out)
        self.assertIn("already running", out)                              # no --serve: it may not be this code
        self.assertEqual(self.last()["see"]["served_by"], "running")
        # the same look on the same code, with the fake browser told to fail: --again looks again
        rc, out, err = self.see("--file", "site/index.html", "--again", mode="exception")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("uncaught", out)

        for mode, said in (("refused", "ERR_CONNECTION_REFUSED"), ("no-status", "status could not be read")):
            rc, out, err = self.see("--url", "http://localhost:3999/x", mode=mode)
            self.assertEqual(rc, 3, out + err)
            self.assertIn("SEE COULD NOT LOOK", out)
            self.assertIn(said, out)
            rec = self.last()
            self.assertEqual((rec["unavailable"], rec["exit"], rec["stable"]), (True, None, None))
        rc, out, err = self.see("--file", "site/index.html", "--widths", "375,1280", mode="ok")
        self.assertEqual(rc, 0)
        self.env["EAOS_SEE_TOTAL"] = "0"
        rc, out, err = self.see("--file", "site/index.html", "--again")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("in all", out)
        self.env.pop("EAOS_SEE_TOTAL")

        self.env["FAKE_BROWSER_WRITES"] = os.path.join(self.cwd, "src", "generated.ts")
        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Sign in", mode="writes")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("SNAPSHOT-UNSTABLE", out)
        self.assertEqual(self.last()["stable"], False)

        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        rc, out, err = self.see("--url", f"http://127.0.0.1:{port}/", "--serve", "echo boot failed; exit 3")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("ended (exit 3)", out)
        self.assertIn("boot failed", out)
        self.assertNotIn("still starting", out)                            # a crash is a crash: no advice to wait

        rc, out, err = self.see("--url", f"http://127.0.0.1:{port}/app", "--serve", "echo booting; sleep 30",
                                "--wait", "1", "--widths", "375,1280", "--step", "wait Sign in")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("did not answer in 1s", out)
        self.assertIn("booting", out)
        self.assertIn("The server was still starting", out)
        self.assertIn("run_in_background", out)
        self.assertIn(f"eaos see T-001 --url http://127.0.0.1:{port}/app --widths 375,1280 --step 'wait Sign in'", out)
        self.assertNotIn("--serve", out.split("then look without --serve:")[1])   # the command to run has no --serve

        browser = self.env["EAOS_BROWSER"]
        self.env["EAOS_BROWSER"] = ""
        rc, out, err = self.see("--file", "site/index.html")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("no Chrome, Chromium, Edge or Brave", out)
        self.assertIn("manual_confirmation_required", out)
        self.env["EAOS_BROWSER"] = browser
        rc, out, err = self.eaos("check", "T-001", "--category", "see", "--cmd", "true")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("eaos see", err)

    def test_busy_or_stopped_records_nothing_and_leaves_nothing(self):
        self.start(paths="site/index.html")
        home = os.path.realpath(self.env["EAOS_USER_HOME"])
        os.makedirs(home, exist_ok=True)
        held = S.claim(os.path.join(home, "see.lock"))
        rc, out, err = self.see("--file", "site/index.html")
        self.assertEqual(rc, 4, out + err)
        self.assertIn("SEE BUSY", out)
        self.assertIn(f"pid {os.getpid()}", out)
        held.close()

        self.env["FAKE_BROWSER"] = "silent"
        p = subprocess.Popen([sys.executable, EAOS, "see", "T-001", "--file", "site/index.html", "--timeout", "30"],
                             cwd=self.cwd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(2)
        p.send_signal(signal.SIGTERM)
        out, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 143, out + err)
        self.assertIn("stopped by a signal", out)
        self.assertEqual(self.state().get("checks", []), [])
        see_dir = os.path.join(self.cwd, ".eaos", "T-001", "see")
        self.assertFalse(os.path.isdir(see_dir) and os.listdir(see_dir))

        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Sign in")   # nothing is stale
        self.assertEqual(rc, 0, out + err)


class TestWhatIsPrinted(SeeCase):
    def test_a_bad_step_prints_the_whole_grammar_and_one_example(self):
        self.start(paths="site/index.html")
        rc, out, err = self.see("--file", "site/index.html", "--step", "press Enter")
        self.assertEqual(rc, 2, out + err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        for part in ("click <css>", "type <css> := <text>", "wait <text>", "(got: press Enter)",
                     '--step "type #', '--step "click ', '--step "wait '):
            self.assertIn(part, err)
        for ln in self.example_steps(err):          # what it prints parses as steps
            S.parse_step(ln)

    @staticmethod
    def example_steps(text):
        return re.findall(r'--step "([^"]+)"', text.split("Example:")[-1])

    def test_a_page_that_needs_a_server_names_the_url_and_the_start_command(self):
        self.write("package.json", json.dumps({"scripts": {"dev": "vite --port 5199"}}))
        self.write("src/App.jsx", "export default () => null\n")
        self.commit("an app")
        self.start(paths="src/App.jsx")
        self.write("src/App.jsx", "export default () => 1\n")
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        say = [ln for ln in out.splitlines() if "eaos see T-001" in ln]
        self.assertEqual(len(say), 1, out)
        self.assertLessEqual(len(say[0]), 240, say[0])
        self.assertIn('eaos see T-001 --url "http://localhost:5199/" --serve "npm run dev" --widths 375,1280 --step', say[0])
        for ln in self.example_steps("Example: " + say[0]):
            S.parse_step(ln)


class TestCitingALook(SeeCase):
    def verify(self, verdict, evidence, *extra):
        return self.eaos("verify", "T-001", "--criterion", "AC-1", "--verdict", verdict, "--evidence", evidence, *extra)

    def test_a_verdict_cites_a_look_only_while_it_holds_for_the_code(self):
        self.start(paths="site/index.html")
        self.write("site/index.html", PAGE + "<p>changed</p>\n")
        browser = self.env["EAOS_BROWSER"]

        rc, out, err = self.finish()                                  # no checker on a change this small
        self.assertEqual(rc, 1, out + err)
        self.assertIn("VERDICTS NEEDED", out)
        self.assertIn("a browser is here", out)
        self.assertIn("verified@", out)
        say = [ln for ln in out.splitlines() if "eaos see T-001" in ln]
        self.assertEqual(len(say), 1, out)
        self.assertLessEqual(len(say[0]), 240, say[0])
        self.assertIn('eaos see T-001 --file site/index.html --widths 375,1280 --step "type #', say[0])
        self.assertIn(' := ', say[0])
        self.assertIn('--step "click ', say[0])
        self.assertIn('--step "wait ', say[0])
        self.assertNotIn("<page>", say[0])
        self.env["EAOS_BROWSER"] = ""
        self.assertIn("no Chrome, Chromium, Edge or Brave", self.finish()[1])
        rc, out, err = self.verify("manual_confirmation_required", "open site/index.html on a phone and submit the form")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("next:", out)
        self.assertNotIn("no_look", self.state()["criteria"]["AC-1"])
        self.env["EAOS_BROWSER"] = browser
        rc, out, err = self.verify("manual_confirmation_required", "open site/index.html on a phone and submit the form")
        self.assertIn("next:", out)                                   # a browser is here and nothing looked
        self.assertTrue(self.state()["criteria"]["AC-1"]["no_look"])

        ref = self.ref(self.see("--file", "site/index.html", "--step", "wait Sign in")[1])
        rc, out, err = self.verify("verified", "the page shows the sign-in form", "--check", ref)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"cites {ref}", out)
        self.assertEqual(self.state()["criteria"]["AC-1"]["check"], ref)

        empty = self.ref(self.see("--file", "site/index.html")[1])    # a look that asserted nothing
        rc, out, err = self.verify("verified", "the page loads", "--check", empty)
        self.assertEqual(rc, 2, out + err)
        self.assertIn("next:", err)
        self.assertEqual(self.verify("failed", "the form is missing", "--check", ref)[0], 2)
        self.assertEqual(self.eaos("verify", "T-001", "--require", "--check", ref)[0], 2)
        rc, out, err = self.finish("--verdict", "AC-1=verified@9999-see: the page shows the form")
        self.assertEqual(rc, 2, out + err)                            # the @id reached verify --check
        self.assertIn("is not a passing check", err)

        self.write("site/index.html", PAGE + "".join(f"<p>line {i}</p>\n" for i in range(170)))
        rc, out, err = self.verify("verified", "the page shows the sign-in form", "--check", ref)
        self.assertEqual(rc, 2, out + err)                            # the look is from before the edit
        out = self.eaos("verify", "T-001", "--require")[1]
        self.assertIn(f"NOTE: AC-1 cites {ref}", out)

        # Big enough for a checker, but a test check passed on this tree: size is covered, so the
        # change a browser shows needs a look first, not a checker.
        rc, out, err = self.finish()
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NOT READY: T-001.", out)
        self.assertIn("look at it first: `eaos see T-001 --file site/index.html --widths 375,1280 --step", out)
        self.assertNotIn("eaos-checker", out)
        look = self.ref(self.see("--file", "site/index.html", "--step", "wait Sign in")[1])
        rc, out, err = self.finish("--verdict", f"AC-1=verified@{look}: the page shows the sign-in form")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, rf"covered by check \d{{4}}-test and look {look}")


class TestALookAgainOnTheSameCode(SeeCase):
    """The same look on the same code says what it saw last time; a typed value, a server already
    running, or --again looks again."""

    def test_same_file_look_is_not_made_again(self):
        self.start(paths="site/index.html")
        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Sign in")
        self.assertEqual(rc, 0, out + err)
        first = self.ref(out)
        self.env["EAOS_BROWSER"] = ""                       # no browser: only the record can answer
        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Sign in")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("no change since", out)
        self.assertIn(f"recorded {first}", out)
        self.assertIn("see.log", out)
        self.assertEqual(self.last()["reused"], int(first[:4]))
        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Sign in", "--again")
        self.assertEqual(rc, 3, out + err)                  # --again looks, and there is no browser
        self.assertNotIn("no change since", out)

    def test_a_failed_look_repeats_its_exit_status(self):
        self.start(paths="site/index.html")
        rc, out, err = self.see("--file", "site/index.html", mode="exception")
        self.assertEqual(rc, 1, out + err)
        self.env["EAOS_BROWSER"] = ""
        rc, out, err = self.see("--file", "site/index.html")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("no change since", out)

    def test_a_typed_value_or_other_code_looks_again(self):
        self.start(paths="site/index.html")
        typed = ("--file", "site/index.html", "--step", "type #email := a@b.c", "--step", "wait Sign in")
        self.assertEqual(self.see(*typed)[0], 0)
        rc, out, err = self.see(*typed)
        self.assertNotIn("no change since", out)            # what was typed is not kept, so not compared
        self.assertEqual(self.see("--file", "site/index.html", "--step", "wait Sign in")[0], 0)
        self.write("site/index.html", PAGE + "<p>more</p>\n")
        rc, out, err = self.see("--file", "site/index.html", "--step", "wait Sign in")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("no change since", out)

    def test_a_page_git_ignores_is_looked_at_again(self):
        self.write(".gitignore", "dist/\n")
        self.commit("ignore the build")
        self.write("dist/index.html", PAGE)
        self.start(paths="site/index.html")
        self.assertEqual(self.see("--file", "dist/index.html", "--step", "wait Sign in")[0], 0)
        self.write("dist/index.html", PAGE + "<p>rebuilt</p>\n")         # a build wrote it again: no snapshot sees it
        rc, out, err = self.see("--file", "dist/index.html", "--step", "wait Sign in")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("no change since", out)

    def test_which_looks_may_stand_for_another(self):
        import argparse
        m = runtime()

        def ns(**kw):
            base = dict(id="T-001", url=None, file=None, serve=None, wait=45, widths="1280", timeout=15,
                        unit=None, step=[])
            base.update(kw)
            return argparse.Namespace(**base)
        self.assertTrue(m._see_reusable(ns(file="a.html")))
        self.assertTrue(m._see_reusable(ns(url="http://localhost:3000/", serve="npm start")))
        self.assertFalse(m._see_reusable(ns(url="http://localhost:3000/")))                 # a server already running
        self.assertFalse(m._see_reusable(ns(file="a.html", step=["type #e := x"])))        # typed values are not kept
        self.assertFalse(m._see_reusable(ns(url="http://localhost:3000/", serve="TOKEN=s npm start")))   # a secret set
        self.assertFalse(m._see_reusable(ns(url="http://u:pw@localhost:3000/", serve="npm start")))


if __name__ == "__main__":
    unittest.main()
