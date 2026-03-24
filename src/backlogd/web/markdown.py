"""Conservative markdown rendering helpers for ticket previews."""

from __future__ import annotations

from markupsafe import Markup, escape


def render_ticket_markdown(body: str) -> Markup:
    """Render ticket markdown conservatively for safe preview."""
    lines: list[str] = []
    for raw_line in body.splitlines():
        line = escape(raw_line)
        if raw_line.startswith("## "):
            lines.append(f"<h2>{line[3:]}</h2>")
        elif raw_line.startswith("# "):
            lines.append(f"<h1>{line[2:]}</h1>")
        elif raw_line.startswith("- "):
            lines.append(f"<div class=\"md-list\">{line}</div>")
        elif raw_line.strip():
            lines.append(f"<p>{line}</p>")
        else:
            lines.append("<br>")
    return Markup("\n".join(lines))
