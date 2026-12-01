"""Debt use cases orchestrated through transaction/query ports."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from uuid import uuid4

from pydantic import ValidationError

from app.modules.debts.application.ports import DebtStore
from app.modules.debts.domain.agreement import DebtState, PaymentAction, overdue_cutoff
from app.modules.debts.domain.errors import DebtValidationError
from app.modules.debts.domain.models import (
    Debt, DebtCreate, DebtDetail, DebtInstallment, DebtMonthlySummary,
    DebtPaymentConfirmation, DebtPaymentCorrection, DebtUpdate,
)
from app.modules.debts.domain.schedule import build_installments
from app.shared.domain.dates import today_in_lima


class DebtService:
    def __init__(self, store: DebtStore, *, clock: Callable[[], date] = today_in_lima) -> None:
        self._store = store
        self._clock = clock

    @staticmethod
    @contextmanager
    def _validation_errors() -> Iterator[None]:
        try:
            yield
        except ValidationError as error:
            raise DebtValidationError("Revisa las cuotas y el primer vencimiento del acuerdo.") from error

    def create(self, data: DebtCreate) -> DebtDetail:
        with self._validation_errors():
            today = self._clock()
            agreement = Debt(debt_id=uuid4(), **data.model_dump())
            state = DebtState(agreement, build_installments(agreement))
            with self._store.transaction() as unit:
                unit.add(state)
                result = state.detail(today)
            return result

    def get(self, debt_id: str) -> DebtDetail:
        with self._validation_errors():
            today = self._clock()
            with self._store.transaction(debt_id) as unit:
                result = unit.load(debt_id).detail(today)
            return result

    def list_all(self, is_active: bool | None = None) -> list[DebtDetail]:
        with self._validation_errors():
            today = self._clock()
            return [state.detail(today) for state in self._store.list_all(is_active)]

    def update(self, debt_id: str, data: DebtUpdate) -> DebtDetail:
        with self._validation_errors():
            today = self._clock()
            with self._store.transaction(debt_id) as unit:
                state, replace_schedule = unit.load(debt_id).updated(data)
                unit.save(state, replace_schedule=replace_schedule)
                result = state.detail(today)
            return result

    def list_installments(self, debt_id: str) -> list[DebtInstallment]:
        return self.get(debt_id).installments

    def _payment(self, debt_id: str, installment_id: str, action: PaymentAction,
                 paid_date: date | None) -> DebtInstallment:
        with self._validation_errors():
            today = self._clock()
            with self._store.transaction(debt_id) as unit:
                state, result = unit.load(debt_id).payment(installment_id, action, paid_date, today)
                unit.save(state)
            return result

    def confirm_payment(self, debt_id: str, installment_id: str, data: DebtPaymentConfirmation) -> DebtInstallment:
        return self._payment(debt_id, installment_id, "confirm", data.paid_date)

    def correct_payment(self, debt_id: str, installment_id: str, data: DebtPaymentCorrection) -> DebtInstallment:
        return self._payment(debt_id, installment_id, "correct", data.paid_date)

    def undo_payment(self, debt_id: str, installment_id: str) -> DebtInstallment:
        return self._payment(debt_id, installment_id, "undo", None)

    def get_monthly_summary(self, year: int, month: int) -> DebtMonthlySummary:
        with self._validation_errors():
            return self._store.monthly_summary(year, month, overdue_cutoff(year, month, self._clock()))
