"""Framework-independent failures carrying only safe, public messages.

Modules may specialize these errors while retaining their existing messages.
Translate raw database/driver exceptions at the persistence boundary, never
pass their text to these constructors. Legacy modules migrate in A3–A6.
"""


class ApplicationError(Exception):
    """Base for explicit business/application failures."""


class NotFoundError(ApplicationError):
    """The requested resource does not exist."""


class ConflictError(ApplicationError):
    """The operation conflicts with the resource's current state."""


class InvalidOperationError(ApplicationError):
    """The requested operation violates a business validation rule."""


class StorageError(ApplicationError):
    """Persistence failed; the message must be sanitized by its adapter."""
