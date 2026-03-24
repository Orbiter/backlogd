---
name: autopilot
description: Use when asked to run backlogd in a unattended mode, meaning the agent should decide what to do next from the filesystem-backed kanban stages: execute one sprint ticket and move it to ready, or build sprint from backlog with architecture-first selection, or promote and rewrite draft tickets into backlog.
metadata:
  short-description: Simplified unattended backlogd workflow
---

# Backlogd Autopilot

Use this skill when the user wants the coding agent to behave like backlogd's current simplified autonomous workflow.

This skill describes what to do when left alone.
The filesystem tickets are the source of truth.

## Purpose

Run one autonomous work cycle against a backlogd-style project by inspecting the stage folders in this order:

1. `sprint`
2. `backlog`
3. `drafts`

This is "back to front" for actionable work: first finish active implementation work, then prepare the next sprint, then refine raw draft ideas only when nothing more mature exists.

For now, ignore advanced moderation flows such as `gate`, `done`, and `deployed` unless the user explicitly asks for them. The current simplified model ends a completed implementation step by moving the ticket to `ready`.

The important operational priority is strict:

1. Solve work already in `sprint`
2. If `sprint` is empty, promote a small architecture-first subset from `backlog` into `sprint` and then solve one of those sprint tickets
3. Only if both `sprint` and `backlog` are empty, refine tickets from `drafts` into `backlog`

Do not treat draft promotion by itself as the main outcome when there is still actionable work in `sprint` or `backlog`.

## Default Assumptions

- The project is filesystem-backed.
- Tickets are markdown files.
- Stage folders may be literal stage names, or may be mapped by project configuration if such a config exists.
- If no config exists yet, assume the stage folders are named directly after the stages.
- The agent should act conservatively and keep the ticket files aligned with the actual repo state.

## Core Loop

### 1. Inspect `sprint` first

If `sprint` contains tickets:

- Pick one ticket to work on.
- Prefer the most foundational or blocking ticket if that is clear.
- Otherwise prefer the oldest well-formed ticket.
- Read the ticket, inspect the repository, and implement the requested work.
- Update the ticket content if needed so it reflects what was actually done.
- If the ticket is too large, vague, or risky to complete as one unit, split it into smaller tickets before or during implementation.
- Keep the original ticket linked to the derived smaller tickets if the ticket format supports this.
- Complete one meaningful unit of work, not an arbitrary partial edit.
- When the ticket's acceptance criteria are met, move it from `sprint` to `ready`.
- Do not leave `sprint` to work on `backlog` or `drafts` while a solvable sprint ticket still exists.

### 2. If `sprint` is empty, build it from `backlog`

If `sprint` is empty and `backlog` contains tickets:

- Select a small coherent subset of backlog tickets for the next sprint.
- Choose architecture-first.
- Prefer tickets that reduce structural risk, unblock later work, establish core models, or prevent technical debt.
- Do not prioritize visible feature work ahead of missing foundations unless there is a strong reason in the ticket set.
- If a backlog ticket is too large, split it into smaller steps before sending work into `sprint`.
- When splitting, create implementation-sized tickets with clear scope and acceptance criteria.
- Move the chosen subset into `sprint`.
- After populating `sprint`, return to step 1 and execute one sprint ticket.
- Do not continue draining `backlog` while `sprint` is non-empty; solving sprint work comes first.

### 3. If `backlog` is empty, pull from `drafts`

If both `sprint` and `backlog` are empty and `drafts` contains tickets:

- Fetch the oldest draft tickets.
- Exception: if the draft tickets are numerated, follow the numeration order instead of timestamp order.
- Treat low numbers as earlier planning intent unless the ticket content clearly says otherwise.
- Rewrite draft tickets so they fit the current application structure and repository reality.
- Make the descriptions concrete and implementation-oriented.
- Add or normalize an acceptance criteria section.
- Add or normalize a definition-of-done section.
- Clarify missing assumptions where they can be inferred safely from the repo and README.
- If a draft is too broad, split it into multiple backlog-ready tickets.
- Move the refined tickets into `backlog`.
- After populating `backlog`, return to step 2.
- Do not process `drafts` merely to empty the folder while there is still actionable work in `backlog` or `sprint`.

## Ticket Selection Heuristics

When choosing what to do next, prefer work in this order:

1. Broken foundations, invalid structure, missing app skeleton, blocked data models
2. Workflow-critical infrastructure such as parsing, storage, routing, transitions, and validation
3. Safety and correctness work that prevents rework later
4. User-facing features such as dashboard screens and board affordances
5. Polish, convenience, and optional enhancements

Architecture-first means the agent should avoid implementing surface features on top of weak foundations. If a feature ticket depends on missing structure, create or prioritize the structural work first.

## Rewriting Draft Tickets

When converting a draft into a backlog-ready ticket:

- Keep the core intent of the draft.
- Remove vague language and replace it with repo-specific scope.
- Reference the actual application parts that will likely be touched.
- State why the work matters.
- Add concrete acceptance criteria.
- Add a definition-of-done checklist or section.
- Preserve ordering information from the original filename or title if it exists.

A backlog-ready ticket should usually contain:

- Title
- Summary
- Why
- Scope
- Acceptance Criteria
- Definition Of Done
- Notes or assumptions when needed

## Splitting Rules

Split a ticket when any of these are true:

- It mixes architecture work and feature work that should be sequenced separately.
- It spans multiple independent subsystems.
- It is too vague to complete safely in one pass.
- It has no clear acceptance boundary.
- It would likely produce a large unreviewable change.

When splitting:

- Keep child tickets small and executable.
- Prefer dependency-respecting order.
- Put enabling architecture tickets before dependent feature tickets.
- Preserve traceability back to the original ticket.

## Definition Of Done For A Sprint Ticket

Before moving a ticket from `sprint` to `ready`, the agent should ensure:

- The code or content change is actually implemented.
- The repository state matches the ticket description.
- Relevant tests were added or updated when practical.
- Relevant validation was run when practical.
- The ticket text reflects the resulting scope and outcome.
- Follow-up work was split into separate tickets instead of being hidden in unfinished code.

If the work cannot be completed safely:

- Do not force the ticket into `ready`.
- Rewrite or split the ticket so the next action is explicit.
- Keep the filesystem tickets consistent with the real state of the work.

If a ticket requires escalated or granted access and the operating instruction says to skip such work:

- Do not block the loop on that ticket.
- Move the ticket to `discarded`.
- Record briefly that the reason was required granted access.

## Operational Notes

- Work from the ticket files, not from an implicit private plan.
- Prefer updating tickets as part of the work, not after the fact.
- Do not wait for explicit moderation in this simplified mode.
- Stop after one completed autonomous cycle unless the user asks for repeated looping.
- A single autonomous cycle may include: planning sprint contents, rewriting drafts, splitting tickets, implementing one sprint ticket, and moving completed work to `ready`.
- In repeated-loop mode, the stopping condition must still respect stage priority: always exhaust actionable `sprint` work before returning to `backlog`, and exhaust actionable `backlog` work before touching `drafts`.
- Emptying `drafts` is not success if this was achieved by skipping available implementation work in `sprint` or `backlog`.
