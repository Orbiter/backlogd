"""Structured application logging for backlogd."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from backlogd.event_store import append_jsonl_record, load_jsonl_records


@dataclass(slots=True)
class ApplicationEvent:
    """A persisted application log event."""

    timestamp: str
    event_type: str
    fields: dict[str, object]


def append_application_log(log_root: str | Path, event_type: str, **fields: object) -> None:
    """Append a structured JSONL application log event."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        **fields,
    }
    append_jsonl_record(Path(log_root) / "application.jsonl", entry, sort_keys=True)


def recent_application_events(log_root: str | Path, limit: int = 10) -> list[ApplicationEvent]:
    """Load recent application log events."""
    events: list[ApplicationEvent] = []
    for raw in load_jsonl_records(Path(log_root) / "application.jsonl"):
        events.append(
            ApplicationEvent(
                timestamp=str(raw.get("timestamp", "")),
                event_type=str(raw.get("event_type", "")),
                fields={key: value for key, value in raw.items() if key not in {"timestamp", "event_type"}},
            )
        )
    return list(reversed(events[-limit:]))
