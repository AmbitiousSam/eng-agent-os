#!/usr/bin/env python3
"""eaos_retro: what the records of a project say about how the work went. Pure: the runtime
reads the files and hands over rows; this counts and words them. No tokens, no model.

Rules it keeps: a number is printed only over tasks that recorded it, and the tasks that did not
are counted beside it; "could not look" is never "nothing"; nothing here judges a task again.
stdlib only."""
import json
import re
import shlex

DUE = 10            # closed tasks since the last retro before one is said to be due
NOISE = 1.5         # at one run a task, a cost change under this factor is not a finding
QUIET_AFTER = 10    # gated tasks a rule must have had the chance to apply to before "in scope of none" is said
NAMES = 5           # how many ids or paths a line names before it counts the rest
LEFT_AFTER = 3      # tasks that left a piece of writing before the retro names it and prints a note lesson
_ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
PASS = ("verified", "conditional-manual")


def episodes(lines):
    """runs.jsonl -> ([well-formed episode, in file order, each with "pos"], lines skipped). A
    line counts only when it is an object with a task id and a closed time in the runtime's own
    form: one bad line never moves or mutes the window."""
    out, skipped = [], 0
    for raw in lines:
        if not raw.strip():
            continue
        try:
            e = json.loads(raw)
        except (ValueError, RecursionError):
            skipped += 1
            continue
        if not (isinstance(e, dict) and isinstance(e.get("task"), str) and isinstance(e.get("closed"), str)
                and _ISO.match(e["closed"])):
            skipped += 1
            continue
        e["pos"] = len(out)
        out.append(e)
    return out, skipped


def latest(eps):
    """{task: its last episode, with "first" = the position of its first close}. An amended close
    is the same task: it is never counted as newly closed."""
    out = {}
    for e in eps:
        first = out[e["task"]]["first"] if e["task"] in out else e["pos"]
        out[e["task"]] = dict(e, first=first)
    return out


def window(eps, mark, everything=False):
    """-> (tasks closed since the mark, how many well-formed lines the mark had seen or None).
    The mark is a count of well-formed lines, not a time: clocks and hand edits cannot move it.
    A mark that is larger than the file (the file was cut) is no mark."""
    seen = mark.get("count") if isinstance(mark, dict) else None
    if everything or not isinstance(seen, int) or isinstance(seen, bool) or seen < 0 or seen > len(eps):
        seen = None
    return {t: e for t, e in latest(eps).items() if seen is None or e["first"] >= seen}, seen


def due(eps, mark):
    """Tasks closed since the last retro whose close kept what a retro reads (the `prompts` key).
    Closes by an older build are not counted: a retro over them would have little to say."""
    return sum(1 for e in window(eps, mark)[0].values() if "prompts" in e)


def _median(xs):
    xs = sorted(xs)
    return None if not xs else (xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2)


def _some(names, n=NAMES):
    names = list(names)
    return ", ".join(str(x) for x in names[:n]) + (f" (+{len(names) - n} more)" if len(names) > n else "")


def _tokens(n):
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.0f}k" if n >= 1e3 else f"{n:.0f}"


def _usd(n):
    return f"${n:,.2f}"


