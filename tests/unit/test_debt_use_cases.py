"""Debt behavior through in-memory ports, with no HTTP or database dependencies."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from app.modules.debts.application.ports import DebtSession
from app.modules.debts.application.service import DebtService
from app.modules.debts.domain.agreement import DebtState
from app.modules.debts.domain.errors import (
    DebtConflictError, DebtNotFoundError, DebtStorageError, DebtValidationError,
)
from app.modules.debts.domain.models import (
    DebtCreate, DebtMonthlySummary, DebtPaymentConfirmation, DebtPaymentCorrection, DebtUpdate,
)


class MemorySession:
    def __init__(self, states: dict[str, DebtState], events: list[str]) -> None:
        self.states = states
        self.events = events
        self.closed = False

    def load(self, debt_id: str) -> DebtState:
        assert not self.closed
        if debt_id not in self.states:
            raise DebtNotFoundError("Deuda no encontrada.")
        self.events.append("load")
        return self.states[debt_id]

    def add(self, state: DebtState) -> None:
        assert not self.closed
        self.events.append("add")
        self.states[str(state.agreement.debt_id)] = deepcopy(state)

    def save(self, state: DebtState, *, replace_schedule: bool = False) -> None:
        assert not self.closed
        self.events.append("replace" if replace_schedule else "save")
        self.states[str(state.agreement.debt_id)] = deepcopy(state)


class MemoryStore:
    def __init__(self) -> None:
        self.states: dict[str, DebtState] = {}
        self.events: list[str] = []
        self.fail_commit = False
        self.summary_calls: list[tuple[int, int, date]] = []

    @contextmanager
    def transaction(self, debt_id: str | None = None) -> Iterator[DebtSession]:
        self.events.append("begin")
        unit = MemorySession(deepcopy(self.states), self.events)
        try:
            yield unit
            if self.fail_commit:
                raise DebtStorageError("No se pudo acceder a las deudas.")
            self.states = unit.states
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise
        finally:
            unit.closed = True

    def list_all(self, is_active: bool | None = None) -> list[DebtState]:
        return [deepcopy(row) for row in self.states.values()
                if is_active is None or row.agreement.is_active == is_active]

    def monthly_summary(self, year: int, month: int, overdue_before: date) -> DebtMonthlySummary:
        self.summary_calls.append((year, month, overdue_before))
        return DebtMonthlySummary(
            year=year, month=month, pending_count=0, paid_count=0,
            total_pending=Decimal("0.00"), total_paid=Decimal("0.00"),
            overdue_before_month_count=0, total_overdue_before_month=Decimal("0.00"),
        )


@pytest.fixture
def use_cases():
    store = MemoryStore()
    clock = [date(2030, 1, 31)]
    return DebtService(store, clock=lambda: clock[0]), store, clock


def agreement(**changes) -> DebtCreate:
    return DebtCreate.model_validate({
        "name": "Préstamo", "creditor": "Persona", "installment_amount": Decimal("6.00"),
        "total_installments": 3, "previously_paid_installments": 1,
        "first_due_date": date(2030, 1, 31), **changes,
    })


def test_declared_progress_calendar_balance_and_overdue_use_injected_clock(use_cases):
    service, store, clock = use_cases
    result = service.create(agreement())
    assert result.paid_installments == 1
    assert result.remaining_balance == Decimal("12.00")
    assert [row.number for row in result.installments] == [2, 3]
    assert [row.due_date for row in result.installments] == [date(2030, 1, 31), date(2030, 2, 28)]
    assert result.overdue_installments == 0
    assert store.events == ["begin", "add", "commit"]
    clock[0] = date(2030, 3, 1)
    assert service.get(str(result.debt_id)).overdue_installments == 2
    assert service.list_all()[0].overdue_installments == 2


def test_archived_debt_can_be_paid_corrected_settled_and_reopened(use_cases):
    service, _, clock = use_cases
    debt = service.create(agreement())
    uid = str(debt.debt_id)
    service.update(uid, DebtUpdate(is_active=False))
    assert service.list_all(True) == []
    assert len(service.list_all(False)) == 1
    iid = str(debt.installments[1].installment_id)
    paid = service.confirm_payment(uid, iid, DebtPaymentConfirmation())
    assert paid.paid_date == clock[0]  # future real-world date, independent of HTTP validation
    corrected = service.correct_payment(uid, iid, DebtPaymentCorrection(paid_date=date(2030, 1, 1)))
    assert corrected.paid_date == date(2030, 1, 1)
    service.confirm_payment(uid, str(debt.installments[0].installment_id), DebtPaymentConfirmation())
    final = service.get(uid)
    assert final.remaining_balance == Decimal("0.00")
    assert final.status == "settled" and final.next_due_date is None
    assert final.paid_installments == 3 and not final.schedule_editable
    service.undo_payment(uid, iid)
    reopened = service.get(uid)
    assert reopened.status == "pending" and reopened.remaining_balance == Decimal("6.00")


def test_schedule_change_with_payment_rolls_back_metadata_then_undo_allows_replacement(use_cases):
    service, store, _ = use_cases
    debt = service.create(agreement())
    uid, iid = str(debt.debt_id), str(debt.installments[0].installment_id)
    service.confirm_payment(uid, iid, DebtPaymentConfirmation())
    with pytest.raises(DebtConflictError, match="No se puede cambiar"):
        service.update(uid, DebtUpdate(name="No guardar", installment_amount=Decimal("20")))
    assert store.events[-1] == "rollback"
    assert service.get(uid).name == "Préstamo"
    renamed = service.update(uid, DebtUpdate(name="Nuevo nombre", notes="  nota  "))
    assert renamed.notes == "nota" and renamed.name == "Nuevo nombre"
    service.undo_payment(uid, iid)
    changed = service.update(uid, DebtUpdate(installment_amount=Decimal("20")))
    assert changed.remaining_balance == Decimal("40.00")
    assert {row.installment_id for row in debt.installments}.isdisjoint(
        row.installment_id for row in changed.installments)
    assert "replace" in store.events


@pytest.mark.parametrize("operation", ["correct", "undo", "duplicate"])
def test_payment_conflicts_leave_the_snapshot_unchanged(use_cases, operation):
    service, store, _ = use_cases
    debt = service.create(agreement())
    uid, iid = str(debt.debt_id), str(debt.installments[0].installment_id)
    if operation == "duplicate":
        service.confirm_payment(uid, iid, DebtPaymentConfirmation())
    before = deepcopy(store.states)
    with pytest.raises(DebtConflictError):
        if operation == "correct":
            service.correct_payment(uid, iid, DebtPaymentCorrection(paid_date=date(2029, 12, 31)))
        elif operation == "undo":
            service.undo_payment(uid, iid)
        else:
            service.confirm_payment(uid, iid, DebtPaymentConfirmation())
    assert store.states == before
    assert store.events[-1] == "rollback"


@pytest.mark.parametrize("operation", ["confirm", "correct"])
def test_core_rejects_future_payment_without_relying_on_http(use_cases, operation):
    service, store, _ = use_cases
    debt = service.create(agreement())
    uid, iid = str(debt.debt_id), str(debt.installments[0].installment_id)
    if operation == "correct":
        service.confirm_payment(uid, iid, DebtPaymentConfirmation())
    before = deepcopy(store.states)
    with pytest.raises(DebtValidationError, match="no puede estar en el futuro"):
        if operation == "confirm":
            service.confirm_payment(uid, iid, DebtPaymentConfirmation(paid_date=date(2030, 2, 1)))
        else:
            service.correct_payment(uid, iid, DebtPaymentCorrection(paid_date=date(2030, 2, 1)))
    assert store.states == before


def test_invalid_merged_agreement_has_existing_public_message_and_rolls_back(use_cases):
    service, store, _ = use_cases
    debt = service.create(agreement())
    before = deepcopy(store.states)
    with pytest.raises(DebtValidationError, match="Revisa las cuotas y el primer vencimiento"):
        service.update(str(debt.debt_id), DebtUpdate(name="No guardar", first_due_date=None))
    assert store.states == before
    assert store.events[-1] == "rollback"


@pytest.mark.parametrize("operation", ["create", "update", "confirm"])
def test_failed_commit_never_returns_success_or_changes_saved_state(use_cases, operation):
    service, store, _ = use_cases
    debt = service.create(agreement())
    before = deepcopy(store.states)
    store.fail_commit = True
    with pytest.raises(DebtStorageError, match="No se pudo acceder"):
        if operation == "create":
            service.create(agreement(name="No guardar"))
        elif operation == "update":
            service.update(str(debt.debt_id), DebtUpdate(installment_amount=Decimal("99")))
        else:
            service.confirm_payment(str(debt.debt_id), str(debt.installments[0].installment_id),
                                    DebtPaymentConfirmation())
    assert store.states == before
    assert store.events[-1] == "rollback"


def test_missing_debt_and_installment_from_another_parent_are_not_found(use_cases):
    service, store, _ = use_cases
    with pytest.raises(DebtNotFoundError, match="Deuda no encontrada"):
        service.get(str(uuid4()))
    first = service.create(agreement())
    second = service.create(agreement())
    before = deepcopy(store.states)
    with pytest.raises(DebtNotFoundError, match="Cuota no encontrada"):
        service.confirm_payment(str(second.debt_id), str(first.installments[0].installment_id),
                                DebtPaymentConfirmation())
    assert store.states == before


def test_fully_declared_settlement_has_no_invented_installments(use_cases):
    service, _, _ = use_cases
    result = service.create(agreement(previously_paid_installments=3, first_due_date=None))
    assert result.installments == [] and result.paid_installments == 3
    assert result.remaining_balance == Decimal("0.00") and result.schedule_editable


@pytest.mark.parametrize(("year", "month", "cutoff"), [
    (2029, 12, date(2029, 12, 1)), (2030, 1, date(2030, 1, 1)),
    (2030, 2, date(2030, 1, 31)), (9999, 12, date(2030, 1, 31)),
])
def test_summary_passes_domain_cutoff_to_query_port(use_cases, year, month, cutoff):
    service, store, _ = use_cases
    result = service.get_monthly_summary(year, month)
    assert (result.year, result.month) == (year, month)
    assert store.summary_calls == [(year, month, cutoff)]


def test_core_imports_without_fastapi_or_sqlalchemy_in_a_fresh_interpreter():
    code = '''
import sys
class RejectFrameworks:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fastapi', 'sqlalchemy'}:
            raise AssertionError('Framework imported by the debt core: ' + fullname)
sys.meta_path.insert(0, RejectFrameworks())
from app.modules.debts.application.service import DebtService
from app.modules.debts.domain.agreement import DebtState
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
