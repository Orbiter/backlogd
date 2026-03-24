"""Deterministic prompt assembly for autonomous agent runs."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from backlogd.agents import AgentRuntimeSettings, load_agent_runtime_settings
from backlogd.tickets import TicketDocument


SECTION_PATTERN = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
MAX_README_CHARS = 4000
STAGE_PRIORITY_POLICY = (
    "Work from sprint first, then backlog, and only refine drafts when both sprint and backlog are empty."
)


@dataclass(slots=True)
class AgentPromptPayload:
    """Structured and inspectable prompt inputs for one autonomous action."""

    action: str
    ticket_id: str
    ticket_title: str
    stage: str
    metadata: dict[str, object]
    summary: str
    acceptance_criteria: str
    definition_of_done: str
    ticket_body: str
    project_root: str
    workspace_readme_excerpt: str
    project_readme_excerpt: str
    moderation: dict[str, object]
    runtime_adapter: str
    runtime_model: str
    stage_priority_policy: str


def build_agent_prompt_payload(
    ticket: TicketDocument,
    *,
    project_root: str | Path,
    project_path: str | Path,
    project_config: dict,
    action: str = "solve",
    runtime: AgentRuntimeSettings | None = None,
) -> AgentPromptPayload:
    """Build a deterministic prompt payload from ticket and project state."""
    runtime_settings = runtime or load_agent_runtime_settings(project_config)
    metadata = dict(ticket.metadata)
    return AgentPromptPayload(
        action=action,
        ticket_id=str(metadata.get("id", "")),
        ticket_title=str(metadata.get("title", "")),
        stage=str(metadata.get("stage", "")),
        metadata=metadata,
        summary=_section_text(ticket.body, "Summary"),
        acceptance_criteria=_section_text(ticket.body, "Acceptance Criteria"),
        definition_of_done=_section_text(ticket.body, "Definition Of Done"),
        ticket_body=ticket.body,
        project_root=str(Path(project_root)),
        workspace_readme_excerpt=_readme_excerpt(Path(project_root) / "README.md"),
        project_readme_excerpt=_readme_excerpt(Path(project_path) / "README.md"),
        moderation=_stable_object(project_config.get("moderation", {})),
        runtime_adapter=runtime_settings.adapter,
        runtime_model=runtime_settings.backend.model,
        stage_priority_policy=STAGE_PRIORITY_POLICY,
    )


def render_agent_prompt(payload: AgentPromptPayload) -> str:
    """Render a shell-runner-ready prompt from structured payload."""
    lines = [
        f"Action: {payload.action}",
        f"Ticket: {payload.ticket_id} - {payload.ticket_title}",
        f"Current stage: {payload.stage}",
        f"Runtime adapter: {payload.runtime_adapter}",
        f"Runtime model: {payload.runtime_model}",
        "",
        "Stage priority policy:",
        payload.stage_priority_policy,
        "",
        "Moderation settings:",
        json.dumps(payload.moderation, indent=2, sort_keys=True),
        "",
        "Ticket summary:",
        payload.summary or "(missing)",
        "",
        "Acceptance criteria:",
        payload.acceptance_criteria or "(missing)",
        "",
        "Definition of done:",
        payload.definition_of_done or "(missing)",
        "",
        "Ticket body:",
        payload.ticket_body.strip(),
        "",
        "Repository README excerpt:",
        payload.workspace_readme_excerpt or "(missing)",
        "",
        "Project workspace README excerpt:",
        payload.project_readme_excerpt or "(missing)",
    ]
    return "\n".join(lines).strip()


def persist_agent_prompt_payload(
    state_root: str | Path,
    run_id: str,
    payload: AgentPromptPayload,
) -> Path:
    """Persist the structured prompt payload for later inspection."""
    prompts_root = Path(state_root) / "prompt-payloads"
    prompts_root.mkdir(parents=True, exist_ok=True)
    path = prompts_root / f"{run_id}.json"
    path.write_text(json.dumps(asdict(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_agent_prompt_payload(path: str | Path) -> AgentPromptPayload:
    """Load a previously persisted prompt payload."""
    return AgentPromptPayload(**json.loads(Path(path).read_text(encoding="utf-8")))


def _section_text(body: str, title: str) -> str:
    matches = list(SECTION_PATTERN.finditer(body))
    for index, match in enumerate(matches):
        if match.group(1).strip() != title:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        return body[start:end].strip()
    return ""


def _readme_excerpt(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")[:MAX_README_CHARS].strip()


def _stable_object(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}
