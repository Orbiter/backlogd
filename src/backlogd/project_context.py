"""Current-project context helpers for the filesystem-backed web app."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from backlogd.project_discovery import ProjectRecord, discover_projects
from backlogd.tickets import (
    TicketValidationError,
    load_ticket_file_relaxed,
    ticket_path_for_stage,
)


def load_project_config(config_path: str | os.PathLike[str]) -> dict:
    """Load one managed-project configuration file from disk."""
    path = Path(config_path)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@dataclass(slots=True)
class ProjectContext:
    """Resolved current-project state shared across web routes."""

    config_path: Path
    projects_root: Path
    settings: dict

    @classmethod
    def from_config_path(cls, config_path: str | os.PathLike[str], projects_root: str | os.PathLike[str]) -> ProjectContext:
        """Load a project context from the configured management paths."""
        path = Path(config_path)
        return cls(
            config_path=path,
            projects_root=Path(projects_root),
            settings=load_project_config(path),
        )

    @property
    def project_name(self) -> str:
        return self.project_path.name

    @property
    def project_path(self) -> Path:
        return self.config_path.parent

    @property
    def managed_project_root(self) -> str:
        return str(self.settings["project-root"])

    def projects(self) -> list[ProjectRecord]:
        """Return all discovered projects under the configured projects root."""
        return discover_projects(self.projects_root)

    def current_project_record(self) -> ProjectRecord | None:
        """Return the discovered record for the configured project when present."""
        return next((item for item in self.projects() if item.name == self.project_name), None)

    def current_project_record_or_raise(self) -> ProjectRecord:
        """Return the discovered project record or raise a route-friendly error."""
        project = self.current_project_record()
        if project is None:
            raise TicketValidationError("Current project could not be discovered")
        return project

    def load_ticket(self, stage: str, filename: str):
        """Load one ticket from the current project using canonical stage mappings."""
        ticket_path = ticket_path_for_stage(
            self.project_path,
            self.settings,
            stage,
            filename,
        )
        return load_ticket_file_relaxed(ticket_path, stage=stage)
