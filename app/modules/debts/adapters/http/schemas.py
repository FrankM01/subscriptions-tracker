"""HTTP contracts reuse neutral models and retain request-validation errors."""

from datetime import date
from pydantic import field_validator

from app.modules.debts.domain.models import (
    DebtAmount, Debt, DebtCreate, DebtDetail, DebtInstallment, DebtMonthlySummary, DebtUpdate,
    DebtPaymentConfirmation as Confirmation,
    DebtPaymentCorrection as Correction,
)
from app.shared.domain.dates import today_in_lima


class DebtPaymentConfirmation(Confirmation):
    @field_validator("paid_date")
    @classmethod
    def payment_not_in_future(cls, value: date | None) -> date | None:
        if value is not None and value > today_in_lima():
            raise ValueError("La fecha de pago no puede estar en el futuro.")
        return value


class DebtPaymentCorrection(Correction):
    @field_validator("paid_date")
    @classmethod
    def payment_not_in_future(cls, value: date) -> date:
        DebtPaymentConfirmation.payment_not_in_future(value)
        return value


__all__ = ["DebtAmount", "Debt", "DebtCreate", "DebtDetail", "DebtInstallment", "DebtMonthlySummary",
           "DebtUpdate", "DebtPaymentConfirmation", "DebtPaymentCorrection"]
