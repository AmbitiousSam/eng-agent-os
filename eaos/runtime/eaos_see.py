#!/usr/bin/env python3
"""eaos_see: look at a page with a browser that is already on this machine. Pure: no .eaos, no git.

Chromium's --remote-debugging-pipe: the browser reads DevTools commands on its fd 3 and writes
answers and events on its fd 4, each one JSON object ended by a NUL byte. No port, no websocket,
nothing another process can attach to. POSIX only. One browser, its own throwaway profile, always
killed: by this process when it ends in any way it can see, and by a small watching process
(Watch) when it is killed in a way it cannot. "Could not look" is CouldNotLook, never an empty
result. stdlib only."""
import base64
import http.client
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse

try:
    import fcntl
except ImportError:         # not POSIX: every look says it could not look
    fcntl = None

APPS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser")
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
         "microsoft-edge", "brave-browser")
FLAGS = ("--headless", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
         "--disable-extensions", "--disable-sync", "--disable-background-networking",
         "--disable-component-update", "--mute-audio", "--hide-scrollbars", "--disable-gpu",
         "--use-mock-keychain", "--password-store=basic")      # never the person's keychain
MAX_SHOT_HEIGHT = 3000
TEXT_KEPT = 20000
PHONE_BELOW = 768
EVENTS_KEPT = 4000
KEPT = ("Page.loadEventFired", "Network.responseReceived", "Runtime.exceptionThrown",
        "Runtime.consoleAPICalled", "Log.entryAdded")
_NO_CONTEXT = ("Cannot find context", "context was destroyed", "Cannot find default execution context")


class CouldNotLook(Exception):
    """The browser, the server or the page could not be reached: nothing was seen."""


class NoContext(CouldNotLook):
    """The page is between two documents and has nothing to ask yet. Asking again is right."""


class StepFailed(Exception):
    """The page was seen and a step of the script did not hold."""


def local_host(host):
    host = (host or "").lower().strip("[]")
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")


def find_browser(env=None):
    """Path of a Chromium-family browser on this machine, or None. EAOS_BROWSER, when set, is the
    only place looked: a path that is not an executable file means none."""
    env = os.environ if env is None else env
    given = env.get("EAOS_BROWSER")
    if given is not None:
        return given if given and os.path.isfile(given) and os.access(given, os.X_OK) else None
    for p in APPS + tuple(os.path.expanduser("~" + a) for a in APPS):
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    for n in NAMES:
        w = shutil.which(n)
        if w:
            return w
    return None


def parse_step(text):
    verb, _, rest = (text or "").strip().partition(" ")
    rest = rest.strip()
    if verb in ("click", "wait") and rest:
        return (verb, rest, None)
    if verb == "type" and " := " in rest:
        sel, _, val = rest.partition(" := ")
        if sel.strip():
            return ("type", sel.strip(), val)
    raise ValueError(text)


# ---------- what outlives a killed caller

_WATCH = r"""
import os, shutil, signal, sys, time
groups, dirs, done = [], [], False
for line in sys.stdin:
    kind, _, value = line.rstrip("\n").partition(" ")
    if kind == "pgid" and value.isdigit():
        groups.append(int(value))
    elif kind == "dir" and os.path.basename(value).startswith("eaos-see-"):
        dirs.append(value)
    elif kind == "done":
        done = True
if not done:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for g in groups:
            try:
                os.killpg(g, sig)
            except OSError:
                pass
        if sig == signal.SIGTERM and groups:
            time.sleep(2)
    for d in dirs:
        shutil.rmtree(d, ignore_errors=True)
"""


