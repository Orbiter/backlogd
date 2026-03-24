"""Durable work-request queue for operator-triggered autonomous actions."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


ACTIVE_WORK_REQUEST_STATES = {"queued", "dispatched"}
TERMINAL_WORK_REQUEST_STATES = {"completed", "cancelled", "failed"}
WORK_REQUEST_STATES = ACTIVE_WORK_REQUEST_STATES | TERMINAL_WORK_REQUEST_STATES


@dataclass(slots=True)
class WorkRequest:
    """One durable operator intent for autonomous work."""

    request_id: str
    ticket_id: str
    ticket_path: str
    stage: str
    action: str
    state: str
    requested_at: str
    updated_at: str


class WorkRequestError(ValueError):
    """Raised when a work request would violate queue rules."""


class WorkRequestStore:
    """Filesystem-backed queue for durable solve/refine/etc. requests."""

    def __init__(self, state_root: str | Path) -> None:
        self.state_root = Path(state_root)
        self.state_path = self.state_root / "work-requests.json"

    def enqueue(
        self,
        *,
        request_id: str,
        ticket_id: str,
        ticket_path: str,
        stage: str,
        action: str,
    ) -> WorkRequest:
        records = self._load()
        existing = self.active_request(ticket_id, action, records=records)
        if existing is not None:
            raise WorkRequestError(
                f"Ticket {ticket_id} already has an active {action} request ({existing.request_id})"
            )

        timestamp = _now_iso()
        record = WorkRequest(
            request_id=request_id,
            ticket_id=ticket_id,
            ticket_path=ticket_path,
            stage=stage,
            action=action,
            state="queued",
            requested_at=timestamp,
            updated_at=timestamp,
        )
        records.append(record)
        self._save(records)
        return record

    def active_request(
        self,
        ticket_id: str,
        action: str,
        *,
        records: list[WorkRequest] | None = None,
    ) -> WorkRequest | None:
        haystack = records if records is not None else self._load()
        for record in reversed(haystack):
            if (
                record.ticket_id == ticket_id
                and record.action == action
                and record.state in ACTIVE_WORK_REQUEST_STATES
            ):
                return record
        return None

    def list_requests(self) -> list[WorkRequest]:
        return self._load()

    def _load(self) -> list[WorkRequest]:
        if not self.state_path.exists():
            return []
        raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        return [WorkRequest(**item) for item in raw]

    def _save(self, records: list[WorkRequest]) -> None:
        self.state_root.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps([asdict(record) for record in records], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def state_root_for_project(project_path: str | Path) -> Path:
    """Return the shared hidden state directory for one managed project."""
    return Path(project_path) / ".state"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
