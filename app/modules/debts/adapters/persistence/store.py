"""SQLAlchemy adapter for debt transactions, snapshots and aggregate queries."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.modules.debts.application.ports import DebtSession
from app.modules.debts.domain.agreement import DebtState
from app.modules.debts.domain.errors import DebtNotFoundError, DebtStorageError
from app.modules.debts.domain.models import Debt, DebtInstallment, DebtMonthlySummary
from app.modules.debts.adapters.persistence.records import DebtInstallmentRecord, DebtRecord


def money(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))


def state_from_record(record: DebtRecord) -> DebtState:
    agreement = Debt(
        debt_id=UUID(record.debt_id), name=record.name, creditor=record.creditor,
        installment_amount=money(record.installment_amount_cents),
        total_installments=record.total_installments,
        previously_paid_installments=record.previously_paid_installments,
        first_due_date=record.first_due_date, notes=record.notes, is_active=record.is_active,
    )
    installments = [DebtInstallment(
        installment_id=UUID(row.installment_id), debt_id=UUID(row.debt_id), number=row.number,
        amount=money(row.amount_cents), due_date=row.due_date, paid_date=row.paid_date,
    ) for row in sorted(record.installments, key=lambda item: item.number)]
    return DebtState(agreement, installments)


def installment_record(row: DebtInstallment) -> DebtInstallmentRecord:
    return DebtInstallmentRecord(
        installment_id=str(row.installment_id), debt_id=str(row.debt_id), number=row.number,
        amount_cents=int(row.amount * 100), due_date=row.due_date, paid_date=row.paid_date,
    )


@contextmanager
def storage_errors() -> Iterator[None]:
    try:
        yield
    except SQLAlchemyError as error:
        raise DebtStorageError("No se pudo acceder a las deudas.") from error


class SqlDebtSession:
    """Session-scoped adapter; all commands lock the same agreement before reading."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._locked: dict[str, DebtRecord] = {}

    def lock(self, debt_id: str) -> DebtRecord:
        if debt_id not in self._locked:
            record = self._session.scalar(select(DebtRecord).where(
                DebtRecord.debt_id == debt_id,
            ).with_for_update())
            if record is None:
                raise DebtNotFoundError("Deuda no encontrada.")
            self._locked[debt_id] = record
        return self._locked[debt_id]

    def load(self, debt_id: str) -> DebtState:
        return state_from_record(self.lock(debt_id))

    def add(self, state: DebtState) -> None:
        agreement = state.agreement
        values = agreement.model_dump(exclude={"installment_amount", "debt_id"})
        record = DebtRecord(**values, debt_id=str(agreement.debt_id),
                            installment_amount_cents=int(agreement.installment_amount * 100))
        record.installments = [installment_record(row) for row in state.installments]
        self._session.add(record)
        self._session.flush()

    def save(self, state: DebtState, *, replace_schedule: bool = False) -> None:
        debt_id = str(state.agreement.debt_id)
        record = self.lock(debt_id)
        if replace_schedule:
            self._session.execute(delete(DebtInstallmentRecord).where(
                DebtInstallmentRecord.debt_id == debt_id,
            ))
            self._session.expire(record, ["installments"])
            record.installments = [installment_record(row) for row in state.installments]
        else:
            existing = {row.installment_id: row for row in record.installments}
            for installment in state.installments:
                existing[str(installment.installment_id)].paid_date = installment.paid_date
        values = state.agreement.model_dump(exclude={"installment_amount", "debt_id"})
        for key, value in values.items():
            setattr(record, key, value)
        record.installment_amount_cents = int(state.agreement.installment_amount * 100)
        self._session.flush()


class SqlAlchemyDebtStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def transaction(self, debt_id: str | None = None) -> Iterator[DebtSession]:
        # Include the caller's validation and projection in this same transaction.
        with storage_errors(), Session(self._engine) as session:
            try:
                if debt_id is not None and self._engine.dialect.name == "sqlite":
                    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                unit = SqlDebtSession(session)
                if debt_id is not None:
                    unit.lock(debt_id)
                yield unit
                session.commit()
            except Exception:
                session.rollback()
                raise

    def list_all(self, is_active: bool | None = None) -> list[DebtState]:
        statement = select(DebtRecord).options(joinedload(DebtRecord.installments)).order_by(
            DebtRecord.name, DebtRecord.debt_id,
        )
        if is_active is not None:
            statement = statement.where(DebtRecord.is_active == is_active)
        with storage_errors(), Session(self._engine) as session:
            return [state_from_record(row) for row in session.scalars(statement).unique()]

    def monthly_summary(self, year: int, month: int, overdue_before: date) -> DebtMonthlySummary:
        pending = DebtInstallmentRecord.paid_date.is_(None)
        in_month = (func.extract("year", DebtInstallmentRecord.due_date) == year) & (
            func.extract("month", DebtInstallmentRecord.due_date) == month
        )
        conditions = {
            "pending": in_month & pending,
            "paid": in_month & DebtInstallmentRecord.paid_date.is_not(None),
            "overdue": (DebtInstallmentRecord.due_date < overdue_before) & pending,
        }
        columns = []
        for name, condition in conditions.items():
            columns.extend([
                func.coalesce(func.sum(case((condition, 1), else_=0)), 0).label(name + "_count"),
                func.coalesce(func.sum(case((condition, DebtInstallmentRecord.amount_cents), else_=0)), 0).label(name + "_cents"),
            ])
        with storage_errors(), Session(self._engine) as session:
            totals = session.execute(select(*columns)).one()
            return DebtMonthlySummary(
                year=year, month=month, pending_count=totals.pending_count, paid_count=totals.paid_count,
                total_pending=money(totals.pending_cents), total_paid=money(totals.paid_cents),
                overdue_before_month_count=totals.overdue_count,
                total_overdue_before_month=money(totals.overdue_cents),
            )
