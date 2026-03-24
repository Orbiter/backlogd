"""Shared ticket dataclasses and error types."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class TicketValidationError(ValueError):
    """Raised when a ticket cannot be parsed or validated."""


@dataclass(slots=True)
class TicketDocument:
    """Structured ticket document."""

    path: Path | None
    metadata: dict[str, object]
    body: str
    revision: str | None = None
