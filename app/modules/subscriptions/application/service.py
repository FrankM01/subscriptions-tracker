"""Subscription use cases through persistence ports and a controlled clock."""

from collections.abc import Callable
from datetime import date
from uuid import uuid4

from app.modules.subscriptions.application.ports import SubscriptionStore
from app.modules.subscriptions.domain.alerts import AlertEngine
from app.modules.subscriptions.domain.costs import CostCalculator
from app.modules.subscriptions.domain.errors import RenewalConflictError, SubscriptionStorageError, SubscriptionValidationError
from app.modules.subscriptions.domain.lifecycle import SubscriptionState, confirm, undo
from app.modules.subscriptions.domain.models import (
    RenewalAlert, RenewalConfirmation, RenewalEntry, Subscription,
    SubscriptionCreate, SubscriptionUpdate, SummaryResponse,
)
from app.shared.domain.dates import today_in_lima


class SubscriptionService:
    def __init__(self, repository: SubscriptionStore, *, clock: Callable[[], date] = today_in_lima) -> None:
        self._store = repository
        self._clock = clock

    def _check_availability(self) -> None:
        if not self._store.is_available():
            raise SubscriptionStorageError("Internal server error")

    def create(self, data: SubscriptionCreate) -> Subscription:
        self._check_availability()
        today = self._clock()
        if data.initial_payment is None and data.renewal_date <= today:
            raise SubscriptionValidationError("renewal_date must be a future date")
        subscription = Subscription(
            subscription_id=uuid4(), name=data.name, cost=data.cost,
            billing_cycle=data.billing_cycle, renewal_date=data.renewal_date, is_active=data.is_active,
        )
        state = SubscriptionState(subscription, subscription.renewal_date.day)
        if data.initial_payment is None:
            with self._store.transaction() as unit:
                unit.add(state)
            return subscription
        try:
            next_state, draft = confirm(state, subscription.renewal_date,
                                        data.initial_payment.paid_date or today,
                                        data.initial_payment.paid_amount, today)
            with self._store.transaction() as unit:
                unit.add(next_state)
                unit.append_renewal(draft)
                result = unit.load(str(subscription.subscription_id)).subscription
            return result
        except (ValueError, OverflowError) as error:
            raise SubscriptionValidationError("La fecha del cobro no permite calcular el siguiente período.") from error
        except SubscriptionStorageError as error:
            raise SubscriptionStorageError("No se pudo guardar la suscripción y su pago.") from error

    def list_all(self) -> list[Subscription]:
        self._check_availability()
        return self._store.list_all()

    def update(self, subscription_id: str, data: SubscriptionUpdate) -> Subscription:
        self._check_availability()
        today = self._clock()
        with self._store.transaction(subscription_id) as unit:
            updated = unit.load(subscription_id).updated(data, today)
            unit.save(updated)
            result = unit.load(subscription_id).subscription
        return result

    def delete(self, subscription_id: str) -> None:
        self._check_availability()
        with self._store.transaction(subscription_id) as unit:
            unit.load(subscription_id)
            if unit.latest_renewal(subscription_id) is not None:
                raise RenewalConflictError("Esta suscripción tiene pagos registrados. Archívala para conservar su historial y el saldo mensual.")
            unit.delete(subscription_id)

    def confirm_renewal(self, subscription_id: str, data: RenewalConfirmation) -> RenewalEntry:
        self._check_availability()
        today = self._clock()
        with self._store.transaction(subscription_id) as unit:
            state, draft = confirm(unit.load(subscription_id), data.scheduled_date,
                                   data.paid_date or today, data.paid_amount, today)
            entry = unit.append_renewal(draft)
            unit.save(state)
        return entry

    def undo_latest_renewal(self, subscription_id: str) -> Subscription:
        self._check_availability()
        with self._store.transaction(subscription_id) as unit:
            current = unit.load(subscription_id)
            latest = unit.latest_renewal(subscription_id)
            restored = undo(current, latest)
            # undo() guarantees a history entry exists before performing any write.
            assert latest is not None
            unit.save(restored)
            unit.remove_renewal(latest.entry.renewal_id)
            result = unit.load(subscription_id).subscription
        return result

    def list_renewals(self, subscription_id: str) -> list[RenewalEntry]:
        self._check_availability()
        with self._store.transaction(subscription_id) as unit:
            unit.load(subscription_id)
            result = unit.history(subscription_id)
        return result

    def get_summary(self) -> SummaryResponse:
        subscriptions = self.list_all()
        return SummaryResponse(total_monthly_cost=CostCalculator.total_monthly_cost(subscriptions))

    def get_alerts(self) -> list[RenewalAlert]:
        subscriptions = self.list_all()
        return AlertEngine.evaluate(subscriptions, self._clock())
