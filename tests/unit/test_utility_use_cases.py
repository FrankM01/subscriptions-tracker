"""Utility workflows against memory ports, with a deterministic Lima calendar."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from app.modules.utilities.application.ports import UtilitySession
from app.modules.utilities.application.service import UtilityService
from app.modules.utilities.domain.errors import (
    UtilityEntryConflictError, UtilityNotFoundError, UtilityStorageError, UtilityValidationError,
)
from app.modules.utilities.domain.models import (
    Utility, UtilityCreate, UtilityEntry, UtilityEntryCreate, UtilityEntryUpdate,
    UtilityMonthlySummary, UtilityPaymentConfirmation, UtilityUpdate,
)


class MemorySession:
    def __init__(self, store: "MemoryStore") -> None:
        self.utilities = deepcopy(store.utilities)
        self.entries = deepcopy(store.entries)

    def load(self, utility_id: str) -> Utility:
        if utility_id not in self.utilities:
            raise UtilityNotFoundError("Servicio no encontrado.")
        return self.utilities[utility_id]

    def add(self, utility: Utility) -> None:
        self.utilities[str(utility.utility_id)] = utility

    def save(self, utility: Utility) -> None:
        self.add(utility)

    def load_entry(self, utility_id: str, entry_id: str) -> UtilityEntry:
        entry = self.entries.get(entry_id)
        if entry is None or str(entry.utility_id) != utility_id:
            raise UtilityNotFoundError("Registro mensual no encontrado.")
        return entry

    def period_exists(self, utility_id: str, year: int, month: int, exclude_id: str | None = None) -> bool:
        return any(str(entry.utility_id) == utility_id and entry.year == year and entry.month == month
                   and key != exclude_id for key, entry in self.entries.items())

    def add_entry(self, entry: UtilityEntry) -> None:
        self.entries[str(entry.entry_id)] = entry

    def save_entry(self, entry: UtilityEntry) -> None:
        self.add_entry(entry)


class MemoryStore:
    def __init__(self) -> None:
        self.utilities: dict[str, Utility] = {}
        self.entries: dict[str, UtilityEntry] = {}
        self.fail_commit = False
        self.events: list[str] = []
        self.summary = UtilityMonthlySummary(year=2031, month=1, pending_count=2, paid_count=1,
                                             total_pending=Decimal("0.30"), total_paid=Decimal("9.00"))
        self.queried_period: tuple[int, int] | None = None

    @contextmanager
    def transaction(self, utility_id: str | None = None) -> Iterator[UtilitySession]:
        self.events.append("begin")
        unit = MemorySession(self)
        try:
            if utility_id is not None:
                unit.load(utility_id)
            yield unit
            if self.fail_commit:
                raise UtilityStorageError("No se pudo acceder al catálogo de servicios.")
            self.utilities, self.entries = unit.utilities, unit.entries
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise

    def get(self, utility_id: str) -> Utility | None:
        return deepcopy(self.utilities.get(utility_id))

    def list_all(self, is_active: bool | None = None) -> list[Utility]:
        return sorted([deepcopy(value) for value in self.utilities.values()
                       if is_active is None or value.is_active == is_active], key=lambda value: value.name)

    def list_entries(self, utility_id: str) -> list[UtilityEntry]:
        return sorted([deepcopy(value) for value in self.entries.values()
                       if str(value.utility_id) == utility_id], key=lambda value: (value.year, value.month), reverse=True)

    def get_monthly_summary(self, year: int, month: int) -> UtilityMonthlySummary:
        self.queried_period = (year, month)
        return self.summary


@pytest.fixture
def utilities():
    store = MemoryStore()
    today = date(2031, 1, 31)
    service = UtilityService(store, clock=lambda: today)
    uid = str(service.create(UtilityCreate(name=" Luz ", provider=" Proveedor ")).utility_id)
    return service, store, uid, today


def entry_command(**changes) -> UtilityEntryCreate:
    return UtilityEntryCreate.model_validate({"year": 2031, "month": 1, "amount": Decimal("6.00"), **changes})


def test_pending_correction_confirmation_undo_and_reconfirmation(utilities):
    service, _, uid, today = utilities
    entry = service.create_entry(uid, entry_command(due_date=today, notes="aporte"))
    eid = str(entry.entry_id)
    corrected = service.update_entry(uid, eid, UtilityEntryUpdate(amount=Decimal("7.25"), due_date=None, notes=None))
    assert corrected.due_date is None and corrected.notes is None
    paid = service.confirm_payment(uid, eid, UtilityPaymentConfirmation())
    assert paid.paid_date == today and paid.amount == Decimal("7.25") and paid.status == "paid"
    corrected = service.update_entry(uid, eid, UtilityEntryUpdate(paid_date=today - timedelta(days=1)))
    assert corrected.paid_date == today - timedelta(days=1)
    undone = service.undo_payment(uid, eid)
    assert undone.status == "pending" and undone.amount == Decimal("7.25") and undone.month == 1
    paid = service.confirm_payment(uid, eid, UtilityPaymentConfirmation(amount=Decimal("8.10")))
    assert paid.amount == Decimal("8.10") and paid.month == 1
    assert service.list_entries(uid) == [paid]


def test_historical_payment_keeps_service_period_separate(utilities):
    service, _, uid, today = utilities
    entry = service.create_entry(uid, entry_command(year=2029, month=12, paid_date=today))
    assert (entry.year, entry.month, entry.paid_date, entry.status) == (2029, 12, today, "paid")


def test_archive_preserves_history_allows_existing_actions_and_requires_reactivation_for_new_periods(utilities):
    service, _, uid, _ = utilities
    entry = service.create_entry(uid, entry_command())
    eid = str(entry.entry_id)
    service.update(uid, UtilityUpdate(is_active=False))
    assert service.list_all(True) == [] and len(service.list_all(False)) == 1
    with pytest.raises(UtilityEntryConflictError, match="Reactiva"):
        service.create_entry(uid, entry_command(month=2))
    service.confirm_payment(uid, eid, UtilityPaymentConfirmation())
    service.update_entry(uid, eid, UtilityEntryUpdate(amount=Decimal("8")))
    service.undo_payment(uid, eid)
    service.update(uid, UtilityUpdate(is_active=True))
    service.create_entry(uid, entry_command(month=2))
    assert [value.month for value in service.list_entries(uid)] == [2, 1]


def test_duplicate_period_and_conflicting_move_are_atomic_but_other_services_are_independent(utilities):
    service, store, uid, _ = utilities
    service.create_entry(uid, entry_command())
    second = service.create_entry(uid, entry_command(month=2))
    before = deepcopy(store.entries)
    for operation in (
        lambda: service.create_entry(uid, entry_command()),
        lambda: service.update_entry(uid, str(second.entry_id), UtilityEntryUpdate(month=1, amount=Decimal("999"))),
    ):
        with pytest.raises(UtilityEntryConflictError, match="Ya existe"):
            operation()
        assert store.entries == before
    other = service.create(UtilityCreate(name="Agua"))
    service.create_entry(str(other.utility_id), entry_command())
    moved = service.update_entry(uid, str(second.entry_id), UtilityEntryUpdate(year=2030))
    assert moved.year == 2030 and moved.amount == Decimal("6.00")


@pytest.mark.parametrize("operation", ["patch_pending", "confirm_paid", "undo_pending"])
def test_invalid_payment_transitions_preserve_entry(utilities, operation):
    service, store, uid, today = utilities
    entry = service.create_entry(uid, entry_command(paid_date=today if operation == "confirm_paid" else None))
    eid = str(entry.entry_id)
    before = deepcopy(store.entries)
    with pytest.raises(UtilityEntryConflictError):
        if operation == "patch_pending":
            service.update_entry(uid, eid, UtilityEntryUpdate(paid_date=today))
        elif operation == "confirm_paid":
            service.confirm_payment(uid, eid, UtilityPaymentConfirmation())
        else:
            service.undo_payment(uid, eid)
    assert store.entries == before


@pytest.mark.parametrize("operation", ["create", "correct", "confirm"])
def test_future_payment_is_rejected_using_injected_clock(utilities, operation):
    service, store, uid, today = utilities
    entry = service.create_entry(uid, entry_command(paid_date=today))
    eid = str(entry.entry_id)
    if operation == "confirm":
        service.undo_payment(uid, eid)
    before = deepcopy(store.entries)
    future = today + timedelta(days=1)
    with pytest.raises(UtilityValidationError, match="futuro"):
        if operation == "create":
            service.create_entry(uid, entry_command(month=2, paid_date=future))
        elif operation == "correct":
            service.update_entry(uid, eid, UtilityEntryUpdate(paid_date=future))
        else:
            service.confirm_payment(uid, eid, UtilityPaymentConfirmation(paid_date=future))
    assert store.entries == before


@pytest.mark.parametrize("operation", ["catalog_create", "catalog_update", "entry_create", "entry_update", "confirm", "undo"])
def test_failed_commit_does_not_publish_partial_changes(utilities, operation):
    service, store, uid, today = utilities
    entry = service.create_entry(uid, entry_command(paid_date=today if operation == "undo" else None))
    eid = str(entry.entry_id)
    before = deepcopy((store.utilities, store.entries))
    store.fail_commit = True
    with pytest.raises(UtilityStorageError):
        if operation == "catalog_create":
            service.create(UtilityCreate(name="Agua"))
        elif operation == "catalog_update":
            service.update(uid, UtilityUpdate(is_active=False))
        elif operation == "entry_create":
            service.create_entry(uid, entry_command(month=2))
        elif operation == "entry_update":
            service.update_entry(uid, eid, UtilityEntryUpdate(month=2, amount=Decimal("99")))
        elif operation == "confirm":
            service.confirm_payment(uid, eid, UtilityPaymentConfirmation())
        else:
            service.undo_payment(uid, eid)
    assert (store.utilities, store.entries) == before
    assert store.events[-1] == "rollback"


def test_missing_parents_entries_and_wrong_parent_never_modify_history(utilities):
    service, store, uid, _ = utilities
    entry = service.create_entry(uid, entry_command())
    other = str(service.create(UtilityCreate(name="Agua")).utility_id)
    before = deepcopy((store.utilities, store.entries))
    for parent, eid in [(other, str(entry.entry_id)), (uid, str(uuid4())), (str(uuid4()), str(entry.entry_id))]:
        for operation in (
            lambda: service.confirm_payment(parent, eid, UtilityPaymentConfirmation()),
            lambda: service.undo_payment(parent, eid),
            lambda: service.update_entry(parent, eid, UtilityEntryUpdate(amount=Decimal("10"))),
        ):
            with pytest.raises(UtilityNotFoundError):
                operation()
    missing = str(uuid4())
    for operation in (
        lambda: service.get(missing), lambda: service.list_entries(missing),
        lambda: service.update(missing, UtilityUpdate(name="Nuevo")),
        lambda: service.create_entry(missing, entry_command()),
    ):
        with pytest.raises(UtilityNotFoundError):
            operation()
    assert (store.utilities, store.entries) == before


def test_provider_clearing_preserves_other_fields_and_summary_uses_query_port(utilities):
    service, store, uid, _ = utilities
    updated = service.update(uid, UtilityUpdate(provider=None))
    assert updated.provider is None and updated.name == "Luz" and updated.is_active
    assert service.get_monthly_summary(2031, 1) == store.summary
    assert store.queried_period == (2031, 1)


def test_core_imports_without_http_or_orm_in_a_fresh_interpreter():
    code = '''
import sys
class RejectFrameworks:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fastapi', 'sqlalchemy'}:
            raise AssertionError('Utility core imported: ' + fullname)
sys.meta_path.insert(0, RejectFrameworks())
from app.modules.utilities.application.service import UtilityService
from app.modules.utilities.domain import payments
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("amount", [Decimal("6"), Decimal("6.1"), Decimal("6.10")])
def test_payment_transitions_preserve_two_decimal_public_amounts(utilities, amount):
    service, _, uid, _ = utilities
    entry = service.create_entry(uid, entry_command(amount=amount))
    eid = str(entry.entry_id)
    expected = str(amount.quantize(Decimal("0.01")))
    assert entry.model_dump(mode="json")["amount"] == expected
    corrected = service.update_entry(uid, eid, UtilityEntryUpdate(amount=amount))
    assert corrected.model_dump(mode="json")["amount"] == expected
    confirmed = service.confirm_payment(uid, eid, UtilityPaymentConfirmation(amount=amount))
    assert confirmed.model_dump(mode="json")["amount"] == expected
    assert service.undo_payment(uid, eid).model_dump(mode="json")["amount"] == expected
