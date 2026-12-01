"""Debt failures independent of transport and persistence frameworks."""

from app.shared.domain.errors import ConflictError, InvalidOperationError, NotFoundError, StorageError


class DebtNotFoundError(NotFoundError):
    pass


class DebtConflictError(ConflictError):
    pass


class DebtValidationError(InvalidOperationError):
    pass


class DebtStorageError(StorageError):
    pass
