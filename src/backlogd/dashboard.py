"""Dashboard summaries for filesystem-backed projects."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime, timezone

from backlogd.classification import normalize_labels, normalize_priority, normalize_severity, normalize_ticket_type
from backlogd.execution import ExecutionStateStore
from backlogd.project_discovery import ProjectRecord
from backlogd.ticket_issues import ticket_issue_category_for_error, ticket_issue_reason_for_error
from backlogd.tickets import TicketValidationError, load_ticket_file_relaxed, refinement_required
from backlogd.work_requests import WorkRequestStore, state_root_for_project


CANONICAL_STAGES = (
    "draft",
    "backlog",
    "sprint",
    "gate",
    "ready",
    "done",
    "deployed",
    "discarded",
)


@dataclass(slots=True)
class ProjectDashboardSummary:
    """Dashboard-facing summary for one project."""

    project: ProjectRecord
    stage_counts: dict[str, int]
    total_tickets: int
    alerts: list[str]
    invalid_ticket_count: int
    gate_count: int
    ready_count: int
    oldest_backlog_age_days: int | None


@dataclass(slots=True)
class DashboardMetrics:
    """Top-level dashboard metrics aggregated across projects."""

    project_count: int
    valid_project_count: int
    invalid_project_count: int
    total_ticket_count: int
    total_ready_count: int
    total_gate_count: int
    total_invalid_ticket_count: int


@dataclass(slots=True)
class TicketCard:
    """Minimal board card data."""

    filename: str
    title: str
    path: Path
    metadata: dict[str, object] | None = None
    blocked: bool = False
    blocker_reason: str | None = None
    invalid_reason: str | None = None
    invalid_category: str | None = None


@dataclass(slots=True)
class StageColumn:
    """A board column for one canonical stage."""

    stage: str
    tickets: list[TicketCard]


def build_project_dashboard_summary(project: ProjectRecord) -> ProjectDashboardSummary:
    """Build stage counts and alerts for a discovered project."""
    stage_counts = {stage: 0 for stage in CANONICAL_STAGES}
    alerts: list[str] = []

    if not project.is_valid:
        alerts.append(project.error or "Invalid project configuration")
        return ProjectDashboardSummary(
            project=project,
            stage_counts=stage_counts,
            total_tickets=0,
            alerts=alerts,
            invalid_ticket_count=0,
            gate_count=0,
            ready_count=0,
            oldest_backlog_age_days=None,
        )

    config = json.loads(project.config_path.read_text(encoding="utf-8"))
    mappings = config.get("stage-mappings", {})
    invalid_ticket_count = 0

    for stage in CANONICAL_STAGES:
        folder_name = mappings.get(stage, stage)
        if not isinstance(folder_name, str) or not folder_name:
            alerts.append(f"Missing stage mapping for {stage}")
            continue

        stage_path = project.management_path / folder_name
        if stage_path.exists():
            files = [item for item in stage_path.iterdir() if item.is_file() and item.suffix == ".md"]
            stage_counts[stage] = len(files)
            invalid_ticket_count += _invalid_ticket_count(files, stage)

    if stage_counts["sprint"] == 0 and stage_counts["backlog"] > 0:
        alerts.append("Sprint is empty while backlog contains work.")
    if stage_counts["ready"] > 0:
        alerts.append("Ready contains tickets awaiting acceptance.")
    if invalid_ticket_count > 0:
        alerts.append(f"{invalid_ticket_count} invalid or legacy ticket files need triage.")

    return ProjectDashboardSummary(
        project=project,
        stage_counts=stage_counts,
        total_tickets=sum(stage_counts.values()),
        alerts=alerts,
        invalid_ticket_count=invalid_ticket_count,
        gate_count=stage_counts["gate"],
        ready_count=stage_counts["ready"],
        oldest_backlog_age_days=_oldest_ticket_age_days(
            project.management_path / mappings.get("backlog", "backlog")
        ),
    )


def build_project_board(project: ProjectRecord) -> list[StageColumn]:
    """Build a board view from filesystem-backed stage folders."""
    if not project.is_valid:
        return [StageColumn(stage=stage, tickets=[]) for stage in CANONICAL_STAGES]

    config = json.loads(project.config_path.read_text(encoding="utf-8"))
    mappings = config.get("stage-mappings", {})
    columns: list[StageColumn] = []

    for stage in CANONICAL_STAGES:
        folder_name = mappings.get(stage, stage)
        stage_path = project.management_path / folder_name
        tickets: list[TicketCard] = []
        if stage_path.exists():
            for item in sorted(stage_path.iterdir(), key=lambda value: value.name):
                if item.is_file() and item.suffix == ".md":
                    metadata, invalid_reason = _ticket_metadata(item, stage)
                    issue_category, issue_reason = _ticket_issue(metadata, invalid_reason)
                    tickets.append(
                        TicketCard(
                            filename=item.name,
                            title=_ticket_title(item),
                            path=item,
                            metadata=_augment_ticket_card_metadata(project.management_path, metadata),
                            blocked=_ticket_blocked(item),
                            blocker_reason=_ticket_blocker_reason(item),
                            invalid_reason=issue_reason,
                            invalid_category=issue_category,
                        )
                    )
        columns.append(StageColumn(stage=stage, tickets=tickets))

    return columns


def filter_board_columns(
    columns: list[StageColumn], query: str = "", sort_mode: str = "latest"
) -> list[StageColumn]:
    """Filter and sort board columns for UI focus tools."""
    normalized_query = query.strip().lower()
    filtered_columns: list[StageColumn] = []

    for column in columns:
        tickets = column.tickets
        if normalized_query:
            tickets = [
                ticket
                for ticket in tickets
                if normalized_query in ticket.title.lower()
                or normalized_query in ticket.filename.lower()
                or normalized_query in _metadata_search_text(ticket.metadata)
            ]

        if sort_mode == "title":
            tickets = sorted(tickets, key=lambda ticket: ticket.title.lower())
        elif sort_mode == "filename":
            tickets = sorted(tickets, key=lambda ticket: ticket.filename.lower())
        else:
            tickets = sorted(tickets, key=_ticket_latest_change_sort_key)

        filtered_columns.append(StageColumn(stage=column.stage, tickets=tickets))

    return filtered_columns


def build_dashboard_metrics(
    summaries: list[ProjectDashboardSummary],
) -> DashboardMetrics:
    """Aggregate top-level dashboard metrics across projects."""
    return DashboardMetrics(
        project_count=len(summaries),
        valid_project_count=sum(1 for summary in summaries if summary.project.is_valid),
        invalid_project_count=sum(1 for summary in summaries if not summary.project.is_valid),
        total_ticket_count=sum(summary.total_tickets for summary in summaries),
        total_ready_count=sum(summary.ready_count for summary in summaries),
        total_gate_count=sum(summary.gate_count for summary in summaries),
        total_invalid_ticket_count=sum(summary.invalid_ticket_count for summary in summaries),
    )


def _ticket_title(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    except (OSError, UnicodeDecodeError):
        return path.stem
    return path.stem


def _ticket_metadata(path: Path, stage: str | None = None) -> tuple[dict[str, object], str | None]:
    try:
        ticket, warning = load_ticket_file_relaxed(path, stage=stage)
        metadata = dict(ticket.metadata)
        if refinement_required(ticket):
            metadata["refinement-required"] = "true"
        _normalize_ticket_card_metadata(metadata)
        return metadata, _board_invalid_reason(metadata, warning)
    except (OSError, UnicodeDecodeError, TicketValidationError) as exc:
        return {}, _board_invalid_reason({}, str(exc))


def _ticket_blocked(path: Path) -> bool:
    metadata, _ = _ticket_metadata(path)
    if metadata.get("blocked-by"):
        return True
    if metadata.get("dependencies"):
        return True
    return False


def _ticket_blocker_reason(path: Path) -> str | None:
    metadata, _ = _ticket_metadata(path)
    if metadata.get("blocked-by"):
        return metadata["blocked-by"]
    if metadata.get("dependencies"):
        return f"depends on {metadata['dependencies']}"
    return None


def _board_invalid_reason(metadata: dict[str, object], warning: str | None) -> str | None:
    if not warning:
        return None
    category, reason = _ticket_issue(metadata, warning)
    if category is None:
        return None
    return reason


def _ticket_issue(metadata: dict[str, object], warning: str | None) -> tuple[str | None, str | None]:
    legacy_format = str(metadata.get("legacy-format", "")).strip().lower() == "true"
    return (
        ticket_issue_category_for_error(warning, legacy_format=legacy_format),
        ticket_issue_reason_for_error(warning, legacy_format=legacy_format),
    )


def _augment_ticket_card_metadata(project_path: Path, metadata: dict[str, object]) -> dict[str, object]:
    enriched = dict(metadata)
    ticket_id = enriched.get("id")
    if isinstance(ticket_id, str):
        state_root = state_root_for_project(project_path)
        request_store = WorkRequestStore(state_root)
        execution_store = ExecutionStateStore(state_root)
        active_execution = execution_store.active_claim_for_ticket(ticket_id)
        if active_execution is not None:
            enriched["automation-status"] = active_execution.state
        if request_store.active_request(ticket_id, "solve") is not None:
            enriched["solve-request-queued"] = "true"
            enriched.setdefault("automation-status", "queued")
        if request_store.active_request(ticket_id, "refine") is not None:
            enriched["refine-request-queued"] = "true"
            enriched.setdefault("automation-status", "queued")
    return enriched


def _normalize_ticket_card_metadata(metadata: dict[str, object]) -> None:
    priority = metadata.get("priority")
    if priority is not None:
        normalized = normalize_priority(str(priority))
        if normalized is not None:
            metadata["priority"] = normalized

    ticket_type = metadata.get("type")
    if ticket_type is not None:
        normalized = normalize_ticket_type(str(ticket_type))
        if normalized is not None:
            metadata["type"] = normalized

    severity = metadata.get("severity")
    if severity is not None:
        normalized = normalize_severity(str(severity))
        if normalized is not None:
            metadata["severity"] = normalized

    labels = metadata.get("labels")
    if labels is not None:
        metadata["labels"] = normalize_labels(labels)


def _metadata_search_text(metadata: dict[str, object] | None) -> str:
    if not metadata:
        return ""
    parts: list[str] = []
    for value in metadata.values():
        if isinstance(value, list):
            parts.extend(str(item).lower() for item in value)
        else:
            parts.append(str(value).lower())
    return " ".join(parts)


def _ticket_latest_change_sort_key(ticket: TicketCard) -> tuple[float, str]:
    try:
        modified = ticket.path.stat().st_mtime
    except OSError:
        modified = 0.0
    return (-modified, ticket.filename.lower())


def _invalid_ticket_count(paths: list[Path], stage: str) -> int:
    count = 0
    for path in paths:
        _, warning = _ticket_metadata(path, stage)
        if warning:
            count += 1
    return count


def _oldest_ticket_age_days(stage_path: Path) -> int | None:
    if not stage_path.exists():
        return None
    files = [item for item in stage_path.iterdir() if item.is_file() and item.suffix == ".md"]
    if not files:
        return None
    oldest = min(item.stat().st_mtime for item in files)
    age_seconds = datetime.now(timezone.utc).timestamp() - oldest
    return max(0, int(age_seconds // 86400))
