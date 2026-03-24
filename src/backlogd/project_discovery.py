"""Filesystem-backed project discovery for backlogd."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class ProjectRecord:
    """Discovered project metadata for UI use."""

    name: str
    management_path: Path
    config_path: Path
    has_config: bool
    is_valid: bool
    project_root: str | None
    error: str | None


def discover_projects(projects_root: str | Path) -> list[ProjectRecord]:
    """Discover managed projects under a filesystem root."""
    root = Path(projects_root)
    if not root.exists():
        return []

    projects: list[ProjectRecord] = []
    for path in sorted((item for item in root.iterdir() if item.is_dir()), key=lambda item: item.name):
        projects.append(_discover_project(path))
    return projects


def _discover_project(project_path: Path) -> ProjectRecord:
    config_path = project_path / "config.json"
    if not config_path.exists():
        return ProjectRecord(
            name=project_path.name,
            management_path=project_path,
            config_path=config_path,
            has_config=False,
            is_valid=False,
            project_root=None,
            error="Missing config.json",
        )

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return ProjectRecord(
            name=project_path.name,
            management_path=project_path,
            config_path=config_path,
            has_config=True,
            is_valid=False,
            project_root=None,
            error=f"Invalid JSON: {exc.msg}",
        )

    project_root = config.get("project-root")
    if not isinstance(project_root, str) or not project_root.strip():
        return ProjectRecord(
            name=project_path.name,
            management_path=project_path,
            config_path=config_path,
            has_config=True,
            is_valid=False,
            project_root=None,
            error="Missing required string field: project-root",
        )

    return ProjectRecord(
        name=project_path.name,
        management_path=project_path,
        config_path=config_path,
        has_config=True,
        is_valid=True,
        project_root=project_root,
        error=None,
    )
