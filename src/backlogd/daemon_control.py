"""Durable operator control state for the autonomous daemon."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


DAEMON_CONTROL_STATES = {"running", "paused"}


@dataclass(slots=True)
class DaemonControlState:
    """Persisted operator control state for autonomous execution."""

    state: str
    updated_at: str
    reason: str = ""


class DaemonControlError(ValueError):
    """Raised when daemon control state would become invalid."""


class DaemonControlStore:
    """Filesystem-backed store for operator pause and resume actions."""

    def __init__(self, state_root: str | Path) -> None:
        self.state_root = Path(state_root)
        self.state_path = self.state_root / "daemon-control.json"

    def load(self) -> DaemonControlState:
        if not self.state_path.exists():
            return DaemonControlState(state="running", updated_at=_now_iso())
        return DaemonControlState(**json.loads(self.state_path.read_text(encoding="utf-8")))

    def set_state(self, state: str, *, reason: str = "") -> DaemonControlState:
        if state not in DAEMON_CONTROL_STATES:
            raise DaemonControlError(f"Unknown daemon control state: {state}")
        record = DaemonControlState(state=state, updated_at=_now_iso(), reason=reason)
        self.state_root.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(asdict(record), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return record


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