def dollars(group, queue=()):
    """The tasks' cost in dollars, priced with the cache (cost["usd"], from the ledger and
    routing.yaml's prices). A task is priced only when it was measured whole and every line of it had
    a price; the rest are counted apart with the reason, never as $0. The cache hit rate is over the
    tasks measured whole, priced or not. host: where `eaos run` kept the host's own figure for a
    queue item, that figure beside ours for the same tasks."""
    priced, why, roles, models = {}, {}, {"lead": 0.0, "checker": 0.0, "other": 0.0}, {}
    read = inp = whole = 0
    for t in group:
        c = t.get("cost") if isinstance(t.get("cost"), dict) else None
        u = c.get("usd") if c and isinstance(c.get("usd"), dict) else None
        if c is None:
            reason = "no ledger lines"
        elif c.get("exact") is False:
            reason = "part of the run was not measured"
        elif u is None:
            reason = "no price table was read"
        else:
            read += int(u.get("read") or 0)
            inp += int(u.get("input") or 0)
            whole += 1
            reason = None if isinstance(u.get("usd"), (int, float)) else "; ".join(u.get("why") or []) or "not priced"
        if reason:
            why[reason] = why.get(reason, 0) + 1
            continue
        priced[t["id"]] = float(u["usd"])
        for role, n in (u.get("by_role") or {}).items():
            k = role if role in ("lead", "checker") else "other"
            roles[k] = round(roles[k] + n, 6)
        for m, n in (u.get("by_model") or {}).items():
            models[m] = round(models.get(m, 0.0) + n, 6)
    host = None
    items = {}
    for t in group:
        q = (t.get("ep") or {}).get("queue") or t.get("queue")
        if isinstance(q, str) and q:
            items.setdefault(q, []).append(t["id"])
    figures = {}
    for e in queue:
        if isinstance(e, dict) and e.get("id") in items:
            costs = [x.get("cost") for x in e.get("sessions") or [] if isinstance(x, dict)]
            if costs and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in costs):
                figures[e["id"]] = sum(costs)
    if figures:
        ours = [all(tid in priced for tid in items[q]) for q in figures]
        host = {"items": len(figures), "host": round(sum(figures.values()), 6),
                "ours": round(sum(priced[tid] for q in figures for tid in items[q] if tid in priced), 6)
                if all(ours) else None, "unpriced": sum(1 for ok in ours if not ok)}
    return {"priced": len(priced), "not_priced": len(group) - len(priced),
            "median": _median(list(priced.values())), "sum": round(sum(priced.values()), 6),
            "roles": roles, "models": models, "why": why, "read": read, "input": inp, "whole": whole,
            "host": host}


