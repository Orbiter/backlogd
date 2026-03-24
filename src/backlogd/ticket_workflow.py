"""Ticket workflow helpers that do not touch persistence directly."""

from __future__ import annotations

from backlogd.ticket_models import TicketDocument, TicketValidationError
from backlogd.ticket_parser import REQUIRED_BODY_SECTIONS


REFINEMENT_MARKER_TITLE = "Refinement Required"
REFINEMENT_MARKER_SENTENCE = (
    "This ticket must not be solved directly but must be refined with automatically generated refinement steps."
)


def ticket_sections(body: str) -> set[str]:
    """Extract second-level markdown section names from a ticket body."""
    sections: set[str] = set()
    for line in body.splitlines():
        if line.startswith("## "):
            sections.add(line[3:].strip())
    return sections


def draft_readiness_gaps(ticket: TicketDocument) -> list[str]:
    """Return missing required sections for promoting a draft to backlog."""
    sections = ticket_sections(ticket.body)
    return [section for section in REQUIRED_BODY_SECTIONS if section not in sections]


def derivation_links(ticket: TicketDocument) -> dict[str, object]:
    """Return derivation-related metadata for a ticket."""
    links: dict[str, object] = {}
    for key in ("parent-id", "derived-from", "child-ids", "supersedes"):
        if key in ticket.metadata:
            links[key] = ticket.metadata[key]
    return links


def dependency_ids(ticket: TicketDocument) -> list[str]:
    """Return normalized dependency ticket IDs."""
    raw = ticket.metadata.get("dependencies", [])
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    if isinstance(raw, str) and raw.strip():
        return [part.strip() for part in raw.split(",") if part.strip()]
    return []


def blocker_reason(ticket: TicketDocument) -> str | None:
    """Return the explicit blocker reason when present."""
    raw = ticket.metadata.get("blocked-by")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def is_blocked(ticket: TicketDocument) -> bool:
    """Check whether a ticket is blocked by dependencies or explicit blockers."""
    return bool(dependency_ids(ticket) or blocker_reason(ticket))


def refinement_required(ticket: TicketDocument) -> bool:
    """Return whether a ticket body already contains the refinement marker."""
    marker = ticket.metadata.get("refinement-required")
    if isinstance(marker, str) and marker.strip().lower() == "true":
        return True
    return REFINEMENT_MARKER_SENTENCE in ticket.body


def add_refinement_marker(ticket: TicketDocument) -> TicketDocument:
    """Append the canonical refinement marker section when it is not present yet."""
    already_required = refinement_required(ticket)
    ticket.metadata["refinement-required"] = "true"
    if already_required:
        return ticket

    body = ticket.body.rstrip()
    marker_block = "\n".join(
        [
            f"## {REFINEMENT_MARKER_TITLE}",
            REFINEMENT_MARKER_SENTENCE,
        ]
    )
    ticket.body = f"{body}\n\n{marker_block}\n" if body else f"{marker_block}\n"
    return ticket


def require_parent_ticket_id(ticket: TicketDocument) -> str:
    """Return the parent ticket id or fail if it is missing."""
    parent_id = str(ticket.metadata.get("id", "")).strip()
    if not parent_id:
        raise TicketValidationError("Parent ticket is missing an id")
    return parent_id
