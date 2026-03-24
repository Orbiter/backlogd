"""Backlog selection and sprint promotion rules."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backlogd.dashboard import TicketCard
from backlogd.tickets import is_blocked, load_ticket_file_relaxed, move_ticket_with_audit


@dataclass(slots=True)
class SprintCandidate:
    """A ranked candidate for sprint promotion."""

    card: TicketCard
    score: int
    rationale: str


def rank_backlog_candidates(cards: list[TicketCard]) -> list[SprintCandidate]:
    """Rank backlog tickets with architecture-first heuristics."""
    ranked: list[SprintCandidate] = []
    for card in cards:
        metadata = card.metadata or {}
        title = card.title.lower()
        ticket_type = metadata.get("type", "").lower()
        priority = metadata.get("priority", "").lower()
        score = 0
        reasons: list[str] = []

        if ticket_type == "architecture" or any(
            token in title
            for token in ("bootstrap", "config", "parser", "transition", "filesystem", "discovery")
        ):
            score += 50
            reasons.append("architecture-first")
        if priority == "high":
            score += 20
            reasons.append("high-priority")
        if card.blocked:
            score -= 100
            reasons.append("blocked")
        ranked.append(
            SprintCandidate(
                card=card,
                score=score,
                rationale=", ".join(reasons) or "default-order",
            )
        )

    return sorted(ranked, key=lambda item: (-item.score, item.card.filename.lower()))


def promote_backlog_to_sprint(
    backlog_cards: list[TicketCard],
    *,
    limit: int,
    project_path: str | Path,
    project_config: dict,
    audit_root: str | Path,
) -> list[SprintCandidate]:
    """Promote a subset of backlog tickets into sprint."""
    candidates = rank_backlog_candidates(backlog_cards)[:limit]
    for candidate in candidates:
        ticket, _ = load_ticket_file_relaxed(candidate.card.path, stage="backlog")
        if is_blocked(ticket):
            continue
        ticket.metadata["promotion-rationale"] = candidate.rationale
        move_ticket_with_audit(
            ticket,
            project_path=project_path,
            project_config=project_config,
            to_stage="sprint",
            audit_root=audit_root,
        )
    return candidates
