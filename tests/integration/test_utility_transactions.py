"""Utility races and rollback after executed writes on SQLite and PostgreSQL."""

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
from app.modules.utilities.domain.errors import UtilityEntryConflictError
from app.modules.utilities.domain.models import UtilityCreate, UtilityEntryCreate, UtilityEntryUpdate, UtilityUpdate
from app.shared.http.auth import get_current_user
from app.shared.infrastructure.database import PROJECT_ROOT, make_engine


@pytest.fixture(params=["sqlite", "postgresql"])
def utility_app(request, tmp_path, monkeypatch):
    admin = None
    engine = None
    schema = "test_utility_transactions_" + uuid4().hex
    if request.param == "postgresql":
        configured = os.getenv("SUBSCRIPTIONS_TEST_POSTGRES_URL")
        if not configured:
            pytest.skip("set SUBSCRIPTIONS_TEST_POSTGRES_URL")
        admin = make_engine(configured)
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        url = make_url(configured).update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    else:
        url = f"sqlite:///{tmp_path / 'utilities.db'}"
    try:
        monkeypatch.setenv("SUBSCRIPTIONS_DATABASE_URL", url)
        command.upgrade(Config(str(PROJECT_ROOT / "alembic.ini")), "head")
        engine = make_engine(url)
        app = create_app(engine=engine, frontend_distribution=tmp_path / "no-build")
        app.dependency_overrides[get_current_user] = lambda: {"sub": "transaction-test"}
        with TestClient(app) as client:
            yield app.state.utility_service, client, engine
    finally:
        if engine is not None:
            engine.dispose()
        if admin is not None:
            with admin.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            admin.dispose()


@pytest.mark.parametrize("operation", ["archive_vs_create", "metadata", "period_move"])
def test_coordinated_writes_keep_catalog_fields_and_unique_periods(utility_app, operation):
    service, _, _ = utility_app
    uid = str(service.create(UtilityCreate(name="Luz", provider="Inicial")).utility_id)
    entries = []
    if operation == "period_move":
        entries = [service.create_entry(uid, UtilityEntryCreate(
            year=2025, month=month, amount=Decimal("6.00"),
        )) for month in [1, 2]]
    start = Barrier(2)

    def run(index):
        start.wait(timeout=10)
        try:
            if operation == "archive_vs_create":
                if index == 0:
                    service.update(uid, UtilityUpdate(is_active=False))
                else:
                    service.create_entry(uid, UtilityEntryCreate(year=2025, month=1, amount=Decimal("6.00")))
            elif operation == "metadata":
                service.update(uid, UtilityUpdate(name="Nuevo") if index == 0 else UtilityUpdate(provider=None))
            else:
                service.update_entry(uid, str(entries[index].entry_id), UtilityEntryUpdate(month=3))
            return "ok"
        except UtilityEntryConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = sorted(executor.map(run, range(2)))
    if operation == "archive_vs_create":
        assert outcomes in (["conflict", "ok"], ["ok", "ok"])
        assert service.get(uid).is_active is False
        assert len(service.list_entries(uid)) == (1 if outcomes == ["ok", "ok"] else 0)
        totals = service.get_monthly_summary(2025, 1)
        assert totals.pending_count == len(service.list_entries(uid))
        assert totals.total_pending == (Decimal("6.00") if totals.pending_count else Decimal("0.00"))
    elif operation == "metadata":
        assert outcomes == ["ok", "ok"]
        result = service.get(uid)
        assert result.name == "Nuevo" and result.provider is None and result.is_active
    else:
        assert outcomes == ["conflict", "ok"]
        months = [entry.month for entry in service.list_entries(uid)]
        assert len(months) == 2 and len(set(months)) == 2 and 3 in months
        assert all(entry.amount == Decimal("6.00") for entry in service.list_entries(uid))


@pytest.mark.parametrize("operation", ["catalog_create", "catalog_update", "entry_create", "entry_update", "confirm", "undo"])
def test_failure_after_executed_write_rolls_back_with_public_error(utility_app, operation):
    service, client, engine = utility_app
    uid = str(service.create(UtilityCreate(name="Luz")).utility_id)
    entry = service.create_entry(uid, UtilityEntryCreate(
        year=2025, month=1, amount=Decimal("6.00"),
        paid_date=date(2025, 1, 15) if operation == "undo" else None,
    ))
    base = f"/utilities/{uid}"
    path = f"{base}/entries/{entry.entry_id}"
    before = (service.list_all(), service.list_entries(uid), service.get_monthly_summary(2025, 1))
    prefix = {
        "catalog_create": "INSERT INTO utilities", "catalog_update": "UPDATE utilities",
        "entry_create": "INSERT INTO utility_entries", "entry_update": "UPDATE utility_entries",
        "confirm": "UPDATE utility_entries", "undo": "UPDATE utility_entries",
    }[operation]
    executed = []

    def fail_after_write(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith(prefix):
            executed.append(statement)
            raise OperationalError(statement, parameters, RuntimeError("private-driver-detail"))

    event.listen(engine, "after_cursor_execute", fail_after_write)
    try:
        if operation == "catalog_create":
            response = client.post("/utilities", json={"name": "Agua"})
        elif operation == "catalog_update":
            response = client.patch(base, json={"is_active": False, "provider": "Nuevo"})
        elif operation == "entry_create":
            response = client.post(base + "/entries", json={"year": 2025, "month": 2, "amount": "9.00"})
        elif operation == "entry_update":
            response = client.patch(path, json={"month": 2, "amount": "9.00"})
        elif operation == "confirm":
            response = client.post(path + "/confirm", json={"amount": "9.00"})
        else:
            response = client.post(path + "/undo")
        assert len(executed) == 1
        assert response.status_code == 500
        assert response.json() == {"detail": "No se pudo acceder al catálogo de servicios."}
        assert "private-driver-detail" not in response.text
    finally:
        event.remove(engine, "after_cursor_execute", fail_after_write)
    assert (service.list_all(), service.list_entries(uid), service.get_monthly_summary(2025, 1)) == before
