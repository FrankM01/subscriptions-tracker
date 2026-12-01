"""Helpers for isolated SQLite repositories in tests."""

from contextlib import contextmanager
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

from app.orm_registry import register_orm_models
from app.shared.infrastructure.database import Base, make_engine
from app.modules.subscriptions.adapters.persistence.store import SqlAlchemySubscriptionStore
from hypothesis import strategies as st
from app.modules.subscriptions.application.ports import SubscriptionStore
from app.modules.subscriptions.application.service import SubscriptionService
from app.modules.subscriptions.domain.lifecycle import SubscriptionState
from app.modules.subscriptions.domain.models import RenewalConfirmation, RenewalEntry, Subscription

register_orm_models()


def valid_name_strategy(max_size: int = 100):
    """Generate names accepted by the current persisted domain constraints."""
    return st.text(min_size=1, max_size=max_size).filter(
        lambda value: bool(value.strip()) and "\x00" not in value
    )


@contextmanager
def temporary_repository() -> Iterator[SqlAlchemySubscriptionStore]:
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        yield SqlAlchemySubscriptionStore(engine)
    finally:
        engine.dispose()


def seed_subscription(store: SubscriptionStore, subscription: Subscription) -> None:
    """Seed historical fixture data directly through the persistence port."""
    with store.transaction() as unit:
        unit.add(SubscriptionState(subscription, subscription.renewal_date.day))


def read_subscription(store: SubscriptionStore, subscription_id: str) -> Subscription:
    with store.transaction(subscription_id) as unit:
        return unit.load(subscription_id).subscription


def subscription_history(store: SubscriptionStore, subscription_id: str) -> list[RenewalEntry]:
    """Read raw history, including the empty result used to verify delete cascade."""
    with store.transaction() as unit:
        return unit.history(subscription_id)


def confirm_subscription(store: SubscriptionStore, subscription_id: str, scheduled_date: date,
                         paid_date: date, paid_amount: Decimal | None = None) -> RenewalEntry:
    return SubscriptionService(store).confirm_renewal(subscription_id, RenewalConfirmation(
        scheduled_date=scheduled_date, paid_date=paid_date, paid_amount=paid_amount,
    ))
