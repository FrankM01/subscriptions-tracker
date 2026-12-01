"""Expense and category transaction boundaries on SQLite and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
import os
from threading import Barrier
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.bootstrap import create_app
from app.modules.expenses.domain.errors import ExpenseConflictError
from app.modules.expenses.domain.models import (
    ExpenseCategoryCreate, ExpenseCategoryUpdate, ExpenseCreate, ExpenseFilters, ExpenseUpdate,
)
from app.shared.http.auth import get_current_user
from app.shared.infrastructure.database import PROJECT_ROOT, make_engine


@pytest.fixture(params=["sqlite", "postgresql"])
def expense_app(request, tmp_path, monkeypatch):
    admin = None
    engine = None
    schema = "test_expense_transactions_" + uuid4().hex
    if request.param == "postgresql":
        configured = os.getenv("SUBSCRIPTIONS_TEST_POSTGRES_URL")
        if not configured:
            pytest.skip("set SUBSCRIPTIONS_TEST_POSTGRES_URL")
        admin = make_engine(configured)
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        url = make_url(configured).update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    else:
        url = f"sqlite:///{tmp_path / 'expenses.db'}"
    try:
        monkeypatch.setenv("SUBSCRIPTIONS_DATABASE_URL", url)
        command.upgrade(Config(str(PROJECT_ROOT / "alembic.ini")), "head")
        engine = make_engine(url)
        app = create_app(engine=engine, frontend_distribution=tmp_path / "no-build")
        app.dependency_overrides[get_current_user] = lambda: {"sub": "transaction-test"}
        with TestClient(app) as client:
            yield app.state.expense_service, client, engine
    finally:
        if engine is not None:
            engine.dispose()
        if admin is not None:
            with admin.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            admin.dispose()


def setup_expense(service):
    parent = service.create_category(ExpenseCategoryCreate(name="Catálogo de prueba"))
    child = service.create_subcategory(str(parent.category_id), ExpenseCategoryCreate(name="Subcategoría de prueba"))
    expense = service.create(ExpenseCreate(
        description="Compra inicial", quantity=Decimal("0.125"), total_amount=Decimal("8.00"),
        expense_date=date(2025, 11, 1), category_id=parent.category_id, subcategory_id=child.subcategory_id,
    ))
    return parent, child, expense


@pytest.mark.parametrize("operation", ["child_archive_vs_create", "child_reactivate_vs_parent_archive", "metadata",
                                       "edit_vs_void", "expense_fields", "duplicate_child", "duplicate_category_rename"])
def test_competing_writes_preserve_classification_names_and_expense_fields(expense_app, operation):
    service, _, _ = expense_app
    parent, child, original = setup_expense(service)
    pid, cid, eid = str(parent.category_id), str(child.subcategory_id), str(original.expense_id)
    other = service.create_category(ExpenseCategoryCreate(name="Otro catálogo"))
    if operation == "child_reactivate_vs_parent_archive":
        service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=False))
    start = Barrier(2)

    def run(index):
        start.wait(timeout=10)
        try:
            if operation == "child_archive_vs_create":
                if index == 0:
                    service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=False))
                else:
                    service.create(ExpenseCreate(description="Nueva compra", total_amount=Decimal("3"), expense_date=date(2025, 11, 1),
                                                  category_id=parent.category_id, subcategory_id=child.subcategory_id))
            elif operation == "child_reactivate_vs_parent_archive":
                if index == 0:
                    service.update_category(pid, ExpenseCategoryUpdate(is_active=False))
                else:
                    service.update_subcategory(pid, cid, ExpenseCategoryUpdate(is_active=True))
            elif operation == "metadata":
                service.update_category(pid, ExpenseCategoryUpdate(name="Renombrado") if index == 0 else ExpenseCategoryUpdate(is_active=False))
            elif operation == "edit_vs_void":
                if index == 0:
                    service.void(eid)
                else:
                    service.update(eid, ExpenseUpdate(description="Corregido"))
            elif operation == "expense_fields":
                service.update(eid, ExpenseUpdate(description="Corregido") if index == 0 else ExpenseUpdate(total_amount=Decimal("9.10")))
            elif operation == "duplicate_child":
                service.create_subcategory(pid, ExpenseCategoryCreate(name="Duplicado"))
            else:
                target = pid if index == 0 else str(other.category_id)
                service.update_category(target, ExpenseCategoryUpdate(name="Mismo nombre"))
            return "ok"
        except ExpenseConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(run, range(2)))
    catalog = service.list_categories()
    final_parent = next(row for row in catalog if row.category_id == parent.category_id)
    final_child = next(row for row in final_parent.subcategories if row.subcategory_id == child.subcategory_id)
    final_expense = service.get(eid)
    if operation == "child_archive_vs_create":
        assert outcomes[0] == "ok" and outcomes[1] in ("ok", "conflict")
        assert final_child.is_active is False and final_expense == original
        rows = service.list_all(ExpenseFilters(year=2025, month=11), "all", 200, 0)
        assert rows.total_count == (2 if outcomes[1] == "ok" else 1)
        assert service.get_summary(ExpenseFilters(year=2025, month=11)).total_amount == (
            Decimal("11.00") if outcomes[1] == "ok" else Decimal("8.00")
        )
    elif operation == "child_reactivate_vs_parent_archive":
        assert outcomes[0] == "ok" and outcomes[1] in ("ok", "conflict")
        assert final_parent.is_active is False
        assert final_child.is_active == (outcomes[1] == "ok")
    elif operation == "metadata":
        assert outcomes == ["ok", "ok"] and final_parent.name == "Renombrado" and not final_parent.is_active
    elif operation == "edit_vs_void":
        assert outcomes[0] == "ok" and outcomes[1] in ("ok", "conflict")
        assert final_expense.is_voided and final_expense.description == ("Corregido" if outcomes[1] == "ok" else "Compra inicial")
    elif operation == "expense_fields":
        assert outcomes == ["ok", "ok"]
        assert final_expense.description == "Corregido" and final_expense.total_amount == Decimal("9.10")
        assert final_expense.quantity == Decimal("0.125")
    elif operation == "duplicate_child":
        assert sorted(outcomes) == ["conflict", "ok"]
        assert sum(row.name == "Duplicado" for row in final_parent.subcategories) == 1
    else:
        assert sorted(outcomes) == ["conflict", "ok"]
        assert sum(row.name == "Mismo nombre" for row in catalog) == 1


@pytest.mark.parametrize("operation", ["category_create", "category_update", "child_create", "child_update", "create", "update", "void", "restore"])
def test_failure_after_executed_write_restores_catalog_expenses_and_reports(expense_app, operation):
    service, client, engine = expense_app
    parent, child, expense = setup_expense(service)
    pid, cid, eid = str(parent.category_id), str(child.subcategory_id), str(expense.expense_id)
    if operation == "restore":
        service.void(eid)
    filters = ExpenseFilters(year=2025, month=11)
    before = (service.list_categories(), service.get(eid), service.list_all(filters, "all", 200, 0), service.get_summary(filters))
    prefix = {
        "category_create": "INSERT INTO expense_categories", "category_update": "UPDATE expense_categories",
        "child_create": "INSERT INTO expense_subcategories", "child_update": "UPDATE expense_subcategories",
        "create": "INSERT INTO expenses", "update": "UPDATE expenses", "void": "UPDATE expenses", "restore": "UPDATE expenses",
    }[operation]
    executed = []

    def fail_after_write(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith(prefix):
            executed.append(statement)
            raise OperationalError(statement, parameters, RuntimeError("private-driver-detail"))

    event.listen(engine, "after_cursor_execute", fail_after_write)
    try:
        if operation == "category_create":
            response = client.post("/expense-categories", json={"name": "Nuevo catálogo"})
        elif operation == "category_update":
            response = client.patch(f"/expense-categories/{pid}", json={"name": "Nuevo nombre", "is_active": False})
        elif operation == "child_create":
            response = client.post(f"/expense-categories/{pid}/subcategories", json={"name": "Nueva subcategoría"})
        elif operation == "child_update":
            response = client.patch(f"/expense-categories/{pid}/subcategories/{cid}", json={"name": "Nuevo nombre", "is_active": False})
        elif operation == "create":
            response = client.post("/expenses", json={"description": "Compra nueva", "total_amount": "99", "category_id": pid,
                                                      "expense_date": "2025-11-01"})
        elif operation == "update":
            response = client.patch(f"/expenses/{eid}", json={"total_amount": "99", "expense_date": "2025-10-31"})
        else:
            response = client.post(f"/expenses/{eid}/{operation}")
        assert len(executed) == 1
        assert response.status_code == 500
        assert response.json() == {"detail": "No se pudo acceder a los gastos diarios."}
        assert "private-driver-detail" not in response.text
    finally:
        event.remove(engine, "after_cursor_execute", fail_after_write)
    assert (service.list_categories(), service.get(eid), service.list_all(filters, "all", 200, 0), service.get_summary(filters)) == before


@pytest.mark.parametrize("query", ["categories", "list", "summary"])
def test_read_operations_use_one_sql_snapshot(expense_app, query):
    service, _, engine = expense_app
    parent, child, expense = setup_expense(service)
    filters = ExpenseFilters(year=2025, month=11, category_id=parent.category_id)
    reads = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            reads.append(statement)

    event.listen(engine, "before_cursor_execute", observe)
    try:
        if query == "categories":
            result = service.list_categories()
            assert any(row.category_id == parent.category_id for row in result)
        elif query == "list":
            result = service.list_all(filters, "active", 1, 0)
            assert result.items == [expense] and result.total_count == 1
        else:
            result = service.get_summary(filters)
            assert result.count == 1 and result.total_amount == Decimal("8.00")
        assert len(reads) == 1
    finally:
        event.remove(engine, "before_cursor_execute", observe)
