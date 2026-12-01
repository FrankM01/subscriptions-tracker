"""Neutral reporting snapshot shared by persistence and income calculations."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class IncomeReportRow:
    category_id: str
    category_name: str
    account_id: str
    account_name: str
    received_date: date
    amount_cents: int
