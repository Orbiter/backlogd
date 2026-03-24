"""Agent plugin contract and runtime settings for backlogd."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence


@dataclass(slots=True)
class AgentTask:
    """A unit of work to hand to a coding agent."""

    ticket_id: str
    title: str
    body: str


@dataclass(slots=True)
class AgentResult:
    """A structured result returned by an agent adapter."""

    success: bool
    summary: str
    follow_up_required: bool = False


@dataclass(slots=True)
class ShellAgentAdapterSpec:
    """Contract metadata for one shell-based agent adapter."""

    name: str
    script_path: Path
    required_options: tuple[str, ...]
    accepts_prompt_argument: bool
    prompt_argument_position: str


@dataclass(slots=True)
class AgentBackendSettings:
    """Backend connection values passed through to shell adapters."""

    host: str
    port: int
    model: str


@dataclass(slots=True)
class AgentRuntimeSettings:
    """Resolved project-level agent runtime selection and backend values."""

    adapter: str
    backend: AgentBackendSettings

    def shell_option_pairs(self) -> tuple[tuple[str, str], ...]:
        """Return contract-aligned shell options for adapter invocation."""
        return (
            ("-m", self.backend.model),
            ("-h", self.backend.host),
            ("-p", str(self.backend.port)),
        )


class AgentPlugin(Protocol):
    """Plugin boundary for backlogd-managed coding agents."""

    name: str

    def run_task(self, task: AgentTask) -> AgentResult:
        """Execute one ticket-sized task."""


class StubAgent:
    """Built-in placeholder agent implementation."""

    name = "stub"

    def run_task(self, task: AgentTask) -> AgentResult:
        return AgentResult(
            success=True,
            summary=f"Stub agent accepted task {task.ticket_id}: {task.title}",
            follow_up_required=False,
        )


class AgentRegistry:
    """Registry for available agent plugins."""

    def __init__(self) -> None:
        self._plugins: dict[str, AgentPlugin] = {}

    def register(self, plugin: AgentPlugin) -> None:
        self._plugins[plugin.name] = plugin

    def get(self, name: str) -> AgentPlugin:
        return self._plugins[name]

    def names(self) -> list[str]:
        return sorted(self._plugins)


SHELL_ADAPTER_REQUIRED_OPTIONS = ("-m", "-h", "-p")
SHELL_ADAPTER_PROMPT_POSITION = "final-argument"
DEFAULT_AGENT_BACKEND_HOST = "localhost"
DEFAULT_AGENT_BACKEND_PORT = 11434
DEFAULT_AGENT_BACKEND_MODEL = "qwen3.5:4b"
DEFAULT_AGENT_RUNTIME_ADAPTER = "opx"


def discover_shell_agent_adapters(agents_root: str | Path) -> list[ShellAgentAdapterSpec]:
    """Discover local shell adapters from the agents directory."""
    root = Path(agents_root)
    if not root.exists():
        return []

    adapters: list[ShellAgentAdapterSpec] = []
    for item in sorted(root.iterdir(), key=lambda path: path.name):
        if not item.is_file() or item.suffix != ".sh":
            continue
        adapters.append(
            ShellAgentAdapterSpec(
                name=item.stem,
                script_path=item,
                required_options=SHELL_ADAPTER_REQUIRED_OPTIONS,
                accepts_prompt_argument=True,
                prompt_argument_position=SHELL_ADAPTER_PROMPT_POSITION,
            )
        )
    return adapters


def load_agent_runtime_settings(project_config: dict) -> AgentRuntimeSettings:
    """Resolve agent runtime settings from project config with bootstrap defaults."""
    runtime_data = project_config.get("agent-runtime", {})
    if not isinstance(runtime_data, dict):
        runtime_data = {}

    backend_data = runtime_data.get("backend", {})
    if not isinstance(backend_data, dict):
        backend_data = {}

    adapter = runtime_data.get("adapter")
    if not isinstance(adapter, str) or not adapter.strip():
        adapter = DEFAULT_AGENT_RUNTIME_ADAPTER

    host = backend_data.get("host")
    if not isinstance(host, str) or not host.strip():
        host = DEFAULT_AGENT_BACKEND_HOST

    port = backend_data.get("port")
    if not isinstance(port, int) or port <= 0:
        port = DEFAULT_AGENT_BACKEND_PORT

    model = backend_data.get("model")
    if not isinstance(model, str) or not model.strip():
        model = DEFAULT_AGENT_BACKEND_MODEL

    return AgentRuntimeSettings(
        adapter=adapter,
        backend=AgentBackendSettings(host=host, port=port, model=model),
    )


def validate_agent_runtime_settings(
    project_config: dict,
    available_adapters: Sequence[str] | None = None,
) -> list[str]:
    """Return validation issues for optional agent-runtime configuration."""
    runtime_data = project_config.get("agent-runtime")
    if runtime_data is None:
        return []
    if not isinstance(runtime_data, dict):
        return ["agent-runtime must be an object."]

    errors: list[str] = []
    adapter = runtime_data.get("adapter")
    if not isinstance(adapter, str) or not adapter.strip():
        errors.append("agent-runtime.adapter must be a non-empty string.")
    elif available_adapters is not None and available_adapters and adapter not in available_adapters:
        errors.append(f"agent-runtime.adapter references unknown adapter: {adapter}.")

    backend_data = runtime_data.get("backend")
    if backend_data is None:
        errors.append("agent-runtime.backend must be provided.")
        return errors
    if not isinstance(backend_data, dict):
        errors.append("agent-runtime.backend must be an object.")
        return errors

    host = backend_data.get("host")
    if not isinstance(host, str) or not host.strip():
        errors.append("agent-runtime.backend.host must be a non-empty string.")

    port = backend_data.get("port")
    if not isinstance(port, int) or port <= 0:
        errors.append("agent-runtime.backend.port must be a positive integer.")

    model = backend_data.get("model")
    if not isinstance(model, str) or not model.strip():
        errors.append("agent-runtime.backend.model must be a non-empty string.")

    return errors
