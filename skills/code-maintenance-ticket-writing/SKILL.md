---
name: code-maintenance-ticket-writing
description: Use when asked to review this backlogd codebase for maintainability, cleanup, encapsulation, isolation, moderation enforcement, comments, testing structure, and other careful code-quality improvements, then write detailed filesystem-backed draft tickets under projects/<project>/drafts without changing product functionality.
metadata:
  short-description: Write backlogd maintenance tickets
---

# Code Maintenance Ticket Writing

Use this skill when the user wants:

- a code-quality review of this backlogd repository
- cleanup and maintainability tickets
- encapsulation and module-boundary tickets
- isolation and safety-hardening tickets
- moderation-enforcement cleanup tickets
- comment and docstring improvement tickets
- careful refactoring tickets that preserve behavior

Do not use this skill for planning new product capabilities or new backend features.

## Purpose

Inspect the current implementation and turn maintainability findings into concrete draft tickets under `projects/<project>/drafts/`.

The output should be real ticket files, not just observations.

## Read First

Before writing tickets, inspect:

1. root `README.md`
2. `projects/<project>/README.md`
3. current `projects/<project>/drafts/`
4. existing ready/sprint/backlog tickets to match ticket style
5. the implementation modules in `src/`
6. the current tests

Focus on the actual code structure before proposing cleanup work.

## What To Look For

- oversized modules
- mixed responsibilities
- repeated logic
- weak encapsulation
- weak isolation between parsing, storage, routing, and workflow logic
- broad exception handling
- duplicated file or JSONL I/O patterns
- weak moderation or permission enforcement at write boundaries
- missing comments on subtle safety or atomicity invariants
- large tests that should be segmented or supported by fixture helpers

Prefer findings grounded in the current code, not generic best-practice lists.

## Ticket Writing Rules

Each new draft ticket should usually include:

- title
- `## Summary`
- `## Why`
- `## Scope`
- `## Acceptance Criteria`
- `## Definition Of Done`
- `## Notes` when useful

Write narrow, behavior-conserving tickets.

Prefer one focused concern per ticket:

- one route-decomposition ticket
- one ticket-module split ticket
- one logging utility extraction ticket
- one moderation-guard ticket

Do not collapse many unrelated refactors into one umbrella file.

## Constraints

- Preserve current functionality by default.
- Prefer low-risk refactors over rewrites.
- Keep cleanup tickets separate from feature tickets.
- Keep the repository’s filesystem-backed workflow model intact.
- Use numerated filenames that continue the project’s numbering.
- Write the tickets directly into `projects/<project>/drafts/`.

## Good Habits

- Reference specific files and modules when describing the problem.
- Describe why the cleanup reduces risk or improves reviewability.
- Make safety-sensitive refactors explicit.
- Avoid “modernize everything” language.
- Avoid tickets that would silently change product behavior.
- If the user asks for many tickets, create many separate files.

## Final Check

Before finishing:

1. confirm the files were written under the correct `drafts/` directory
2. verify numbering and filenames are coherent
3. spot-check a few tickets for scope and safety
4. summarize the maintenance themes written
