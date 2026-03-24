"""Guardrail escalation payloads and gate-ticket creation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backlogd.tickets import TicketDocument, TicketStore


@dataclass(slots=True)
class EscalationRequest:
    """A blocked operation that requires moderation."""

    ticket_id: str
    title: str
    operation: str
    reason: str
    requested_by: str
    command: str | None = None
    run_id: str | None = None
    source_ticket_id: str | None = None
    source_ticket_path: str | None = None


def escalation_to_gate_ticket(
    request: EscalationRequest, gate_root: str | Path
) -> TicketDocument:
    """Materialize a blocked operation as a gate ticket."""
    store = TicketStore(stage_root=Path(gate_root))
    body = (
        f"# {request.title}\n\n"
        "## Summary\n"
        f"Approval requested for operation `{request.operation}`.\n\n"
        "## Why\n"
        f"{request.reason}\n\n"
        "## Scope\n"
        f"- requested by: {request.requested_by}\n"
        f"- operation: {request.operation}\n"
    )
    if request.command:
        body += f"- command: `{request.command}`\n"
    if request.run_id:
        body += f"- run id: `{request.run_id}`\n"
    if request.source_ticket_id:
        body += f"- source ticket id: `{request.source_ticket_id}`\n"
    if request.source_ticket_path:
        body += f"- source ticket path: `{request.source_ticket_path}`\n"
    body += (
        "\n## Acceptance Criteria\n"
        "- A moderator can approve or reject the requested operation.\n\n"
        "## Definition Of Done\n"
        "- The gate ticket contains enough information for moderation.\n"
    )
    metadata = {
        "approval": request.operation,
        "requested-by": request.requested_by,
        "reason": request.reason,
    }
    if request.run_id:
        metadata["run-id"] = request.run_id
    if request.source_ticket_id:
        metadata["source-ticket-id"] = request.source_ticket_id
    if request.source_ticket_path:
        metadata["source-ticket-path"] = request.source_ticket_path
    return store.create_ticket(
        ticket_id=request.ticket_id,
        title=request.title,
        stage="gate",
        body=body,
        metadata=metadata,
    )
