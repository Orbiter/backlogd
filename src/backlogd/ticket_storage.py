"""Filesystem-backed ticket persistence and stage/path helpers."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from backlogd.audit import append_audit_event
from backlogd.stages import validate_stage_transition
from backlogd.ticket_models import TicketDocument, TicketValidationError
from backlogd.ticket_parser import (
    format_ticket_error,
    serialize_ticket,
    ticket_filename,
    ticket_revision,
)
from backlogd.ticket_workflow import require_parent_ticket_id


@dataclass(slots=True)
class TicketStore:
    """Filesystem-backed ticket creation and save service."""

    stage_root: Path

    def create_ticket(
        self,
        *,
        ticket_id: str,
        title: str,
        stage: str,
        status: str = "open",
        body: str = "",
        metadata: dict[str, object] | None = None,
    ) -> TicketDocument:
        ticket_metadata: dict[str, object] = {
            "id": ticket_id,
            "title": title,
            "stage": stage,
            "status": status,
        }
        if metadata:
            ticket_metadata.update(metadata)

        filename = ticket_filename(ticket_id, title)
        ticket_path = self.stage_root / filename
        if ticket_path.exists():
            raise TicketValidationError(format_ticket_error(ticket_path, "Ticket file already exists"))

        ticket = TicketDocument(path=ticket_path, metadata=ticket_metadata, body=body)
        save_ticket(ticket)
        return ticket

    def save(self, ticket: TicketDocument) -> TicketDocument:
        return save_ticket(ticket)

    def split_ticket(
        self,
        parent: TicketDocument,
        *,
        children: list[dict[str, str]],
        stage: str | None = None,
    ) -> list[TicketDocument]:
        """Create child tickets derived from a parent ticket."""
        parent_id = require_parent_ticket_id(parent)
        child_docs: list[TicketDocument] = []
        next_index = 1
        for child in children:
            child_id = f"{parent_id}.{next_index}"
            child_docs.append(
                self.create_ticket(
                    ticket_id=child_id,
                    title=child["title"],
                    stage=stage or str(parent.metadata.get("stage", "backlog")),
                    body=child["body"],
                    metadata={
                        "parent-id": parent_id,
                        "derived-from": parent.path.name if parent.path else parent_id,
                    },
                )
            )
            next_index += 1
        parent.metadata["child-ids"] = [child.metadata["id"] for child in child_docs]
        return child_docs


def stage_directory(project_path: str | Path, project_config: dict, stage: str) -> Path:
    """Resolve a canonical stage to a filesystem directory inside the managed project root."""
    project_root = Path(project_path).resolve()
    stage_mappings = project_config.get("stage-mappings", {})
    folder_name = stage_mappings.get(stage, stage)
    if not isinstance(folder_name, str) or not folder_name:
        raise TicketValidationError(f"Missing stage mapping for stage: {stage}")
    candidate = (project_root / folder_name).resolve(strict=False)
    try:
        candidate.relative_to(project_root)
    except ValueError as exc:
        raise TicketValidationError(f"Unsafe stage mapping for stage: {stage}") from exc
    return candidate


def ticket_path_for_stage(
    project_path: str | Path,
    project_config: dict,
    stage: str,
    filename: str,
) -> Path:
    """Resolve a ticket path safely within its mapped stage directory."""
    ticket_name = Path(filename)
    if ticket_name.name != filename or ticket_name.suffix != ".md":
        raise TicketValidationError(f"Unsafe ticket filename: {filename}")

    stage_path = stage_directory(project_path, project_config, stage)
    candidate = (stage_path / ticket_name.name).resolve(strict=False)
    try:
        candidate.relative_to(stage_path)
    except ValueError as exc:
        raise TicketValidationError(f"Unsafe ticket path: {filename}") from exc
    return candidate


def save_ticket(ticket: TicketDocument) -> TicketDocument:
    """Atomically save a ticket to disk without silently overwriting a newer revision."""
    if ticket.path is None:
        raise TicketValidationError("Cannot save a ticket without a file path")

    ensure_ticket_not_stale(ticket)
    rendered = serialize_ticket(ticket)
    ticket.path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=ticket.path.parent,
        prefix=f".{ticket.path.stem}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        handle.write(rendered)
        temp_path = Path(handle.name)

    os.replace(temp_path, ticket.path)
    ticket.revision = ticket_revision(rendered)
    return ticket


def save_ticket_with_audit(ticket: TicketDocument, audit_root: str | Path, detail: str = "ticket saved") -> TicketDocument:
    """Save a ticket and append an audit event."""
    saved = save_ticket(ticket)
    append_audit_event(audit_root, "save", saved.path, detail)
    return saved


def move_ticket(
    ticket: TicketDocument,
    *,
    project_path: str | Path,
    project_config: dict,
    to_stage: str,
) -> TicketDocument:
    """Move a ticket to another stage folder after validating the transition."""
    current_stage = ticket.metadata.get("stage")
    if not isinstance(current_stage, str):
        raise TicketValidationError("Ticket is missing a valid current stage")

    allowed, error = validate_stage_transition(current_stage, to_stage, project_config)
    if not allowed:
        raise TicketValidationError(error or "Transition is not allowed")

    if ticket.path is None:
        raise TicketValidationError("Cannot move a ticket without a file path")

    destination_dir = stage_directory(project_path, project_config, to_stage)
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination_path = destination_dir / ticket.path.name
    if destination_path.exists():
        raise TicketValidationError(
            format_ticket_error(destination_path, "Destination ticket file already exists")
        )

    ticket.metadata["stage"] = to_stage
    save_ticket(ticket)
    os.replace(ticket.path, destination_path)
    ticket.path = destination_path
    return ticket


def move_ticket_with_audit(
    ticket: TicketDocument,
    *,
    project_path: str | Path,
    project_config: dict,
    to_stage: str,
    audit_root: str | Path,
) -> TicketDocument:
    """Move a ticket and append an audit event."""
    from_stage = ticket.metadata.get("stage", "")
    moved = move_ticket(
        ticket,
        project_path=project_path,
        project_config=project_config,
        to_stage=to_stage,
    )
    append_audit_event(
        audit_root,
        "move",
        moved.path,
        f"{from_stage} -> {to_stage}",
    )
    return moved


def rename_ticket_for_title(ticket: TicketDocument) -> TicketDocument:
    """Rename a ticket file to match the canonical title-based filename."""
    if ticket.path is None:
        raise TicketValidationError("Cannot rename a ticket without a file path")

    ticket_id = ticket.metadata.get("id")
    title = ticket.metadata.get("title")
    if not isinstance(ticket_id, str) or not isinstance(title, str):
        raise TicketValidationError("Ticket is missing id or title for rename")

    destination_path = ticket.path.with_name(ticket_filename(ticket_id, title))
    if destination_path == ticket.path:
        return ticket
    if destination_path.exists():
        raise TicketValidationError(
            format_ticket_error(destination_path, "Destination ticket file already exists")
        )

    ensure_ticket_not_stale(ticket)
    save_ticket(ticket)
    os.replace(ticket.path, destination_path)
    ticket.path = destination_path
    return ticket


def ensure_ticket_not_stale(ticket: TicketDocument) -> None:
    """Fail if the on-disk ticket changed since it was loaded."""
    if ticket.path is None or ticket.revision is None:
        return
    if not ticket.path.exists():
        raise TicketValidationError("Ticket file no longer exists")
    current = ticket_revision(ticket.path.read_text(encoding="utf-8"))
    if current != ticket.revision:
        raise TicketValidationError(
            format_ticket_error(ticket.path, "Ticket has changed on disk; reload before saving")
        )
