"""Stable ASGI entrypoint; application composition lives in bootstrap."""

from app.bootstrap import create_app


app = create_app()
