"""Web controller and route registration helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from pathlib import Path
from typing import Any

from flask import Flask, Response, g, jsonify, redirect, render_template, request, url_for

from backlogd.audit import append_audit_event, recent_audit_events
from backlogd.agents import discover_shell_agent_adapters
from backlogd.autonomy import build_autonomy_status
from backlogd.classification import PRIORITY_LEVELS, RECOMMENDED_LABELS, SEVERITY_LEVELS, TICKET_TYPES
from backlogd.daemon_control import DaemonControlStore
from backlogd.dashboard import (
    build_dashboard_metrics,
    build_project_board,
    build_project_dashboard_summary,
    filter_board_columns,
)
from backlogd.deployment import build_deployment_batch, deploy_done_tickets
from backlogd.execution import ExecutionStateError, ExecutionStateStore
from backlogd.llm import LlmFunctionError, generate_llm_text, load_llm_function_settings
from backlogd.observability import append_application_log, recent_application_events
from backlogd.permissions import allowed_actions, can
from backlogd.planning import promote_backlog_to_sprint
from backlogd.project_context import ProjectContext
from backlogd.settings_validation import validate_project_settings
from backlogd.ticket_issues import (
    ticket_issue_category_for_error,
    ticket_issue_guidance_for_error,
    ticket_issue_reason_for_error,
)
from backlogd.tickets import (
    TicketStore,
    TicketValidationError,
    add_refinement_marker,
    blocker_reason,
    draft_readiness_gaps,
    draft_title_from_requirement,
    is_blocked,
    load_ticket_file_relaxed,
    move_ticket,
    move_ticket_with_audit,
    next_ticket_id,
    parse_ticket_text,
    rename_ticket_for_title,
    save_ticket_with_audit,
    stage_directory,
)
from backlogd.web.markdown import render_ticket_markdown
from backlogd.web.serializers import (
    serialize_application_event,
    serialize_autonomy_status,
    serialize_dashboard_metrics,
    serialize_dashboard_summary,
    serialize_stage_column,
)
from backlogd.work_requests import WorkRequestError, WorkRequestStore, state_root_for_project


CANONICAL_STAGES = ("draft", "backlog", "sprint", "gate", "ready", "done", "deployed", "discarded")


@dataclass(slots=True)
class WebController:
    """Thin controller facade around the current project-scoped web actions."""

    app: Flask
    project_context: ProjectContext
    repo_root: Path

    def resolve_linked_source_ticket(self, ticket):
        source_path = ticket.metadata.get("source-ticket-path") if ticket else None
        if not isinstance(source_path, str) or not source_path.strip():
            return None, None

        filename = Path(source_path).name
        source_ticket_id = str(ticket.metadata.get("source-ticket-id", "")).strip()
        for stage in CANONICAL_STAGES:
            try:
                candidate, _ = self.project_context.load_ticket(stage, filename)
            except FileNotFoundError:
                continue
            except TicketValidationError:
                continue
            if source_ticket_id and str(candidate.metadata.get("id", "")).strip() != source_ticket_id:
                continue
            return candidate, stage
        return None, None

    def automation_status_for_ticket(self, ticket) -> str | None:
        ticket_id = ticket.metadata.get("id") if ticket else None
        if not isinstance(ticket_id, str):
            return None
        state_root = state_root_for_project(self.project_context.project_path)
        execution = ExecutionStateStore(state_root).active_claim_for_ticket(ticket_id)
        if execution is not None:
            return execution.state
        request_record = WorkRequestStore(state_root).active_request(ticket_id, "solve")
        if request_record is not None:
            return request_record.state
        return None

    def draft_body_from_requirement(self, title: str, requirement: str) -> str:
        return "\n".join(
            [
                f"# {title}",
                "",
                "## Summary",
                requirement.strip(),
                "",
            ]
        )

    def settings_input_name(self, path: tuple[str, ...]) -> str:
        return "settings__" + "__".join(path)

    def settings_input_label(self, path: tuple[str, ...]) -> str:
        if len(path) == 1:
            return path[0]
        return ".".join(path[1:])

    def settings_section_rows(self, settings_data: dict[str, Any]) -> list[dict[str, Any]]:
        rows = []
        for key, value in settings_data.items():
            rows.append(
                {
                    "key": key,
                    "fields": self.settings_fields((key,), value),
                }
            )
        return rows

    def settings_fields(self, path: tuple[str, ...], value: Any) -> list[dict[str, Any]]:
        if isinstance(value, dict):
            fields: list[dict[str, Any]] = []
            for key, nested_value in value.items():
                fields.extend(self.settings_fields(path + (key,), nested_value))
            return fields

        field = {
            "name": self.settings_input_name(path),
            "label": self.settings_input_label(path),
            "value": value,
            "kind": "text",
        }
        if isinstance(value, bool):
            field["kind"] = "checkbox"
        elif isinstance(value, list):
            field["kind"] = "textarea"
            field["value"] = "\n".join(str(item) for item in value)
        elif isinstance(value, int):
            field["kind"] = "number"
        elif isinstance(value, float):
            field["kind"] = "number"
            field["step"] = "any"
        return [field]

    def settings_value_from_form(self, path: tuple[str, ...], template: Any) -> Any:
        if isinstance(template, dict):
            return {
                key: self.settings_value_from_form(path + (key,), value)
                for key, value in template.items()
            }

        field_name = self.settings_input_name(path)
        if isinstance(template, bool):
            return field_name in request.form
        raw_value = request.form.get(field_name, "")
        if isinstance(template, list):
            return [line.strip() for line in raw_value.splitlines() if line.strip()]
        if isinstance(template, int):
            try:
                return int(raw_value.strip())
            except ValueError:
                return raw_value.strip()
        if isinstance(template, float):
            try:
                return float(raw_value.strip())
            except ValueError:
                return raw_value.strip()
        return raw_value.strip()

    def render_settings(self, settings_data: dict[str, Any], saved: bool = False) -> str:
        adapter_specs = discover_shell_agent_adapters(self.repo_root / "agents")
        return render_template(
            "settings.html",
            active_page="settings",
            current_project_name=self.project_context.project_name,
            project_config_path=self.app.config["PROJECT_CONFIG_PATH"],
            management_path=self.project_context.project_path,
            project_root=self.app.config["MANAGED_PROJECT_ROOT"],
            settings_sections=self.settings_section_rows(settings_data),
            settings_validation_errors=validate_project_settings(
                settings_data,
                available_adapters=[spec.name for spec in adapter_specs],
            ),
            settings_saved=saved,
        )

    def current_actor_role(self) -> str:
        """Resolve the caller role for explicit route-level permission checks."""
        candidates = (
            request.form.get("role"),
            request.args.get("role"),
            request.headers.get("X-Backlogd-Role"),
        )
        for candidate in candidates:
            if isinstance(candidate, str):
                role = candidate.strip().lower()
                if role:
                    return role
        return "moderator"

    def require_action(self, action: str) -> str | Response:
        """Enforce route-level permissions and return the allowed actor role."""
        role = self.current_actor_role()
        if can(role, action, self.app.config["PROJECT_SETTINGS"]):
            return role
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "permission_denied",
            project=self.project_context.project_name,
            role=role,
            action=action,
            method=request.method,
            path=request.path,
        )
        return Response(f"Permission denied for action: {action}", status=403)

    def start_request_timer(self) -> None:
        g.request_started_at = perf_counter()

    def log_request(self, response):
        duration_ms = int((perf_counter() - getattr(g, "request_started_at", perf_counter())) * 1000)
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "http_request",
            method=request.method,
            path=request.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response

    def handle_ticket_validation_error(self, error: TicketValidationError):
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ticket_validation_error",
            method=request.method,
            path=request.path,
            detail=str(error),
        )
        return (
            render_template(
                "ticket_detail.html",
                active_page="board",
                current_project_name=self.project_context.project_name,
                ticket=None,
                current_stage="",
                filename="",
                draft_gaps=[],
                blocked=False,
                blocker_reason=None,
                rendered_body="",
                audit_events=[],
                ticket_revision="",
                moderator_actions=allowed_actions("moderator", self.app.config["PROJECT_SETTINGS"]),
                automation_actions=allowed_actions("automation", self.app.config["PROJECT_SETTINGS"]),
                priority_levels=PRIORITY_LEVELS,
                severity_levels=SEVERITY_LEVELS,
                ticket_types=TICKET_TYPES,
                recommended_labels=RECOMMENDED_LABELS,
                stages=[],
                error=str(error),
            ),
            400,
        )

    def index(self) -> str:
        projects = self.project_context.projects()
        summaries = [build_project_dashboard_summary(project) for project in projects]
        metrics = build_dashboard_metrics(summaries)
        return render_template(
            "base.html",
            active_page="dashboard",
            project_root=self.app.config["MANAGED_PROJECT_ROOT"],
            project_config_path=self.app.config["PROJECT_CONFIG_PATH"],
            projects=projects,
            summaries=summaries,
            metrics=metrics,
            autonomy_status=build_autonomy_status(
                self.project_context.project_path,
                self.app.config["PROJECT_SETTINGS"],
            ),
            dashboard_events=recent_application_events(self.app.config["APP_LOG_ROOT"], limit=12),
        )

    def dashboard_api(self):
        projects = self.project_context.projects()
        summaries = [build_project_dashboard_summary(project) for project in projects]
        metrics = build_dashboard_metrics(summaries)
        events = recent_application_events(self.app.config["APP_LOG_ROOT"], limit=12)
        return jsonify(
            {
                "metrics": serialize_dashboard_metrics(metrics),
                "summaries": [serialize_dashboard_summary(summary) for summary in summaries],
                "events": [serialize_application_event(event) for event in events],
                "autonomy": serialize_autonomy_status(
                    build_autonomy_status(
                        self.project_context.project_path,
                        self.app.config["PROJECT_SETTINGS"],
                    )
                ),
                "project_root": self.app.config["MANAGED_PROJECT_ROOT"],
                "project_config_path": self.app.config["PROJECT_CONFIG_PATH"],
            }
        )

    def board(self) -> str:
        project = self.project_context.current_project_record()
        columns = build_project_board(project) if project is not None else []
        query = request.args.get("q", "")
        sort_mode = request.args.get("sort", "latest")
        columns = filter_board_columns(columns, query=query, sort_mode=sort_mode)
        return render_template(
            "board.html",
            active_page="board",
            current_project_name=self.project_context.project_name,
            columns=columns,
            query=query,
            sort_mode=sort_mode,
            initial_board_payload={
                "project_name": self.project_context.project_name,
                "query": query,
                "sort_mode": sort_mode,
                "columns": [serialize_stage_column(column) for column in columns],
            },
        )

    def board_api(self):
        project = self.project_context.current_project_record()
        columns = build_project_board(project) if project is not None else []
        query = request.args.get("q", "")
        sort_mode = request.args.get("sort", "latest")
        filtered = filter_board_columns(columns, query=query, sort_mode=sort_mode)
        return jsonify(
            {
                "project_name": self.project_context.project_name,
                "query": query,
                "sort_mode": sort_mode,
                "columns": [serialize_stage_column(column) for column in filtered],
            }
        )

    def settings(self):
        if request.method == "POST":
            current_settings = self.app.config["PROJECT_SETTINGS"]
            updated_settings = self.settings_value_from_form((), current_settings)
            config_path = Path(self.app.config["PROJECT_CONFIG_PATH"])
            config_path.write_text(json.dumps(updated_settings, indent=2) + "\n", encoding="utf-8")
            self.project_context.settings = updated_settings
            self.app.config["PROJECT_SETTINGS"] = updated_settings
            self.app.config["MANAGED_PROJECT_ROOT"] = self.project_context.managed_project_root
            return redirect(url_for("settings", saved=1))
        return self.render_settings(
            self.app.config["PROJECT_SETTINGS"],
            saved=request.args.get("saved") == "1",
        )

    def _draft_to_ticket_skill_text(self) -> str:
        skill_path = self.repo_root / "skills" / "draft-to-ticket" / "SKILL.md"
        return skill_path.read_text(encoding="utf-8")

    def _rewrite_draft_ticket_prompt(self, source_text: str, ticket_id: str) -> str:
        return "\n\n".join(
            [
                "Rewrite the following backlogd draft into one backlog-ready ticket.",
                "Follow the attached skill text exactly.",
                "Return only markdown for one ticket with YAML front matter and no code fences.",
                f"Keep the ticket id as {ticket_id}.",
                "Set stage to backlog.",
                "Set status to open.",
                "The body must include these sections:",
                "## Summary",
                "## Why",
                "## Scope",
                "## Acceptance Criteria",
                "## Definition Of Done",
                "Add ## Notes only if needed.",
                "Skill:",
                self._draft_to_ticket_skill_text(),
                "Draft ticket:",
                source_text,
            ]
        )

    def _clean_llm_ticket_text(self, text: str) -> str:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines:
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        return cleaned

    def daemon_pause(self):
        actor = self.require_action("move-ticket")
        if isinstance(actor, Response):
            return actor
        reason = request.form.get("reason", "").strip()
        DaemonControlStore(state_root_for_project(self.project_context.project_path)).set_state(
            "paused",
            reason=reason or "Operator paused autonomous work.",
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "daemon_paused",
            project=self.project_context.project_name,
            role=actor,
            action="move-ticket",
            detail=reason or "Operator paused autonomous work.",
        )
        return redirect(url_for("index"))

    def daemon_resume(self):
        actor = self.require_action("move-ticket")
        if isinstance(actor, Response):
            return actor
        DaemonControlStore(state_root_for_project(self.project_context.project_path)).set_state(
            "running",
            reason="Operator resumed autonomous work.",
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "daemon_resumed",
            project=self.project_context.project_name,
            role=actor,
            action="move-ticket",
            detail="Operator resumed autonomous work.",
        )
        return redirect(url_for("index"))

    def sprint_promote(self):
        actor = self.require_action("promote-backlog")
        if isinstance(actor, Response):
            return actor
        project = self.project_context.current_project_record_or_raise()
        columns = build_project_board(project)
        backlog_column = next((column for column in columns if column.stage == "backlog"), None)
        limit = int(request.form.get("limit", "3"))
        promote_backlog_to_sprint(
            backlog_column.tickets if backlog_column is not None else [],
            limit=limit,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "sprint_promote",
            project=self.project_context.project_name,
            role=actor,
            action="promote-backlog",
            limit=limit,
        )
        return redirect(url_for("board"))

    def draft_intake(self):
        actor = self.require_action("edit-ticket")
        if isinstance(actor, Response):
            return actor
        requirement = request.form.get("requirement", "").strip()
        title = request.form.get("title", "").strip() or draft_title_from_requirement(requirement)
        draft_root = stage_directory(self.project_context.project_path, self.app.config["PROJECT_SETTINGS"], "draft")
        store = TicketStore(stage_root=draft_root)
        ticket = store.create_ticket(
            ticket_id=next_ticket_id(self.project_context.project_path, self.app.config["PROJECT_SETTINGS"]),
            title=title,
            stage="draft",
            body=self.draft_body_from_requirement(title, requirement),
            metadata={"source": "web-intake"},
        )
        append_audit_event(self.app.config["AUDIT_ROOT"], "save", ticket.path, "draft created from web intake")
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "draft_intake",
            project=self.project_context.project_name,
            role=actor,
            action="edit-ticket",
            ticket_id=ticket.metadata.get("id"),
            stage="draft",
        )
        return redirect(url_for("board"))

    def _queue_column(self, stage: str):
        project = self.project_context.current_project_record()
        columns = build_project_board(project) if project is not None else []
        return next((column for column in columns if column.stage == stage), None)

    def gate(self) -> str:
        gate_column = self._queue_column("gate")
        return render_template(
            "gate.html",
            active_page="gate",
            current_project_name=self.project_context.project_name,
            gate_tickets=gate_column.tickets if gate_column is not None else [],
        )

    def ready_queue(self) -> str:
        ready_column = self._queue_column("ready")
        return render_template(
            "ready.html",
            active_page="ready",
            current_project_name=self.project_context.project_name,
            ready_tickets=ready_column.tickets if ready_column is not None else [],
        )

    def done_queue(self) -> str:
        done_column = self._queue_column("done")
        done_tickets = done_column.tickets if done_column is not None else []
        batch = build_deployment_batch(done_tickets) if done_tickets else None
        return render_template(
            "done.html",
            active_page="done",
            current_project_name=self.project_context.project_name,
            done_tickets=done_tickets,
            deployment_batch=batch,
        )

    def ticket_detail(self, stage: str, filename: str) -> str:
        ticket = None
        error = None
        try:
            ticket, error = self.project_context.load_ticket(stage, filename)
        except TicketValidationError as exc:
            error = str(exc)
        return render_template(
            "ticket_detail.html",
            active_page="board",
            current_project_name=self.project_context.project_name,
            ticket=ticket,
            current_stage=stage,
            filename=filename,
            draft_gaps=draft_readiness_gaps(ticket) if ticket is not None else [],
            blocked=is_blocked(ticket) if ticket is not None else False,
            blocker_reason=blocker_reason(ticket) if ticket is not None else None,
            automation_status=self.automation_status_for_ticket(ticket) if ticket is not None else None,
            ticket_issue_category=ticket_issue_category_for_error(error),
            ticket_issue_reason=ticket_issue_reason_for_error(error),
            ticket_issue_guidance=ticket_issue_guidance_for_error(error),
            rendered_body=render_ticket_markdown(ticket.body) if ticket is not None else "",
            audit_events=recent_audit_events(self.app.config["AUDIT_ROOT"], ticket.path if ticket else None),
            ticket_revision=ticket.revision if ticket is not None else "",
            moderator_actions=allowed_actions("moderator", self.app.config["PROJECT_SETTINGS"]),
            automation_actions=allowed_actions("automation", self.app.config["PROJECT_SETTINGS"]),
            priority_levels=PRIORITY_LEVELS,
            severity_levels=SEVERITY_LEVELS,
            ticket_types=TICKET_TYPES,
            recommended_labels=RECOMMENDED_LABELS,
            stages=build_project_board(self.project_context.current_project_record()),
            error=error,
        )

    def ticket_edit(self, stage: str, filename: str):
        actor = self.require_action("edit-ticket")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket(stage, filename)
        ticket.metadata["title"] = request.form["title"].strip()
        ticket.metadata["status"] = request.form["status"].strip()
        ticket.metadata["priority"] = request.form.get("priority", "").strip()
        ticket.metadata["type"] = request.form.get("type", "").strip()
        ticket.metadata["severity"] = request.form.get("severity", "").strip()
        labels_value = request.form.get("labels", "").strip()
        if labels_value:
            ticket.metadata["labels"] = labels_value
        else:
            ticket.metadata.pop("labels", None)
        for key in ("priority", "type", "severity"):
            if ticket.metadata.get(key) == "":
                ticket.metadata.pop(key, None)
        ticket.body = request.form["body"]
        ticket.revision = request.form.get("revision", ticket.revision)
        save_ticket_with_audit(ticket, self.app.config["AUDIT_ROOT"], detail="ticket edited")
        rename_ticket_for_title(ticket)
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ticket_edit",
            project=self.project_context.project_name,
            role=actor,
            action="edit-ticket",
            ticket_id=ticket.metadata.get("id"),
            stage=ticket.metadata.get("stage"),
        )
        return redirect(
            url_for(
                "ticket_detail",
                stage=ticket.metadata["stage"],
                filename=ticket.path.name,
            )
        )

    def ticket_move(self, stage: str, filename: str):
        actor = self.require_action("move-ticket")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket(stage, filename)
        ticket.revision = request.form.get("revision", ticket.revision)
        moved = move_ticket_with_audit(
            ticket,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            to_stage=request.form["to_stage"].strip(),
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ticket_move",
            project=self.project_context.project_name,
            role=actor,
            action="move-ticket",
            ticket_id=moved.metadata.get("id"),
            to_stage=moved.metadata.get("stage"),
        )
        return redirect(
            url_for(
                "ticket_detail",
                stage=moved.metadata["stage"],
                filename=moved.path.name,
            )
        )

    def ticket_refine(self, stage: str, filename: str):
        actor = self.require_action("edit-ticket")
        if isinstance(actor, Response):
            return actor
        if stage not in {"draft", "backlog", "sprint"}:
            raise TicketValidationError("Refine action is only available in draft, backlog, or sprint")
        ticket, _ = self.project_context.load_ticket(stage, filename)
        add_refinement_marker(ticket)
        save_ticket_with_audit(ticket, self.app.config["AUDIT_ROOT"], detail="ticket marked for refinement")
        WorkRequestStore(state_root_for_project(self.project_context.project_path)).enqueue(
            request_id=f"refine-{ticket.metadata.get('id')}",
            ticket_id=str(ticket.metadata.get("id")),
            ticket_path=str(ticket.path),
            stage=stage,
            action="refine",
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ticket_refine",
            project=self.project_context.project_name,
            role=actor,
            action="edit-ticket",
            ticket_id=ticket.metadata.get("id"),
            stage=ticket.metadata.get("stage"),
        )
        return redirect(url_for("board"))

    def ticket_intake(self, filename: str):
        actor = self.require_action("edit-ticket")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket("draft", filename)
        if ticket.path is None:
            raise TicketValidationError("Draft ticket is missing a file path")

        source_text = ticket.path.read_text(encoding="utf-8")
        ticket_id = str(ticket.metadata.get("id", "")).strip()
        if not ticket_id:
            raise TicketValidationError("Draft ticket is missing an id")

        settings = load_llm_function_settings(self.app.config["PROJECT_SETTINGS"], "draft-assist")
        try:
            generated = generate_llm_text(
                settings,
                prompt=self._rewrite_draft_ticket_prompt(source_text, ticket_id),
                system="You rewrite rough backlogd drafts into concrete backlog-ready tickets.",
            )
        except LlmFunctionError as exc:
            raise TicketValidationError(str(exc)) from exc

        rewritten = parse_ticket_text(self._clean_llm_ticket_text(generated))
        rewritten_title = str(rewritten.metadata.get("title", "")).strip()
        if not rewritten_title:
            raise TicketValidationError("LLM intake response did not contain a valid ticket title")

        ticket.metadata = dict(ticket.metadata) | dict(rewritten.metadata)
        ticket.metadata["id"] = ticket_id
        ticket.metadata["title"] = rewritten_title
        ticket.metadata["stage"] = "draft"
        ticket.metadata["status"] = str(rewritten.metadata.get("status", "open")).strip() or "open"
        ticket.metadata["source-ticket-path"] = filename
        ticket.metadata["source-ticket-id"] = ticket_id
        ticket.body = rewritten.body

        save_ticket_with_audit(ticket, self.app.config["AUDIT_ROOT"], detail="draft rewritten from intake")
        ticket = rename_ticket_for_title(ticket)
        moved = move_ticket_with_audit(
            ticket,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            to_stage="backlog",
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ticket_intake",
            project=self.project_context.project_name,
            role=actor,
            action="edit-ticket",
            ticket_id=moved.metadata.get("id"),
            stage=moved.metadata.get("stage"),
            detail=str(moved.metadata.get("title", "")),
        )
        return redirect(url_for("board"))

    def ticket_solve(self, stage: str, filename: str):
        actor = self.require_action("move-ticket")
        if isinstance(actor, Response):
            return actor
        if stage not in {"backlog", "sprint"}:
            raise TicketValidationError("Solve action is only available in backlog or sprint")
        ticket, _ = self.project_context.load_ticket(stage, filename)
        if str(ticket.metadata.get("refinement-required", "")).strip().lower() == "true":
            raise TicketValidationError("Refinement-marked tickets must be refined before direct solve work.")
        store = WorkRequestStore(state_root_for_project(self.project_context.project_path))
        store.enqueue(
            request_id=f"solve-{ticket.metadata.get('id')}",
            ticket_id=str(ticket.metadata.get("id")),
            ticket_path=str(ticket.path),
            stage=stage,
            action="solve",
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ticket_solve_queued",
            project=self.project_context.project_name,
            role=actor,
            action="move-ticket",
            ticket_id=ticket.metadata.get("id"),
            stage=ticket.metadata.get("stage"),
        )
        return redirect(url_for("board"))

    def gate_approve(self, filename: str):
        actor = self.require_action("approve-gate")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket("gate", filename)
        linked_ticket, linked_stage = self.resolve_linked_source_ticket(ticket)
        run_id = str(ticket.metadata.get("run-id", "")).strip()
        state_root = state_root_for_project(self.project_context.project_path)

        if linked_ticket is not None and run_id:
            if linked_stage != "sprint":
                linked_ticket = move_ticket_with_audit(
                    linked_ticket,
                    project_path=self.project_context.project_path,
                    project_config=self.app.config["PROJECT_SETTINGS"],
                    to_stage="sprint",
                    audit_root=self.app.config["AUDIT_ROOT"],
                )
            try:
                ExecutionStateStore(state_root).update_state(
                    run_id,
                    "queued",
                    summary="gate approved; requeued after moderation",
                )
            except ExecutionStateError:
                pass
            try:
                WorkRequestStore(state_root).enqueue(
                    request_id=f"gate-approve-{run_id}",
                    ticket_id=str(linked_ticket.metadata.get("id")),
                    ticket_path=str(linked_ticket.path),
                    stage=str(linked_ticket.metadata.get("stage")),
                    action="solve",
                )
            except WorkRequestError:
                pass
            ticket.metadata["gate-resolution"] = "approved"
            ticket.body = f"{ticket.body.rstrip()}\n\n## Gate Resolution\nApproved and requeued for autonomous execution.\n"
            move_ticket_with_audit(
                ticket,
                project_path=self.project_context.project_path,
                project_config=self.app.config["PROJECT_SETTINGS"],
                to_stage="discarded",
                audit_root=self.app.config["AUDIT_ROOT"],
            )
            append_application_log(
                self.app.config["APP_LOG_ROOT"],
                "gate_approve",
                project=self.project_context.project_name,
                role=actor,
                action="approve-gate",
                ticket_id=ticket.metadata.get("id"),
                linked_ticket_id=linked_ticket.metadata.get("id"),
                to_stage="discarded",
            )
            return redirect(
                url_for("ticket_detail", stage=linked_ticket.metadata["stage"], filename=linked_ticket.path.name)
            )

        moved = move_ticket_with_audit(
            ticket,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            to_stage="sprint",
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "gate_approve",
            project=self.project_context.project_name,
            role=actor,
            action="approve-gate",
            ticket_id=moved.metadata.get("id"),
            to_stage=moved.metadata.get("stage"),
        )
        return redirect(url_for("ticket_detail", stage=moved.metadata["stage"], filename=moved.path.name))

    def gate_reject(self, filename: str):
        actor = self.require_action("reject-gate")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket("gate", filename)
        reason = request.form.get("reason", "").strip()
        linked_ticket, _ = self.resolve_linked_source_ticket(ticket)
        run_id = str(ticket.metadata.get("run-id", "")).strip()

        if reason:
            ticket.body = f"{ticket.body.rstrip()}\n\n## Rejection Reason\n{reason}\n"
        if linked_ticket is not None and run_id:
            try:
                ExecutionStateStore(state_root_for_project(self.project_context.project_path)).update_state(
                    run_id,
                    "failed",
                    summary=reason or "gate rejected",
                )
            except ExecutionStateError:
                pass
            if reason:
                linked_ticket.body = f"{linked_ticket.body.rstrip()}\n\n## Rejection Reason\n{reason}\n"
            linked_ticket = move_ticket_with_audit(
                linked_ticket,
                project_path=self.project_context.project_path,
                project_config=self.app.config["PROJECT_SETTINGS"],
                to_stage="discarded",
                audit_root=self.app.config["AUDIT_ROOT"],
            )
            ticket.metadata["gate-resolution"] = "rejected"
            move_ticket_with_audit(
                ticket,
                project_path=self.project_context.project_path,
                project_config=self.app.config["PROJECT_SETTINGS"],
                to_stage="discarded",
                audit_root=self.app.config["AUDIT_ROOT"],
            )
            append_application_log(
                self.app.config["APP_LOG_ROOT"],
                "gate_reject",
                project=self.project_context.project_name,
                role=actor,
                action="reject-gate",
                ticket_id=ticket.metadata.get("id"),
                linked_ticket_id=linked_ticket.metadata.get("id"),
                to_stage="discarded",
            )
            return redirect(
                url_for("ticket_detail", stage=linked_ticket.metadata["stage"], filename=linked_ticket.path.name)
            )

        moved = move_ticket_with_audit(
            ticket,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            to_stage="discarded",
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "gate_reject",
            project=self.project_context.project_name,
            role=actor,
            action="reject-gate",
            ticket_id=moved.metadata.get("id"),
            to_stage=moved.metadata.get("stage"),
        )
        return redirect(url_for("ticket_detail", stage=moved.metadata["stage"], filename=moved.path.name))

    def ready_accept(self, filename: str):
        actor = self.require_action("accept-ready")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket("ready", filename)
        moved = move_ticket_with_audit(
            ticket,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            to_stage="done",
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ready_accept",
            project=self.project_context.project_name,
            role=actor,
            action="accept-ready",
            ticket_id=moved.metadata.get("id"),
            to_stage=moved.metadata.get("stage"),
        )
        return redirect(url_for("ticket_detail", stage=moved.metadata["stage"], filename=moved.path.name))

    def ready_reject(self, filename: str):
        actor = self.require_action("move-ticket")
        if isinstance(actor, Response):
            return actor
        ticket, _ = self.project_context.load_ticket("ready", filename)
        reason = request.form.get("reason", "").strip()
        if reason:
            ticket.body = f"{ticket.body.rstrip()}\n\n## Rejection Reason\n{reason}\n"
        moved = move_ticket_with_audit(
            ticket,
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            to_stage="sprint",
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "ready_reject",
            project=self.project_context.project_name,
            role=actor,
            action="move-ticket",
            ticket_id=moved.metadata.get("id"),
            to_stage=moved.metadata.get("stage"),
        )
        return redirect(url_for("ticket_detail", stage=moved.metadata["stage"], filename=moved.path.name))

    def done_deploy(self):
        actor = self.require_action("deploy-done")
        if isinstance(actor, Response):
            return actor
        project = self.project_context.current_project_record_or_raise()
        columns = build_project_board(project)
        done_column = next((column for column in columns if column.stage == "done"), None)
        deploy_done_tickets(
            done_column.tickets if done_column is not None else [],
            project_path=self.project_context.project_path,
            project_config=self.app.config["PROJECT_SETTINGS"],
            audit_root=self.app.config["AUDIT_ROOT"],
        )
        append_application_log(
            self.app.config["APP_LOG_ROOT"],
            "done_deploy",
            project=self.project_context.project_name,
            role=actor,
            action="deploy-done",
            ticket_count=len(done_column.tickets if done_column is not None else []),
        )
        return redirect(url_for("done_queue"))


def register_web_routes(app: Flask, controller: WebController) -> None:
    """Bind web routes and request hooks to the application."""
    app.before_request(controller.start_request_timer)
    app.after_request(controller.log_request)
    app.register_error_handler(TicketValidationError, controller.handle_ticket_validation_error)

    app.add_url_rule("/", endpoint="index", view_func=controller.index, methods=["GET"])
    app.add_url_rule("/api/dashboard", endpoint="dashboard_api", view_func=controller.dashboard_api, methods=["GET"])
    app.add_url_rule("/board", endpoint="board", view_func=controller.board, methods=["GET"])
    app.add_url_rule("/api/board", endpoint="board_api", view_func=controller.board_api, methods=["GET"])
    app.add_url_rule("/settings", endpoint="settings", view_func=controller.settings, methods=["GET", "POST"])
    app.add_url_rule("/daemon/pause", endpoint="daemon_pause", view_func=controller.daemon_pause, methods=["POST"])
    app.add_url_rule("/daemon/resume", endpoint="daemon_resume", view_func=controller.daemon_resume, methods=["POST"])
    app.add_url_rule("/sprint/promote", endpoint="sprint_promote", view_func=controller.sprint_promote, methods=["POST"])
    app.add_url_rule("/drafts/intake", endpoint="draft_intake", view_func=controller.draft_intake, methods=["POST"])
    app.add_url_rule("/gate", endpoint="gate", view_func=controller.gate, methods=["GET"])
    app.add_url_rule("/ready", endpoint="ready_queue", view_func=controller.ready_queue, methods=["GET"])
    app.add_url_rule("/done", endpoint="done_queue", view_func=controller.done_queue, methods=["GET"])
    app.add_url_rule(
        "/tickets/<stage>/<path:filename>",
        endpoint="ticket_detail",
        view_func=controller.ticket_detail,
        methods=["GET"],
    )
    app.add_url_rule(
        "/tickets/<stage>/<path:filename>/edit",
        endpoint="ticket_edit",
        view_func=controller.ticket_edit,
        methods=["POST"],
    )
    app.add_url_rule(
        "/tickets/<stage>/<path:filename>/move",
        endpoint="ticket_move",
        view_func=controller.ticket_move,
        methods=["POST"],
    )
    app.add_url_rule(
        "/tickets/draft/<path:filename>/intake",
        endpoint="ticket_intake",
        view_func=controller.ticket_intake,
        methods=["POST"],
    )
    app.add_url_rule(
        "/tickets/<stage>/<path:filename>/refine",
        endpoint="ticket_refine",
        view_func=controller.ticket_refine,
        methods=["POST"],
    )
    app.add_url_rule(
        "/tickets/<stage>/<path:filename>/solve",
        endpoint="ticket_solve",
        view_func=controller.ticket_solve,
        methods=["POST"],
    )
    app.add_url_rule(
        "/gate/<path:filename>/approve",
        endpoint="gate_approve",
        view_func=controller.gate_approve,
        methods=["POST"],
    )
    app.add_url_rule(
        "/gate/<path:filename>/reject",
        endpoint="gate_reject",
        view_func=controller.gate_reject,
        methods=["POST"],
    )
    app.add_url_rule(
        "/ready/<path:filename>/accept",
        endpoint="ready_accept",
        view_func=controller.ready_accept,
        methods=["POST"],
    )
    app.add_url_rule(
        "/ready/<path:filename>/reject",
        endpoint="ready_reject",
        view_func=controller.ready_reject,
        methods=["POST"],
    )
    app.add_url_rule("/done/deploy", endpoint="done_deploy", view_func=controller.done_deploy, methods=["POST"])
