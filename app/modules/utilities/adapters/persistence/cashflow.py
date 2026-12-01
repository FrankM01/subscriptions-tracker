"""Module-owned actual cash movement projection; never filters archived parents."""
from datetime import date
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.sql import Select
from app.modules.utilities.adapters.persistence.records import UtilityEntryRecord


def cashflow_total(start: date, end: date) -> Select:
    return select(func.coalesce(func.sum(cast(UtilityEntryRecord.amount_cents, BigInteger)), 0).label('amount_cents')).where(
        UtilityEntryRecord.paid_date >= start, UtilityEntryRecord.paid_date <= end,
    )
