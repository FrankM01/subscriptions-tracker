"""Compatibility exports until A12."""

from app.modules.subscriptions.adapters.http.router import get_service, router

__all__ = ["get_service", "router"]
