---
name: design
description: Load before writing the D-n lines of a goal plan, or when a task adds a module, a table, a public interface or a screen; the questions whose answers must be settled before items start.
sources: [lab/specs/2026-09-17-eaos-v4-architecture.md, lab/specs/2026-12-06-factory-line-design.md]
---

# Design checklist

A design decision is one line of the goal's contract: `- D-1 <the decision, with the number or the
name that makes it checkable>`. What the repository already answers is not a decision. What only the
person can answer is asked once, in the same round as the contract. `eaos.context.md` holds the
person's facts; read it before you ask.

## 1. Boundaries
- Which module owns this? What may call it, and what must it not import?
- What is the public surface (routes, exports, CLI flags), and what stays private?

## 2. Data model
- Which entities and fields are new or changed, and who writes each?
- Is there a migration, and do old rows stay readable?
- What is derived and never stored?

## 3. Scale numbers
- Rows, requests, payload size, concurrent users: real figures, from the context file or the person.
- At what number does this design stop working?

## 4. Caching
- What is cached, where, for how long, and what invalidates it?
- "Nothing is cached" is a decision. Write it.

## 5. Failure modes
- For each outside call: what does the user see when it is slow, down or wrong?
- Retries and idempotency. What happens to a write that half landed?

## 6. UX states
- For each screen: empty, loading, error, partial, no permission.
- The narrowest width it must hold.

## After the decisions
- Each item names the decisions it must honour (`honours D-1` in the plan, `--honours` on `goal item`).
- A builder that must depart from one asks first.
- The acceptance checker grades every `D-n` on the goal: verified means the code, or its behaviour, is
  as decided.
