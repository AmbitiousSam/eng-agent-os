#!/usr/bin/env python3
"""A stand-in for the Claude Code CLI under `eaos run`, for tests only. It spends nothing.
$FAKE_HOST_PLAN names a JSON file holding a list of turns; each start takes the first turn off
the list and does it. A turn: {"ops": [["eaos", ...args] | ["write", path, text]], "result": text,
"is_error": bool, "denials": [...], "sleep": seconds, "silent": bool, "exit": n}. Every start is
appended to $FAKE_HOST_LOG as one JSON line: the argv, EAOS_QUEUE_ID, each op's exit code and output."""
import json
import os
import subprocess
import sys
import time

EAOS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                    "eaos", "runtime", "eaos")


def main():
    argv = sys.argv[1:]
    with open(os.environ["FAKE_HOST_PLAN"]) as f:
        plan = json.load(f)
    turn = plan.pop(0) if plan else {"result": "nothing left in the plan"}
    with open(os.environ["FAKE_HOST_PLAN"], "w") as f:
        json.dump(plan, f)
    sid = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a in ("--session-id", "--resume")), "none")
    codes, outs = [], []
    for op in turn.get("ops") or []:
        if op[0] == "write":
            os.makedirs(os.path.dirname(os.path.abspath(op[1])), exist_ok=True)
            with open(op[1], "w") as f:
                f.write(op[2])
            codes.append(0)
            outs.append("")
        else:
            r = subprocess.run([sys.executable, EAOS, *op[1:]], capture_output=True, text=True)
            codes.append(r.returncode)
            outs.append(r.stdout)
    with open(os.environ["FAKE_HOST_LOG"], "a") as f:
        f.write(json.dumps({"argv": argv, "queue": os.environ.get("EAOS_QUEUE_ID"), "codes": codes, "outs": outs}) + "\n")
    time.sleep(turn.get("sleep") or 0)
    if not turn.get("silent"):
        print(json.dumps({"type": "result", "is_error": bool(turn.get("is_error")), "subtype": "success",
                          "result": turn.get("result") or "done", "session_id": sid, "num_turns": 3,
                          "total_cost_usd": 0.01, "duration_ms": 5,
                          "permission_denials": turn.get("denials") or []}))
    sys.exit(turn.get("exit") or 0)


if __name__ == "__main__":
    main()
