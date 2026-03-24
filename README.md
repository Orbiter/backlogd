# backlogd

backlogd combines agentic coding with standard software engineering principles, we call this "Continuous Task Evolution"

backlogd maintains a set of projects and for each project a backlog of tasks.
backlogd works through all tasks and, if required/wanted, extends the task continuously:
tasks are not static — they can be refined, split, or extended as new insights emerge during execution.

The system can also introduce its own tasks, for example:
- to clarify specifications
- to reduce technical debt
- to improve structure or dependencies
- to suggest useful new features

A developer stays in control by taking the role of:
- moderator (approving and shaping tasks)
- product owner (guiding priorities and direction)

backlogd does not replace coding agents.
It coordinates them within a structured, evolving workflow.

For simplicity, backlogd comes with its own coding agent "opx"
but it can instead use any other agent through a plug-in system.

## Implementation Bootstrap

The repository is being bootstrapped as a Flask application with a conventional `src/` layout.
It is also being developed in a bootstrap manner through repeated autonomous work cycles driven by a single standing prompt:

`Use the workflow from skills/backlogd-autopilot/SKILL.md and keep looping. Always solve actionable sprint tickets first. Only promote from backlog if sprint is empty, and only process drafts if both sprint and backlog are empty. Do not count draft promotion as completion while executable backlog work remains.`

Current code layout:

```text
pyproject.toml
src/
  backlogd/
    web/
      static/
      templates/
tests/
  fixtures/
projects/
  backlogd/
    config.json
    drafts/
    backlog/
    sprint/
    ready/
```

This keeps the runtime application code separate from the filesystem-backed project-management data.

The current bootstrap server entrypoint is:

```bash
PYTHONPATH=src python -m backlogd.web
```

At startup, the app reads the project config path from `BACKLOGD_PROJECT_CONFIG`.
If that environment variable is not set, it defaults to `projects/backlogd/config.json`.
The managed project root is then loaded from the `project-root` field inside that JSON file.

## Run The Web App

The user dashboard is the root route of the Flask app:

- `http://127.0.0.1:5001/` shows the dashboard from the same machine
- `http://127.0.0.1:5001/board` shows the kanban board from the same machine
- the development server binds to `0.0.0.0` by default so port-forwarding and remote access work without extra flags

From the repository root, install dependencies and start the server like this:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
PYTHONPATH=src python -m backlogd.web
```

The default project config already points at this repository:

- `BACKLOGD_PROJECT_CONFIG=projects/backlogd/config.json`

That variable is optional for local development because the app uses the same file by default.

Optional environment overrides:

```bash
BACKLOGD_HOST=0.0.0.0
BACKLOGD_PORT=5001
BACKLOGD_DEBUG=1
```

Example:

```bash
BACKLOGD_DEBUG=1 PYTHONPATH=src python -m backlogd.web
```

## Local Runbook

Typical local tasks:

1. Create and activate a virtual environment.
2. Install the package in editable mode.
3. Run the Flask app against either the bootstrap project or the demo fixture.
4. Run the automated test suite after changes.

Bootstrap project:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
PYTHONPATH=src python3 -m backlogd.web
```

Demo fixture project:

```bash
BACKLOGD_PROJECT_CONFIG=tests/fixtures/demo-project/config.json \
PYTHONPATH=src python3 -m backlogd.web
```

Automated test command:

```bash
PYTHONPATH=src python3 -m unittest tests.test_app
```

Basic troubleshooting:

- if routes fail to load project data, confirm `BACKLOGD_PROJECT_CONFIG` points to a real `config.json`
- if the board looks empty, inspect the mapped stage folders referenced by that config
- if ticket edits fail, check for stale revisions or invalid metadata values in the ticket front matter
- if the UI surfaces a `legacy` ticket issue, add front matter with `id`, `title`, `stage`, and `status`, then keep the markdown body and add the standard execution sections
- if the UI surfaces an `incomplete` ticket issue, fill the missing required metadata first and then confirm the execution sections are still present
- if the UI surfaces a `malformed` ticket issue, repair the front matter into strict `key: value` lines before retrying
- if logs are needed, inspect `projects/backlogd/.audit/events.jsonl` and `projects/backlogd/.audit/application.jsonl`

## Ticket Normalization

backlogd treats an executable ticket as a markdown file with:

- YAML front matter containing `id`, `title`, `stage`, and `status`
- a markdown body that includes `Summary`, `Why`, `Scope`, `Acceptance Criteria`, and `Definition Of Done`

