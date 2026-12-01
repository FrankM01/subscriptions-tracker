"""Income use cases coordinate only domain policies and persistence ports."""

from collections.abc import Callable
from datetime import date
from uuid import uuid4

from app.modules.income.application.ports import IncomeSession, IncomeStore
from app.modules.income.domain import policies
from app.modules.income.domain.errors import DUPLICATE_NAME, IncomeConflictError, IncomeValidationError
from app.modules.income.domain.models import (
    Income, IncomeAccount, IncomeCategory, IncomeCategoryCreate, IncomeCategoryUpdate,
    IncomeCreate, IncomeFilters, IncomeMonthlySummary, IncomePage, IncomeState, IncomeUpdate,
)
from app.modules.income.domain.reporting import monthly_summary
from app.shared.domain.dates import today_in_lima


class IncomeService:
    def __init__(self, repository: IncomeStore, clock: Callable[[], date] = today_in_lima) -> None:
        self._repository = repository
        self._clock = clock

    @staticmethod
    def _unique_name(unit: IncomeSession, name: str, exclude_id: str | None = None) -> None:
        if unit.name_exists(policies.name_key(name), exclude_id):
            raise IncomeConflictError(DUPLICATE_NAME)

    def list_accounts(self) -> list[IncomeAccount]:
        return self._repository.list_accounts()

    def list_categories(self) -> list[IncomeCategory]:
        return self._repository.list_categories()

    def create_category(self, data: IncomeCategoryCreate) -> IncomeCategory:
        with self._repository.transaction(catalog=True) as unit:
            self._unique_name(unit, data.name)
            result = IncomeCategory(category_id=uuid4(), name=data.name)
            unit.add_category(result)
        return result

    def update_category(self, category_id: str, data: IncomeCategoryUpdate) -> IncomeCategory:
        with self._repository.transaction(catalog=True) as unit:
            original = unit.load_category(category_id)
            if data.name is not None:
                self._unique_name(unit, data.name, category_id)
            result = original.model_copy(update=data.model_dump(exclude_unset=True))
            unit.save_category(result)
        return result

    def create(self, data: IncomeCreate) -> Income:
        with self._repository.transaction() as unit:
            policies.require_active(unit.load_category(str(data.category_id)))
            unit.load_account(str(data.account_id))
            result = policies.create(data, self._clock())
            unit.add_income(result)
        return result

    def get(self, income_id: str) -> Income:
        return self._repository.get(income_id)

    def update(self, income_id: str, data: IncomeUpdate) -> Income:
        with self._repository.transaction() as unit:
            original = unit.load_income(income_id)
            result = policies.edit(original, data, self._clock())
            if result.category_id != original.category_id:
                policies.require_active(unit.load_category(str(result.category_id)))
            if result.account_id != original.account_id:
                unit.load_account(str(result.account_id))
            unit.save_income(result)
        return result

    def _set_voided(self, income_id: str, voided: bool) -> Income:
        with self._repository.transaction() as unit:
            result = policies.set_voided(unit.load_income(income_id), voided)
            unit.save_income(result)
        return result

    def void(self, income_id: str) -> Income:
        return self._set_voided(income_id, True)

    def restore(self, income_id: str) -> Income:
        return self._set_voided(income_id, False)

    def list_all(self, filters: IncomeFilters, state: IncomeState = "active", limit: int = 50, offset: int = 0) -> IncomePage:
        policies.comparison_periods(filters.year, filters.month, self._clock())
        if state not in ("active", "voided", "all") or not 1 <= limit <= 200 or offset < 0:
            raise IncomeValidationError("Revisa el estado y la paginación de ingresos.")
        return self._repository.list_all(filters, state, limit, offset)

    def get_summary(self, filters: IncomeFilters) -> IncomeMonthlySummary:
        today = self._clock()
        start, end, previous_start, _ = policies.comparison_periods(filters.year, filters.month, today)
        rows = self._repository.report_snapshot(filters, previous_start or start, end)
        return monthly_summary(filters, rows, today)
