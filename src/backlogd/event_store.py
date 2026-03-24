"""Shared JSONL persistence helpers for append-only backlogd event streams."""

from __future__ import annotations

import json
from pathlib import Path


def append_jsonl_record(path: str | Path, payload: dict[str, object], *, sort_keys: bool = False) -> None:
    """Append one JSON record to a `.jsonl` file, creating parent directories as needed."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=sort_keys) + "\n")


def load_jsonl_records(path: str | Path) -> list[dict[str, object]]:
    """Load all non-empty JSON records from a `.jsonl` file."""
    source = Path(path)
    if not source.exists():
        return []

    records: list[dict[str, object]] = []
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        records.append(json.loads(line))
    return records