def summarize(tasks, rules, mark, total_lines, skipped=0, everything=False, queue=(), problems=(), repeats=()):
    """tasks: one row a task that closed or is open: {"id", "ep": its latest episode with
    "first" or None, "caught": list or None, "gate": dict or None, "cost": {"total",
    "lead_responses", "exact", "checker": tokens of its checker chats} or None, "no_look": int, "lead_edits_refused": int or None,
    "unread": bool}. rules: active rule dicts. mark: the last retro's mark or None.
    total_lines: well-formed lines in runs.jsonl now. -> a dict of plain values."""
    seen = mark.get("count") if isinstance(mark, dict) else None
    if everything or not isinstance(seen, int) or isinstance(seen, bool) or seen < 0 or seen > total_lines:
        seen = None
    closed = sorted((t for t in tasks if t.get("ep")), key=lambda t: t["ep"]["first"])
    inwin = [t for t in closed if seen is None or t["ep"]["first"] >= seen]
    before = [t for t in closed if t not in inwin][-10:]
    s = {"tasks": len(inwin), "all": len(closed), "count": total_lines, "since": (mark or {}).get("at") if seen is not None else None,
         "every": seen is None, "skipped": skipped, "problems": list(problems),
         "open": [t["id"] for t in tasks if not t.get("ep") and not t.get("unread")],
         "unread": [t["id"] for t in tasks if t.get("unread")]}
    verdicts = {}
    for t in inwin:
        v = "abandoned" if t["ep"].get("abandoned") else str(t["ep"].get("verdict") or "no verdict")
        verdicts[v] = verdicts.get(v, 0) + 1
    s["verdicts"] = verdicts
    s["manual"] = sum(1 for t in inwin for c in (t["ep"].get("criteria") or {}).values()
                      if isinstance(c, dict) and c.get("verdict") == "manual_confirmation_required")
    s["no_look"] = sum(int(t.get("no_look") or 0) for t in inwin)

    # prompts: one count an ask. Tasks that share an ask (items of a goal in one chat, or the tasks
    # of one ask `eaos run` worked) are one. What the runner sent is kept apart from what was typed.
    def count(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
    asks, uncounted, run = {}, [], {}
    for t in inwin:
        n = t["ep"].get("prompts")
        if not isinstance(n, int) or isinstance(n, bool):
            uncounted.append(t["id"])
            continue
        q = t["ep"].get("queue")
        key = ("queue", q) if isinstance(q, str) and q else ("ask", t["ep"].get("ask_id") or t["id"])
        if key not in asks or n >= asks[key][0]:
            asks[key] = (n, t["id"])
        sent, answers = count(t["ep"].get("prompts_run")), count(t["ep"].get("answers_run"))
        was = run.get(key, (0, 0))
        run[key] = (max(was[0], sent), max(was[1], min(answers, sent)))
    s["prompts"] = {"asks": len(asks), "typed": sum(n for n, _ in asks.values()),
                    "one": sum(1 for n, _ in asks.values() if n == 1),
                    "most": max(asks.values()) if asks else None, "uncounted": uncounted,
                    "run": sum(n for n, _ in run.values()), "answers": sum(a for _, a in run.values())}

    # refused before the person saw it
    by, kinds, unrecorded = {}, {}, []
    for t in inwin:
        if not isinstance(t.get("caught"), list):
            unrecorded.append(t["id"])
            continue
        for c in t["caught"]:
            if not isinstance(c, dict):
                continue
            who = str(c.get("by") or "?")
            by[who] = by.get(who, 0) + 1
            for k in c.get("kinds") or ["kind not kept"]:
                kinds.setdefault(who, {})
                kinds[who][k] = kinds[who].get(k, 0) + 1
    s["caught"] = {"by": by, "kinds": kinds, "unrecorded": unrecorded,
                   "tasks": sum(1 for t in inwin if t.get("caught"))}
    s["lead_edits"] = {t["id"]: t["lead_edits_refused"] for t in inwin if t.get("lead_edits_refused")}

    gated = [t for t in inwin if isinstance(t.get("gate"), dict) and t["gate"].get("on")]
    s["gated"] = len(gated)
    s["checker"] = sum(1 for t in gated if (t["gate"].get("checker") or {}).get("required"))

    # rules: per rule, where it was in scope, what it refused, how often it was waived. All three are
    # counted over one window: the closed tasks that recorded the rules in scope (`rules_seen`), closed
    # since the rule was learned, not since the last retro: a rule is judged on all it has seen. Tasks
    # that did not record the rules are said apart, never as zero: closed by an older build (gated,
    # nothing kept) or closed without the gate (no start call, so no rule was ever in scope).
    with_scope = [t for t in closed if isinstance(t.get("gate"), dict) and isinstance(t["gate"].get("rules_seen"), list)]
    s["rules_counted"] = len(with_scope)
    s["rules_ungated"] = sum(1 for t in closed if t not in with_scope
                             and not (isinstance(t.get("gate"), dict) and t["gate"].get("on")))
    s["rules_outside"] = len(closed) - len(with_scope) - s["rules_ungated"]

    def refusals(t, rid):
        return sum(1 for c in t.get("caught") or [] if isinstance(c, dict)
                   for k in c.get("kinds") or [] if (re.match(r"^rule (\S+)", str(k)) or [None, None])[1] == rid)
    rows, undated = [], 0
    for r in rules:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str):
            continue
        at = (r.get("source") or {}).get("at") if isinstance(r.get("source"), dict) else None
        if not isinstance(at, str):
            undated += 1
        since = [t for t in with_scope if isinstance(at, str) and str(t["ep"].get("closed")) >= at]
        ids = {t["id"] for t in since}
        every = [w for w in r.get("waived") or [] if isinstance(w, dict)]
        waived = [w for w in every if w.get("task") in ids]
        rows.append({"id": r["id"], "form": r.get("form"),
                     "in_scope": sum(1 for t in since if r["id"] in t["gate"]["rules_seen"]),
                     "chances": len(since), "refused": sum(refusals(t, r["id"]) for t in since),
                     "waived": len(waived), "waived_all": len(every),
                     "reasons": [str(w.get("reason") or "")[:60] for w in every[-2:]], "kept": bool(r.get("kept"))})
    s["rules"] = rows
    s["rules_undated"] = undated

    docs, blind = {}, 0
    for t in gated:
        left = t["gate"].get("docs_left")
        if left is None and "docs_left" in t["gate"]:
            blind += 1
        for p in left or []:
            docs[p] = docs.get(p, 0) + 1
    s["docs"] = sorted(docs.items(), key=lambda kv: (-kv[1], kv[0]))
    s["docs_blind"] = blind

    def cost(group):
        m = [t["cost"] for t in group if isinstance(t.get("cost"), dict) and t["cost"].get("total")
             and t["cost"].get("exact") is not False]       # a part-measured total is not a measure
        return {"measured": len(m), "unmeasured": len(group) - len(m), "tokens": _median([c["total"] for c in m]),
                "responses": _median([c.get("lead_responses") or 0 for c in m])}

    s["cost"], s["cost_before"] = cost(inwin), cost(before)
    s["dollars"] = dollars(inwin, queue)

    # the checker's share of the tokens, over the tasks measured whole that kept a checker count,
    # beside how often it failed work in them (only where the refusals were recorded)
    def whole(t):
        c = t.get("cost")
        if not (isinstance(c, dict) and c.get("total") and c.get("exact") is not False):
            return False
        n = c.get("checker")
        return isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= c["total"]
    m = [t for t in inwin if whole(t)]
    ran = [t for t in m if t["cost"]["checker"] > 0]
    told = [t for t in ran if isinstance(t.get("caught"), list)]
    refused = [sum(1 for c in t["caught"] if isinstance(c, dict) and c.get("by") == "checker") for t in told]
    s["checker_share"] = {"measured": len(m), "unmeasured": len(inwin) - len(m),
                          "checker": sum(t["cost"]["checker"] for t in m), "total": sum(t["cost"]["total"] for t in m),
                          "ran": len(ran), "refused": sum(refused), "refused_in": sum(1 for n in refused if n),
                          "refusals_unrecorded": len(ran) - len(told)}
    waits = {}
    for e in queue:
        if isinstance(e, dict) and e.get("status") in ("waiting", "failed"):
            k = str(e.get("wait") or e.get("status"))
            waits[k] = waits.get(k, 0) + 1
    s["queue"] = waits

    # repeats: the repository's own check commands run again through Bash on code that had not
    # changed (one row a run again, written by the PostToolUse hook), since the last retro
    cmds = {}
    for r in repeats or ():
        if (isinstance(r, dict) and isinstance(r.get("cmd"), str) and isinstance(r.get("at"), str)
                and _ISO.match(r["at"]) and (s["since"] is None or r["at"] >= str(s["since"]))):
            cmds[r["cmd"]] = cmds.get(r["cmd"], 0) + 1
    s["repeats"] = {"runs": sum(cmds.values()), "cmds": cmds}
    return s


