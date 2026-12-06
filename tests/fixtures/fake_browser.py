#!/usr/bin/env python3
"""A stand-in for a Chromium browser on --remote-debugging-pipe, for tests only. It reads DevTools
commands on fd 3 and answers on fd 4, each JSON object ended by a NUL byte. $FAKE_BROWSER picks
what goes wrong: ok, missing-text, http500, exception, console, refused, silent, writes,
no-status, dialog, no-context-once, eval-throws, away, blank."""
import json
import os

MODE = os.environ.get("FAKE_BROWSER", "ok")
PNG = "iVBORw0KGgo="        # the PNG signature in base64: enough to be a file


def send(obj):
    os.write(4, json.dumps(obj).encode("utf-8") + b"\0")


def main():
    buf, width, clicked, evals, held = b"", 1280, False, 0, None
    while True:
        chunk = os.read(3, 65536)
        if not chunk:
            return
        buf += chunk
        while b"\0" in buf:
            raw, _, buf = buf.partition(b"\0")
            m = json.loads(raw.decode("utf-8"))
            if MODE == "silent":
                continue
            i, meth, p, s = m.get("id"), m.get("method"), m.get("params") or {}, m.get("sessionId")

            def ok(result=None, i=i, s=s):
                o = {"id": i, "result": result or {}}
                if s:
                    o["sessionId"] = s
                send(o)

            def event(name, params, s=s):
                send({"method": name, "params": params, "sessionId": s})

            if meth == "Browser.getVersion":
                ok({"product": "FakeChrome/1.0"})
            elif meth == "Target.createTarget":
                ok({"targetId": "t1"})
            elif meth == "Target.attachToTarget":
                ok({"sessionId": "s1"})
            elif meth == "Emulation.setDeviceMetricsOverride":
                width = int(p.get("width") or 1280)
                ok()
            elif meth == "Page.navigate":
                if MODE == "refused":
                    ok({"frameId": "f1", "errorText": "net::ERR_CONNECTION_REFUSED"})
                    continue
                if MODE == "writes" and os.environ.get("FAKE_BROWSER_WRITES"):
                    with open(os.environ["FAKE_BROWSER_WRITES"], "a") as f:
                        f.write("written while the page loaded\n")
                ok({"frameId": "f1"})
                if MODE != "no-status":
                    event("Network.responseReceived", {"type": "Document", "frameId": "f1",
                                                       "response": {"status": 500 if MODE == "http500" else 200}})
                event("Network.responseReceived", {"type": "Script", "frameId": "f1", "response": {"status": 404}})
                if MODE == "exception":
                    event("Runtime.exceptionThrown", {"exceptionDetails": {
                        "text": "Uncaught", "exception": {"description": "TypeError: x is not a function"}}})
                if MODE == "console":
                    event("Runtime.consoleAPICalled", {"type": "error", "args": [{"value": "boom"}]})
                event("Page.loadEventFired", {})
            elif meth == "Runtime.evaluate":
                evals += 1
                expr = p.get("expression") or ""
                if MODE == "no-context-once" and evals == 1:
                    send({"id": i, "error": {"message": "Cannot find context with specified id"}, "sessionId": s})
                elif "querySelector" in expr:
                    if MODE == "eval-throws":
                        ok({"result": {}, "exceptionDetails": {"text": "SyntaxError: not a valid selector"}})
                    elif MODE == "dialog" and held is None:
                        held = (i, s)
                        event("Page.javascriptDialogOpening", {"message": "Are you sure?", "type": "confirm"})
                    else:
                        clicked = True
                        ok({"result": {"value": "ok"}})
                elif "readyState" in expr:
                    ok({"result": {"value": True}})
                elif "location.hostname" in expr:
                    ok({"result": {"value": "example.com" if MODE == "away" and clicked else "localhost"}})
                elif "indexOf" in expr:
                    ok({"result": {"value": MODE != "missing-text"}})
                elif "scrollWidth" in expr:
                    ok({"result": {"value": width + (40 if width < 768 else 0)}})
                elif "scrollHeight" in expr:
                    ok({"result": {"value": 900}})
                else:
                    ok({"result": {"value": "" if MODE == "blank" else "Sign in\nEmail\nPassword\n"}})
            elif meth == "Page.handleJavaScriptDialog":
                ok()
                if held:
                    send({"id": held[0], "result": {"result": {"value": "ok"}}, "sessionId": held[1]})
                    clicked = True
            elif meth == "Page.captureScreenshot":
                ok({"data": PNG})
            else:
                ok()


if __name__ == "__main__":
    main()
