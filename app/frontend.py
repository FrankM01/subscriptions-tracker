"""Temporary compatibility exports; remove after migration in A12."""

from app.shared.http.frontend import (
    mount_frontend,
)

__all__ = ['mount_frontend']