class Watch:
    """A small process in its own session that holds the read end of a pipe. It is told each
    process group and each throwaway profile this process starts. When the pipe closes without
    the word `done` (this process was killed, by any signal), it ends those groups and removes
    those directories. Nothing is ever killed from a number read out of a file."""

    def __init__(self):
        try:
            self.p = subprocess.Popen([sys.executable, "-c", _WATCH], stdin=subprocess.PIPE,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      start_new_session=True)
        except OSError:
            self.p = None

    def _tell(self, line):
        if self.p is None or self.p.stdin is None:
            return
        try:
            self.p.stdin.write((line + "\n").encode("utf-8"))
            self.p.stdin.flush()
        except (OSError, ValueError):
            pass

    def pgid(self, pid):
        self._tell(f"pgid {int(pid)}")

    def dir(self, path):
        self._tell(f"dir {path}")

    def done(self):
        """Everything was ended by the caller itself: the watch has nothing to do."""
        self._tell("done")
        if self.p is None:
            return
        try:
            self.p.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        self.p = None


def claim(path, wait=0):
    """One look at a time on this machine. -> an open file that holds the lock (close it to let
    go), or None when another process holds it. The kernel drops the lock when its holder ends in
    any way, so nothing is ever stale."""
    if fcntl is None:
        raise CouldNotLook("this system has no file locks: eaos see runs on macOS and Linux")
    try:
        f = open(path, "a+")
    except OSError as e:
        raise CouldNotLook(f"the lock file could not be opened: {e}")
    end = time.time() + wait
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.time() >= end:
                f.close()
                return None
            time.sleep(0.5)
    f.seek(0)
    f.truncate()
    f.write(f"pid {os.getpid()}, since {time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
    f.flush()
    return f


def holder(path):
    try:
        with open(path) as f:
            return f.read().strip() or "unknown"
    except OSError:
        return "unknown"


def _high(fd):
    return fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10)


