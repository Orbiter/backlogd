"""Local development entrypoint for the Flask app."""

from __future__ import annotations

import os

from .app import create_app


def main() -> None:
    app = create_app()
    app.run(
        host=os.environ.get("BACKLOGD_HOST", "0.0.0.0"),
        port=int(os.environ.get("BACKLOGD_PORT", "5001")),
        debug=os.environ.get("BACKLOGD_DEBUG", "").lower() in {"1", "true", "yes"},
    )


if __name__ == "__main__":
    main()
