"""Explicit, connection-free registration of all persisted business records."""

from sqlalchemy import MetaData
from app.shared.infrastructure.database import Base


def register_orm_models() -> MetaData:
    """Load every record once through Python's module cache and return shared metadata."""
    from app.modules.subscriptions.adapters.persistence import records as subscriptions
    from app.modules.debts.adapters.persistence import records as debts
    from app.modules.utilities.adapters.persistence import records as utilities
    from app.modules.expenses.adapters.persistence import records as expenses
    from app.modules.income.adapters.persistence import records as income

    return Base.metadata
