"""Temporary compatibility exports; remove after migration in A12."""

from app.shared.domain.dates import (
    PRODUCT_TIMEZONE,
    today_in_lima,
)

__all__ = ['PRODUCT_TIMEZONE', 'today_in_lima']
