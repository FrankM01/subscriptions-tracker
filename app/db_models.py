"""Transitional metadata registration and ORM imports until A12."""

from app.shared.infrastructure.database import Base
from app.modules.subscriptions.adapters.persistence.records import SubscriptionRecord, RenewalRecord
from app.modules.debts.adapters.persistence.records import DebtRecord, DebtInstallmentRecord
from app.modules.utilities.adapters.persistence.records import UtilityRecord, UtilityEntryRecord
from app.modules.expenses.adapters.persistence.records import (
    ExpenseCategoryRecord, ExpenseSubcategoryRecord, ExpenseRecord,
)

__all__ = ["Base", "SubscriptionRecord", "RenewalRecord", "DebtRecord", "DebtInstallmentRecord",
           "UtilityRecord", "UtilityEntryRecord", "ExpenseCategoryRecord", "ExpenseSubcategoryRecord", "ExpenseRecord"]
