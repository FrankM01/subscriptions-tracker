"""SQLAlchemy adapter: neutral mappings, queries and coordinated utility writes."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.utilities.adapters.persistence.records import UtilityRecord, UtilityEntryRecord
from app.modules.utilities.application.ports import UtilitySession
from app.modules.utilities.domain.errors import UtilityNotFoundError, UtilityStorageError
from app.modules.utilities.domain.models import Utility, UtilityEntry, UtilityMonthlySummary


@contextmanager
def storage_errors() -> Iterator[None]:
    try:
        yield
    except SQLAlchemyError as error:
        raise UtilityStorageError("No se pudo acceder al catálogo de servicios.") from error


def _to_model(record: UtilityRecord) -> Utility:
    return Utility(
        utility_id=UUID(record.utility_id),
        name=record.name,
        provider=record.provider,
        is_active=record.is_active,
    )


def _to_entry(record: UtilityEntryRecord) -> UtilityEntry:
    return UtilityEntry(
        entry_id=UUID(record.entry_id), utility_id=UUID(record.utility_id),
        year=record.year, month=record.month,
        amount=(Decimal(record.amount_cents) / 100).quantize(Decimal("0.01")),
        due_date=record.due_date, paid_date=record.paid_date, notes=record.notes,
    )


class SqlUtilitySession:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._locked: dict[str, UtilityRecord] = {}

    def lock(self, utility_id: str) -> UtilityRecord:
        if utility_id not in self._locked:
            record = self._session.scalar(select(UtilityRecord).where(
                UtilityRecord.utility_id == utility_id,
            ).with_for_update())
            if record is None:
                raise UtilityNotFoundError("Servicio no encontrado.")
            self._locked[utility_id] = record
        return self._locked[utility_id]

    def load(self, utility_id: str) -> Utility:
        return _to_model(self.lock(utility_id))

    def add(self, utility: Utility) -> None:
        record = UtilityRecord(**utility.model_dump(mode="json"))
        self._session.add(record)
        self._session.flush()
        self._locked[str(utility.utility_id)] = record

    def save(self, utility: Utility) -> None:
        record = self.lock(str(utility.utility_id))
        record.name, record.provider, record.is_active = utility.name, utility.provider, utility.is_active
        self._session.flush()

    def _entry_record(self, utility_id: str, entry_id: str) -> UtilityEntryRecord:
        record = self._session.scalar(select(UtilityEntryRecord).where(
            UtilityEntryRecord.entry_id == entry_id,
            UtilityEntryRecord.utility_id == utility_id,
        ))
        if record is None:
            raise UtilityNotFoundError("Registro mensual no encontrado.")
        return record

    def load_entry(self, utility_id: str, entry_id: str) -> UtilityEntry:
        return _to_entry(self._entry_record(utility_id, entry_id))

    def period_exists(self, utility_id: str, year: int, month: int, exclude_id: str | None = None) -> bool:
        query = select(UtilityEntryRecord.entry_id).where(
            UtilityEntryRecord.utility_id == utility_id,
            UtilityEntryRecord.year == year, UtilityEntryRecord.month == month,
        )
        if exclude_id is not None:
            query = query.where(UtilityEntryRecord.entry_id != exclude_id)
        return self._session.scalar(query) is not None

    def add_entry(self, entry: UtilityEntry) -> None:
        self._session.add(UtilityEntryRecord(
            **entry.model_dump(mode="json", exclude={"amount", "status", "due_date", "paid_date"}),
            amount_cents=int(entry.amount * 100), due_date=entry.due_date, paid_date=entry.paid_date,
        ))
        self._session.flush()

    def save_entry(self, entry: UtilityEntry) -> None:
        record = self._entry_record(str(entry.utility_id), str(entry.entry_id))
        record.year, record.month = entry.year, entry.month
        record.amount_cents = int(entry.amount * 100)
        record.due_date, record.paid_date, record.notes = entry.due_date, entry.paid_date, entry.notes
        self._session.flush()


class SqlAlchemyUtilityStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def transaction(self, utility_id: str | None = None) -> Iterator[UtilitySession]:
        with storage_errors(), Session(self._engine) as session:
            try:
                if self._engine.dialect.name == "sqlite":
                    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                unit = SqlUtilitySession(session)
                if utility_id is not None:
                    unit.lock(utility_id)
                yield unit
                session.commit()
            except Exception:
                session.rollback()
                raise

    def get(self, utility_id: str) -> Utility | None:
        with storage_errors(), Session(self._engine) as session:
            record = session.get(UtilityRecord, utility_id)
            return _to_model(record) if record is not None else None

    def list_all(self, is_active: bool | None = None) -> list[Utility]:
        statement = select(UtilityRecord).order_by(UtilityRecord.name, UtilityRecord.utility_id)
        if is_active is not None:
            statement = statement.where(UtilityRecord.is_active == is_active)
        with storage_errors(), Session(self._engine) as session:
            return [_to_model(record) for record in session.scalars(statement)]

    def list_entries(self, utility_id: str) -> list[UtilityEntry]:
        statement = (
            select(UtilityEntryRecord)
            .where(UtilityEntryRecord.utility_id == utility_id)
            .order_by(UtilityEntryRecord.year.desc(), UtilityEntryRecord.month.desc())
        )
        with storage_errors(), Session(self._engine) as session:
            return [_to_entry(record) for record in session.scalars(statement)]

    def get_monthly_summary(self, year: int, month: int) -> UtilityMonthlySummary:
        # One aggregate query keeps counts and amounts on the same DB snapshot.
        # Do not join/filter active services: archiving must not erase obligations.
        pending = UtilityEntryRecord.paid_date.is_(None)
        paid = UtilityEntryRecord.paid_date.is_not(None)
        statement = select(
            func.coalesce(func.sum(case((pending, 1), else_=0)), 0).label("pending_count"),
            func.coalesce(func.sum(case((paid, 1), else_=0)), 0).label("paid_count"),
            func.coalesce(func.sum(case((pending, UtilityEntryRecord.amount_cents), else_=0)), 0).label("pending_cents"),
            func.coalesce(func.sum(case((paid, UtilityEntryRecord.amount_cents), else_=0)), 0).label("paid_cents"),
        ).where(UtilityEntryRecord.year == year, UtilityEntryRecord.month == month)
        with storage_errors(), Session(self._engine) as session:
            totals = session.execute(statement).one()
            return UtilityMonthlySummary(
                year=year, month=month, pending_count=totals.pending_count,
                paid_count=totals.paid_count,
                total_pending=(Decimal(totals.pending_cents) / 100).quantize(Decimal("0.01")),
                total_paid=(Decimal(totals.paid_cents) / 100).quantize(Decimal("0.01")),
            )
