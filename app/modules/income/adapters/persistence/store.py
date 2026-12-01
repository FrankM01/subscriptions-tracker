"""Exact income storage with serialized writes and consistent read snapshots."""

from calendar import monthrange
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.income.adapters.persistence.records import IncomeAccountRecord, IncomeCategoryRecord, IncomeRecord
from app.modules.income.application.ports import IncomeSession
from app.modules.income.domain.errors import (
    DUPLICATE_NAME, IncomeConflictError, IncomeNotFoundError, IncomeStorageError, IncomeValidationError,
)
from app.modules.income.domain.models import Income, IncomeAccount, IncomeCategory, IncomeFilters, IncomePage, IncomeState
from app.modules.income.domain.policies import name_key
from app.modules.income.domain.reporting import IncomeReportRow, money


@contextmanager
def storage_errors(*, catalog: bool = False) -> Iterator[None]:
    try:
        yield
    except ValidationError as error:
        raise IncomeValidationError("Revisa los datos del ingreso.") from error
    except IntegrityError as error:
        unique = (getattr(error.orig, "sqlstate", None) == "23505"
                  or getattr(error.orig, "sqlite_errorcode", None) == 2067)
        if catalog and unique:
            raise IncomeConflictError(DUPLICATE_NAME) from error
        raise IncomeStorageError("No se pudo acceder a los ingresos.") from error
    except SQLAlchemyError as error:
        raise IncomeStorageError("No se pudo acceder a los ingresos.") from error


def _category(row: IncomeCategoryRecord) -> IncomeCategory:
    return IncomeCategory(category_id=UUID(row.category_id), name=row.name, is_active=row.is_active)


def _account(row: IncomeAccountRecord) -> IncomeAccount:
    return IncomeAccount(account_id=UUID(row.account_id), name=row.name)


def _income(row: IncomeRecord) -> Income:
    return Income(income_id=UUID(row.income_id), amount=money(row.amount_cents), received_date=row.received_date,
                  category_id=UUID(row.category_id), account_id=UUID(row.account_id),
                  source=row.source, notes=row.notes, is_voided=row.is_voided)


class SqlIncomeSession:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _category_record(self, category_id: str) -> IncomeCategoryRecord:
        row = self._session.get(IncomeCategoryRecord, category_id)
        if row is None:
            raise IncomeNotFoundError("Categoría de ingreso no encontrada.")
        return row

    def _income_record(self, income_id: str) -> IncomeRecord:
        row = self._session.get(IncomeRecord, income_id)
        if row is None:
            raise IncomeNotFoundError("Ingreso no encontrado.")
        return row

    def load_income(self, income_id: str) -> Income:
        return _income(self._income_record(income_id))

    def load_category(self, category_id: str) -> IncomeCategory:
        return _category(self._category_record(category_id))

    def load_account(self, account_id: str) -> IncomeAccount:
        row = self._session.get(IncomeAccountRecord, account_id)
        if row is None:
            raise IncomeNotFoundError("Cuenta de ingreso no encontrada.")
        return _account(row)

    def name_exists(self, key: str, exclude_id: str | None = None) -> bool:
        statement = select(IncomeCategoryRecord.category_id).where(IncomeCategoryRecord.name_key == key)
        if exclude_id is not None:
            statement = statement.where(IncomeCategoryRecord.category_id != exclude_id)
        return self._session.scalar(statement) is not None

    def add_category(self, category: IncomeCategory) -> None:
        self._session.add(IncomeCategoryRecord(category_id=str(category.category_id), name=category.name,
                                              name_key=name_key(category.name), is_active=category.is_active))
        self._session.flush()

    def save_category(self, category: IncomeCategory) -> None:
        row = self._category_record(str(category.category_id))
        row.name, row.name_key, row.is_active = category.name, name_key(category.name), category.is_active
        self._session.flush()

    @staticmethod
    def _values(income: Income) -> dict[str, Any]:
        return {"income_id": str(income.income_id), "amount_cents": int(income.amount * 100),
                "received_date": income.received_date, "category_id": str(income.category_id),
                "account_id": str(income.account_id), "source": income.source,
                "notes": income.notes, "is_voided": income.is_voided}

    def add_income(self, income: Income) -> None:
        self._session.add(IncomeRecord(**self._values(income)))
        self._session.flush()

    def save_income(self, income: Income) -> None:
        row = self._income_record(str(income.income_id))
        for key, value in self._values(income).items():
            setattr(row, key, value)
        self._session.flush()


class SqlAlchemyIncomeStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def transaction(self, *, catalog: bool = False) -> Iterator[IncomeSession]:
        with storage_errors(catalog=catalog), Session(self._engine) as session:
            try:
                # One module-specific lock prevents lost updates and archive/assign races,
                # including category renames and insertions that have no row to lock yet.
                if self._engine.dialect.name == "sqlite":
                    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                else:
                    session.execute(text("SELECT pg_advisory_xact_lock(1128417614, 1)"))
                yield SqlIncomeSession(session)
                session.commit()
            except Exception:
                session.rollback()
                raise

    def list_categories(self) -> list[IncomeCategory]:
        with storage_errors(), Session(self._engine) as session:
            return [_category(row) for row in session.scalars(
                select(IncomeCategoryRecord).order_by(IncomeCategoryRecord.name_key, IncomeCategoryRecord.category_id),
            )]

    def list_accounts(self) -> list[IncomeAccount]:
        with storage_errors(), Session(self._engine) as session:
            return [_account(row) for row in session.scalars(
                select(IncomeAccountRecord).order_by(IncomeAccountRecord.name, IncomeAccountRecord.account_id),
            )]

    def get(self, income_id: str) -> Income:
        with storage_errors(), Session(self._engine) as session:
            row = session.get(IncomeRecord, income_id)
            if row is None:
                raise IncomeNotFoundError("Ingreso no encontrado.")
            return _income(row)

    @staticmethod
    def _conditions(filters: IncomeFilters, start: date, end: date):
        conditions = [IncomeRecord.received_date >= start, IncomeRecord.received_date <= end]
        if filters.category_id is not None:
            conditions.append(IncomeRecord.category_id == str(filters.category_id))
        if filters.account_id is not None:
            conditions.append(IncomeRecord.account_id == str(filters.account_id))
        if filters.search.strip():
            conditions.append(IncomeRecord.source.icontains(filters.search.strip(), autoescape=True))
        return conditions

    def list_all(self, filters: IncomeFilters, state: IncomeState, limit: int, offset: int) -> IncomePage:
        start = date(filters.year, filters.month, 1)
        end = date(filters.year, filters.month, monthrange(filters.year, filters.month)[1])
        statement = select(IncomeRecord).where(*self._conditions(filters, start, end)).order_by(
            IncomeRecord.received_date.desc(), IncomeRecord.income_id,
        )
        if state != "all":
            statement = statement.where(IncomeRecord.is_voided == (state == "voided"))
        # A single statement keeps total and page consistent under concurrent edits.
        with storage_errors(), Session(self._engine) as session:
            rows = list(session.scalars(statement))
            return IncomePage(items=[_income(row) for row in rows[offset:offset + limit]],
                              total_count=len(rows), limit=limit, offset=offset)

    def report_snapshot(self, filters: IncomeFilters, start: date, end: date) -> list[IncomeReportRow]:
        statement = select(IncomeRecord, IncomeCategoryRecord.name, IncomeAccountRecord.name).join(
            IncomeCategoryRecord, IncomeRecord.category_id == IncomeCategoryRecord.category_id,
        ).join(IncomeAccountRecord, IncomeRecord.account_id == IncomeAccountRecord.account_id).where(
            *self._conditions(filters, start, end), IncomeRecord.is_voided.is_(False),
        )
        with storage_errors(), Session(self._engine) as session:
            return [IncomeReportRow(category_id=row.category_id, category_name=category,
                                    account_id=row.account_id, account_name=account,
                                    received_date=row.received_date, amount_cents=row.amount_cents)
                    for row, category, account in session.execute(statement)]
