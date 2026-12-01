"""HTTP contracts retain payment-date validation and the original schemas."""

from datetime import date
from pydantic import field_validator

from app.modules.utilities.domain.models import (
    PersonalAmount, Utility, UtilityCreate, UtilityUpdate, UtilityEntry,
    UtilityMonthlySummary, UtilityEntryCreate as Create,
    UtilityEntryUpdate as Update, UtilityPaymentConfirmation as Confirmation,
)
from app.shared.domain.dates import today_in_lima


def validate_payment_date(value: date | None) -> date | None:
    if value is not None and value > today_in_lima():
        raise ValueError("La fecha de pago no puede estar en el futuro.")
    return value


class UtilityEntryCreate(Create):
    @field_validator("paid_date")
    @classmethod
    def payment_must_not_be_future(cls, value: date | None) -> date | None:
        return validate_payment_date(value)


class UtilityEntryUpdate(Update):
    """Corrections preserve payment state; use confirm/undo to change it."""

    @field_validator("paid_date")
    @classmethod
    def validate_paid_date(cls, value: date | None) -> date | None:
        return validate_payment_date(value)


class UtilityPaymentConfirmation(Confirmation):
    @field_validator("paid_date")
    @classmethod
    def validate_paid_date(cls, value: date | None) -> date | None:
        return validate_payment_date(value)


__all__ = ["PersonalAmount", "Utility", "UtilityCreate", "UtilityUpdate", "UtilityEntry",
           "UtilityMonthlySummary", "UtilityEntryCreate", "UtilityEntryUpdate",
           "UtilityPaymentConfirmation"]
