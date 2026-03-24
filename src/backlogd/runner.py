"""Shell-agent runner and durable session capture for backlogd."""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from backlogd.agents import AgentRuntimeSettings, AgentTask, ShellAgentAdapterSpec, discover_shell_agent_adapters


@dataclass(slots=True)
class AgentRunRecord:
    """Structured result for one shell-agent execution attempt."""

    run_id: str
    adapter: str
    model: str
    ticket_id: str
    ticket_title: str
    prompt: str
    started_at: str
    finished_at: str
    duration_ms: int
    exit_code: int | None
    timed_out: bool
    success: bool
    outcome: str
    stdout: str
    stderr: str


class AgentRunnerError(ValueError):
    """Raised when the shell-agent runner cannot execute safely."""


class ShellAgentRunner:
    """Execute configured shell adapters and persist structured run records."""

    def __init__(self, *, agents_root: str | Path, state_root: str | Path) -> None:
        self.agents_root = Path(agents_root)
        self.state_root = Path(state_root)
        self.runs_root = self.state_root / "agent-runs"

    def run(
        self,
        *,
        run_id: str,
        runtime: AgentRuntimeSettings,
        task: AgentTask,
        prompt: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> AgentRunRecord:
        """Execute one ticket-sized run through the selected shell adapter."""
        adapter = self._resolve_adapter(runtime.adapter)
        started = _utc_now()
        effective_prompt = prompt or default_agent_prompt(task)
        command = [str(adapter.script_path)]
        for option, value in runtime.shell_option_pairs():
            command.extend([option, value])
        command.append(effective_prompt)

        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                cwd=self.agents_root.parent,
            )
            finished = _utc_now()
            record = AgentRunRecord(
                run_id=run_id,
                adapter=adapter.name,
                model=runtime.backend.model,
                ticket_id=task.ticket_id,
                ticket_title=task.title,
                prompt=effective_prompt,
                started_at=started.isoformat(),
                finished_at=finished.isoformat(),
                duration_ms=int((finished - started).total_seconds() * 1000),
                exit_code=completed.returncode,
                timed_out=False,
                success=completed.returncode == 0,
                outcome="success" if completed.returncode == 0 else "agent-exit-nonzero",
                stdout=completed.stdout,
                stderr=completed.stderr,
            )
        except subprocess.TimeoutExpired as exc:
            finished = _utc_now()
            record = AgentRunRecord(
                run_id=run_id,
                adapter=adapter.name,
                model=runtime.backend.model,
                ticket_id=task.ticket_id,
                ticket_title=task.title,
                prompt=effective_prompt,
                started_at=started.isoformat(),
                finished_at=finished.isoformat(),
                duration_ms=int((finished - started).total_seconds() * 1000),
                exit_code=None,
                timed_out=True,
                success=False,
                outcome="timeout",
                stdout=_coerce_timeout_stream(exc.stdout),
                stderr=_coerce_timeout_stream(exc.stderr),
                )
        self._save(record)
        return record

    def load_record(self, run_id: str) -> AgentRunRecord:
        """Load a previously persisted run record by id."""
        path = self.runs_root / f"{run_id}.json"
        if not path.exists():
            raise AgentRunnerError(f"Unknown run record: {run_id}")
        return AgentRunRecord(**json.loads(path.read_text(encoding="utf-8")))

    def _resolve_adapter(self, adapter_name: str) -> ShellAgentAdapterSpec:
        for adapter in discover_shell_agent_adapters(self.agents_root):
            if adapter.name == adapter_name:
                return adapter
        raise AgentRunnerError(f"Unknown shell adapter: {adapter_name}")

    def _save(self, record: AgentRunRecord) -> None:
        self.runs_root.mkdir(parents=True, exist_ok=True)
        path = self.runs_root / f"{record.run_id}.json"
        path.write_text(json.dumps(asdict(record), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def default_agent_prompt(task: AgentTask) -> str:
    """Build the narrow bootstrap prompt until richer prompt assembly exists."""
    return "\n".join(
        [
            f"Ticket {task.ticket_id}: {task.title}",
            "",
            task.body.strip(),
        ]
    ).strip()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_timeout_stream(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
