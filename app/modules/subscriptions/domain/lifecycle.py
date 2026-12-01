"""Pure schedule, payment and undo policies."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.modules.subscriptions.domain.errors import RenewalConflictError, SubscriptionValidationError
from app.modules.subscriptions.domain.models import BillingCycle, RenewalEntry, Subscription, SubscriptionUpdate
from app.modules.subscriptions.domain.schedule import calculate_next_renewal_date


@dataclass(frozen=True)
class SubscriptionState:
    subscription: Subscription
    anchor_day: int

    def updated(self, data: SubscriptionUpdate, today: date) -> "SubscriptionState":
        fields = {key: value for key, value in data.model_dump(exclude_unset=True).items() if value is not None}
        if not fields:
            raise SubscriptionValidationError("At least one non-null field must be provided for update")
        if not self.subscription.is_active and fields.get("is_active") is True and "renewal_date" not in fields:
            raise SubscriptionValidationError("renewal_date must be reviewed when reactivating a subscription")
        renewal_date = data.renewal_date
        if renewal_date is not None and renewal_date <= today:
            raise SubscriptionValidationError("renewal_date must be a future date")
        updated = Subscription.model_validate({**self.subscription.model_dump(), **fields})
        return SubscriptionState(updated, renewal_date.day if renewal_date is not None else self.anchor_day)


@dataclass(frozen=True)
class RenewalDraft:
    subscription_id: str
    scheduled_date: date
    paid_date: date
    paid_amount: Decimal
    resulting_renewal_date: date
    resulting_billing_cycle: BillingCycle
    resulting_anchor_day: int


@dataclass(frozen=True)
class RenewalState:
    entry: RenewalEntry
    resulting_renewal_date: date
    resulting_billing_cycle: BillingCycle
    resulting_anchor_day: int


def confirm(state: SubscriptionState, scheduled_date: date, paid_date: date,
            paid_amount: Decimal | None, today: date) -> tuple[SubscriptionState, RenewalDraft]:
    subscription = state.subscription
    if subscription.renewal_date != scheduled_date:
        raise RenewalConflictError("The pending renewal date has changed")
    if paid_date > today:
        raise SubscriptionValidationError("paid_date cannot be in the future")
    next_date = calculate_next_renewal_date(scheduled_date, subscription.billing_cycle, state.anchor_day)
    next_state = SubscriptionState(subscription.model_copy(update={"renewal_date": next_date}), state.anchor_day)
    draft = RenewalDraft(
        subscription_id=str(subscription.subscription_id), scheduled_date=scheduled_date,
        paid_date=paid_date, paid_amount=subscription.cost if paid_amount is None else paid_amount,
        resulting_renewal_date=next_date, resulting_billing_cycle=subscription.billing_cycle,
        resulting_anchor_day=state.anchor_day,
    )
    return next_state, draft


def undo(state: SubscriptionState, latest: RenewalState | None) -> SubscriptionState:
    if latest is None:
        raise RenewalConflictError("There is no renewal confirmation to undo")
    subscription = state.subscription
    current_schedule = (subscription.renewal_date, subscription.billing_cycle, state.anchor_day)
    confirmed_schedule = (latest.resulting_renewal_date, latest.resulting_billing_cycle, latest.resulting_anchor_day)
    if current_schedule != confirmed_schedule:
        raise RenewalConflictError("The subscription schedule changed after this confirmation")
    return SubscriptionState(subscription.model_copy(update={"renewal_date": latest.entry.scheduled_date}),
                             state.anchor_day)