class Browser:
    def __init__(self, binary, seconds=15, watch=None):
        if fcntl is None:
            raise CouldNotLook("this system has no pipe transport: eaos see runs on macOS and Linux")
        self.seconds, self.n, self.buf, self.events, self.dialogs = seconds, 0, b"", [], []
        self.profile = tempfile.mkdtemp(prefix="eaos-see-")
        if watch:
            watch.dir(self.profile)
        self.proc = self.r = self.w = None
        a, b = os.pipe()        # we write b, the browser reads a on its fd 3
        c, d = os.pipe()        # the browser writes d on its fd 4, we read c
        ends = [_high(x) for x in (a, b, c, d)]     # all four out of the way of 3 and 4
        for x in (a, b, c, d):
            os.close(x)
        child_r, self.w, self.r, child_w = ends
        kept = {}
        for fd in (3, 4):       # whatever this process had open there comes back afterwards
            try:
                kept[fd] = _high(fd)
            except OSError:
                pass
        try:
            os.dup2(child_r, 3, inheritable=True)
            os.dup2(child_w, 4, inheritable=True)
            self.proc = subprocess.Popen(
                [binary, *FLAGS, "--user-data-dir=" + self.profile, "about:blank"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                pass_fds=(3, 4), start_new_session=True)
            if watch:
                watch.pgid(self.proc.pid)
        except OSError as e:
            self.close()
            raise CouldNotLook(f"the browser did not start: {e}")
        finally:
            for fd in (3, 4):
                if fd in kept:
                    os.dup2(kept[fd], fd, inheritable=False)
                    os.close(kept[fd])
                else:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
            os.close(child_r)
            os.close(child_w)

    def _send(self, msg):
        data = json.dumps(msg).encode("utf-8") + b"\0"
        try:
            while data:
                data = data[os.write(self.w, data):]
        except (OSError, TypeError):
            raise CouldNotLook("the browser closed")

    def _event(self, got):
        """An event from the browser. A dialog (alert, confirm, beforeunload) would block every
        later command: it is dismissed at once and written down. Only the events a look reads are
        kept, so a chatty page cannot grow this without bound."""
        name, p = got.get("method"), got.get("params") or {}
        if name == "Page.javascriptDialogOpening":
            self.dialogs.append(f"{p.get('type') or 'dialog'}: {str(p.get('message') or '')[:200]}")
            self.n += 1
            msg = {"id": self.n, "method": "Page.handleJavaScriptDialog", "params": {"accept": False}}
            if got.get("sessionId"):
                msg["sessionId"] = got["sessionId"]
            self._send(msg)
            return
        if name not in KEPT or len(self.events) >= EVENTS_KEPT:
            return
        if name == "Network.responseReceived" and p.get("type") != "Document":
            return
        self.events.append(got)

    def read(self, deadline):
        """One message, or None when the deadline passes."""
        while b"\0" not in self.buf:
            left = deadline - time.time()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.r], [], [], left)
            if not ready:
                return None
            chunk = os.read(self.r, 1 << 20)
            if not chunk:
                raise CouldNotLook("the browser closed")
            self.buf += chunk
        raw, _, self.buf = self.buf.partition(b"\0")
        try:
            got = json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            raise CouldNotLook("the browser sent something that is not a DevTools message")
        return got if isinstance(got, dict) else {}

    def call(self, method, params=None, session=None, seconds=None):
        self.n += 1
        want = self.n
        msg = {"id": want, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        self._send(msg)
        seconds = seconds or self.seconds
        deadline = time.time() + seconds
        while True:
            got = self.read(deadline)
            if got is None:
                raise CouldNotLook(f"the browser did not answer {method} in {seconds}s")
            if got.get("id") == want:
                if "error" in got:
                    text = str((got["error"] or {}).get("message"))
                    if any(x in text for x in _NO_CONTEXT):
                        raise NoContext(text)
                    raise CouldNotLook(f"{method}: {text}")
                return got.get("result") or {}
            self._event(got)

    def pump(self, seconds):
        deadline = time.time() + seconds
        while True:
            got = self.read(deadline)
            if got is None:
                return
            self._event(got)

    def wait_event(self, method, session, seconds, start=0):
        deadline, i = time.time() + seconds, start
        while True:
            for m in self.events[i:]:
                if m.get("method") == method and m.get("sessionId") == session:
                    return True
            i = len(self.events)
            got = self.read(deadline)
            if got is None:
                return False
            self._event(got)

    def close(self):
        stop(self.proc, grace=2)
        for fd in (self.r, self.w):
            try:
                if fd is not None:
                    os.close(fd)
            except OSError:
                pass
        self.r = self.w = None
        shutil.rmtree(self.profile, ignore_errors=True)


def stop(proc, grace=3):
    """End a process we started and everything in its group. Safe to call twice or with None."""
    if proc is None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        pass
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)     # the group, even when its leader already left
    except OSError:
        pass
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def port_open(url):
    """Does anything accept a connection where this URL points? A connect, never a request."""
    u = urllib.parse.urlsplit(url)
    try:
        socket.create_connection((u.hostname, u.port or (443 if u.scheme == "https" else 80)), timeout=1).close()
        return True
    except (OSError, ValueError):
        return False


def answers(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme == "https":
        return port_open(url)
    try:
        c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=2)
        c.request("GET", u.path or "/")
        c.getresponse()
        c.close()
        return True
    except (OSError, http.client.HTTPException, ValueError):
        return False


