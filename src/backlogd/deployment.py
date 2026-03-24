"""Deployment-stage batching for done tickets."""

from __future__ import annotations

from dataclasses import dataclass

from backlogd.dashboard import TicketCard
from backlogd.tickets import load_ticket_file_relaxed, move_ticket_with_audit


@dataclass(slots=True)
class DeploymentBatch:
    """A batch of done tickets prepared for deployment."""

    ticket_titles: list[str]
    summary: str


def build_deployment_batch(cards: list[TicketCard]) -> DeploymentBatch:
    """Build a simple deployment summary from done tickets."""
    titles = [card.title for card in cards]
    summary_lines = ["Deployment batch includes:"]
    for title in titles:
        summary_lines.append(f"- {title}")
    return DeploymentBatch(ticket_titles=titles, summary="\n".join(summary_lines))


def deploy_done_tickets(
    cards: list[TicketCard],
    *,
    project_path,
    project_config,
    audit_root,
) -> DeploymentBatch:
    """Move all provided done tickets to deployed and return the batch summary."""
    batch = build_deployment_batch(cards)
    for card in cards:
        ticket, _ = load_ticket_file_relaxed(card.path, stage="done")
        ticket.metadata["deployment-summary"] = batch.summary
        move_ticket_with_audit(
            ticket,
            project_path=project_path,
            project_config=project_config,
            to_stage="deployed",
            audit_root=audit_root,
        )
    return batch
