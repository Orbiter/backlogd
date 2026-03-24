"""Durable execution-state primitives for autonomous backlog work."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import tempfile


ACTIVE_EXECUTION_STATES = {"queued", "running", "blocked", "awaiting-moderation"}
TERMINAL_EXECUTION_STATES = {"failed", "completed"}
EXECUTION_STATES = ACTIVE_EXECUTION_STATES | TERMINAL_EXECUTION_STATES
VALID_EXECUTION_TRANSITIONS = {
    "queued": {"queued", "running", "blocked", "awaiting-moderation", "failed", "completed"},
    "running": {"running", "blocked", "awaiting-moderation", "failed", "completed"},
    "blocked": {"blocked", "queued", "running", "awaiting-moderation", "failed", "completed"},
    "awaiting-moderation": {"awaiting-moderation", "queued", "failed", "completed"},
    "failed": set(),
    "completed": set(),
}


@dataclass(slots=True)
class ExecutionRecord:
    """One persisted execution attempt for a ticket."""

    run_id: str
    ticket_id: str
    ticket_path: str
    state: str
    claimed_at: str
    updated_at: str
    summary: str = ""


class ExecutionStateError(ValueError):
    """Raised when durable execution state would become inconsistent."""


class ExecutionStateStore:
    """Filesystem-backed store for ticket execution state.

    The store intentionally keeps one append-style history file of run records rather than
    mutating separate per-ticket lock files. Active-claim checks therefore derive from the
    latest record for a ticket whose state is still considered active.
    """

    def __init__(self, state_root: str | Path) -> None:
        self.state_root = Path(state_root)
        self.state_path = self.state_root / "execution-state.json"

    def claim_ticket(self, *, run_id: str, ticket_id: str, ticket_path: str) -> ExecutionRecord:
        """Claim a ticket for execution if no active claim exists yet."""
        records = self._load()
        existing = self.active_claim_for_ticket(ticket_id, records=records)
        if existing is not None:
            raise ExecutionStateError(f"Ticket {ticket_id} is already claimed by run {existing.run_id}")

        timestamp = _now_iso()
        record = ExecutionRecord(
            run_id=run_id,
            ticket_id=ticket_id,
            ticket_path=ticket_path,
            state="queued",
            claimed_at=timestamp,
            updated_at=timestamp,
        )
        records.append(record)
        self._save(records)
        return record

    def update_state(self, run_id: str, state: str, *, summary: str = "") -> ExecutionRecord:
        """Update a persisted execution run to a new state."""
        if state not in EXECUTION_STATES:
            raise ExecutionStateError(f"Unknown execution state: {state}")

        records = self._load()
        for index, record in enumerate(records):
            if record.run_id != run_id:
                continue
            allowed_states = VALID_EXECUTION_TRANSITIONS.get(record.state, set())
            # Terminal states are intentionally one-way so a retry must create a new run id
            # instead of silently reviving an old execution record.
            if state not in allowed_states:
                raise ExecutionStateError(f"Invalid transition for run {run_id}: {record.state} -> {state}")
            updated = ExecutionRecord(
                run_id=record.run_id,
                ticket_id=record.ticket_id,
                ticket_path=record.ticket_path,
                state=state,
                claimed_at=record.claimed_at,
                updated_at=_now_iso(),
                summary=summary or record.summary,
            )
            records[index] = updated
            self._save(records)
            return updated

        raise ExecutionStateError(f"Unknown run id: {run_id}")

    def list_records(self) -> list[ExecutionRecord]:
        """Return all persisted execution records."""
        return self._load()

    def active_claim_for_ticket(
        self,
        ticket_id: str,
        *,
        records: list[ExecutionRecord] | None = None,
    ) -> ExecutionRecord | None:
        """Return the newest active claim for a ticket when one exists."""
        haystack = records if records is not None else self._load()
        for record in reversed(haystack):
            if record.ticket_id == ticket_id and record.state in ACTIVE_EXECUTION_STATES:
                return record
        return None

    def _load(self) -> list[ExecutionRecord]:
        if not self.state_path.exists():
            return []
        raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        return [ExecutionRecord(**item) for item in raw]

    def _save(self, records: list[ExecutionRecord]) -> None:
        self.state_root.mkdir(parents=True, exist_ok=True)
        rendered = json.dumps([asdict(record) for record in records], indent=2, sort_keys=True) + "\n"
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=self.state_root,
            prefix=".execution-state.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(rendered)
            temp_path = Path(handle.name)

        # Atomic replace keeps the execution ledger readable even if the process crashes
        # between serialization and the final state-file update.
        os.replace(temp_path, self.state_path)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
