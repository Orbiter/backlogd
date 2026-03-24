"""Ticket markdown parsing, serialization, and metadata validation."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from backlogd.classification import (
    normalize_labels,
    normalize_priority,
    normalize_severity,
    normalize_ticket_type,
)
from backlogd.ticket_models import TicketDocument, TicketValidationError


REQUIRED_FIELDS = ("id", "title", "stage", "status")
REQUIRED_BODY_SECTIONS = (
    "Summary",
    "Why",
    "Scope",
    "Acceptance Criteria",
    "Definition Of Done",
)
SLUG_PATTERN = re.compile(r"[^a-z0-9]+")
TICKET_ID_PATTERN = re.compile(r"^(\d+)")


def parse_ticket_text(text: str, path: Path | None = None) -> TicketDocument:
    """Parse a ticket from markdown text with YAML-like front matter."""
    metadata, body = _split_front_matter(text, path)
    _validate_ticket_metadata(metadata, path)
    return TicketDocument(
        path=path,
        metadata=metadata,
        body=body,
        revision=_ticket_revision(text),
    )


def parse_ticket_file(path: str | Path) -> TicketDocument:
    """Parse a ticket from a markdown file on disk."""
    ticket_path = Path(path)
    return parse_ticket_text(ticket_path.read_text(encoding="utf-8"), path=ticket_path)


def load_ticket_file_relaxed(path: str | Path, stage: str | None = None) -> tuple[TicketDocument, str | None]:
    """Load a ticket, falling back to legacy markdown-only files when needed."""
    ticket_path = Path(path)
    text = ticket_path.read_text(encoding="utf-8")
    try:
        return parse_ticket_text(text, path=ticket_path), None
    except TicketValidationError as exc:
        metadata = {
            "id": ticket_path.name.split("-", 1)[0],
            "title": _legacy_ticket_title(text, ticket_path),
            "stage": stage or ticket_path.parent.name,
            "status": "open",
            "legacy-format": "true",
        }
        return TicketDocument(
            path=ticket_path,
            metadata=metadata,
            body=text,
            revision=_ticket_revision(text),
        ), str(exc)


def serialize_ticket(ticket: TicketDocument) -> str:
    """Serialize a structured ticket back to markdown."""
    _validate_ticket_metadata(ticket.metadata, ticket.path)
    lines = ["---"]
    for key, value in ticket.metadata.items():
        if isinstance(value, list):
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {item}")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    lines.append(ticket.body.rstrip())
    lines.append("")
    return "\n".join(lines)


def slugify_ticket_title(title: str) -> str:
    """Convert a title into a stable filename slug."""
    normalized = SLUG_PATTERN.sub("-", title.strip().lower()).strip("-")
    return normalized or "ticket"


def ticket_filename(ticket_id: str, title: str) -> str:
    """Build the canonical filename for a ticket."""
    return f"{ticket_id}-{slugify_ticket_title(title)}.md"


def next_ticket_id(project_path: str | Path, project_config: dict) -> str:
    """Return the next top-level numeric ticket ID for a project."""
    project_root = Path(project_path)
    stage_mappings = project_config.get("stage-mappings", {})
    stage_names = set(stage_mappings.values()) if isinstance(stage_mappings, dict) else set()
    if not stage_names:
        stage_names = {
            "drafts",
            "backlog",
            "sprint",
            "gate",
            "ready",
            "done",
            "deployed",
            "discarded",
        }

    max_id = 0
    width = 3
    for stage_name in stage_names:
        stage_dir = project_root / stage_name
        if not stage_dir.exists():
            continue
        for path in stage_dir.glob("*.md"):
            match = TICKET_ID_PATTERN.match(path.stem)
            if not match:
                continue
            digits = match.group(1)
            max_id = max(max_id, int(digits))
            width = max(width, len(digits))

    return f"{max_id + 1:0{width}d}"


def draft_title_from_requirement(requirement: str) -> str:
    """Generate a simple title from a one-line draft requirement."""
    text = requirement.strip()
    if not text:
        raise TicketValidationError("Draft requirement must not be empty")

    words = re.findall(r"[A-Za-z0-9']+", text)
    if not words:
        raise TicketValidationError("Draft requirement must include letters or numbers")
    return " ".join(words[:8]).title()


def format_ticket_error(path: Path | None, message: str) -> str:
    """Render a path-aware validation error message."""
    if path is None:
        return message
    return f"{path}: {message}"


def ticket_revision(text: str) -> str:
    """Hash ticket text for stale-write detection."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _split_front_matter(text: str, path: Path | None) -> tuple[dict[str, object], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise TicketValidationError(format_ticket_error(path, "Missing YAML front matter"))

    metadata_lines: list[str] = []
    body_start = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            body_start = index + 1
            break
        metadata_lines.append(lines[index])

    if body_start is None:
        raise TicketValidationError(format_ticket_error(path, "Unterminated YAML front matter"))

    metadata = _parse_front_matter_lines(metadata_lines, path)
    body = "\n".join(lines[body_start:]).lstrip("\n")
    return metadata, body


def _parse_front_matter_lines(lines: list[str], path: Path | None) -> dict[str, object]:
    metadata: dict[str, object] = {}
    current_list_key: str | None = None

    for line in lines:
        if not line.strip():
            continue
        if line.startswith("  - "):
            if current_list_key is None:
                raise TicketValidationError(format_ticket_error(path, "List item without a parent key"))
            values = metadata.setdefault(current_list_key, [])
            if not isinstance(values, list):
                raise TicketValidationError(
                    format_ticket_error(path, f"Key '{current_list_key}' cannot mix scalar and list values")
                )
            values.append(line[4:].strip())
            continue
        if ":" not in line:
            raise TicketValidationError(format_ticket_error(path, f"Invalid metadata line: {line}"))

        key, raw_value = line.split(":", 1)
        key = key.strip()
        value = raw_value.strip()
        if not key:
            raise TicketValidationError(format_ticket_error(path, "Metadata key cannot be empty"))
        if not value:
            metadata[key] = []
            current_list_key = key
            continue

        metadata[key] = value
        current_list_key = None

    return metadata


def _validate_ticket_metadata(metadata: dict[str, object], path: Path | None) -> None:
    for field in REQUIRED_FIELDS:
        value = metadata.get(field)
        if not isinstance(value, str) or not value.strip():
            raise TicketValidationError(format_ticket_error(path, f"Missing required string field: {field}"))

    _normalize_classification_fields(metadata, path)


def _legacy_ticket_title(text: str, path: Path) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def _ticket_revision(text: str) -> str:
    return ticket_revision(text)


def _normalize_classification_fields(metadata: dict[str, object], path: Path | None) -> None:
    priority = metadata.get("priority")
    if priority is not None:
        normalized_priority = normalize_priority(str(priority))
        if normalized_priority is None:
            raise TicketValidationError(format_ticket_error(path, f"Unsupported priority: {priority}"))
        metadata["priority"] = normalized_priority

    ticket_type = metadata.get("type")
    if ticket_type is not None:
        normalized_type = normalize_ticket_type(str(ticket_type))
        if normalized_type is None:
            raise TicketValidationError(format_ticket_error(path, f"Unsupported ticket type: {ticket_type}"))
        metadata["type"] = normalized_type

    severity = metadata.get("severity")
    if severity is not None:
        normalized_severity = normalize_severity(str(severity))
        if normalized_severity is None:
            raise TicketValidationError(format_ticket_error(path, f"Unsupported severity: {severity}"))
        metadata["severity"] = normalized_severity

    labels = metadata.get("labels")
    if labels is not None:
        metadata["labels"] = normalize_labels(labels)
