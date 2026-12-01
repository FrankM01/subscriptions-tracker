"""Use cases coordinate classification, catalog and expense transactions."""

from collections.abc import Callable
from datetime import date
from uuid import UUID, uuid4

from app.modules.expenses.application.ports import ExpenseSession, ExpenseStore
from app.modules.expenses.domain import policies
from app.modules.expenses.domain.errors import DUPLICATE_NAME, ExpenseConflictError
from app.modules.expenses.domain.models import (
    Expense, ExpenseCategory, ExpenseCategoryCreate, ExpenseCategoryDetail, ExpenseCategoryUpdate,
    ExpenseCreate, ExpenseFilters, ExpenseMonthlySummary, ExpensePage, ExpenseSubcategory, ExpenseUpdate,
)
from app.modules.expenses.domain.reporting import monthly_summary
from app.shared.domain.dates import today_in_lima


class ExpenseService:
    def __init__(self, repository: ExpenseStore, clock: Callable[[], date] = today_in_lima) -> None:
        self._repository = repository
        self._clock = clock

    @staticmethod
    def _unique_name(unit: ExpenseSession, name: str, category_id: str | None = None, exclude_id: str | None = None) -> None:
        if unit.name_exists(policies.name_key(name), category_id, exclude_id):
            raise ExpenseConflictError(DUPLICATE_NAME)

    @staticmethod
    def _classification(unit: ExpenseSession, category_id: UUID, subcategory_id: UUID | None) -> None:
        parent = unit.load_category(str(category_id))
        policies.validate_classification(parent, None)
        if subcategory_id is not None:
            policies.validate_classification(parent, unit.load_subcategory(str(subcategory_id)))

    def list_categories(self) -> list[ExpenseCategoryDetail]:
        return self._repository.list_categories()

    def create_category(self, data: ExpenseCategoryCreate) -> ExpenseCategory:
        with self._repository.transaction(catalog=True) as unit:
            self._unique_name(unit, data.name)
            result = ExpenseCategory(category_id=uuid4(), name=data.name)
            unit.add_category(result)
        return result

    def update_category(self, category_id: str, data: ExpenseCategoryUpdate) -> ExpenseCategory:
        with self._repository.transaction(catalog=True) as unit:
            original = unit.load_category(category_id)
            if data.name is not None:
                self._unique_name(unit, data.name, exclude_id=category_id)
            result = original.model_copy(update=data.model_dump(exclude_unset=True))
            unit.save_category(result)
        return result

    def create_subcategory(self, category_id: str, data: ExpenseCategoryCreate) -> ExpenseSubcategory:
        with self._repository.transaction(catalog=True) as unit:
            parent = unit.load_category(category_id)
            policies.require_subcategory_creation(parent)
            self._unique_name(unit, data.name, category_id)
            result = ExpenseSubcategory(category_id=parent.category_id, subcategory_id=uuid4(), name=data.name)
            unit.add_subcategory(result)
        return result

    def update_subcategory(self, category_id: str, subcategory_id: str, data: ExpenseCategoryUpdate) -> ExpenseSubcategory:
        with self._repository.transaction(catalog=True) as unit:
            parent = unit.load_category(category_id)
            original = unit.load_subcategory(subcategory_id, category_id)
            result = policies.update_subcategory(parent, original, data)
            if data.name is not None:
                self._unique_name(unit, data.name, category_id, subcategory_id)
            unit.save_subcategory(result)
        return result

    def create(self, data: ExpenseCreate) -> Expense:
        with self._repository.transaction() as unit:
            self._classification(unit, data.category_id, data.subcategory_id)
            result = policies.create(data, self._clock())
            unit.add_expense(result)
        return result

    def get(self, expense_id: str) -> Expense:
        return self._repository.get(expense_id)

    def update(self, expense_id: str, data: ExpenseUpdate) -> Expense:
        with self._repository.transaction() as unit:
            original = unit.load_expense(expense_id)
            result = policies.edit(original, data, self._clock())
            if (result.category_id, result.subcategory_id) != (original.category_id, original.subcategory_id):
                self._classification(unit, result.category_id, result.subcategory_id)
            unit.save_expense(result)
        return result

    def _set_voided(self, expense_id: str, is_voided: bool) -> Expense:
        with self._repository.transaction() as unit:
            result = policies.set_voided(unit.load_expense(expense_id), is_voided)
            unit.save_expense(result)
        return result

    def void(self, expense_id: str) -> Expense:
        return self._set_voided(expense_id, True)

    def restore(self, expense_id: str) -> Expense:
        return self._set_voided(expense_id, False)

    def list_all(self, filters: ExpenseFilters, state: str, limit: int, offset: int) -> ExpensePage:
        return self._repository.list_all(filters, state, limit, offset)

    def get_summary(self, filters: ExpenseFilters) -> ExpenseMonthlySummary:
        return monthly_summary(filters, self._repository.summary_rows(filters), self._clock())