Normalization path for older loose notes:

1. Keep the existing markdown content that still describes the work accurately.
2. Add YAML front matter with `id`, `title`, `stage`, and `status`.
3. Add or rename sections so the body has `Summary`, `Why`, `Scope`, `Acceptance Criteria`, and `Definition Of Done`.
4. Save the normalized file into the correct stage directory.
5. Reload the board or ticket detail view and confirm backlogd no longer reports a ticket issue.

Readable but non-executable notes may still appear as `legacy`, `incomplete`, or `malformed` in the UI. backlogd does not relax path or metadata safety checks in order to make those notes executable automatically.

## Testing Strategy

The project currently uses the Python standard library `unittest` stack and keeps the test strategy intentionally close to the filesystem-backed workflow model.

Testing layers:

- unit tests for parsing, normalization, stage rules, permissions, planning, and helper modules
- integration-style filesystem tests that create temporary project folders and ticket files
- Flask route tests that exercise the HTML views and write actions through the test client
- fixture-oriented test data under `tests/fixtures/` for reusable project and ticket scenarios as that area grows

The current suite lives in `tests/test_app.py` and validates both domain logic and route behavior against temporary on-disk projects rather than mock-only flows.

Run the suite from the repository root:

```bash
PYTHONPATH=src python3 -m unittest tests.test_app
```

When adding work, prefer keeping tests close to the workflow slice being changed:

- parser and metadata changes should add unit coverage
- filesystem moves, saves, and transitions should add temporary-project integration coverage
- UI route or template changes should add Flask client assertions
- malformed config and malformed ticket cases should be covered explicitly, not left as incidental behavior

## Security Notes

The current security model is intentionally narrow and explicit:

- mapped stage folders must remain inside the configured project management directory
- ticket filenames resolved from routes must stay within their mapped stage folder and must refer to markdown files
- rendered markdown is escaped before HTML output, so ticket content is shown as inert text rather than active browser content

Current explicit deferrals:

- CSRF protection is not implemented yet
- authentication and multi-user authorization are not implemented yet
- broader write-operation hardening beyond local filesystem scope is not implemented yet

## Observability

The application now keeps two local JSONL event streams under the project audit/log area:

- `events.jsonl` for ticket-level audit events such as saves and moves
- `application.jsonl` for request-level and server-side operational events

Current application log coverage includes:

- HTTP request path, method, status code, and duration
- ticket edit and move operations
- sprint-promotion and done-deploy actions
- ticket validation errors surfaced through the web layer

## Minimum Viable Workflow Slice

The current MVP slice for backlogd is the smallest end-to-end proof that the filesystem-backed workflow works in a real Flask application.

Included in the MVP:

- one managed project loaded from `projects/<name>/config.json`
- stage-backed ticket visibility for `backlog`, `sprint`, `gate`, `ready`, `done`, and `deployed`
- dashboard, board, settings, ready, gate, done, and ticket-detail routes
- ticket parsing, edit, move, save, rename, and stage-transition behavior
- backlog-to-sprint promotion and ready-to-done acceptance flow
- invalid-ticket surfacing, dependency/blocker surfacing, audit logging, and request logging

Explicitly outside the MVP:

- authenticated multi-user operation
- CSRF protection
- background daemons or fully automatic unattended scheduling
- advanced plugin execution beyond the current local boundary interfaces

This MVP is narrow enough to run locally, demonstrate the workflow, and serve as the base for later HUD/frontend and automation work.

## Delivery Roadmap

The current delivery phases, aligned to the repository state, are:

Phase 1: foundations

- project discovery, config loading, ticket parsing, validation, naming, stage moves, permissions, and safety boundaries
- filesystem-backed audit logging and application logging
- test harness and local runbook

Phase 2: workflow UI

- dashboard, board, settings, ticket detail, gate, ready, and done views
- sprint promotion, ready acceptance, deployment batching, and invalid-ticket surfacing
- shared layout and navigation foundation

Phase 3: demoability and operator confidence

- committed demo fixture project
- clearer metrics, dependency visibility, blocked work handling, and troubleshooting documentation

Phase 4: next implementation focus

- HUD-style frontend redesign from the newer `drafts` tickets
- activity feed and operator log presentation in the UI
- broader automation and moderation flows once the current UI direction is stabilized

This ordering keeps structural and operational work ahead of visual polish so later feature work does not accumulate avoidable technical debt.

## Project Management

