"""Income workflows exercised against memory ports and an injected clock."""

from contextlib import contextmanager
from copy import deepcopy
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.income.application.service import IncomeService
from app.modules.income.domain.errors import IncomeConflictError, IncomeNotFoundError, IncomeStorageError, IncomeValidationError
from app.modules.income.domain.models import (
    IncomeAccount, IncomeCategory, IncomeCategoryCreate, IncomeCategoryUpdate, IncomeCreate, IncomeFilters, IncomePage, IncomeState, IncomeUpdate,
)
from app.modules.income.domain.policies import name_key
from app.modules.income.domain.reporting import IncomeReportRow, monthly_summary


class MemoryStore:
    def __init__(self):
        category = IncomeCategory(category_id=uuid4(), name="Sueldo")
        account = IncomeAccount(account_id=uuid4(), name="BCP")
        self.categories = {str(category.category_id): category}
        self.accounts = {str(account.account_id): account}
        self.incomes = {}
        self.fail_commit = False

    @contextmanager
    def transaction(self, *, catalog=False):
        unit = deepcopy(self)
        yield unit
        if self.fail_commit:
            raise IncomeStorageError("Fallo simulado.")
        self.categories, self.incomes = unit.categories, unit.incomes

    def load_category(self, identifier):
        if identifier not in self.categories:
            raise IncomeNotFoundError("Categoría no encontrada.")
        return self.categories[identifier]

    def load_account(self, identifier):
        if identifier not in self.accounts:
            raise IncomeNotFoundError("Cuenta no encontrada.")
        return self.accounts[identifier]

    def load_income(self, identifier):
        if identifier not in self.incomes:
            raise IncomeNotFoundError("Ingreso no encontrado.")
        return self.incomes[identifier]

    get = load_income

    def name_exists(self, key, exclude_id=None):
        return any(name_key(category.name) == key and identifier != exclude_id
                   for identifier, category in self.categories.items())

    def add_category(self, category):
        self.categories[str(category.category_id)] = category

    save_category = add_category

    def add_income(self, income):
        self.incomes[str(income.income_id)] = income

    save_income = add_income

    def list_accounts(self):
        return list(self.accounts.values())

    def list_categories(self):
        return list(self.categories.values())

    def list_all(self, filters: IncomeFilters, state: IncomeState, limit: int, offset: int) -> IncomePage:
        raise NotImplementedError

    def report_snapshot(self, filters: IncomeFilters, start: date, end: date) -> list[IncomeReportRow]:
        raise NotImplementedError


@pytest.fixture
def incomes():
    store = MemoryStore()
    service = IncomeService(store, clock=lambda: date(2026, 11, 30))
    return service, store, next(iter(store.categories.values())), next(iter(store.accounts.values()))


def command(category, account, **changes):
    return IncomeCreate.model_validate({"amount": "20.10", "category_id": category.category_id,
                                       "account_id": account.account_id, **changes})


def test_lifecycle_with_archived_category_and_clearing_source(incomes):
    service, _, category, account = incomes
    income = service.create(command(category, account, source="Cliente"))
    iid, cid = str(income.income_id), str(category.category_id)
    assert income.received_date == date(2026, 11, 30)
    service.update_category(cid, IncomeCategoryUpdate(is_active=False))
    updated = service.update(iid, IncomeUpdate(source=None, amount=Decimal("21")))
    assert updated.source is None and updated.amount == Decimal("21.00")
    service.void(iid)
    with pytest.raises(IncomeConflictError):
        service.update(iid, IncomeUpdate(notes="No"))
    with pytest.raises(IncomeConflictError):
        service.void(iid)
    restored = service.restore(iid)
    assert not restored.is_voided and restored.category_id == category.category_id
    with pytest.raises(IncomeConflictError):
        service.restore(iid)
    with pytest.raises(IncomeConflictError):
        service.create(command(category, account))
    service.update_category(cid, IncomeCategoryUpdate(is_active=True))
    assert service.create(command(category, account)).income_id != income.income_id


