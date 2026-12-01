"""HTTP expense commands preserve date validation and public wire contracts."""

from datetime import date
from pydantic import field_validator

from app.modules.expenses.domain.models import (
    ExpenseAmount, ExpenseQuantity,
    ExpenseCategoryCreate, ExpenseCategory, ExpenseSubcategoryCreate, ExpenseSubcategory, Expense,
    ExpenseCategoryUpdate, ExpenseCategoryDetail, ExpenseFilters, ExpensePage, ExpenseGroupTotal,
    ExpenseDayTotal, ExpenseMonthlySummary,
    ExpenseCreate as Create, ExpenseUpdate as Update,
)
from app.shared.domain.dates import today_in_lima


def validate_date(value: date) -> date:
    if value < date(1900, 1, 1) or value > today_in_lima():
        raise ValueError("La fecha debe ser entre 1900 y hoy en Lima.")
    return value


class ExpenseCreate(Create):
    @field_validator("expense_date")
    @classmethod
    def validate_date(cls, value: date) -> date:
        return validate_date(value)


class ExpenseUpdate(Update):
    @field_validator("expense_date")
    @classmethod
    def validate_date(cls, value: date | None) -> date | None:
        return validate_date(value) if value is not None else None


__all__ = [
    "ExpenseAmount", "ExpenseQuantity", "ExpenseCategoryCreate", "ExpenseCategory",
    "ExpenseSubcategoryCreate", "ExpenseSubcategory", "ExpenseCreate", "Expense",
    "ExpenseCategoryUpdate", "ExpenseCategoryDetail", "ExpenseUpdate", "ExpenseFilters",
    "ExpensePage", "ExpenseGroupTotal", "ExpenseDayTotal", "ExpenseMonthlySummary",
]
