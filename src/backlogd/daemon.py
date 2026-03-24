"""Autonomous daemon loop skeleton for stage-priority scanning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backlogd.dashboard import CANONICAL_STAGES
from backlogd.tickets import stage_directory


@dataclass(slots=True)
class StageScan:
    """One stage snapshot within a daemon scan cycle."""

    stage: str
    ticket_filenames: list[str]


@dataclass(slots=True)
class DaemonDecision:
    """Stage-priority decision for the next daemon action."""

    selected_stage: str | None
    scans: list[StageScan]
    reason: str


class DaemonLoop:
    """Minimal autonomous loop skeleton with strict stage-priority scanning."""

    def __init__(self, project_path: str | Path, project_config: dict) -> None:
        self.project_path = Path(project_path)
        self.project_config = project_config

    def run_once(self) -> DaemonDecision:
        """Scan stages once and return the next stage the daemon should handle."""
        scans = self.scan_stages()
        by_stage = {scan.stage: scan for scan in scans}

        if by_stage["sprint"].ticket_filenames:
            return DaemonDecision(
                selected_stage="sprint",
                scans=scans,
                reason="Sprint contains actionable work.",
            )
        if by_stage["backlog"].ticket_filenames:
            return DaemonDecision(
                selected_stage="backlog",
                scans=scans,
                reason="Sprint is empty and backlog contains work to promote.",
            )
        if by_stage["draft"].ticket_filenames:
            return DaemonDecision(
                selected_stage="draft",
                scans=scans,
                reason="Sprint and backlog are empty, so drafts should be refined next.",
            )
        return DaemonDecision(
            selected_stage=None,
            scans=scans,
            reason="No actionable tickets found in sprint, backlog, or draft.",
        )

    def scan_stages(self) -> list[StageScan]:
        """Return stage snapshots in canonical order."""
        scans: list[StageScan] = []
        for stage in CANONICAL_STAGES:
            directory = stage_directory(self.project_path, self.project_config, stage)
            filenames = []
            if directory.exists():
                filenames = sorted(
                    item.name for item in directory.iterdir() if item.is_file() and item.suffix == ".md"
                )
            scans.append(StageScan(stage=stage, ticket_filenames=filenames))
        return scans
