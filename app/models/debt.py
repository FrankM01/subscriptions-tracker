"""Compatibility exports until A12."""

from app.modules.debts.adapters.http.schemas import (
    DebtAmount, Debt, DebtCreate, DebtDetail, DebtInstallment, DebtMonthlySummary,
    DebtPaymentConfirmation, DebtPaymentCorrection, DebtUpdate,
)

__all__ = ["DebtAmount", "Debt", "DebtCreate", "DebtDetail", "DebtInstallment",
           "DebtMonthlySummary", "DebtPaymentConfirmation", "DebtPaymentCorrection", "DebtUpdate"]
