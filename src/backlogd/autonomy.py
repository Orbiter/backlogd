"""Operator-facing autonomy status and recent-run read models."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from backlogd.daemon import DaemonLoop
from backlogd.daemon_control import DaemonControlStore
from backlogd.execution import ExecutionRecord, ExecutionStateStore
from backlogd.runner import AgentRunRecord
from backlogd.verification import VerificationVerdict, load_verification_verdict
from backlogd.work_requests import WorkRequestStore, state_root_for_project


@dataclass(slots=True)
class RecentRunSummary:
    """Dashboard-friendly summary for one recent autonomous run."""

    run_id: str
    ticket_id: str
    ticket_title: str
    adapter: str
    outcome: str
    started_at: str
    finished_at: str
    execution_state: str | None
    reason: str
    verification_verdict: str | None
    recommended_stage: str | None


@dataclass(slots=True)
class AutonomyStatus:
    """Current operator-facing autonomy snapshot."""

    status: str
    reason: str
    active_run_id: str | None
    active_ticket_id: str | None
    active_ticket_path: str | None
    recent_runs: list[RecentRunSummary]


def build_autonomy_status(
    project_path: str | Path,
    project_config: dict,
    *,
    recent_run_limit: int = 6,
) -> AutonomyStatus:
    """Summarize current autonomous state and recent runs for one managed project."""
    state_root = state_root_for_project(project_path)
    control_state = DaemonControlStore(state_root).load()
    execution_records = ExecutionStateStore(state_root).list_records()
    active_execution = _latest_active_execution(execution_records)
    recent_runs = load_recent_run_summaries(state_root, limit=recent_run_limit, executions=execution_records)

    if control_state.state == "paused":
        return AutonomyStatus(
            status="paused",
            reason=control_state.reason or "Operator paused autonomous work.",
            active_run_id=active_execution.run_id if active_execution is not None else None,
            active_ticket_id=active_execution.ticket_id if active_execution is not None else None,
            active_ticket_path=active_execution.ticket_path if active_execution is not None else None,
            recent_runs=recent_runs,
        )

    if active_execution is not None:
        return AutonomyStatus(
            status=active_execution.state,
            reason=active_execution.summary or _status_label(active_execution.state),
            active_run_id=active_execution.run_id,
            active_ticket_id=active_execution.ticket_id,
            active_ticket_path=active_execution.ticket_path,
            recent_runs=recent_runs,
        )

    active_request = _latest_active_request(project_path)
    if active_request is not None:
        return AutonomyStatus(
            status=f"{active_request.action}-{active_request.state}",
            reason=f"{active_request.action} request is {active_request.state}.",
            active_run_id=None,
            active_ticket_id=active_request.ticket_id,
            active_ticket_path=active_request.ticket_path,
            recent_runs=recent_runs,
        )

    decision = DaemonLoop(project_path, project_config).run_once()
    return AutonomyStatus(
        status="idle" if decision.selected_stage is None else f"awaiting-{decision.selected_stage}",
        reason=decision.reason,
        active_run_id=None,
        active_ticket_id=None,
        active_ticket_path=None,
        recent_runs=recent_runs,
    )


def load_recent_run_summaries(
    state_root: str | Path,
    *,
    limit: int = 6,
    executions: list[ExecutionRecord] | None = None,
) -> list[RecentRunSummary]:
    """Load recent persisted agent runs with linked execution and verification state."""
    root = Path(state_root)
    runs_root = root / "agent-runs"
    if not runs_root.exists():
        return []

    execution_by_run = {
        record.run_id: record
        for record in (executions if executions is not None else ExecutionStateStore(root).list_records())
    }
    records: list[AgentRunRecord] = []
    for path in sorted(runs_root.glob("*.json")):
        records.append(AgentRunRecord(**json.loads(path.read_text(encoding="utf-8"))))
    records.sort(key=lambda record: (record.finished_at, record.started_at, record.run_id), reverse=True)

    summaries: list[RecentRunSummary] = []
    for record in records[:limit]:
        execution = execution_by_run.get(record.run_id)
        verdict = _load_verdict(root, record.run_id)
        summaries.append(
            RecentRunSummary(
                run_id=record.run_id,
                ticket_id=record.ticket_id,
                ticket_title=record.ticket_title,
                adapter=record.adapter,
                outcome=record.outcome,
                started_at=record.started_at,
                finished_at=record.finished_at,
                execution_state=execution.state if execution is not None else None,
                reason=_run_reason(record, execution, verdict),
                verification_verdict=verdict.verdict if verdict is not None else None,
                recommended_stage=verdict.recommended_stage if verdict is not None else None,
            )
        )
    return summaries


def _latest_active_execution(records: list[ExecutionRecord]) -> ExecutionRecord | None:
    active = [record for record in records if record.state in {"queued", "running", "blocked", "awaiting-moderation"}]
    if not active:
        return None
    return max(active, key=lambda record: (record.updated_at, record.claimed_at, record.run_id))


def _latest_active_request(project_path: str | Path):
    requests = WorkRequestStore(state_root_for_project(project_path)).list_requests()
    active = [request for request in requests if request.state in {"queued", "dispatched"}]
    if not active:
        return None
    return max(active, key=lambda request: (request.updated_at, request.requested_at, request.request_id))


def _load_verdict(state_root: Path, run_id: str) -> VerificationVerdict | None:
    path = state_root / "verification" / f"{run_id}.json"
    if not path.exists():
        return None
    return load_verification_verdict(path)


def _run_reason(
    record: AgentRunRecord,
    execution: ExecutionRecord | None,
    verdict: VerificationVerdict | None,
) -> str:
    if execution is not None and execution.summary:
        return execution.summary
    if verdict is not None:
        return verdict.rationale
    if record.timed_out:
        return "Run timed out."
    if record.exit_code not in (None, 0):
        return f"Agent exited with code {record.exit_code}."
    return record.outcome.replace("-", " ")


def _status_label(state: str) -> str:
    labels = {
        "queued": "Autonomous work is queued.",
        "running": "An agent is currently executing a ticket.",
        "blocked": "Autonomous work is blocked.",
        "awaiting-moderation": "Autonomous work is waiting for moderation.",
    }
    return labels.get(state, state.replace("-", " "))
