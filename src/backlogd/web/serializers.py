"""JSON response-shaping helpers for backlogd web routes."""

from __future__ import annotations


def serialize_dashboard_metrics(metrics) -> dict[str, int]:
    return {
        "project_count": metrics.project_count,
        "valid_project_count": metrics.valid_project_count,
        "invalid_project_count": metrics.invalid_project_count,
        "total_ticket_count": metrics.total_ticket_count,
        "total_ready_count": metrics.total_ready_count,
        "total_gate_count": metrics.total_gate_count,
        "total_invalid_ticket_count": metrics.total_invalid_ticket_count,
    }


def serialize_dashboard_summary(summary) -> dict[str, object]:
    return {
        "project": {
            "name": summary.project.name,
            "is_valid": summary.project.is_valid,
            "management_path": str(summary.project.management_path),
            "config_path": str(summary.project.config_path),
            "project_root": summary.project.project_root,
            "error": summary.project.error,
        },
        "stage_counts": summary.stage_counts,
        "total_tickets": summary.total_tickets,
        "alerts": summary.alerts,
        "invalid_ticket_count": summary.invalid_ticket_count,
        "gate_count": summary.gate_count,
        "ready_count": summary.ready_count,
        "oldest_backlog_age_days": summary.oldest_backlog_age_days,
    }


def serialize_application_event(event) -> dict[str, object]:
    return {
        "timestamp": event.timestamp,
        "event_type": event.event_type,
        "fields": event.fields,
    }


def serialize_autonomy_status(status) -> dict[str, object]:
    return {
        "status": status.status,
        "reason": status.reason,
        "active_run_id": status.active_run_id,
        "active_ticket_id": status.active_ticket_id,
        "active_ticket_path": status.active_ticket_path,
        "recent_runs": [
            {
                "run_id": run.run_id,
                "ticket_id": run.ticket_id,
                "ticket_title": run.ticket_title,
                "adapter": run.adapter,
                "outcome": run.outcome,
                "started_at": run.started_at,
                "finished_at": run.finished_at,
                "execution_state": run.execution_state,
                "reason": run.reason,
                "verification_verdict": run.verification_verdict,
                "recommended_stage": run.recommended_stage,
            }
            for run in status.recent_runs
        ],
    }


def serialize_ticket_card(ticket) -> dict[str, object]:
    return {
        "filename": ticket.filename,
        "title": ticket.title,
        "path": str(ticket.path),
        "metadata": ticket.metadata or {},
        "blocked": ticket.blocked,
        "blocker_reason": ticket.blocker_reason,
        "invalid_reason": ticket.invalid_reason,
        "invalid_category": ticket.invalid_category,
    }


def serialize_stage_column(column) -> dict[str, object]:
    return {
        "stage": column.stage,
        "tickets": [serialize_ticket_card(ticket) for ticket in column.tickets],
    }
