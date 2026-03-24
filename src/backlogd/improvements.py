"""Self-generated improvement ticket helpers."""

from __future__ import annotations

from pathlib import Path

from backlogd.tickets import TicketDocument, TicketStore


IMPROVEMENT_CATEGORIES = {
    "clarification",
    "technical-debt",
    "structure",
    "dependency",
    "feature-idea",
}


def create_improvement_ticket(
    *,
    stage_root: str | Path,
    ticket_id: str,
    title: str,
    category: str,
    rationale: str,
    source_ticket_id: str | None = None,
) -> TicketDocument:
    """Create a self-generated improvement ticket with provenance."""
    if category not in IMPROVEMENT_CATEGORIES:
        raise ValueError(f"Unsupported improvement category: {category}")

    store = TicketStore(stage_root=Path(stage_root))
    body = (
        f"# {title}\n\n"
        "## Summary\n"
        f"Self-generated improvement ticket in category `{category}`.\n\n"
        "## Why\n"
        f"{rationale}\n\n"
        "## Scope\n"
        "- Review and refine the suggested improvement.\n\n"
        "## Acceptance Criteria\n"
        "- The improvement rationale is clear and actionable.\n\n"
        "## Definition Of Done\n"
        "- The ticket is either accepted into planned work or discarded deliberately.\n"
    )
    metadata = {
        "generated-by": "backlogd",
        "improvement-category": category,
        "provenance": "self-generated",
    }
    if source_ticket_id:
        metadata["source-ticket-id"] = source_ticket_id
    return store.create_ticket(
        ticket_id=ticket_id,
        title=title,
        stage="backlog",
        body=body,
        metadata=metadata,
    )


def improvement_generation_allowed(existing_generated_count: int, limit: int = 10) -> bool:
    """Basic safeguard against runaway generated-ticket growth."""
    return existing_generated_count < limit
