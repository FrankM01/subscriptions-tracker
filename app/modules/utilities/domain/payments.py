"""Pure utility payment transitions; the service supplies today's date."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.modules.utilities.domain.errors import UtilityEntryConflictError, UtilityValidationError
from app.modules.utilities.domain.models import (
    Utility, UtilityEntry, UtilityEntryCreate, UtilityEntryUpdate, UtilityPaymentConfirmation, UtilityUpdate,
)


def validate_payment_date(value: date | None, today: date) -> None:
    if value is not None and value > today:
        raise UtilityValidationError("La fecha de pago no puede estar en el futuro.")


def update_utility(utility: Utility, data: UtilityUpdate) -> Utility:
    return utility.model_copy(update=data.model_dump(exclude_unset=True))


def create_entry(utility: Utility, data: UtilityEntryCreate, today: date) -> UtilityEntry:
    validate_payment_date(data.paid_date, today)
    if not utility.is_active:
        raise UtilityEntryConflictError("Reactiva el servicio antes de registrar otro período.")
    return UtilityEntry(
        entry_id=uuid4(), utility_id=utility.utility_id,
        **data.model_dump(exclude={"amount"}), amount=data.amount.quantize(Decimal("0.01")),
    )


def correct_entry(entry: UtilityEntry, data: UtilityEntryUpdate, today: date) -> UtilityEntry:
    validate_payment_date(data.paid_date, today)
    fields = data.model_dump(exclude_unset=True)
    if "paid_date" in fields and entry.paid_date is None:
        raise UtilityEntryConflictError("Usa la confirmación para registrar el pago pendiente.")
    if data.amount is not None:
        fields["amount"] = data.amount.quantize(Decimal("0.01"))
    return entry.model_copy(update=fields)


def confirm(entry: UtilityEntry, data: UtilityPaymentConfirmation, today: date) -> UtilityEntry:
    validate_payment_date(data.paid_date, today)
    if entry.paid_date is not None:
        raise UtilityEntryConflictError("El pago ya está confirmado.")
    return entry.model_copy(update={
        "paid_date": data.paid_date or today,
        "amount": (data.amount if data.amount is not None else entry.amount).quantize(Decimal("0.01")),
    })


def undo(entry: UtilityEntry) -> UtilityEntry:
    if entry.paid_date is None:
        raise UtilityEntryConflictError("No hay un pago confirmado para revertir.")
    return entry.model_copy(update={"paid_date": None})
