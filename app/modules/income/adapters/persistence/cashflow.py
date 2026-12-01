"""Module-owned actual cash movement projection; never filters archived parents."""
from datetime import date
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.sql import Select
from app.modules.income.adapters.persistence.records import IncomeRecord


def cashflow_total(start: date, end: date) -> Select:
    return select(func.coalesce(func.sum(cast(IncomeRecord.amount_cents, BigInteger)), 0).label('amount_cents')).where(
        IncomeRecord.received_date >= start, IncomeRecord.received_date <= end, IncomeRecord.is_voided.is_(False),
    )
