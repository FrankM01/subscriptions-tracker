"""Subscription failures independent of HTTP and SQL drivers."""

from app.shared.domain.errors import ConflictError, InvalidOperationError, NotFoundError, StorageError


class SubscriptionNotFoundError(NotFoundError):
    pass


class RenewalConflictError(ConflictError):
    pass


class SubscriptionValidationError(InvalidOperationError):
    pass


class SubscriptionStorageError(StorageError):
    pass
