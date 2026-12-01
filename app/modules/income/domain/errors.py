"""Income failures exposed through adapters, without HTTP dependencies."""

from app.shared.domain.errors import ConflictError, InvalidOperationError, NotFoundError, StorageError


class IncomeNotFoundError(NotFoundError):
    pass


class IncomeConflictError(ConflictError):
    pass


class IncomeValidationError(InvalidOperationError, ValueError):
    pass


class IncomeStorageError(StorageError):
    pass


DUPLICATE_NAME = "Ya existe una categoría con ese nombre. Revisa también las archivadas."
