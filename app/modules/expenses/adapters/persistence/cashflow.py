"""Module-owned actual cash movement projection; never filters archived parents."""
from datetime import date
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.sql import Select
from app.modules.expenses.adapters.persistence.records import ExpenseRecord


def cashflow_total(start: date, end: date) -> Select:
    return select(func.coalesce(func.sum(cast(ExpenseRecord.total_amount_cents, BigInteger)), 0).label('amount_cents')).where(
        ExpenseRecord.expense_date >= start, ExpenseRecord.expense_date <= end, ExpenseRecord.is_voided.is_(False),
    )
