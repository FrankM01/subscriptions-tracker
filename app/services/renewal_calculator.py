"""Compatibility exports until A12."""

from app.modules.subscriptions.domain.schedule import calculate_next_renewal_date

__all__ = ['calculate_next_renewal_date']
