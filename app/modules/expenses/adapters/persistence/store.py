"""SQL adapter for catalog locking, exact storage and filtered snapshots."""

from calendar import monthrange
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.expenses.adapters.persistence.records import (
    ExpenseCategoryRecord as CategoryRecord, ExpenseSubcategoryRecord as SubcategoryRecord, ExpenseRecord,
)
from app.modules.expenses.application.ports import ExpenseSession
from app.modules.expenses.domain.errors import (
    DUPLICATE_NAME, ExpenseConflictError, ExpenseNotFoundError, ExpenseStorageError, ExpenseValidationError,
)
from app.modules.expenses.domain.models import (
    Expense, ExpenseCategory, ExpenseCategoryDetail, ExpenseFilters, ExpensePage, ExpenseSubcategory,
)
from app.modules.expenses.domain.policies import name_key
from app.modules.expenses.domain.reporting import ExpenseReportRow, money


@contextmanager
def storage_errors(*, catalog: bool = False) -> Iterator[None]:
    try:
        yield
    except ValidationError as error:
        raise ExpenseValidationError("Revisa los datos del gasto.") from error
    except IntegrityError as error:
        if catalog:
            raise ExpenseConflictError(DUPLICATE_NAME) from error
        raise ExpenseStorageError("No se pudo acceder a los gastos diarios.") from error
    except SQLAlchemyError as error:
        raise ExpenseStorageError("No se pudo acceder a los gastos diarios.") from error


def _category(row: CategoryRecord) -> ExpenseCategory:
    return ExpenseCategory(category_id=UUID(row.category_id), name=row.name, is_active=row.is_active)


def _subcategory(row: SubcategoryRecord) -> ExpenseSubcategory:
    return ExpenseSubcategory(subcategory_id=UUID(row.subcategory_id), category_id=UUID(row.category_id),
                              name=row.name, is_active=row.is_active)


def _expense(row: ExpenseRecord) -> Expense:
    return Expense(
        expense_id=UUID(row.expense_id), description=row.description,
        quantity=(Decimal(row.quantity_millis) / 1000).quantize(Decimal("0.001")),
        total_amount=money(row.total_amount_cents), expense_date=row.expense_date,
        category_id=UUID(row.category_id),
        subcategory_id=UUID(row.subcategory_id) if row.subcategory_id else None,
        notes=row.notes, is_voided=row.is_voided,
    )


class SqlExpenseSession:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _category_record(self, category_id: str) -> CategoryRecord:
        row = self._session.scalar(select(CategoryRecord).where(
            CategoryRecord.category_id == category_id,
        ).with_for_update())
        if row is None:
            raise ExpenseNotFoundError("Categoría no encontrada.")
        return row

    def _subcategory_record(self, subcategory_id: str, category_id: str | None = None) -> SubcategoryRecord:
        query = select(SubcategoryRecord).where(SubcategoryRecord.subcategory_id == subcategory_id)
        if category_id is not None:
            query = query.where(SubcategoryRecord.category_id == category_id)
        row = self._session.scalar(query)
        if row is None:
            message = "Subcategoría no encontrada." if category_id is None else "Subcategoría no encontrada en esta categoría."
            raise ExpenseNotFoundError(message)
        return row

    def _expense_record(self, expense_id: str) -> ExpenseRecord:
        row = self._session.scalar(select(ExpenseRecord).where(
            ExpenseRecord.expense_id == expense_id,
        ).with_for_update())
        if row is None:
            raise ExpenseNotFoundError("Gasto no encontrado.")
        return row

    def load_category(self, category_id: str) -> ExpenseCategory:
        return _category(self._category_record(category_id))

    def load_subcategory(self, subcategory_id: str, category_id: str | None = None) -> ExpenseSubcategory:
        return _subcategory(self._subcategory_record(subcategory_id, category_id))

    def load_expense(self, expense_id: str) -> Expense:
        return _expense(self._expense_record(expense_id))

    def name_exists(self, key: str, category_id: str | None = None, exclude_id: str | None = None) -> bool:
        if category_id is None:
            query = select(CategoryRecord.category_id).where(CategoryRecord.name_key == key)
            if exclude_id is not None:
                query = query.where(CategoryRecord.category_id != exclude_id)
        else:
            query = select(SubcategoryRecord.subcategory_id).where(
                SubcategoryRecord.category_id == category_id, SubcategoryRecord.name_key == key,
            )
            if exclude_id is not None:
                query = query.where(SubcategoryRecord.subcategory_id != exclude_id)
        return self._session.scalar(query) is not None

    def add_category(self, category: ExpenseCategory) -> None:
        self._session.add(CategoryRecord(**category.model_dump(mode="json"), name_key=name_key(category.name)))
        self._session.flush()

    def save_category(self, category: ExpenseCategory) -> None:
        row = self._category_record(str(category.category_id))
        row.name, row.name_key, row.is_active = category.name, name_key(category.name), category.is_active
        self._session.flush()

    def add_subcategory(self, child: ExpenseSubcategory) -> None:
        self._session.add(SubcategoryRecord(**child.model_dump(mode="json"), name_key=name_key(child.name)))
        self._session.flush()

    def save_subcategory(self, child: ExpenseSubcategory) -> None:
        row = self._subcategory_record(str(child.subcategory_id), str(child.category_id))
        row.name, row.name_key, row.is_active = child.name, name_key(child.name), child.is_active
        self._session.flush()

    @staticmethod
    def _expense_values(expense: Expense) -> dict[str, Any]:
        return {
            "expense_id": str(expense.expense_id), "description": expense.description,
            "expense_date": expense.expense_date, "quantity_millis": int(expense.quantity * 1000),
            "total_amount_cents": int(expense.total_amount * 100), "category_id": str(expense.category_id),
            "subcategory_id": str(expense.subcategory_id) if expense.subcategory_id else None,
            "notes": expense.notes, "is_voided": expense.is_voided,
        }

    def add_expense(self, expense: Expense) -> None:
        self._session.add(ExpenseRecord(**self._expense_values(expense)))
        self._session.flush()

    def save_expense(self, expense: Expense) -> None:
        row = self._expense_record(str(expense.expense_id))
        for key, value in self._expense_values(expense).items():
            setattr(row, key, value)
        self._session.flush()


class SqlAlchemyExpenseStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def transaction(self, *, catalog: bool = False) -> Iterator[ExpenseSession]:
        with storage_errors(catalog=catalog), Session(self._engine) as session:
            try:
                if self._engine.dialect.name == "sqlite":
                    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                yield SqlExpenseSession(session)
                session.commit()
            except Exception:
                session.rollback()
                raise

    def list_categories(self) -> list[ExpenseCategoryDetail]:
        # Outer join includes empty and archived categories in the same snapshot.
        statement = select(CategoryRecord, SubcategoryRecord).outerjoin(
            SubcategoryRecord, CategoryRecord.category_id == SubcategoryRecord.category_id,
        ).order_by(CategoryRecord.name_key, SubcategoryRecord.name_key)
        with storage_errors(), Session(self._engine) as session:
            categories: dict[str, ExpenseCategoryDetail] = {}
            for parent, child in session.execute(statement):
                if parent.category_id not in categories:
                    categories[parent.category_id] = ExpenseCategoryDetail(
                        **_category(parent).model_dump(), subcategories=[],
                    )
                if child is not None:
                    categories[parent.category_id].subcategories.append(_subcategory(child))
            return list(categories.values())

    def get(self, expense_id: str) -> Expense:
        with storage_errors(), Session(self._engine) as session:
            row = session.get(ExpenseRecord, expense_id)
            if row is None:
                raise ExpenseNotFoundError("Gasto no encontrado.")
            return _expense(row)

    @staticmethod
    def _conditions(filters: ExpenseFilters):
        first = date(filters.year, filters.month, 1)
        last = date(filters.year, filters.month, monthrange(filters.year, filters.month)[1])
        conditions = [ExpenseRecord.expense_date >= first, ExpenseRecord.expense_date <= last]
        if filters.category_id is not None:
            conditions.append(ExpenseRecord.category_id == str(filters.category_id))
        if filters.subcategory_id is not None:
            conditions.append(ExpenseRecord.subcategory_id == str(filters.subcategory_id))
        if filters.search.strip():
            conditions.append(ExpenseRecord.description.icontains(filters.search.strip(), autoescape=True))
        return conditions

    def list_all(self, filters: ExpenseFilters, state: str, limit: int, offset: int) -> ExpensePage:
        statement = select(ExpenseRecord).where(*self._conditions(filters)).order_by(
            ExpenseRecord.expense_date.desc(), ExpenseRecord.expense_id,
        )
        if state != "all":
            statement = statement.where(ExpenseRecord.is_voided == (state == "voided"))
        # Count and page are derived from one statement/snapshot, even while editing.
        with storage_errors(), Session(self._engine) as session:
            rows = list(session.scalars(statement))
            return ExpensePage(items=[_expense(row) for row in rows[offset:offset + limit]],
                               total_count=len(rows), limit=limit, offset=offset)

    def summary_rows(self, filters: ExpenseFilters) -> list[ExpenseReportRow]:
        statement = select(ExpenseRecord, CategoryRecord.name, SubcategoryRecord.name).join(
            CategoryRecord, ExpenseRecord.category_id == CategoryRecord.category_id,
        ).outerjoin(SubcategoryRecord, ExpenseRecord.subcategory_id == SubcategoryRecord.subcategory_id).where(
            *self._conditions(filters), ExpenseRecord.is_voided.is_(False),
        )
        with storage_errors(), Session(self._engine) as session:
            return [ExpenseReportRow(
                category_id=row.category_id, subcategory_id=row.subcategory_id,
                expense_date=row.expense_date, total_amount_cents=row.total_amount_cents,
                category_name=category_name, subcategory_name=subcategory_name,
            ) for row, category_name, subcategory_name in session.execute(statement)]