def serve(command, url, cwd, log_path, seconds, watch=None):
    """Start the caller's server and wait until the URL answers. -> the process; the caller stops it."""
    if port_open(url):
        raise CouldNotLook(f"{url} already answers before the server was started: that is another "
                           f"process's server, and maybe not this code")
    try:
        with open(log_path, "wb") as log:
            proc = subprocess.Popen(command, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        raise CouldNotLook(f"the server command could not be started: {e}")
    try:
        if watch:
            watch.pgid(proc.pid)
        end = time.time() + seconds
        while time.time() < end:
            if proc.poll() is not None:
                raise CouldNotLook(f"the server command ended (exit {proc.returncode}) before {url} answered")
            if answers(url):
                return proc
            time.sleep(0.5)
        raise CouldNotLook(f"{url} did not answer in {seconds}s")
    except BaseException:
        stop(proc)
        raise


_CLICK = ("(function(s){var e=document.querySelector(s);if(!e)return '';"
          "e.scrollIntoView({block:'center'});e.click();return 'ok'})(%s)")
_TYPE = ("(function(s,v){var e=document.querySelector(s);if(!e)return '';e.focus();"
         "var p=e instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:"
         "e instanceof HTMLInputElement?HTMLInputElement.prototype:null;"
         "var d=p&&Object.getOwnPropertyDescriptor(p,'value');"
         "if(d&&d.set)d.set.call(e,v);else e.value=v;"      # the native setter: a framework sees the change
         "e.dispatchEvent(new Event('input',{bubbles:true}));"
         "e.dispatchEvent(new Event('change',{bubbles:true}));return 'ok'})(%s,%s)")
_HAS = "!!(document.body&&document.body.innerText.indexOf(%s)>=0)"
_READY = "document.readyState==='complete'"
_HOST = "location.hostname"
_TEXT = "document.body?document.body.innerText:''"
_WIDE = "document.documentElement.scrollWidth"
_TALL = "Math.max(document.documentElement.scrollHeight,document.body?document.body.scrollHeight:0)"


def _eval(b, s, expr):
    r = b.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, s)
    d = r.get("exceptionDetails")
    if d:
        raise StepFailed((d.get("exception") or {}).get("description") or d.get("text") or "script error")
    return (r.get("result") or {}).get("value")


def _until(b, s, expr, seconds, truthy=True):
    """Ask until the answer is truthy (or, with truthy=False, until there is any answer). Only a
    page between two documents is asked again: a browser that died or does not answer is
    CouldNotLook at once, never "nothing matched"."""
    end = time.time() + seconds
    while True:
        try:
            got = _eval(b, s, expr)
            if got or not truthy:
                return got
        except NoContext:
            pass
        if time.time() >= end:
            return None
        b.pump(0.2)


def run_step(b, s, step, seconds):
    verb, a, v = step
    if verb == "click":
        ok, why = _until(b, s, _CLICK % json.dumps(a), seconds), f"nothing matches {a}"
    elif verb == "type":
        ok, why = _until(b, s, _TYPE % (json.dumps(a), json.dumps(v)), seconds), f"nothing matches {a}"
    else:
        ok, why = _until(b, s, _HAS % json.dumps(a), seconds), f"the text never appeared: {a}"
    if not ok:
        raise StepFailed(f"{why} (waited {seconds}s)")


