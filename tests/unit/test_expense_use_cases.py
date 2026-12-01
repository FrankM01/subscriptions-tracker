"""Expense and classification workflows through memory ports and a fixed clock."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from app.modules.expenses.application.ports import ExpenseSession
from app.modules.expenses.application.service import ExpenseService
from app.modules.expenses.domain.errors import (
    DUPLICATE_NAME, ExpenseClassificationError, ExpenseConflictError, ExpenseNotFoundError,
    ExpenseStorageError, ExpenseValidationError,
)
from app.modules.expenses.domain.models import (
    Expense, ExpenseCategory, ExpenseCategoryCreate, ExpenseCategoryDetail, ExpenseCategoryUpdate,
    ExpenseCreate, ExpenseFilters, ExpensePage, ExpenseSubcategory, ExpenseUpdate,
)
from app.modules.expenses.domain.reporting import ExpenseReportRow


class MemorySession:
    def __init__(self, store: "MemoryStore") -> None:
        self.categories = deepcopy(store.categories)
        self.subcategories = deepcopy(store.subcategories)
        self.expenses = deepcopy(store.expenses)

    def load_category(self, category_id: str) -> ExpenseCategory:
        if category_id not in self.categories:
            raise ExpenseNotFoundError("Categoría no encontrada.")
        return self.categories[category_id]

    def load_subcategory(self, subcategory_id: str, category_id: str | None = None) -> ExpenseSubcategory:
        child = self.subcategories.get(subcategory_id)
        if child is None or (category_id is not None and str(child.category_id) != category_id):
            raise ExpenseNotFoundError("Subcategoría no encontrada.")
        return child

    def load_expense(self, expense_id: str) -> Expense:
        if expense_id not in self.expenses:
            raise ExpenseNotFoundError("Gasto no encontrado.")
        return self.expenses[expense_id]

    def name_exists(self, key: str, category_id: str | None = None, exclude_id: str | None = None) -> bool:
        if category_id is None:
            return any(identifier != exclude_id and value.name.casefold() == key
                       for identifier, value in self.categories.items())
        return any(identifier != exclude_id and str(value.category_id) == category_id and value.name.casefold() == key
                   for identifier, value in self.subcategories.items())

    def add_category(self, category: ExpenseCategory) -> None:
        self.categories[str(category.category_id)] = category

    def save_category(self, category: ExpenseCategory) -> None:
        self.add_category(category)

    def add_subcategory(self, child: ExpenseSubcategory) -> None:
        self.subcategories[str(child.subcategory_id)] = child

    def save_subcategory(self, child: ExpenseSubcategory) -> None:
        self.add_subcategory(child)

    def add_expense(self, expense: Expense) -> None:
        self.expenses[str(expense.expense_id)] = expense

    def save_expense(self, expense: Expense) -> None:
        self.add_expense(expense)


class MemoryStore:
    def __init__(self) -> None:
        self.categories: dict[str, ExpenseCategory] = {}
        self.subcategories: dict[str, ExpenseSubcategory] = {}
        self.expenses: dict[str, Expense] = {}
        self.fail_commit = False
        self.events: list[str] = []
        self.report_rows: list[ExpenseReportRow] = []
        self.queries: list[tuple] = []
        self.page = ExpensePage(items=[], total_count=0, limit=50, offset=0)

    @contextmanager
    def transaction(self, *, catalog: bool = False) -> Iterator[ExpenseSession]:
        self.events.append("begin")
        unit = MemorySession(self)
        try:
            yield unit
            if self.fail_commit:
                raise ExpenseStorageError("No se pudo acceder a los gastos diarios.")
            self.categories, self.subcategories, self.expenses = unit.categories, unit.subcategories, unit.expenses
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise

    def list_categories(self) -> list[ExpenseCategoryDetail]:
        return [ExpenseCategoryDetail(**parent.model_dump(), subcategories=[
            child for child in self.subcategories.values() if child.category_id == parent.category_id
        ]) for parent in self.categories.values()]

    def get(self, expense_id: str) -> Expense:
        return MemorySession(self).load_expense(expense_id)

    def list_all(self, filters: ExpenseFilters, state: str, limit: int, offset: int) -> ExpensePage:
        self.queries.append((filters, state, limit, offset))
        return self.page

    def summary_rows(self, filters: ExpenseFilters) -> list[ExpenseReportRow]:
        self.queries.append((filters,))
        return self.report_rows


@pytest.fixture
def expenses():
    store = MemoryStore()
    today = date(2032, 2, 29)
    service = ExpenseService(store, clock=lambda: today)
    parent = service.create_category(ExpenseCategoryCreate(name=" Comida   y bebidas "))
    child = service.create_subcategory(str(parent.category_id), ExpenseCategoryCreate(name="Almuerzo"))
    return service, store, parent, child, today


def command(parent: ExpenseCategory, child: ExpenseSubcategory | None = None, **changes) -> ExpenseCreate:
    return ExpenseCreate.model_validate({
        "description": " Almuerzo ", "quantity": Decimal("2"), "total_amount": Decimal("8"),
        "category_id": parent.category_id, "subcategory_id": child.subcategory_id if child else None, **changes,
    })


def test_create_edit_void_restore_preserve_quantity_independence_and_clock(expenses):
    service, _, parent, child, today = expenses
    created = service.create(command(parent, child))
    eid = str(created.expense_id)
    assert created.expense_date == today and created.description == "Almuerzo"
    assert created.quantity == Decimal("2") and created.total_amount == Decimal("8")
    assert created.model_dump(mode="json")["quantity"] == "2.000"
    assert created.model_dump(mode="json")["total_amount"] == "8.00"
    edited = service.update(eid, ExpenseUpdate(quantity=Decimal("0.125"), notes=" aporte "))
    assert edited.quantity == Decimal("0.125") and edited.total_amount == Decimal("8") and edited.notes == "aporte"
    edited = service.update(eid, ExpenseUpdate(total_amount=Decimal("3.1"), notes=None))
    assert edited.quantity == Decimal("0.125") and edited.model_dump(mode="json")["total_amount"] == "3.10"
    assert edited.notes is None
    assert service.void(eid).is_voided
    assert service.restore(eid) == edited


def test_archive_keeps_history_and_allows_edit_and_restore_without_new_assignments(expenses):
    service, store, parent, child, _ = expenses
    pid, cid = str(parent.category_id), str(child.subcategory_id)
    original = service.create(command(parent, child))
    eid = str(original.expense_id)
    service.update_category(pid, ExpenseCategoryUpdate(is_active=False))
    service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=False))
    assert len(service.list_categories()) == 1
    assert not service.list_categories()[0].is_active
    with pytest.raises(ExpenseConflictError, match="categoría está archivada"):
        service.create(command(parent, child))
    edited = service.update(eid, ExpenseUpdate(description="Corrección", category_id=parent.category_id,
                                               subcategory_id=child.subcategory_id))
    assert edited.category_id == original.category_id and edited.subcategory_id == original.subcategory_id
    service.void(eid)
    assert service.restore(eid).subcategory_id == child.subcategory_id
    assert len(store.expenses) == 1


def test_changing_category_clears_implicit_subcategory_and_wrong_parent_is_atomic(expenses):
    service, store, parent, child, _ = expenses
    original = service.create(command(parent, child))
    eid = str(original.expense_id)
    other = service.create_category(ExpenseCategoryCreate(name="Transporte"))
    before = deepcopy(store.expenses)
    with pytest.raises(ExpenseClassificationError, match="no pertenece"):
        service.update(eid, ExpenseUpdate(category_id=other.category_id, subcategory_id=child.subcategory_id))
    assert store.expenses == before
    changed = service.update(eid, ExpenseUpdate(category_id=other.category_id))
    assert changed.category_id == other.category_id and changed.subcategory_id is None
    assert service.update(eid, ExpenseUpdate(category_id=parent.category_id, subcategory_id=child.subcategory_id)).subcategory_id == child.subcategory_id
    assert service.update(eid, ExpenseUpdate(subcategory_id=None)).subcategory_id is None


def test_normalized_duplicate_names_include_archived_and_respect_parent_scope(expenses):
    service, _, parent, child, _ = expenses
    pid = str(parent.category_id)
    service.update_category(pid, ExpenseCategoryUpdate(is_active=False))
    with pytest.raises(ExpenseConflictError, match="Ya existe") as error:
        service.create_category(ExpenseCategoryCreate(name=" COMIDA y BEBIDAS "))
    assert str(error.value) == DUPLICATE_NAME
    other = service.create_category(ExpenseCategoryCreate(name="Otro"))
    with pytest.raises(ExpenseConflictError, match="Ya existe"):
        service.update_category(str(other.category_id), ExpenseCategoryUpdate(name=parent.name))
    service.update_category(pid, ExpenseCategoryUpdate(is_active=True))
    service.update_subcategory(pid, str(child.subcategory_id), ExpenseCategoryUpdate(is_active=False))
    with pytest.raises(ExpenseConflictError, match="Ya existe"):
        service.create_subcategory(pid, ExpenseCategoryCreate(name="ALMUERZO"))
    sibling = service.create_subcategory(pid, ExpenseCategoryCreate(name="Desayuno"))
    with pytest.raises(ExpenseConflictError, match="Ya existe"):
        service.update_subcategory(pid, str(sibling.subcategory_id), ExpenseCategoryUpdate(name="almuerzo"))
    assert service.create_subcategory(str(other.category_id), ExpenseCategoryCreate(name="Almuerzo")).name == "Almuerzo"
    assert service.update_category(pid, ExpenseCategoryUpdate(name=parent.name)).name == parent.name


def test_child_reactivation_and_new_assignments_require_active_parent_and_child(expenses):
    service, store, parent, child, _ = expenses
    pid, cid = str(parent.category_id), str(child.subcategory_id)
    service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=False))
    with pytest.raises(ExpenseConflictError, match="subcategoría está archivada"):
        service.create(command(parent, child))
    service.update_category(pid, ExpenseCategoryUpdate(is_active=False))
    before = deepcopy(store.subcategories)
    with pytest.raises(ExpenseConflictError, match="Reactiva primero"):
        service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=True))
    with pytest.raises(ExpenseConflictError, match="antes de agregar"):
        service.create_subcategory(pid, ExpenseCategoryCreate(name="Cena"))
    assert store.subcategories == before
    service.update_category(pid, ExpenseCategoryUpdate(is_active=True))
    service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=True))
    assert service.create(command(parent, child)).subcategory_id == child.subcategory_id


@pytest.mark.parametrize("operation", ["void_twice", "restore_active", "edit_voided"])
def test_invalid_state_transitions_leave_expense_unchanged(expenses, operation):
    service, store, parent, _, _ = expenses
    eid = str(service.create(command(parent)).expense_id)
    if operation != "restore_active":
        service.void(eid)
    before = deepcopy(store.expenses)
    with pytest.raises(ExpenseConflictError):
        if operation == "void_twice":
            service.void(eid)
        elif operation == "restore_active":
            service.restore(eid)
        else:
            service.update(eid, ExpenseUpdate(description="Nueva"))
    assert store.expenses == before


@pytest.mark.parametrize("operation", ["create", "update"])
@pytest.mark.parametrize("invalid_date", [date(1899, 12, 31), date(2032, 3, 1)])
def test_dates_are_validated_against_injected_clock(expenses, operation, invalid_date):
    service, store, parent, _, _ = expenses
    eid = str(service.create(command(parent)).expense_id)
    before = deepcopy(store.expenses)
    with pytest.raises(ExpenseValidationError, match="1900 y hoy en Lima"):
        if operation == "create":
            service.create(command(parent, expense_date=invalid_date))
        else:
            service.update(eid, ExpenseUpdate(expense_date=invalid_date))
    assert store.expenses == before


@pytest.mark.parametrize("operation", ["category_create", "category_update", "child_create", "child_update",
                                       "create", "update", "void", "restore"])
def test_failed_commit_preserves_catalog_and_expenses(expenses, operation):
    service, store, parent, child, _ = expenses
    pid, cid = str(parent.category_id), str(child.subcategory_id)
    eid = str(service.create(command(parent, child)).expense_id)
    if operation == "restore":
        service.void(eid)
    before = deepcopy((store.categories, store.subcategories, store.expenses))
    store.fail_commit = True
    with pytest.raises(ExpenseStorageError):
        if operation == "category_create":
            service.create_category(ExpenseCategoryCreate(name="Otro"))
        elif operation == "category_update":
            service.update_category(pid, ExpenseCategoryUpdate(name="Otro", is_active=False))
        elif operation == "child_create":
            service.create_subcategory(pid, ExpenseCategoryCreate(name="Cena"))
        elif operation == "child_update":
            service.update_subcategory(pid, cid, ExpenseCategoryUpdate(name="Cena", is_active=False))
        elif operation == "create":
            service.create(command(parent))
        elif operation == "update":
            service.update(eid, ExpenseUpdate(total_amount=Decimal("99")))
        elif operation == "void":
            service.void(eid)
        else:
            service.restore(eid)
    assert (store.categories, store.subcategories, store.expenses) == before
    assert store.events[-1] == "rollback"


def test_missing_resources_and_wrong_subcategory_parent_are_not_found(expenses):
    service, store, parent, child, _ = expenses
    missing = str(uuid4())
    other = service.create_category(ExpenseCategoryCreate(name="Otro"))
    before = deepcopy((store.categories, store.subcategories, store.expenses))
    for operation in (
        lambda: service.get(missing), lambda: service.void(missing), lambda: service.restore(missing),
        lambda: service.update(missing, ExpenseUpdate(description="Nueva")),
        lambda: service.update_category(missing, ExpenseCategoryUpdate(name="Nueva")),
        lambda: service.create_subcategory(missing, ExpenseCategoryCreate(name="Nueva")),
        lambda: service.update_subcategory(str(other.category_id), str(child.subcategory_id), ExpenseCategoryUpdate(name="Nueva")),
        lambda: service.create(command(parent, subcategory_id=uuid4())),
        lambda: service.create(command(parent, category_id=uuid4())),
    ):
        with pytest.raises(ExpenseNotFoundError):
            operation()
    assert (store.categories, store.subcategories, store.expenses) == before


def test_query_ports_receive_filters_and_pagination_without_affecting_summary(expenses):
    service, store, parent, child, today = expenses
    filters = ExpenseFilters(year=2032, month=2, category_id=parent.category_id,
                             subcategory_id=child.subcategory_id, search="%Almuerzo_")
    assert service.list_all(filters, "all", 10, 20) == store.page
    assert store.queries[-1] == (filters, "all", 10, 20)
    store.report_rows = [ExpenseReportRow(str(parent.category_id), str(child.subcategory_id), today, 800, parent.name, child.name)]
    summary = service.get_summary(filters)
    assert store.queries[-1] == (filters,)
    assert summary.total_amount == Decimal("8.00") and summary.count == 1
    assert len(summary.days) == 29 and summary.days[-1].cumulative_amount == Decimal("8.00")


def test_core_imports_without_http_or_orm_in_a_fresh_interpreter():
    code = '''
import sys
class RejectFrameworks:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fastapi', 'sqlalchemy'}:
            raise AssertionError('Expense core imported: ' + fullname)
sys.meta_path.insert(0, RejectFrameworks())
from app.modules.expenses.application.service import ExpenseService
from app.modules.expenses.domain.reporting import monthly_summary
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[2],
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