def lines(s, me="eaos"):
    """The summary as lines for a person. Every line but the first is printed only when it has
    something to say; what could not be counted is said beside what was."""
    if not s["tasks"]:
        head = ("RETRO: no task has closed here yet" if not s["all"] else
                f"RETRO: no task has closed since the last retro ({s['since']}); {s['all']} closed in all")
        out = [head]
    else:
        out = [f"RETRO: {s['tasks']} task(s) closed "
               + ("(every task here; no retro before this one)" if s["every"] else
                  f"since the last retro ({s['since']}); {s['all']} closed in all")]
        out.append("closed: " + ", ".join(f"{n} {v}" for v, n in sorted(s["verdicts"].items(), key=lambda kv: -kv[1]))
                   + (f"; {s['manual']} criteria left for a person to confirm" if s["manual"] else ""))
        if s["no_look"]:
            out.append(f"a person was asked to try what a browser on this machine could have shown: {s['no_look']} "
                       f"verdict(s). `{me} see` can look first")
        p = s["prompts"]
        if p["asks"]:
            out.append(f"prompts: {p['typed']} typed for {p['asks']} ask(s), {p['one']} of them took one prompt; "
                       f"most: {p['most'][1]} ({p['most'][0]})"
                       + (f"; not counted for {len(p['uncounted'])} task(s)" if p["uncounted"] else "")
                       + (f"; {p['run']} more sent by {me} run, not counted as typed"
                          + (f" ({p['answers']} of them carried the person's answer)" if p.get("answers") else "")
                          if p.get("run") else ""))
        else:
            out.append(f"prompts: not counted for any of the {s['tasks']} task(s) (closed by an older build, or "
                       f"the chat could not be read)")
        c = s["caught"]
        total = sum(c["by"].values())
        if not total and len(c["unrecorded"]) == s["tasks"]:     # no number over tasks that never recorded one
            out.append(f"refused before the person saw it: not recorded for any of the {s['tasks']} task(s) "
                       f"(closed by an older build)")
        elif total or c["unrecorded"]:
            out.append(f"refused before the person saw it: {total} time(s) in {c['tasks']} task(s)"
                       + (f"; not recorded for {len(c['unrecorded'])} task(s)" if c["unrecorded"] else ""))
            for who, n in sorted(c["by"].items(), key=lambda kv: -kv[1]):
                ks = sorted(c["kinds"].get(who, {}).items(), key=lambda kv: (-kv[1], kv[0]))
                out.append(f"  {who} {n}: " + _some(f"{k} {m}" for k, m in ks))
        if s["lead_edits"]:
            out.append(f"lead edits past the allowance: {sum(s['lead_edits'].values())} ({_some(sorted(s['lead_edits']))})")
        if s["gated"]:
            out.append(f"checker: asked for on {s['checker']} of {s['gated']} gated task(s)")
        said = False
        for r in s["rules"]:
            if r.get("waived_all", r["waived"]) >= 2 and not r["kept"]:
                said = True
                out.append(f"  rule {r['id']} ({r['form']}), since it was learned: waived {r['waived']} time(s), refused {r['refused']}, in "
                           f"scope of {r['in_scope']} of {r['chances']} task(s)"
                           + (f" ({r['waived_all']} waivers in all)" if r.get("waived_all", 0) > r["waived"] else "")
                           + f"; last reasons: {'; '.join(r['reasons'])}. "
                           f"Keep it: {me} learn '{{\"op\":\"keep\",\"id\":\"{r['id']}\"}}'  remove it: {me} learn "
                           f"'{{\"op\":\"remove\",\"id\":\"{r['id']}\"}}'")
            elif r["chances"] >= QUIET_AFTER and not r["in_scope"]:
                said = True
                out.append(f"  rule {r['id']} ({r['form']}): in scope of none of the {r['chances']} gated task(s) "
                           f"closed since it was learned. Its scope may be wrong, or it is no longer needed: "
                           f"{me} rules, then {me} learn '{{\"op\":\"remove\",\"id\":\"{r['id']}\"}}'")
        apart = [f"{n} {why}" for n, why in ((s.get("rules_outside"), "closed by an older build"),
                                             (s.get("rules_ungated"), "closed without the gate")) if n]
        if said and apart:
            out.append(f"  rules: counted over the {s.get('rules_counted', 0)} closed task(s) that recorded the "
                       f"rules in scope; not counted: {', '.join(apart)}")
        if s["rules_undated"]:
            out.append(f"  {s['rules_undated']} rule(s) carry no date, so nothing is said of how often they applied")
        often = [(p, n) for p, n in s["docs"] if n >= LEFT_AFTER]
        rest = len(s["docs"]) - len(often)
        if often:
            lesson = json.dumps({"form": "note", "scope": ["<the code>"],
                                 "text": f"{often[0][0]} names this: read it when this changes", "why": "<one line>"},
                                separators=(",", ":"), ensure_ascii=False)
            out.append(f"living writing left as it was by {LEFT_AFTER} or more task(s), where no checker looked. "
                       f"To have it read each time: {me} learn {shlex.quote(lesson)}. Left: " + _some(f"{p} {n} task(s)" for p, n in often)
                       + (f"; {rest} more left by fewer than {LEFT_AFTER} task(s)" if rest else ""))
        elif rest:
            out.append(f"writing left by fewer than {LEFT_AFTER} task(s) each, where no checker looked: {rest}")
        if s["docs_blind"]:
            out.append(f"  whether writing was left could not be looked at for {s['docs_blind']} task(s)")
        d = s.get("dollars") or {}
        why = "; ".join(f"{k} ({n})" for k, n in sorted((d.get("why") or {}).items(), key=lambda kv: (-kv[1], kv[0])))
        if d.get("priced"):
            r = d["roles"]
            parts = [f"lead {_usd(r['lead'])}", f"checker {_usd(r['checker'])}"] + \
                ([f"other units {_usd(r['other'])}"] if r["other"] else [])
            out.append(f"cost in dollars, priced with the cache: median {_usd(d['median'])} a task, {_usd(d['sum'])} in "
                       f"all over {d['priced']} priced task(s); " + ", ".join(parts)
                       + ("; by model: " + ", ".join(f"{m} {_usd(n)}" for m, n in
                                                      sorted(d["models"].items(), key=lambda kv: (-kv[1], kv[0])))
                          if d["models"] else "")
                       + (f"; not priced for {d['not_priced']} task(s): {why}" if d["not_priced"] else ""))
        elif d.get("why"):
            out.append(f"cost in dollars: not priced for any of the {s['tasks']} task(s): {why}")
        if d.get("input"):
            out.append(f"cache hit rate: {100 * d['read'] / d['input']:.0f}% of input tokens were cache reads "
                       f"({d['whole']} task(s) measured whole)")
        h = d.get("host")
        if h:
            out.append(f"host's own figure (total_cost_usd, its estimate) for {h['items']} queue item(s): "
                       f"{_usd(h['host'])}; " + (f"priced here for the same tasks: {_usd(h['ours'])}"
                                                 if h["ours"] is not None else
                                                 f"not priced here for the same tasks ({h['unpriced']} item(s))"))
        now, was = s["cost"], s["cost_before"]
        if now["measured"]:
            line = (f"cost: median {_tokens(now['tokens'])} tokens and {now['responses']:g} lead response(s) a task "
                    f"({now['measured']} measured)")
            if was["measured"] and was["tokens"]:
                f = now["tokens"] / was["tokens"]
                line += (f"; the {was['measured']} before: {_tokens(was['tokens'])} and {was['responses']:g}: "
                         + (f"up {f:.1f} times" if f >= NOISE else f"down to {f:.1f} of it" if f <= 1 / NOISE else
                            f"no clear change (under {NOISE:g} times is noise at one run a task)"))
            else:
                line += "; nothing earlier to compare with"
            out.append(line + (f"; not measured for {now['unmeasured']} task(s)" if now["unmeasured"] else ""))
        else:
            out.append(f"cost: not measured for any of the {s['tasks']} task(s) (no ledger lines, or only part of the "
                       f"run was measured: the Stop hook writes them)")
        k = s.get("checker_share") or {}
        if k.get("measured"):
            if k["ran"]:
                line = (f"checker share of tokens: {100 * k['checker'] / k['total']:.0f}% ({_tokens(k['checker'])} of "
                        f"{_tokens(k['total'])} over {k['measured']} measured task(s)); a checker chat ran on {k['ran']} "
                        f"of them and "
                        + ("its refusals were not recorded (closed by an older build)"
                           if k["refusals_unrecorded"] == k["ran"] else
                           f"failed work {k['refused']} time(s) in {k['refused_in']} of those"
                           + (f"; its refusals not recorded for {k['refusals_unrecorded']} task(s)"
                              if k["refusals_unrecorded"] else "")))
            else:
                line = f"checker share of tokens: no checker chat was measured in the {k['measured']} measured task(s)"
            out.append(line + (f"; not measured for {k['unmeasured']} task(s)" if k["unmeasured"] else ""))
    rp = s.get("repeats") or {}
    if rp.get("runs"):
        out.append(f"repeated runs on unchanged code: {rp['runs']} ("
                   + _some(f"{c} {n}" for c, n in sorted(rp["cmds"].items(), key=lambda kv: (-kv[1], kv[0])))
                   + f"); `{me} check` says a recorded result again without running it")
    if s["queue"]:
        out.append("queue: " + ", ".join(f"{n} {k}" for k, n in sorted(s["queue"].items())) + f" ({me} queue)")
    if s["open"]:
        out.append(f"open: {len(s['open'])} task(s): {_some(s['open'])}")
    if s["unread"]:
        out.append(f"could not read: {_some(s['unread'])}")
    if s["skipped"]:
        out.append(f"{s['skipped']} line(s) of runs.jsonl are not episode records and were not counted")
    out += [f"could not look: {p}" for p in s["problems"]]
    return out
