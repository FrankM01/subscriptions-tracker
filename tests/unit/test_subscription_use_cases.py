"""Subscription behavior through memory ports and an injected calendar date."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
from uuid import UUID, uuid4

import pytest

from app.modules.subscriptions.application.ports import SubscriptionSession
from app.modules.subscriptions.application.service import SubscriptionService
from app.modules.subscriptions.domain.errors import (
    RenewalConflictError, SubscriptionNotFoundError, SubscriptionStorageError, SubscriptionValidationError,
)
from app.modules.subscriptions.domain.lifecycle import RenewalDraft, RenewalState, SubscriptionState
from app.modules.subscriptions.domain.models import (
    BillingCycle, InitialSubscriptionPayment, RenewalConfirmation, RenewalEntry,
    Subscription, SubscriptionCreate, SubscriptionUpdate,
)


class MemorySession:
    def __init__(self, owner: "MemoryStore") -> None:
        self.owner = owner
        self.states = deepcopy(owner.states)
        self.renewals = deepcopy(owner.renewals)
        self.closed = False

    def load(self, subscription_id: str) -> SubscriptionState:
        assert not self.closed
        if subscription_id not in self.states:
            raise SubscriptionNotFoundError("Subscription not found")
        return self.states[subscription_id]

    def add(self, state: SubscriptionState) -> None:
        assert not self.closed
        self.states[str(state.subscription.subscription_id)] = deepcopy(state)

    def save(self, state: SubscriptionState) -> None:
        assert not self.closed
        self.states[str(state.subscription.subscription_id)] = deepcopy(state)

    def append_renewal(self, draft: RenewalDraft) -> RenewalEntry:
        assert not self.closed
        self.owner.next_id += 1
        entry = RenewalEntry(
            renewal_id=self.owner.next_id, subscription_id=UUID(draft.subscription_id),
            scheduled_date=draft.scheduled_date, paid_date=draft.paid_date, paid_amount=draft.paid_amount,
        )
        self.renewals[entry.renewal_id] = RenewalState(
            entry, draft.resulting_renewal_date, draft.resulting_billing_cycle, draft.resulting_anchor_day,
        )
        if self.owner.fail_append:
            raise SubscriptionStorageError("Internal server error")
        return entry

    def latest_renewal(self, subscription_id: str) -> RenewalState | None:
        entries = self.history(subscription_id)
        return self.renewals[entries[0].renewal_id] if entries else None

    def remove_renewal(self, renewal_id: int) -> None:
        assert not self.closed
        del self.renewals[renewal_id]

    def history(self, subscription_id: str) -> list[RenewalEntry]:
        assert not self.closed
        return [row.entry for _, row in sorted(self.renewals.items(), reverse=True)
                if str(row.entry.subscription_id) == subscription_id]

    def delete(self, subscription_id: str) -> None:
        assert not self.closed
        del self.states[subscription_id]
        self.renewals = {key: value for key, value in self.renewals.items()
                         if str(value.entry.subscription_id) != subscription_id}


class MemoryStore:
    def __init__(self) -> None:
        self.states: dict[str, SubscriptionState] = {}
        self.renewals: dict[int, RenewalState] = {}
        self.next_id = 0
        self.available = True
        self.fail_commit = False
        self.fail_append = False
        self.events: list[str] = []

    def is_available(self) -> bool:
        return self.available

    def list_all(self) -> list[Subscription]:
        return [deepcopy(row.subscription) for row in self.states.values()]

    @contextmanager
    def transaction(self, subscription_id: str | None = None) -> Iterator[SubscriptionSession]:
        self.events.append("begin")
        unit = MemorySession(self)
        try:
            if subscription_id is not None:
                unit.load(subscription_id)
            yield unit
            if self.fail_commit:
                raise SubscriptionStorageError("Internal server error")
            self.states, self.renewals = unit.states, unit.renewals
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise
        finally:
            unit.closed = True


@pytest.fixture
def subscriptions():
    store = MemoryStore()
    clock = [date(2031, 1, 31)]
    return SubscriptionService(store, clock=lambda: clock[0]), store, clock


def command(**changes) -> SubscriptionCreate:
    return SubscriptionCreate.model_validate({
        "name": "Internet", "cost": Decimal("6.00"), "billing_cycle": "monthly",
        "renewal_date": date(2031, 2, 28), **changes,
    })


def paid(service: SubscriptionService) -> Subscription:
    return service.create(command(renewal_date=date(2031, 1, 31),
                                  initial_payment=InitialSubscriptionPayment()))


def test_initial_payment_anchor_late_confirmation_and_latest_only_undo(subscriptions):
    service, store, clock = subscriptions
    subscription = paid(service)
    uid = str(subscription.subscription_id)
    assert subscription.renewal_date == date(2031, 2, 28)
    assert store.states[uid].anchor_day == 31
    history = service.list_renewals(uid)
    assert history[0].scheduled_date == date(2031, 1, 31)
    assert history[0].paid_date == clock[0] and history[0].paid_amount == Decimal("6.00")
    clock[0] = date(2031, 6, 15)
    entry = service.confirm_renewal(uid, RenewalConfirmation(scheduled_date=date(2031, 2, 28)))
    assert entry.paid_date == clock[0]
    assert store.states[uid].subscription.renewal_date == date(2031, 3, 31)
    assert len(service.list_renewals(uid)) == 2
    restored = service.undo_latest_renewal(uid)
    assert restored.renewal_date == date(2031, 2, 28)
    assert service.list_renewals(uid) == history
    service.undo_latest_renewal(uid)
    assert service.list_renewals(uid) == []
    with pytest.raises(RenewalConflictError, match="no renewal confirmation"):
        service.undo_latest_renewal(uid)


def test_yearly_leap_anchor_and_inactive_initial_history(subscriptions):
    service, store, clock = subscriptions
    clock[0] = date(2032, 3, 1)
    result = service.create(command(
        billing_cycle=BillingCycle.yearly, is_active=False, renewal_date=date(2032, 2, 29),
        initial_payment=InitialSubscriptionPayment(paid_amount=Decimal("7.25")),
    ))
    uid = str(result.subscription_id)
    assert result.renewal_date == date(2033, 2, 28) and not result.is_active
    assert store.states[uid].anchor_day == 29
    assert service.list_renewals(uid)[0].paid_amount == Decimal("7.25")
    assert service.get_summary().total_monthly_cost == Decimal("0.00")


@pytest.mark.parametrize("change", ["date", "cycle", "anchor"])
def test_undo_checks_complete_schedule_checkpoint(subscriptions, change):
    service, store, _ = subscriptions
    result = paid(service)
    uid = str(result.subscription_id)
    if change == "date":
        data = SubscriptionUpdate(renewal_date=date(2031, 5, 31))
    elif change == "cycle":
        data = SubscriptionUpdate(billing_cycle=BillingCycle.yearly)
    else:
        # Same date and cycle, but explicitly reviewing Feb 28 resets anchor to 28.
        data = SubscriptionUpdate(renewal_date=date(2031, 2, 28))
    service.update(uid, data)
    before = deepcopy((store.states, store.renewals))
    with pytest.raises(RenewalConflictError, match="schedule changed"):
        service.undo_latest_renewal(uid)
    assert (store.states, store.renewals) == before


def test_price_change_preserves_history_and_does_not_prevent_undo(subscriptions):
    service, _, _ = subscriptions
    result = paid(service)
    uid = str(result.subscription_id)
    service.update(uid, SubscriptionUpdate(cost=Decimal("20.00"), name="Nuevo nombre"))
    assert service.list_renewals(uid)[0].paid_amount == Decimal("6.00")
    restored = service.undo_latest_renewal(uid)
    assert restored.cost == Decimal("20.00") and restored.name == "Nuevo nombre"


def test_archive_and_reactivate_require_review_without_losing_history(subscriptions):
    service, store, clock = subscriptions
    result = paid(service)
    uid = str(result.subscription_id)
    service.update(uid, SubscriptionUpdate(is_active=False))
    assert service.get_alerts() == []
    assert service.get_summary().total_monthly_cost == Decimal("0.00")
    with pytest.raises(SubscriptionValidationError, match="must be reviewed"):
        service.update(uid, SubscriptionUpdate(is_active=True))
    with pytest.raises(SubscriptionValidationError, match="future date"):
        service.update(uid, SubscriptionUpdate(is_active=True, renewal_date=clock[0]))
    updated = service.update(uid, SubscriptionUpdate(is_active=True, renewal_date=date(2031, 3, 13)))
    assert updated.is_active and store.states[uid].anchor_day == 13
    assert len(service.list_renewals(uid)) == 1


def test_stale_confirmation_is_rejected_without_new_history(subscriptions):
    service, store, _ = subscriptions
    result = paid(service)
    before = deepcopy((store.states, store.renewals))
    with pytest.raises(RenewalConflictError, match="pending renewal date has changed"):
        service.confirm_renewal(str(result.subscription_id), RenewalConfirmation(scheduled_date=date(2031, 1, 31)))
    assert (store.states, store.renewals) == before


@pytest.mark.parametrize("operation", ["initial", "pending", "confirm", "update", "undo", "delete"])
def test_failed_commit_preserves_subscription_schedule_and_history(subscriptions, operation):
    service, store, _ = subscriptions
    result = service.create(command()) if operation == "delete" else paid(service)
    uid = str(result.subscription_id)
    before = deepcopy((store.states, store.renewals))
    store.fail_commit = True
    with pytest.raises(SubscriptionStorageError):
        if operation == "initial":
            paid(service)
        elif operation == "pending":
            service.create(command())
        elif operation == "confirm":
            service.confirm_renewal(uid, RenewalConfirmation(scheduled_date=result.renewal_date))
        elif operation == "update":
            service.update(uid, SubscriptionUpdate(cost=Decimal("20")))
        elif operation == "undo":
            service.undo_latest_renewal(uid)
        else:
            service.delete(uid)
    assert (store.states, store.renewals) == before
    assert store.events[-1] == "rollback"


def test_failed_initial_history_insert_rolls_back_new_parent_with_public_message(subscriptions):
    service, store, _ = subscriptions
    store.fail_append = True
    with pytest.raises(SubscriptionStorageError, match="No se pudo guardar la suscripción y su pago"):
        paid(service)
    assert store.states == {} and store.renewals == {}


@pytest.mark.parametrize("initial", [False, True])
def test_core_validates_future_payment_with_injected_clock(subscriptions, initial):
    service, store, clock = subscriptions
    future = clock[0] + timedelta(days=1)
    if initial:
        with pytest.raises(SubscriptionValidationError, match="paid_date cannot be in the future"):
            service.create(command(initial_payment=InitialSubscriptionPayment(paid_date=future)))
    else:
        result = service.create(command())
        before = deepcopy((store.states, store.renewals))
        with pytest.raises(SubscriptionValidationError, match="paid_date cannot be in the future"):
            service.confirm_renewal(str(result.subscription_id), RenewalConfirmation(
                scheduled_date=result.renewal_date, paid_date=future,
            ))
        assert (store.states, store.renewals) == before


def test_pending_date_and_initial_calendar_overflow_have_explicit_errors(subscriptions):
    service, store, clock = subscriptions
    with pytest.raises(SubscriptionValidationError, match="renewal_date must be a future date"):
        service.create(command(renewal_date=clock[0]))
    with pytest.raises(SubscriptionValidationError, match="no permite calcular"):
        service.create(command(renewal_date=date(9999, 12, 31), initial_payment=InitialSubscriptionPayment()))
    assert store.states == {} and store.renewals == {}


def test_summary_and_alerts_use_active_subscriptions_and_injected_today(subscriptions):
    service, store, clock = subscriptions
    values = [
        ("Vencida", "monthly", Decimal("6.00"), clock[0] - timedelta(days=400), True),
        ("Anual", "yearly", Decimal("100.00"), clock[0] + timedelta(days=30), True),
        ("Fuera de ventana", "monthly", Decimal("1.00"), clock[0] + timedelta(days=8), True),
        ("Inactiva", "monthly", Decimal("99.00"), clock[0], False),
    ]
    for name, cycle, cost, due, active in values:
        subscription = Subscription(subscription_id=uuid4(), name=name, cost=cost,
                                    billing_cycle=BillingCycle(cycle), renewal_date=due, is_active=active)
        store.states[str(subscription.subscription_id)] = SubscriptionState(subscription, due.day)
    assert service.get_summary().total_monthly_cost == Decimal("15.33")
    assert [(row.name, row.days_until_renewal) for row in service.get_alerts()] == [("Vencida", -400), ("Anual", 30)]


def test_delete_protects_history_and_unpaid_delete_still_works(subscriptions):
    service, store, _ = subscriptions
    result = paid(service)
    uid = str(result.subscription_id)
    with pytest.raises(RenewalConflictError, match="pagos registrados"):
        service.delete(uid)
    assert len(service.list_renewals(uid)) == 1
    service.undo_latest_renewal(uid)
    service.delete(uid)
    assert store.states == {} and store.renewals == {}
    for operation in (lambda: service.delete(uid), lambda: service.list_renewals(uid)):
        with pytest.raises(SubscriptionNotFoundError, match="Subscription not found"):
            operation()


def test_unavailable_storage_has_existing_public_message(subscriptions):
    service, store, _ = subscriptions
    store.available = False
    with pytest.raises(SubscriptionStorageError, match="Internal server error"):
        service.create(command())
    assert store.events == []


def test_core_imports_without_http_or_orm_in_a_fresh_interpreter():
    code = '''
import sys
class RejectFrameworks:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fastapi', 'sqlalchemy'}:
            raise AssertionError('Subscription core imported: ' + fullname)
sys.meta_path.insert(0, RejectFrameworks())
from app.modules.subscriptions.application.service import SubscriptionService
from app.modules.subscriptions.domain.lifecycle import SubscriptionState
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
