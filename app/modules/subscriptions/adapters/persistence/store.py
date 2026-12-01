"""SQLAlchemy persistence adapter; business decisions stay in the core."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.subscriptions.adapters.persistence.records import RenewalRecord, SubscriptionRecord
from app.modules.subscriptions.application.ports import SubscriptionSession
from app.modules.subscriptions.domain.errors import SubscriptionNotFoundError, SubscriptionStorageError
from app.modules.subscriptions.domain.lifecycle import RenewalDraft, RenewalState, SubscriptionState
from app.modules.subscriptions.domain.models import BillingCycle, RenewalEntry, Subscription


def cents(amount: Decimal) -> int:
    value = (amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if value <= 0:
        raise ValueError("Amount must be at least one cent")
    return int(value)


def model(record: SubscriptionRecord) -> Subscription:
    return Subscription(
        subscription_id=UUID(record.subscription_id), name=record.name,
        cost=Decimal(record.cost_cents) / Decimal(100), billing_cycle=BillingCycle(record.billing_cycle),
        renewal_date=record.renewal_date, is_active=record.is_active,
    )


def entry(record: RenewalRecord) -> RenewalEntry:
    return RenewalEntry(
        renewal_id=record.renewal_id, subscription_id=UUID(record.subscription_id),
        scheduled_date=record.scheduled_date, paid_date=record.paid_date,
        paid_amount=Decimal(record.paid_amount_cents) / Decimal(100),
    )


@contextmanager
def storage_errors() -> Iterator[None]:
    try:
        yield
    except SQLAlchemyError as error:
        raise SubscriptionStorageError("Internal server error") from error


class SqlSubscriptionSession:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._locked: dict[str, SubscriptionRecord] = {}

    def lock(self, subscription_id: str) -> SubscriptionRecord:
        if subscription_id not in self._locked:
            record = self._session.scalar(select(SubscriptionRecord).where(
                SubscriptionRecord.subscription_id == subscription_id,
            ).with_for_update())
            if record is None:
                raise SubscriptionNotFoundError("Subscription not found")
            self._locked[subscription_id] = record
        return self._locked[subscription_id]

    def load(self, subscription_id: str) -> SubscriptionState:
        record = self.lock(subscription_id)
        return SubscriptionState(model(record), record.anchor_day)

    def add(self, state: SubscriptionState) -> None:
        subscription = state.subscription
        record = SubscriptionRecord(
            subscription_id=str(subscription.subscription_id), name=subscription.name,
            cost_cents=cents(subscription.cost), billing_cycle=subscription.billing_cycle.value,
            renewal_date=subscription.renewal_date, anchor_day=state.anchor_day,
            is_active=subscription.is_active,
        )
        self._session.add(record)
        self._session.flush()
        self._locked[str(subscription.subscription_id)] = record

    def save(self, state: SubscriptionState) -> None:
        subscription = state.subscription
        record = self.lock(str(subscription.subscription_id))
        record.name = subscription.name
        record.cost_cents = cents(subscription.cost)
        record.billing_cycle = subscription.billing_cycle.value
        record.renewal_date = subscription.renewal_date
        record.anchor_day = state.anchor_day
        record.is_active = subscription.is_active
        self._session.flush()

    def append_renewal(self, draft: RenewalDraft) -> RenewalEntry:
        record = RenewalRecord(
            subscription_id=draft.subscription_id, scheduled_date=draft.scheduled_date,
            paid_date=draft.paid_date, paid_amount_cents=cents(draft.paid_amount),
            resulting_renewal_date=draft.resulting_renewal_date,
            resulting_billing_cycle=draft.resulting_billing_cycle.value,
            resulting_anchor_day=draft.resulting_anchor_day,
        )
        self._session.add(record)
        self._session.flush()
        return entry(record)

    def latest_renewal(self, subscription_id: str) -> RenewalState | None:
        record = self._session.scalar(select(RenewalRecord).where(
            RenewalRecord.subscription_id == subscription_id,
        ).order_by(RenewalRecord.renewal_id.desc()).limit(1))
        if record is None:
            return None
        return RenewalState(entry(record), record.resulting_renewal_date,
                            BillingCycle(record.resulting_billing_cycle), record.resulting_anchor_day)

    def history(self, subscription_id: str) -> list[RenewalEntry]:
        records = self._session.scalars(select(RenewalRecord).where(
            RenewalRecord.subscription_id == subscription_id,
        ).order_by(RenewalRecord.renewal_id.desc()))
        return [entry(record) for record in records]

    def remove_renewal(self, renewal_id: int) -> None:
        self._session.execute(delete(RenewalRecord).where(RenewalRecord.renewal_id == renewal_id))

    def delete(self, subscription_id: str) -> None:
        self._session.delete(self.lock(subscription_id))
        self._session.flush()


class SqlAlchemySubscriptionStore:
    def __init__(self, engine: Engine | None) -> None:
        self._engine = engine

    def is_available(self) -> bool:
        if self._engine is None:
            return False
        try:
            with self._engine.connect() as connection:
                connection.exec_driver_sql("SELECT 1")
        except SQLAlchemyError:
            return False
        return True

    @contextmanager
    def transaction(self, subscription_id: str | None = None) -> Iterator[SubscriptionSession]:
        if self._engine is None:
            raise SubscriptionStorageError("Internal server error")
        with storage_errors(), Session(self._engine) as session:
            try:
                # All operations on an existing agreement lock the same parent.
                if self._engine.dialect.name == "sqlite":
                    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                unit = SqlSubscriptionSession(session)
                if subscription_id is not None:
                    unit.lock(subscription_id)
                yield unit
                session.commit()
            except Exception:
                session.rollback()
                raise

    def list_all(self) -> list[Subscription]:
        if self._engine is None:
            raise SubscriptionStorageError("Internal server error")
        with storage_errors(), Session(self._engine) as session:
            return [model(record) for record in session.scalars(select(SubscriptionRecord))]
