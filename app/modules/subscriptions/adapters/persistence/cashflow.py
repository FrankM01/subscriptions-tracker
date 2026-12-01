"""Module-owned actual cash movement projection; never filters archived parents."""
from datetime import date
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.sql import Select
from app.modules.subscriptions.adapters.persistence.records import RenewalRecord


def cashflow_total(start: date, end: date) -> Select:
    return select(func.coalesce(func.sum(cast(RenewalRecord.paid_amount_cents, BigInteger)), 0).label('amount_cents')).where(
        RenewalRecord.paid_date >= start, RenewalRecord.paid_date <= end,
    )