def view(b, url, width, steps, seconds, out, deadline=None):
    height = 812 if width < PHONE_BELOW else 800
    on_file = url.startswith("file:")
    tid = b.call("Target.createTarget", {"url": "about:blank"})["targetId"]
    s = b.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
    v = {"width": width, "height": height, "status": None, "failed": None, "errors": [], "exceptions": [],
         "asserted": 0, "dialogs": []}
    b.dialogs = v["dialogs"]
    try:
        for d in ("Page", "Runtime", "Log", "Network"):
            b.call(d + ".enable", None, s)
        b.call("Emulation.setDeviceMetricsOverride",
               {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < PHONE_BELOW}, s)
        mark = len(b.events)
        nav = b.call("Page.navigate", {"url": url}, s)
        if nav.get("errorText"):
            raise CouldNotLook(f"{url} did not load: {nav['errorText']}")
        if not b.wait_event("Page.loadEventFired", s, seconds, mark):
            raise CouldNotLook(f"{url} did not finish loading in {seconds}s")
        b.pump(0.5)
        for i, st in enumerate(steps, 1):
            if deadline is not None and time.time() > deadline:
                raise CouldNotLook("it took too long in all")
            try:
                run_step(b, s, st, seconds)
                b.pump(0.3)
                host = _until(b, s, _HOST, 3, truthy=False)
                if host is None and not on_file:
                    raise CouldNotLook("the page could not say where it is after a step")
                if host and not local_host(host):
                    # a step that leaves this machine ends the look: nothing more is typed or clicked there
                    raise StepFailed(f"the page left this machine (now on {host}); the look stops here")
                if st[0] == "wait":
                    v["asserted"] += 1
            except StepFailed as e:     # the picture is still taken: it shows where it stopped
                v["failed"] = f"step {i} ({st[0]} {st[1]}): {e}"
                break
        # a last step that navigates leaves the page between documents: wait for it, then read
        _until(b, s, _READY, min(seconds, 5))
        b.pump(0.3)
        text, wide, tall = "", 0, height
        try:
            text = _until(b, s, _TEXT, 3, truthy=False) or ""
            wide = _until(b, s, _WIDE, 3, truthy=False) or 0
            tall = _until(b, s, _TALL, 3, truthy=False) or height
        except StepFailed as e:
            v["failed"] = v["failed"] or f"the page could not be read: {e}"
        shot = b.call("Page.captureScreenshot", {
            "format": "png", "captureBeyondViewport": True,
            "clip": {"x": 0, "y": 0, "width": width, "scale": 1,
                     "height": min(max(int(tall), height), MAX_SHOT_HEIGHT)}}, s)
        for m in b.events[mark:]:
            if m.get("sessionId") != s:
                continue
            name, p = m.get("method"), m.get("params") or {}
            if name == "Network.responseReceived":
                if v["status"] is None and p.get("frameId") == nav.get("frameId"):
                    v["status"] = (p.get("response") or {}).get("status")
            elif name == "Runtime.exceptionThrown":
                d = p.get("exceptionDetails") or {}
                v["exceptions"].append(str((d.get("exception") or {}).get("description") or d.get("text") or "error")[:500])
            elif name == "Runtime.consoleAPICalled" and p.get("type") == "error":
                v["errors"].append(" ".join(str(a.get("value", a.get("description", "")))
                                            for a in p.get("args") or [])[:500])
            elif name == "Log.entryAdded" and (p.get("entry") or {}).get("level") == "error":
                e = p["entry"]
                v["errors"].append(f"{e.get('text') or ''} {e.get('url') or ''}".strip()[:500])
        text = str(text)
        v.update({"png": f"{width}.png", "txt": f"{width}.txt", "text_chars": len(text),
                  "scroll_width": int(wide), "text": text[:TEXT_KEPT]})
        with open(os.path.join(out, v["png"]), "wb") as f:
            f.write(base64.b64decode(shot.get("data") or ""))
        with open(os.path.join(out, v["txt"]), "w", encoding="utf-8") as f:
            f.write(text[:TEXT_KEPT])
        return v
    finally:
        try:
            b.call("Target.closeTarget", {"targetId": tid}, None, 3)
        except CouldNotLook:
            pass


def look(binary, url, widths, steps, seconds, out, watch=None, deadline=None):
    """-> {"browser": product, "views": [one per width]}. Raises CouldNotLook. The steps run at
    the first width only: one profile is one signed-in state, and a script run twice in it would
    meet a different page the second time. The browser is always killed."""
    b = Browser(binary, seconds, watch)
    try:
        product = b.call("Browser.getVersion").get("product") or os.path.basename(binary)
        views = []
        for n, w in enumerate(widths):
            if deadline is not None and time.time() > deadline:
                raise CouldNotLook("it took too long in all")
            views.append(view(b, url, w, steps if n == 0 else (), seconds, out, deadline))
        return {"browser": product, "views": views}
    except (OSError, ValueError, KeyError, TypeError, StepFailed) as e:
        raise CouldNotLook(f"the browser could not be driven: {type(e).__name__}: {e}")
    finally:
        b.close()
