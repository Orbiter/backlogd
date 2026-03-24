"""Filesystem-backed audit logging for backlogd."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from backlogd.event_store import append_jsonl_record, load_jsonl_records


@dataclass(slots=True)
class AuditEvent:
    """A persisted audit event."""

    timestamp: str
    event_type: str
    ticket_path: str
    detail: str


def append_audit_event(audit_root: str | Path, event_type: str, ticket_path: str | Path, detail: str) -> None:
    """Append a JSONL audit event."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "ticket_path": str(ticket_path),
        "detail": detail,
    }
    append_jsonl_record(Path(audit_root) / "events.jsonl", entry)


def recent_audit_events(audit_root: str | Path, ticket_path: str | Path | None = None, limit: int = 10) -> list[AuditEvent]:
    """Load recent audit events, optionally filtered by ticket path."""
    target = str(ticket_path) if ticket_path is not None else None
    events: list[AuditEvent] = []
    for raw in load_jsonl_records(Path(audit_root) / "events.jsonl"):
        if target is not None and raw.get("ticket_path") != target:
            continue
        events.append(
            AuditEvent(
                timestamp=raw["timestamp"],
                event_type=raw["event_type"],
                ticket_path=raw["ticket_path"],
                detail=raw["detail"],
            )
        )
    return list(reversed(events[-limit:]))
