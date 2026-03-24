"""Central project-settings validation for managed backlogd projects."""

from __future__ import annotations

from backlogd.agents import validate_agent_runtime_settings
from backlogd.autonomy_config import validate_autonomy_policy_settings
from backlogd.llm import validate_llm_function_settings


CANONICAL_STAGES = ("draft", "backlog", "sprint", "gate", "ready", "done", "deployed", "discarded")


def validate_project_settings(
    settings_data: dict,
    available_adapters: list[str] | None = None,
) -> list[str]:
    """Return configuration issues that should be visible across web, daemon, and tests."""
    errors: list[str] = []
    project_root = settings_data.get("project-root")
    if not isinstance(project_root, str) or not project_root.strip():
        errors.append("Missing project-root.")

    stage_mappings = settings_data.get("stage-mappings", {})
    if not isinstance(stage_mappings, dict):
        errors.append("stage-mappings must be an object.")
    else:
        for stage in CANONICAL_STAGES:
            folder_name = stage_mappings.get(stage)
            if not isinstance(folder_name, str) or not folder_name.strip():
                errors.append(f"Missing stage mapping for {stage}.")

    moderation = settings_data.get("moderation", {})
    if moderation and not isinstance(moderation, dict):
        errors.append("moderation must be an object when provided.")

    errors.extend(validate_autonomy_policy_settings(settings_data, available_adapters=available_adapters))
    errors.extend(validate_agent_runtime_settings(settings_data, available_adapters=available_adapters))
    errors.extend(validate_llm_function_settings(settings_data, "draft-assist"))
    return errors
