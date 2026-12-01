"""Expense errors independent of HTTP and persistence frameworks."""

from app.shared.domain.errors import ConflictError, InvalidOperationError, NotFoundError, StorageError


class ExpenseNotFoundError(NotFoundError):
    pass


class ExpenseConflictError(ConflictError):
    pass


class ExpenseClassificationError(InvalidOperationError):
    pass


class ExpenseValidationError(InvalidOperationError):
    pass


class ExpenseStorageError(StorageError):
    pass


DUPLICATE_NAME = "Ya existe ese nombre en el mismo nivel. Revisa también las categorías archivadas."
