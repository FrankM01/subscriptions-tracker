"""Debt-specific persistence ports; no ORM/session types cross this boundary."""

from contextlib import AbstractContextManager
from datetime import date
from typing import Protocol

from app.modules.debts.domain.agreement import DebtState
from app.modules.debts.domain.models import DebtMonthlySummary


class DebtSession(Protocol):
    def load(self, debt_id: str) -> DebtState: ...
    def add(self, state: DebtState) -> None: ...
    def save(self, state: DebtState, *, replace_schedule: bool = False) -> None: ...


class DebtStore(Protocol):
    def transaction(self, debt_id: str | None = None) -> AbstractContextManager[DebtSession]: ...
    def list_all(self, is_active: bool | None = None) -> list[DebtState]: ...
    def monthly_summary(self, year: int, month: int, overdue_before: date) -> DebtMonthlySummary: ...