backlogd comes with a very simple issue tracker that has it's own management zone for each project.
Issues are simply markdown files within the file system and they are stored in folders that represent development stages in a kanban-board style.
Each managed project gets its own folder under `projects/`.

## Project Folder Structure

The folder under `projects/<project-name>/` is the management zone of a project.
This folder contains the ticket stages, the project configuration, and later other project-management artifacts.

Example:

```text
projects/
  backlogd/
    config.json
    drafts/
    backlog/
    sprint/
    gate/
    ready/
    done/
    deployed/
    discarded/
```

The project folder is not necessarily the same as the actual source-code root of the software project.
This is important because backlogd may manage:

- itself
- another repository
- a project whose management files live in a separate location

For that reason, every project must contain a `config.json` file.

## Project Configuration

Every managed project needs a `config.json` file in its project folder.
This file defines where the actual code of the managed project lives and later also contains settings for moderation, auto-moderation, stage mapping, and related workflow behavior.

The configuration format is JSON.

The minimum bootstrap setting is:

```json
{
  "project-root": "/absolute/path/to/the/real/project/root"
}
```

`project-root` points to the actual code root of the project that backlogd should inspect and modify.

The broader bootstrap schema is:

```json
{
  "project-root": "/absolute/path/to/the/real/project/root",
  "stage-mappings": {
    "draft": "drafts",
    "backlog": "backlog",
    "sprint": "sprint",
    "gate": "gate",
    "ready": "ready",
    "done": "done",
    "deployed": "deployed",
    "discarded": "discarded"
  },
  "moderation": {
    "mode": "manual",
    "auto-promote-backlog-to-sprint": false,
    "auto-accept-ready": false,
    "auto-deploy-done": false
  },
  "autonomy": {
    "enabled": false,
    "loop-interval-seconds": 30,
    "default-agent": "opx",
    "concurrency": 1,
    "retry-limit": 1,
    "stale-claim-timeout-seconds": 900,
    "validation-commands": [
      "PYTHONPATH=src python3 -m unittest tests.test_app"
    ],
    "escalation-policy": {
      "on-timeout": true,
      "on-nonzero-exit": false
    }
  },
  "agent-runtime": {
    "adapter": "opx",
    "backend": {
      "host": "localhost",
      "port": 11434,
      "model": "qwen3.5:4b"
    }
  },
  "llm-functions": {
    "draft-assist": {
      "host": "localhost",
      "port": 11434,
      "model": "qwen3.5:4b"
    }
  }
}
```

Current field meanings:

- `project-root`: absolute path to the real code root that backlogd should inspect and modify
- `stage-mappings`: mapping from canonical backlogd stage names to actual folder names inside the project management folder
- `moderation.mode`: high-level moderation mode such as `manual` or a later autonomous mode
- `moderation.auto-promote-backlog-to-sprint`: whether backlogd may populate `sprint` automatically
- `moderation.auto-accept-ready`: whether backlogd may move accepted work beyond `ready`
- `moderation.auto-deploy-done`: whether backlogd may move `done` work into deployment automatically
- `autonomy.enabled`: whether unattended daemon-style work is enabled for the project
- `autonomy.loop-interval-seconds`: target scan interval for repeated autonomous loops
- `autonomy.default-agent`: default shell adapter name for autonomous execution
- `autonomy.concurrency`: maximum concurrent ticket executions for the first prototype
- `autonomy.retry-limit`: maximum retry attempts for one autonomous run before manual follow-up
- `autonomy.stale-claim-timeout-seconds`: how long a claim may sit before it is considered stale
- `autonomy.validation-commands`: repo-specific commands that autonomous verification should treat as the default validation list
- `autonomy.escalation-policy.on-timeout`: whether autonomous timeout should stop and request moderation
- `autonomy.escalation-policy.on-nonzero-exit`: whether a nonzero agent exit should escalate instead of staying in sprint
- `agent-runtime.adapter`: the shell adapter name to invoke from `agents/`
- `agent-runtime.backend.host`: backend hostname passed through to the adapter's required `-h` option
- `agent-runtime.backend.port`: backend port passed through to the adapter's required `-p` option
- `agent-runtime.backend.model`: model name passed through to the adapter's required `-m` option
- `llm-functions.<name>.host`: backend hostname for lightweight UI-assist calls such as `draft-assist`
- `llm-functions.<name>.port`: backend port for lightweight UI-assist calls
- `llm-functions.<name>.model`: model name for lightweight UI-assist calls

For the bootstrap project `projects/backlogd/`, the config points back to this repository root itself and uses direct stage-folder mappings:

