"""Flask application factory for backlogd."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask

from backlogd.project_context import ProjectContext
from backlogd.web.controllers import WebController, register_web_routes
from backlogd.web.markdown import render_ticket_markdown


DEFAULT_PROJECT_CONFIG = Path("projects/backlogd/config.json")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _default_project_config_path() -> Path:
    return _repo_root() / DEFAULT_PROJECT_CONFIG


def create_app(config: dict | None = None) -> Flask:
    """Create and configure the Flask application."""
    package_root = Path(__file__).resolve().parent
    app = Flask(
        __name__,
        template_folder=str(package_root / "templates"),
        static_folder=str(package_root / "static"),
        static_url_path="/static",
    )

    app.config.update(
        PROJECT_CONFIG_PATH=str(
            os.environ.get("BACKLOGD_PROJECT_CONFIG", _default_project_config_path())
        ),
        PROJECT_ROOT=str(_repo_root()),
        PROJECTS_ROOT=str(_repo_root() / "projects"),
        AUDIT_ROOT=str(_repo_root() / "projects" / "backlogd" / ".audit"),
        APP_LOG_ROOT=str(_repo_root() / "projects" / "backlogd" / ".audit"),
    )

    if config:
        app.config.update(config)

    project_context = ProjectContext.from_config_path(
        app.config["PROJECT_CONFIG_PATH"],
        app.config["PROJECTS_ROOT"],
    )
    app.config["PROJECT_SETTINGS"] = project_context.settings
    app.config["MANAGED_PROJECT_ROOT"] = project_context.managed_project_root

    controller = WebController(app=app, project_context=project_context, repo_root=_repo_root())
    register_web_routes(app, controller)
    return app


__all__ = ["create_app", "render_ticket_markdown"]
