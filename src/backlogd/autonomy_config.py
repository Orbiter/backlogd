"""Configuration helpers for project-level autonomous execution policy."""

from __future__ import annotations

from dataclasses import dataclass

from backlogd.agents import DEFAULT_AGENT_RUNTIME_ADAPTER


DEFAULT_AUTONOMY_ENABLED = False
DEFAULT_AUTONOMY_LOOP_INTERVAL_SECONDS = 30
DEFAULT_AUTONOMY_CONCURRENCY = 1
DEFAULT_AUTONOMY_RETRY_LIMIT = 1
DEFAULT_AUTONOMY_STALE_CLAIM_TIMEOUT_SECONDS = 900


@dataclass(slots=True)
class AutonomyPolicySettings:
    """Resolved project-level autonomy policy values."""

    enabled: bool
    loop_interval_seconds: int
    default_agent: str
    concurrency: int
    retry_limit: int
    stale_claim_timeout_seconds: int
    validation_commands: list[str]
    escalate_on_timeout: bool
    escalate_on_nonzero_exit: bool


def load_autonomy_policy_settings(project_config: dict) -> AutonomyPolicySettings:
    """Resolve autonomy policy settings with safe bootstrap defaults."""
    autonomy_data = project_config.get("autonomy", {})
    if not isinstance(autonomy_data, dict):
        autonomy_data = {}

    enabled = autonomy_data.get("enabled")
    if not isinstance(enabled, bool):
        enabled = DEFAULT_AUTONOMY_ENABLED

    loop_interval = autonomy_data.get("loop-interval-seconds")
    if not isinstance(loop_interval, int) or loop_interval <= 0:
        loop_interval = DEFAULT_AUTONOMY_LOOP_INTERVAL_SECONDS

    default_agent = autonomy_data.get("default-agent")
    if not isinstance(default_agent, str) or not default_agent.strip():
        default_agent = DEFAULT_AGENT_RUNTIME_ADAPTER

    concurrency = autonomy_data.get("concurrency")
    if not isinstance(concurrency, int) or concurrency <= 0:
        concurrency = DEFAULT_AUTONOMY_CONCURRENCY

    retry_limit = autonomy_data.get("retry-limit")
    if not isinstance(retry_limit, int) or retry_limit < 0:
        retry_limit = DEFAULT_AUTONOMY_RETRY_LIMIT

    stale_claim_timeout = autonomy_data.get("stale-claim-timeout-seconds")
    if not isinstance(stale_claim_timeout, int) or stale_claim_timeout <= 0:
        stale_claim_timeout = DEFAULT_AUTONOMY_STALE_CLAIM_TIMEOUT_SECONDS

    validation_commands = autonomy_data.get("validation-commands")
    if not isinstance(validation_commands, list) or any(
        not isinstance(item, str) or not item.strip() for item in validation_commands
    ):
        validation_commands = []

    escalation_policy = autonomy_data.get("escalation-policy", {})
    if not isinstance(escalation_policy, dict):
        escalation_policy = {}
    escalate_on_timeout = escalation_policy.get("on-timeout")
    if not isinstance(escalate_on_timeout, bool):
        escalate_on_timeout = True
    escalate_on_nonzero_exit = escalation_policy.get("on-nonzero-exit")
    if not isinstance(escalate_on_nonzero_exit, bool):
        escalate_on_nonzero_exit = False

    return AutonomyPolicySettings(
        enabled=enabled,
        loop_interval_seconds=loop_interval,
        default_agent=default_agent,
        concurrency=concurrency,
        retry_limit=retry_limit,
        stale_claim_timeout_seconds=stale_claim_timeout,
        validation_commands=validation_commands,
        escalate_on_timeout=escalate_on_timeout,
        escalate_on_nonzero_exit=escalate_on_nonzero_exit,
    )


def validate_autonomy_policy_settings(
    project_config: dict,
    *,
    available_adapters: list[str] | None = None,
) -> list[str]:
    """Return validation issues for an optional autonomy policy block."""
    autonomy_data = project_config.get("autonomy")
    if autonomy_data is None:
        return []
    if not isinstance(autonomy_data, dict):
        return ["autonomy must be an object."]

    errors: list[str] = []
    enabled = autonomy_data.get("enabled")
    if enabled is not None and not isinstance(enabled, bool):
        errors.append("autonomy.enabled must be a boolean.")

    loop_interval = autonomy_data.get("loop-interval-seconds")
    if loop_interval is not None and (not isinstance(loop_interval, int) or loop_interval <= 0):
        errors.append("autonomy.loop-interval-seconds must be a positive integer.")

    default_agent = autonomy_data.get("default-agent")
    if default_agent is not None:
        if not isinstance(default_agent, str) or not default_agent.strip():
            errors.append("autonomy.default-agent must be a non-empty string.")
        elif available_adapters is not None and available_adapters and default_agent not in available_adapters:
            errors.append(f"autonomy.default-agent references unknown adapter: {default_agent}.")

    concurrency = autonomy_data.get("concurrency")
    if concurrency is not None and (not isinstance(concurrency, int) or concurrency <= 0):
        errors.append("autonomy.concurrency must be a positive integer.")

    retry_limit = autonomy_data.get("retry-limit")
    if retry_limit is not None and (not isinstance(retry_limit, int) or retry_limit < 0):
        errors.append("autonomy.retry-limit must be a non-negative integer.")

    stale_claim_timeout = autonomy_data.get("stale-claim-timeout-seconds")
    if stale_claim_timeout is not None and (
        not isinstance(stale_claim_timeout, int) or stale_claim_timeout <= 0
    ):
        errors.append("autonomy.stale-claim-timeout-seconds must be a positive integer.")

    validation_commands = autonomy_data.get("validation-commands")
    if validation_commands is not None:
        if not isinstance(validation_commands, list):
            errors.append("autonomy.validation-commands must be a list of non-empty strings.")
        elif any(not isinstance(item, str) or not item.strip() for item in validation_commands):
            errors.append("autonomy.validation-commands must be a list of non-empty strings.")

    escalation_policy = autonomy_data.get("escalation-policy")
    if escalation_policy is not None:
        if not isinstance(escalation_policy, dict):
            errors.append("autonomy.escalation-policy must be an object.")
        else:
            on_timeout = escalation_policy.get("on-timeout")
            if on_timeout is not None and not isinstance(on_timeout, bool):
                errors.append("autonomy.escalation-policy.on-timeout must be a boolean.")
            on_nonzero_exit = escalation_policy.get("on-nonzero-exit")
            if on_nonzero_exit is not None and not isinstance(on_nonzero_exit, bool):
                errors.append("autonomy.escalation-policy.on-nonzero-exit must be a boolean.")

    return errors
