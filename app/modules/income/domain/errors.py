"""Income failures exposed through adapters, without HTTP dependencies."""


class IncomeNotFoundError(Exception):
    pass


class IncomeConflictError(Exception):
    pass


class IncomeValidationError(ValueError):
    pass


class IncomeStorageError(Exception):
    pass
