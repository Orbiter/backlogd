"""Stage transition rules for backlogd."""

from __future__ import annotations


DEFAULT_STAGE_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"backlog", "discarded"},
    "backlog": {"sprint", "draft", "discarded"},
    "sprint": {"ready", "backlog", "gate", "discarded"},
    "gate": {"sprint", "discarded"},
    "ready": {"done", "sprint", "discarded"},
    "done": {"deployed", "ready", "discarded"},
    "deployed": set(),
    "discarded": set(),
}


def allowed_transitions(config: dict | None = None) -> dict[str, set[str]]:
    """Return transition rules, including optional config overrides.

    Overrides replace a stage's allowed targets wholesale so operators can tighten or loosen
    workflow movement intentionally without mutating the canonical defaults in place.
    """
    transitions = {
        stage: set(targets)
        for stage, targets in DEFAULT_STAGE_TRANSITIONS.items()
    }
    overrides = (config or {}).get("transitions", {})
    if isinstance(overrides, dict):
        for stage, targets in overrides.items():
            if isinstance(stage, str) and isinstance(targets, list):
                transitions[stage] = {
                    target for target in targets if isinstance(target, str)
                }
    return transitions


def validate_stage_transition(
    from_stage: str, to_stage: str, config: dict | None = None
) -> tuple[bool, str | None]:
    """Validate a stage transition and explain denials for operator-visible errors."""
    transitions = allowed_transitions(config)

    if from_stage not in transitions:
        return False, f"Unknown source stage: {from_stage}"
    if to_stage not in transitions:
        return False, f"Unknown target stage: {to_stage}"
    if to_stage not in transitions[from_stage]:
        return False, f"Transition from {from_stage} to {to_stage} is not allowed"
    return True, None
