"""Ticket classification helpers."""

from __future__ import annotations


PRIORITY_LEVELS = ("low", "medium", "high", "critical")
SEVERITY_LEVELS = ("minor", "major", "critical")
TICKET_TYPES = ("feature", "bug", "chore", "research", "architecture")
RECOMMENDED_LABELS = (
    "architecture",
    "automation",
    "dashboard",
    "documentation",
    "filesystem",
    "frontend",
    "kanban",
    "markdown",
    "moderation",
    "observability",
    "planning",
    "security",
    "testing",
    "tickets",
    "workflow",
)


def normalize_priority(value: str | None) -> str | None:
    """Normalize a priority string into the supported set."""
    if value is None:
        return None
    normalized = value.strip().lower()
    return normalized if normalized in PRIORITY_LEVELS else None


def normalize_ticket_type(value: str | None) -> str | None:
    """Normalize a ticket type string into the supported set."""
    if value is None:
        return None
    normalized = value.strip().lower()
    return normalized if normalized in TICKET_TYPES else None


def normalize_severity(value: str | None) -> str | None:
    """Normalize a severity string into the supported set."""
    if value is None:
        return None
    normalized = value.strip().lower()
    return normalized if normalized in SEVERITY_LEVELS else None


def normalize_labels(value: object) -> list[str]:
    """Normalize freeform labels into a stable deduplicated lowercase list."""
    if value is None:
        return []
    if isinstance(value, str):
        raw_items = value.split(",")
    elif isinstance(value, list):
        raw_items = [str(item) for item in value]
    else:
        raw_items = [str(value)]

    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        label = item.strip().lower()
        if not label or label in seen:
            continue
        normalized.append(label)
        seen.add(label)
    return normalized
