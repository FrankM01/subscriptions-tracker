"""Compatibility names until A12; commands now belong to DebtService."""

from app.modules.debts.adapters.persistence.store import SqlAlchemyDebtStore as DebtRepository
from app.modules.debts.domain.errors import DebtConflictError, DebtNotFoundError

__all__ = ["DebtRepository", "DebtConflictError", "DebtNotFoundError"]
