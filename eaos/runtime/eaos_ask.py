#!/usr/bin/env python3
"""eaos_ask: the asker's own words, read from the host's transcript.

The lead writes a task's title and criteria. This reads what the person typed, so the checker
and the report can show it beside the lead's reading of it. Nobody retypes it, so nobody can
reword it. Read only: it never blocks anything and never changes what a task must do. stdlib only.

Transcript layout this relies on (Claude Code, checked on real sessions 2026-11-30):
  a prompt the person typed is a line with type "user", no "isMeta", no "isSidechain", an
  "origin" that is absent (headless) or of kind "human" (the host marks its own messages, such
  as a finished unit's notice, with another kind), and a message.content that is a string, or a
  list holding text and no tool result. A slash command
  arrives as <command-name>/x</command-name><command-args>the words</command-args>; the words
  are the prompt. One prompt can be written on several lines that share "promptId".

An ask is the last prompt before the task was opened. A short one ("yes, do it") says little
alone, so the prompts just before it are kept beside it. Nothing here judges an ask: it is shown.
"""
import datetime
import json
import re

ASK_MAX = 1500      # characters of one prompt that are kept; a pasted log is not an ask
THIN_WORDS = 12     # an ask shorter than this carries the prompts before it
BEFORE_MAX = 2      # how many of them

_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
_COMMAND = re.compile(r"<command-name>")
_HOST = re.compile(r"^\s*<(system-reminder|task-notification|local-command|user-prompt-submit-hook|"
                   r"bash-input|bash-stdout|bash-stderr)\b")


def _text(content):
    """The words of one transcript line, or None when it is not a person's prompt."""
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        text = "\n".join(b.get("text") or "" for b in content
                         if isinstance(b, dict) and b.get("type") == "text"
                         and not _HOST.match(b.get("text") or ""))
    else:
        return None
    if _COMMAND.search(text):
        m = _ARGS.search(text)
        text = m.group(1) if m else ""      # a command with no words after it asks for nothing
    elif _HOST.match(text):
        return None
    text = text.strip()
    return text or None


def clip(text, limit=ASK_MAX):
    return text if len(text) <= limit else text[:limit].rstrip() + f" ... (+{len(text) - limit} characters)"


def _scan(path):
    """Every prompt the person typed in this chat, in order: [(id, text, timestamp or None)].
    None when the transcript cannot be read."""
    out, seen = [], {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f):
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict) or d.get("type") != "user":
                    continue
                if d.get("isMeta") or d.get("isSidechain") or d.get("isCompactSummary"):
                    continue
                origin = d.get("origin")
                if origin and not (isinstance(origin, dict) and origin.get("kind") == "human"):
                    continue    # the host's own message: a finished unit's notice, a scheduled wake
                m = d.get("message") if isinstance(d.get("message"), dict) else {}
                text = _text(m.get("content"))
                if text is None:
                    continue
                pid = str(d.get("promptId") or d.get("uuid") or f"line-{n}")
                if pid in seen:     # the same prompt, written again (a resumed chat copies its history)
                    continue
                seen[pid] = True
                out.append((pid, text, d.get("timestamp")))
    except OSError:
        return None
    return out


def prompts(path):
    """Every prompt the person typed in this chat, in order: [{"id", "text"}]. A transcript that
    cannot be read gives None, which is not the same as a chat with no prompt in it."""
    found = _scan(path)
    return None if found is None else [{"id": p, "text": t} for p, t, _ in found]


def last_prompt_at(path):
    """When the person last typed, as local time `YYYY-MM-DDTHH:MM:SS` (the form the runtime
    stamps its own records with). "" when the chat has no prompt. None when that cannot be
    told: the transcript cannot be read, or its last prompt carries no time that parses."""
    found = _scan(path)
    if found is None:
        return None
    if not found:
        return ""
    try:
        t = datetime.datetime.fromisoformat(str(found[-1][2]).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is not None:
        t = t.astimezone().replace(tzinfo=None)
    return t.isoformat(timespec="seconds")


def ask_of(found):
    """The ask among a chat's prompts so far: the last one, and when it is short the ones before."""
    if not found:
        return None
    last = found[-1]
    before = []
    if len(last["text"].split()) < THIN_WORDS:
        before = [clip(p["text"]) for p in found[-1 - BEFORE_MAX:-1]]
    return {"id": last["id"], "text": clip(last["text"]), "before": before}


def read_back(prompt):
    """How a prompt that `eaos run` sent to a headless session reads back from its transcript ->
    the set of texts it can show as. A slash command can be kept as typed or as its words."""
    text = str(prompt or "").strip()
    out = {clip(text)} if text else set()
    m = re.match(r"^/[\w:.-]+(?:\s+(.*))?$", text, re.S)
    if m and (m.group(1) or "").strip():
        out.add(clip(m.group(1).strip()))
    return out


def split_sent(later, sent):
    """later: prompts after the ask (as followups gives them). sent: [(prompt, carried an answer
    the person gave)] that `eaos run` sent. Each sent prompt accounts for one prompt it reads back
    as. -> (the prompts the person typed, how many eaos run sent, how many of those carried an answer)."""
    pool = [(read_back(p), bool(a)) for p, a in sent]
    typed, n, answers = [], 0, 0
    for q in later:
        i = next((k for k, (forms, _a) in enumerate(pool) if q in forms), None)
        if i is None:
            typed.append(q)
            continue
        n += 1
        answers += pool.pop(i)[1]
    return typed, n, answers


def followups(found, ask_id):
    """Prompts typed after the ask: each one is a time the person had to come back. None when the
    ask is no longer in the transcript, so the count cannot be known."""
    if found is None:
        return None
    for i, p in enumerate(found):
        if p["id"] == ask_id:
            return [clip(q["text"]) for q in found[i + 1:]]
    return None