```json
{
  "project-root": "/Users/admin/git/backlogd",
  "stage-mappings": {
    "draft": "drafts",
    "backlog": "backlog",
    "sprint": "sprint",
    "gate": "gate",
    "ready": "ready",
    "done": "done",
    "deployed": "deployed",
    "discarded": "discarded"
  },
  "moderation": {
    "mode": "manual",
    "auto-promote-backlog-to-sprint": false,
    "auto-accept-ready": false,
    "auto-deploy-done": false
  },
  "agent-runtime": {
    "adapter": "opx",
    "backend": {
      "host": "localhost",
      "port": 11434,
      "model": "qwen3.5:4b"
    }
  },
  "llm-functions": {
    "draft-assist": {
      "host": "localhost",
      "port": 11434,
      "model": "qwen3.5:4b"
    }
  }
}
```

This makes backlogd a self-hosting bootstrap project:
its management folder is `projects/backlogd/`, while its actual project root is the repository root.

Other projects may point somewhere else entirely.

For backlogd, some of those stages have special meaning:
- draft: a stage where tickets may be edited before they are well-formulated and ready to become a ticket in the backlog. Can be auto-edited by a LLM also.
- backlog: the stage where a moderator may manually pick tickets to be moved to the sprint stage; however, backlogd may be granted to do that itself.
- sprint: the stage where backlogd auto-picks tickets to be solved. A sprint is considered the set of all activities that are commited at once to production.
- gate: a stage where tickets are parked to get the approval for gated operations. A moderator must grant given operations so the work may go on.
- ready: the stage where solved sprint tickets are moved to. A moderator may test and accept those tickets or backlogd may be granted to do that itself.
- done: tickets from the ready stage which had been accepted by the moderator or granted the done status by backlogd.
- deployed: tickets from the done stage that had been transmitted to production i.e. by doing a commit. A commit may also be made automatically i.e. using a summary of all done-tickets.
- discarded: tickets that had been denied to be solved or are superfluous; they are just moved here and not considered any more.

All tickets may be stored in folders that are named exactly like the stage, but they may also be stored in folders named differently; they can be mapped to the stage names with special meaning. For this a mapping table exists in the project configuration file.

Ticket files may be moderated from the outside: you may create a daemon yourself that create/move/deletes tickets automatically; the tickets files are the ground truth of the software engineering process. No API is needed to apply an external steering; you can also use another coding agent for moderation.

## Ticket Format

Tickets are markdown files.
The canonical format is markdown with a YAML front matter block followed by conventional markdown sections.

Example:

```md
---
id: 003
title: Filesystem Project Discovery
stage: backlog
status: open
priority: high
type: feature
labels:
  - architecture
project: backlogd
---

# Filesystem Project Discovery

## Summary
Implement discovery of managed projects under the `projects/` directory.

## Why
The server needs to list available projects and load the ticket state from the filesystem.

## Scope
- Detect project directories.
- Detect presence or absence of project config.

## Acceptance Criteria
- The server can enumerate projects from disk.

## Definition Of Done
- The implementation is covered by automated tests where practical.

## Notes
Additional context, assumptions, and follow-up references.
```

Required front matter fields:

- `id`: stable ticket identifier
- `title`: human-readable ticket title
- `stage`: canonical current stage such as `draft`, `backlog`, `sprint`, or `ready`
- `status`: basic workflow state such as `open`, `blocked`, or `done`

Recommended front matter fields:

- `priority`: relative execution priority
- `type`: such as `feature`, `bug`, `chore`, `research`, or `architecture`
- `labels`: freeform labels for search and filtering
- `project`: owning project key
- `dependencies`: referenced ticket IDs that must be completed first
- `created-at`: creation timestamp
- `updated-at`: last update timestamp
- `assignee`: human or agent owner

Expected body sections:

- `Summary`
- `Why`
- `Scope`
- `Acceptance Criteria`
- `Definition Of Done`
- `Notes`

Automation rules:

- Front matter should stay machine-readable and compact.
- Unknown front matter fields should be preserved when tickets are rewritten.
- The body remains human-editable markdown.
- Stage folder location and the `stage` field should stay consistent.
- Ticket IDs must remain stable when a file moves between stage folders.

## Draft Refinement

Draft tickets are not backlog-ready just because they exist.
A draft is ready for promotion to `backlog` only when it has enough structure to be implemented or split safely.

Minimum promotion criteria:

- a stable ticket ID and title
- a clear `Summary`
- a concrete `Why`
- a bounded `Scope`
- explicit `Acceptance Criteria`
- explicit `Definition Of Done`

