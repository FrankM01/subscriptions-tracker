"""Public utility failures independent of HTTP and database drivers."""

from app.shared.domain.errors import ConflictError, InvalidOperationError, NotFoundError, StorageError


class UtilityNotFoundError(NotFoundError):
    pass


class UtilityEntryConflictError(ConflictError):
    pass


class UtilityValidationError(InvalidOperationError):
    pass


class UtilityStorageError(StorageError):
    pass