def test_classification_and_duplicates_are_checked_without_partial_changes(incomes):
    service, store, category, account = incomes
    income = service.create(command(category, account))
    before = deepcopy(store.incomes)
    with pytest.raises(IncomeNotFoundError):
        service.update(str(income.income_id), IncomeUpdate(account_id=uuid4()))
    assert store.incomes == before
    other = service.create_category(IncomeCategoryCreate(name="  Trabajo   extra "))
    service.update_category(str(other.category_id), IncomeCategoryUpdate(is_active=False))
    with pytest.raises(IncomeConflictError):
        service.update(str(income.income_id), IncomeUpdate(category_id=other.category_id))
    with pytest.raises(IncomeConflictError):
        service.create_category(IncomeCategoryCreate(name="trabajo extra"))
    with pytest.raises(IncomeConflictError):
        service.update_category(str(other.category_id), IncomeCategoryUpdate(name="SUELDO"))
    assert store.incomes == before


@pytest.mark.parametrize("operation", ["create", "update", "void", "restore", "category_create", "category_update"])
def test_failed_commit_never_exposes_changes(incomes, operation):
    service, store, category, account = incomes
    income = service.create(command(category, account))
    iid = str(income.income_id)
    if operation == "restore":
        service.void(iid)
    before = deepcopy((store.incomes, store.categories))
    store.fail_commit = True
    with pytest.raises(IncomeStorageError):
        if operation == "create": service.create(command(category, account))
        elif operation == "update": service.update(iid, IncomeUpdate(amount=Decimal("9")))
        elif operation == "void": service.void(iid)
        elif operation == "restore": service.restore(iid)
        elif operation == "category_create": service.create_category(IncomeCategoryCreate(name="Otro"))
        else: service.update_category(str(category.category_id), IncomeCategoryUpdate(name="Nuevo"))
    assert (store.incomes, store.categories) == before


def test_service_revalidates_dates_and_defaults_using_its_clock(incomes):
    service, store, category, account = incomes
    for value in (date(1899, 12, 31), date(2026, 12, 1)):
        with pytest.raises(IncomeValidationError):
            service.create(command(category, account, received_date=value))
    assert not store.incomes
    income = service.create(command(category, account))
    with pytest.raises(IncomeValidationError):
        service.update(str(income.income_id), IncomeUpdate(received_date=date(2026, 12, 1)))
    assert service.get(str(income.income_id)) == income


def row(day, cents, category, account):
    return IncomeReportRow(str(category.category_id), category.name, str(account.account_id), account.name, day, cents)


def test_report_equal_elapsed_days_groups_daily_zeroes_and_exact_percentage(incomes):
    _, _, category, account = incomes
    rows = [row(date(2026, 11, 1), 100, category, account), row(date(2026, 11, 10), 100, category, account),
            row(date(2026, 10, 1), 300, category, account), row(date(2026, 10, 31), 99999, category, account)]
    report = monthly_summary(IncomeFilters(year=2026, month=11), rows, date(2026, 11, 10))
    assert report.total_amount == Decimal("2.00") and report.count == 2
    assert len(report.days) == 10 and report.days[1].total_amount == 0
    assert report.days[-1].cumulative_amount == report.total_amount
    assert report.categories[0].total_amount == report.accounts[0].total_amount == report.total_amount
    assert report.comparison.previous_end == date(2026, 10, 10)
    assert report.comparison.previous_amount == Decimal("3.00")
    assert report.comparison.difference_amount == Decimal("-1.00")
    assert report.comparison.percentage_change == Decimal("-33.33")


def test_report_closed_month_zero_baseline_and_earliest_month(incomes):
    _, _, category, account = incomes
    report = monthly_summary(IncomeFilters(year=2024, month=2), [], date(2026, 11, 30))
    assert len(report.days) == 29 and report.total_amount == 0
    assert report.comparison.previous_end == date(2024, 1, 31)
    assert report.comparison.previous_amount == 0 and report.comparison.percentage_change is None
    earliest = monthly_summary(IncomeFilters(year=1900, month=1),
                               [row(date(1900, 1, 1), 100, category, account)], date(2026, 11, 30))
    assert earliest.comparison.previous_start is None and earliest.comparison.previous_amount is None
    assert earliest.comparison.difference_amount is None


@pytest.mark.parametrize('current,previous,expected', [(39, 32, '21.88'), (7, 32, '-78.13'), (0, 32, '-100.00')])
def test_percentage_rounds_half_up_in_both_directions(incomes, current, previous, expected):
    _, _, category, account = incomes
    report = monthly_summary(IncomeFilters(year=2026, month=11), [
        row(date(2026, 11, 1), current, category, account),
        row(date(2026, 10, 1), previous, category, account),
    ], date(2026, 11, 30))
    assert report.comparison.percentage_change == Decimal(expected)
