"""Shared operator-facing ticket problem classification helpers."""

from __future__ import annotations


def ticket_issue_category_for_error(error: str | None, *, legacy_format: bool = False) -> str | None:
    """Classify a ticket parsing or safety error into a stable operator-facing category."""
    if not error:
        return None
    if "Unsafe" in error:
        return "unsafe-path"
    if legacy_format or "Missing YAML front matter" in error:
        return "legacy"
    if "Missing required string field" in error:
        return "incomplete"
    return "malformed"


def ticket_issue_reason_for_error(error: str | None, *, legacy_format: bool = False) -> str | None:
    """Return the operator-facing reason string for a ticket issue category."""
    category = ticket_issue_category_for_error(error, legacy_format=legacy_format)
    if category == "legacy":
        return "Legacy markdown note that should be normalized before backlogd can execute it."
    if category == "unsafe-path":
        return "Unsafe ticket path or stage mapping. backlogd will not open this file."
    if category == "incomplete":
        return "Structured ticket is incomplete and missing required metadata."
    if category == "malformed":
        return "Ticket metadata is malformed and needs repair before backlogd can execute it."
    return None


def ticket_issue_guidance_for_error(error: str | None, *, legacy_format: bool = False) -> list[str]:
    """Return normalization guidance for a classified ticket issue."""
    category = ticket_issue_category_for_error(error, legacy_format=legacy_format)
    if category == "legacy":
        return [
            "Add YAML front matter with id, title, stage, and status.",
            "Keep the existing markdown body, then add Summary, Why, Scope, Acceptance Criteria, and Definition Of Done sections.",
            "Save the normalized ticket in the correct stage folder before promoting it.",
        ]
    if category == "incomplete":
        return [
            "Fill in the missing required front-matter fields first.",
            "Confirm the ticket still has Summary, Why, Scope, Acceptance Criteria, and Definition Of Done sections.",
            "Reload the ticket detail page to confirm backlogd can parse it cleanly.",
        ]
    if category == "malformed":
        return [
            "Repair the front matter so each metadata line uses key: value format.",
            "Keep list fields consistently formatted instead of mixing scalar and list values.",
            "Reload the ticket detail page after the metadata repair.",
        ]
    return []