Refinement rules:

- preserve the core intent of the draft
- rewrite vague text so it matches the current repository and application structure
- split oversized drafts before promotion when a single implementation boundary is not clear
- keep numeric ordering when drafts are already numerated

The frontend should surface missing refinement sections so moderators or agents can see why a draft is not yet backlog-ready.

## Ticket File Naming

Ticket identity is based on the ticket ID, not on the title.

Filename convention:

```text
<ticket-id>-<slugified-title>.md
```

Example:

```text
001-flask-application-factory-entrypoint.md
```

Rules:

- The numeric or otherwise stable ticket ID comes first.
- The title part is a lowercase slug and is human-oriented.
- Stage moves must not change the ticket ID.
- A title rename may update the slug, but references must continue to use the stable ticket ID.
- Collision handling should prefer preserving the ID and disambiguating only the slug portion if needed.
- Existing numerated ticket files in this repository already follow the intended convention.

## Guardrail Moderation

Coding agents have guardrails that ensure safe operation on your computer. This is good but prevents automatic operation of such a software engineering process.
We don't want to remove guardrails completely so we shift moderation into a "gate" stage.
In case that a coding agent wants to get a process granted it might trigger a user interaction. That interaction is catched and the process is shifted to the
gate stage where the process to be granted can be moderated. If during moderation the activity is rejected, the ticket is moved to discarded.

Blocked-operation payload fields should include at least:

- stable ticket ID
- title
- requested operation name
- reason for escalation
- requesting actor
- optional command or operation detail when available

This payload should be representable as a gate-stage ticket without depending on a live API session.

## Product Owner Activity

The programmer becomes product owner. Features can be formulated initially inside the draft stage and can also be edited everywhere else.

## Agent Plugin Boundary

backlogd may use its own built-in coding agent or an external adapter.
The plugin boundary should support at least:

- a plugin name
- a ticket-sized task payload
- a structured result payload
- success or failure reporting
- indication that follow-up work is still required

The initial built-in implementation may be a stub adapter, but the workflow should not depend on a single hard-coded agent implementation.

## Shell Agent Adapter Contract

Local shell-based adapters live under `agents/` and are discovered by filename.
The current bundled adapters are `agents/opx.sh` and `agents/codex.sh`.
`opx.sh` remains the reference adapter for the baseline Ollama-style host/port/model flow.

Current shell-adapter contract:

- one adapter script per agent, ending in `.sh`
- adapter name derived from the script filename stem
- required runtime options: `-m` for model, `-h` for host, and `-p` for port
- the task prompt passed as the final argument
- the script may support additional flags, but the shared contract must remain compatible with the required options above

The current implementation exposes this contract in `src/backlogd/agents.py` through shell-adapter discovery and metadata rather than tying the workflow directly to one specific script.

## Continuous Task Evolution

Tasks are not fixed forever.
They may be refined, split, or extended while work is ongoing.

Minimum evolution rules:

- derived tickets must preserve traceability back to their source ticket
- child tickets should record the parent ticket ID
- parent tickets may record the IDs of created child tickets
- superseded or split work should stay explicit in metadata rather than being implied informally

This repository uses lightweight metadata links such as:

- `parent-id`
- `derived-from`
- `child-ids`
- `supersedes`

The goal is to support both human and agent-driven refinement without losing the history of how work evolved.

## Self-Generated Improvement Tickets

backlogd may introduce its own tickets, but this must be explicit and bounded.

Required provenance fields for generated tickets include:

- `generated-by`
- `improvement-category`
- `provenance`
- optional `source-ticket-id`

Initial supported categories:

- clarification
- technical-debt
- structure
- dependency
- feature-idea

Generated-ticket growth should be guarded by simple limits so the system does not flood the backlog with self-authored work.

## Ticket Classification

Supported priority levels:

- low
- medium
- high
- critical

Supported severity levels:

- minor
- major
- critical

Supported ticket types:

- feature
- bug
- chore
- research
- architecture

Recommended labels for consistent manual tagging:

- architecture
- automation
- dashboard
- documentation
- filesystem
- frontend
- kanban
- markdown
- moderation
- observability
- planning
- security
- testing
- tickets
- workflow

`labels` remain freeform, but backlogd normalizes them to lowercase and removes duplicates so filtering, reporting, and sprint selection stay consistent.
These fields are meant to stay simple enough for manual editing while still supporting search, reporting, and sprint selection.
