"""Pure agreement/payment policies and detail projections."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.modules.debts.domain.errors import DebtConflictError, DebtNotFoundError, DebtValidationError
from app.modules.debts.domain.models import Debt, DebtDetail, DebtInstallment, DebtUpdate
from app.modules.debts.domain.schedule import build_installments


SCHEDULE_FIELDS = {
    "installment_amount", "total_installments", "previously_paid_installments", "first_due_date",
}
PaymentAction = Literal["confirm", "correct", "undo"]


@dataclass(frozen=True)
class DebtState:
    agreement: Debt
    installments: list[DebtInstallment]

    def detail(self, today: date) -> DebtDetail:
        installments = sorted(self.installments, key=lambda row: row.number)
        pending = [row for row in installments if row.paid_date is None]
        confirmed = len(installments) - len(pending)
        return DebtDetail(
            **self.agreement.model_dump(), installments=installments,
            paid_installments=self.agreement.previously_paid_installments + confirmed,
            pending_installments=len(pending),
            remaining_balance=sum((row.amount for row in pending), Decimal("0.00")),
            next_due_date=min((row.due_date for row in pending), default=None),
            overdue_installments=sum(row.due_date < today for row in pending),
            status="settled" if not pending else "pending", schedule_editable=not confirmed,
        )

    def updated(self, data: DebtUpdate) -> tuple["DebtState", bool]:
        fields = data.model_dump(exclude_unset=True)
        changed = {key for key in fields if fields[key] != getattr(self.agreement, key)}
        schedule_changed = bool(changed & SCHEDULE_FIELDS)
        if schedule_changed and any(row.paid_date is not None for row in self.installments):
            raise DebtConflictError("No se puede cambiar el acuerdo con pagos confirmados.")
        agreement = Debt.model_validate({**self.agreement.model_dump(), **fields})
        installments = build_installments(agreement) if schedule_changed else self.installments
        return DebtState(agreement, installments), schedule_changed

    def payment(self, installment_id: str, action: PaymentAction,
                paid_date: date | None, today: date) -> tuple["DebtState", DebtInstallment]:
        current = next((row for row in self.installments if str(row.installment_id) == installment_id), None)
        if current is None:
            raise DebtNotFoundError("Cuota no encontrada.")
        if action == "confirm":
            if current.paid_date is not None:
                raise DebtConflictError("El pago ya está confirmado.")
            target = paid_date or today
        elif action == "correct":
            if current.paid_date is None:
                raise DebtConflictError("Primero confirma el pago de la cuota.")
            if paid_date is None:
                raise DebtValidationError("Indica la fecha de pago.")
            target = paid_date
        else:
            if current.paid_date is None:
                raise DebtConflictError("No hay un pago confirmado para revertir.")
            target = None
        if target is not None and target > today:
            raise DebtValidationError("La fecha de pago no puede estar en el futuro.")
        updated = current.model_copy(update={"paid_date": target})
        installments = [updated if row.installment_id == current.installment_id else row
                        for row in self.installments]
        return DebtState(self.agreement, installments), updated


def overdue_cutoff(year: int, month: int, today: date) -> date:
    """Earlier arrears exclude the selected month and dates not overdue yet."""
    return min(date(year, month, 1), today)
