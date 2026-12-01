"""Clock-dependent validation, separate from storage and transport."""

from calendar import monthrange
from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.modules.income.domain.errors import IncomeConflictError, IncomeValidationError
from app.modules.income.domain.models import Income, IncomeCategory, IncomeCreate, IncomeUpdate


def validate_received_date(value: date, today: date) -> date:
    if value < date(1900, 1, 1) or value > today:
        raise IncomeValidationError("La fecha debe ser entre 1900 y hoy en Lima.")
    return value


def comparison_periods(year: int, month: int, today: date) -> tuple[date, date, date | None, date | None]:
    """Current month compares equal elapsed days; closed months compare in full."""
    start = date(year, month, 1)
    if year < 1900 or start > today:
        raise IncomeValidationError("Selecciona un mes entre enero de 1900 y el mes actual.")
    current = (year, month) == (today.year, today.month)
    end = today if current else date(year, month, monthrange(year, month)[1])
    if (year, month) == (1900, 1):
        return start, end, None, None
    py, pm = (year, month - 1) if month > 1 else (year - 1, 12)
    last = monthrange(py, pm)[1]
    previous_end = date(py, pm, min(today.day, last) if current else last)
    return start, end, date(py, pm, 1), previous_end


def name_key(value: str) -> str:
    return " ".join(value.split()).casefold()


def require_active(category: IncomeCategory) -> None:
    if not category.is_active:
        raise IncomeConflictError("Reactiva la categoría antes de asignarla a un ingreso.")


def create(data: IncomeCreate, today: date) -> Income:
    received = data.received_date if "received_date" in data.model_fields_set else today
    validate_received_date(received, today)
    return Income(**{**data.model_dump(), "received_date": received,
                     "amount": data.amount.quantize(Decimal("0.01"))}, income_id=uuid4())


def edit(original: Income, data: IncomeUpdate, today: date) -> Income:
    if original.is_voided:
        raise IncomeConflictError("Restaura el ingreso antes de editarlo.")
    changes = data.model_dump(exclude_unset=True)
    if data.amount is not None:
        changes["amount"] = data.amount.quantize(Decimal("0.01"))
    result = original.model_copy(update=changes)
    validate_received_date(result.received_date, today)
    return result


def set_voided(original: Income, voided: bool) -> Income:
    if original.is_voided == voided:
        raise IncomeConflictError("El ingreso ya está anulado." if voided else "El ingreso ya está vigente.")
    return original.model_copy(update={"is_voided": voided})
