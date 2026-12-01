"""Preserve HTTP date validation while reusing neutral contracts."""

from datetime import date
from typing import Any
from pydantic import field_validator, model_validator

from app.modules.subscriptions.domain.models import (
    BillingCycle, Subscription, RenewalEntry, SummaryResponse, RenewalAlert,
    InitialSubscriptionPayment as InitialPayment,
    SubscriptionCreate as Create, SubscriptionUpdate as Update, RenewalConfirmation as Confirmation,
)
from app.shared.domain.dates import today_in_lima
from app.shared.http.schemas import ErrorResponse


class InitialSubscriptionPayment(InitialPayment):
    """Actual payment for the billing date supplied when creating a subscription."""

    @field_validator("paid_date")
    @classmethod
    def payment_date_must_not_be_future(cls, value: date | None) -> date | None:
        if value is not None and value > today_in_lima():
            raise ValueError("paid_date cannot be in the future")
        return value


class SubscriptionCreate(Create):
    @field_validator("initial_payment", mode="before")
    @classmethod
    def validate_initial_payment(cls, value: Any) -> InitialPayment | None:
        if value is None:
            return None
        if isinstance(value, InitialPayment):
            value = value.model_dump()
        return InitialSubscriptionPayment.model_validate(value)

    @model_validator(mode="after")
    def validate_pending_date(self) -> "SubscriptionCreate":
        if self.initial_payment is None and self.renewal_date <= today_in_lima():
            raise ValueError("renewal_date must be a future date")
        return self


class SubscriptionUpdate(Update):
    @field_validator("renewal_date")
    @classmethod
    def renewal_date_must_be_future(cls, value: date | None) -> date | None:
        if value is not None and value <= today_in_lima():
            raise ValueError("renewal_date must be a future date")
        return value


class RenewalConfirmation(Confirmation):
    """Command to confirm the specific currently pending billing period."""

    @field_validator("paid_date")
    @classmethod
    def paid_date_must_not_be_future(cls, value: date | None) -> date | None:
        if value is not None and value > today_in_lima():
            raise ValueError("paid_date cannot be in the future")
        return value


__all__ = ["BillingCycle", "Subscription", "RenewalEntry", "SummaryResponse", "RenewalAlert",
           "InitialSubscriptionPayment", "SubscriptionCreate", "SubscriptionUpdate",
           "RenewalConfirmation", "ErrorResponse"]
