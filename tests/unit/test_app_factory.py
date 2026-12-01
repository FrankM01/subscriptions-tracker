"""Instance isolation, engine ownership and HTTP error boundaries."""

from contextlib import ExitStack
from datetime import timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event, text

from app import bootstrap
from app.bootstrap import create_app
from app.shared.domain.dates import today_in_lima
from app.shared.domain.errors import (
    ApplicationError, ConflictError, InvalidOperationError, NotFoundError, StorageError,
)
from app.shared.http.auth import get_current_user
from app.shared.infrastructure.database import Base, make_engine


def test_two_apps_keep_all_five_modules_independent(tmp_path):
    engines = [make_engine("sqlite:///:memory:") for _ in range(2)]
    try:
        for engine in engines:
            Base.metadata.create_all(engine)
            with engine.begin() as connection:
                connection.execute(text("INSERT INTO income_accounts (account_id,name) VALUES ('00000000-0000-0000-0000-000000000001','BCP')"))
        apps = [create_app(engine=engine, frontend_distribution=tmp_path) for engine in engines]
        for app in apps:
            app.dependency_overrides[get_current_user] = lambda: {"sub": "factory-test"}
        with ExitStack() as stack:
            clients = [stack.enter_context(TestClient(app)) for app in apps]
            for index, client in enumerate(clients):
                name = f"App {index}"
                subscription = client.post("/subscriptions", json={
                    "name": name, "cost": "10.00", "billing_cycle": "monthly",
                    "renewal_date": (today_in_lima() + timedelta(days=20)).isoformat(),
                })
                utility = client.post("/utilities", json={"name": name})
                debt = client.post("/debts", json={
                    "name": name, "creditor": name, "installment_amount": "10.00",
                    "total_installments": 2, "first_due_date": today_in_lima().isoformat(),
                })
                category = client.post("/expense-categories", json={"name": name})
                for response in (subscription, utility, debt, category):
                    assert response.status_code == 201, response.text
                expense = client.post("/expenses", json={
                    "description": name, "quantity": "1", "total_amount": "8.00",
                    "expense_date": today_in_lima().isoformat(),
                    "category_id": category.json()["category_id"],
                })
                assert expense.status_code == 201, expense.text
                income_category = client.post("/income-categories", json={"name": name})
                assert income_category.status_code == 201
                income = client.post("/incomes", json={
                    "amount": "100", "source": name,
                    "category_id": income_category.json()["category_id"],
                    "account_id": "00000000-0000-0000-0000-000000000001",
                })
                assert income.status_code == 201, income.text
            # Assert after both apps have written, catching a last-created-app singleton.
            for index, client in enumerate(clients):
                for path in ("/subscriptions", "/utilities", "/debts", "/expense-categories"):
                    response = client.get(path)
                    assert response.status_code == 200
                    assert [row["name"] for row in response.json()] == [f"App {index}"]
                today = today_in_lima()
                response = client.get("/expenses", params={"year": today.year, "month": today.month})
                assert response.status_code == 200
                assert [row["description"] for row in response.json()["items"]] == [f"App {index}"]
                assert client.get("/subscriptions/summary").json()["total_monthly_cost"] == "10.00"
                response = client.get("/incomes", params={"year": today.year, "month": today.month})
                assert response.status_code == 200
                assert [row["source"] for row in response.json()["items"]] == [f"App {index}"]
    finally:
        for engine in engines:
            engine.dispose()


def test_authentication_overrides_are_local_to_each_app(tmp_path, monkeypatch):
    monkeypatch.setenv("SUBSCRIPTIONS_ENV", "local")
    engine = make_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        first = create_app(engine=engine, frontend_distribution=tmp_path)
        second = create_app(engine=engine, frontend_distribution=tmp_path)
        first.dependency_overrides[get_current_user] = lambda: {"sub": "only-first"}
        with TestClient(first) as one, TestClient(second) as two:
            assert one.get("/subscriptions").status_code == 200
            assert two.get("/subscriptions").status_code == 401
    finally:
        engine.dispose()


@pytest.mark.parametrize("owned", [False, True])
@pytest.mark.parametrize("failure", [False, True])
def test_shutdown_disposes_only_owned_engine_even_on_failure(tmp_path, monkeypatch, owned, failure):
    engine = make_engine("sqlite:///:memory:")
    disposed = []
    event.listen(engine, "engine_disposed", lambda _: disposed.append(True))
    monkeypatch.setattr(bootstrap, "make_engine", lambda: engine)
    try:
        app = create_app(engine=None if owned else engine, frontend_distribution=tmp_path)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE ownership_probe (value INTEGER)"))
            connection.execute(text("INSERT INTO ownership_probe VALUES (7)"))
        if failure:
            with pytest.raises(RuntimeError, match="test failure"):
                with TestClient(app):
                    raise RuntimeError("test failure")
        else:
            with TestClient(app):
                pass
        assert disposed == ([True] if owned else [])
        if not owned:
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT value FROM ownership_probe")) == 7
    finally:
        engine.dispose()


@pytest.mark.parametrize("owned", [False, True])
def test_composition_failure_releases_only_owned_engine(tmp_path, monkeypatch, owned):
    engine = make_engine("sqlite:///:memory:")
    disposed = []
    event.listen(engine, "engine_disposed", lambda _: disposed.append(True))
    monkeypatch.setattr(bootstrap, "make_engine", lambda: engine)

    def fail_mount(*_args):
        raise RuntimeError("mount failed")

    monkeypatch.setattr(bootstrap, "mount_frontend", fail_mount)
    try:
        with pytest.raises(RuntimeError, match="mount failed"):
            create_app(engine=None if owned else engine, frontend_distribution=tmp_path)
        assert disposed == ([True] if owned else [])
    finally:
        engine.dispose()


@pytest.mark.parametrize(("error_type", "expected_status"), [
    (NotFoundError, 404), (ConflictError, 409), (InvalidOperationError, 422), (StorageError, 500),
])
def test_application_errors_keep_public_detail_without_framework_in_domain(tmp_path, error_type, expected_status):
    engine = make_engine("sqlite:///:memory:")
    try:
        app = create_app(engine=engine, frontend_distribution=tmp_path)

        @app.get("/test-error")
        def failing_operation():
            raise error_type("Mensaje público del módulo.")

        with TestClient(app) as client:
            response = client.get("/test-error")
        assert response.status_code == expected_status
        assert response.json() == {"detail": "Mensaje público del módulo."}
    finally:
        engine.dispose()


def test_unspecialized_application_error_is_sanitized(tmp_path):
    engine = make_engine("sqlite:///:memory:")
    try:
        app = create_app(engine=engine, frontend_distribution=tmp_path)

        @app.get("/test-error")
        def failing_operation():
            raise ApplicationError("Internal implementation detail")

        with TestClient(app) as client:
            response = client.get("/test-error")
        assert response.status_code == 500
        assert response.json() == {"detail": "Internal server error"}
    finally:
        engine.dispose()
