"""Module-owned actual cash movement projection; never filters archived parents."""
from datetime import date
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.sql import Select
from app.modules.debts.adapters.persistence.records import DebtInstallmentRecord


def cashflow_total(start: date, end: date) -> Select:
    return select(func.coalesce(func.sum(cast(DebtInstallmentRecord.amount_cents, BigInteger)), 0).label('amount_cents')).where(
        DebtInstallmentRecord.paid_date >= start, DebtInstallmentRecord.paid_date <= end,
    )
