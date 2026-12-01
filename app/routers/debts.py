"""Compatibility exports until A12; HTTP implementation belongs to Deudas."""

from app.modules.debts.adapters.http.router import get_service, router

__all__ = ["get_service", "router"]
