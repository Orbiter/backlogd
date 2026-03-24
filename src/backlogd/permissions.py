"""Permissions model for moderator and automation actions."""

from __future__ import annotations


ROLE_PERMISSIONS: dict[str, set[str]] = {
    "moderator": {
        "edit-ticket",
        "move-ticket",
        "approve-gate",
        "reject-gate",
        "promote-backlog",
        "accept-ready",
        "deploy-done",
    },
    "automation": {
        "edit-ticket",
        "move-ticket",
        "promote-backlog",
    },
    "viewer": set(),
}


def allowed_actions(role: str, config: dict | None = None) -> set[str]:
    """Return allowed actions for a role under the current config."""
    actions = set(ROLE_PERMISSIONS.get(role, set()))
    moderation = (config or {}).get("moderation", {})
    if role == "automation":
        if not moderation.get("auto-promote-backlog-to-sprint", False):
            actions.discard("promote-backlog")
        if moderation.get("auto-accept-ready", False):
            actions.add("accept-ready")
        if moderation.get("auto-deploy-done", False):
            actions.add("deploy-done")
    return actions


def can(role: str, action: str, config: dict | None = None) -> bool:
    """Check if a role may perform an action."""
    return action in allowed_actions(role, config)
