"""Pure classification and expense transitions with an explicit calendar date."""

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from app.modules.expenses.domain.errors import ExpenseClassificationError, ExpenseConflictError, ExpenseValidationError
from app.modules.expenses.domain.models import (
    Expense, ExpenseCategory, ExpenseCategoryUpdate, ExpenseCreate, ExpenseSubcategory, ExpenseUpdate,
)


def name_key(name: str) -> str:
    return name.casefold()


def validate_classification(parent: ExpenseCategory, child: ExpenseSubcategory | None) -> None:
    if not parent.is_active:
        raise ExpenseConflictError("La categoría está archivada. Reactívala o selecciona otra.")
    if child is not None:
        if child.category_id != parent.category_id:
            raise ExpenseClassificationError("La subcategoría no pertenece a la categoría seleccionada.")
        if not child.is_active:
            raise ExpenseConflictError("La subcategoría está archivada. Reactívala o selecciona otra.")


def require_subcategory_creation(parent: ExpenseCategory) -> None:
    if not parent.is_active:
        raise ExpenseConflictError("Reactiva la categoría antes de agregar subcategorías.")


def update_subcategory(parent: ExpenseCategory, child: ExpenseSubcategory, data: ExpenseCategoryUpdate) -> ExpenseSubcategory:
    if data.is_active is True and not parent.is_active:
        raise ExpenseConflictError("Reactiva primero la categoría principal.")
    return child.model_copy(update=data.model_dump(exclude_unset=True))


def validate_date(value: date, today: date) -> None:
    if value < date(1900, 1, 1) or value > today:
        raise ExpenseValidationError("La fecha debe ser entre 1900 y hoy en Lima.")


def normalized_values(data: ExpenseCreate) -> dict[str, Any]:
    return {**data.model_dump(), "quantity": data.quantity.quantize(Decimal("0.001")),
            "total_amount": data.total_amount.quantize(Decimal("0.01"))}


def create(data: ExpenseCreate, today: date) -> Expense:
    # Omitted dates follow the injected clock, including non-HTTP callers.
    expense_date = data.expense_date if "expense_date" in data.model_fields_set else today
    validate_date(expense_date, today)
    return Expense(expense_id=uuid4(), **{**normalized_values(data), "expense_date": expense_date})


def edit(original: Expense, data: ExpenseUpdate, today: date) -> Expense:
    if original.is_voided:
        raise ExpenseConflictError("Restaura el gasto antes de editarlo.")
    fields = data.model_dump(exclude_unset=True)
    if data.category_id is not None and data.category_id != original.category_id and "subcategory_id" not in fields:
        fields["subcategory_id"] = None
    try:
        merged = ExpenseCreate.model_validate({**original.model_dump(exclude={"expense_id", "is_voided"}), **fields})
    except ValidationError as error:
        raise ExpenseValidationError("Revisa los datos del gasto.") from error
    validate_date(merged.expense_date, today)
    return original.model_copy(update=normalized_values(merged))


def set_voided(original: Expense, is_voided: bool) -> Expense:
    if original.is_voided == is_voided:
        raise ExpenseConflictError("El gasto ya está anulado." if is_voided else "El gasto ya está vigente.")
    return original.model_copy(update={"is_voided": is_voided})
