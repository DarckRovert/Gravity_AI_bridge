"""Gravity AI — Unified Entrypoint (FastAPI + Uvicorn)."""

from __future__ import annotations

import os
import uvicorn

from kernel.config import settings


def main() -> None:
    host = os.environ.get("GRAVITY_HOST", "127.0.0.1")
    port = int(os.environ.get("GRAVITY_PORT", str(settings.server_port)))
    uvicorn.run("server.app:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
