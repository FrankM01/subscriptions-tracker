"""Subscription write races and multi-step rollback on both supported engines."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
import os
from threading import Barrier
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.bootstrap import create_app
from app.modules.subscriptions.application.service import SubscriptionService
from app.modules.subscriptions.domain.errors import RenewalConflictError, SubscriptionNotFoundError
from app.modules.subscriptions.domain.models import (
    BillingCycle, InitialSubscriptionPayment, RenewalConfirmation, SubscriptionCreate, SubscriptionUpdate,
)
from app.shared.domain.dates import today_in_lima
from app.shared.http.auth import get_current_user
from app.shared.infrastructure.database import PROJECT_ROOT, make_engine


@pytest.fixture(params=["sqlite", "postgresql"])
def subscription_app(request, tmp_path, monkeypatch):
    admin = None
    engine = None
    schema = "test_subscription_transactions_" + uuid4().hex
    if request.param == "postgresql":
        configured = os.getenv("SUBSCRIPTIONS_TEST_POSTGRES_URL")
        if not configured:
            pytest.skip("set SUBSCRIPTIONS_TEST_POSTGRES_URL")
        admin = make_engine(configured)
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        url = make_url(configured).update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    else:
        url = f"sqlite:///{tmp_path / 'subscriptions.db'}"
    try:
        monkeypatch.setenv("SUBSCRIPTIONS_DATABASE_URL", url)
        command.upgrade(Config(str(PROJECT_ROOT / "alembic.ini")), "head")
        engine = make_engine(url)
        app = create_app(engine=engine, frontend_distribution=tmp_path / "no-build")
        app.dependency_overrides[get_current_user] = lambda: {"sub": "transaction-test"}
        with TestClient(app) as client:
            yield app.state.subscription_service, client, engine
    finally:
        if engine is not None:
            engine.dispose()
        if admin is not None:
            with admin.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            admin.dispose()


def already_paid(service: SubscriptionService):
    return service.create(SubscriptionCreate(
        name="Prueba", cost=Decimal("10.00"), billing_cycle=BillingCycle.monthly,
        renewal_date=date(2025, 1, 31), initial_payment=InitialSubscriptionPayment(),
    ))


@pytest.mark.parametrize("operation", ["undo", "update_vs_confirm", "delete_vs_confirm"])
def test_competing_writes_preserve_schedule_history_and_parent(subscription_app, operation):
    service, _, engine = subscription_app
    subscription = already_paid(service)
    uid = str(subscription.subscription_id)
    reviewed = today_in_lima() + timedelta(days=200)
    start = Barrier(2)

    def run(index: int) -> str:
        start.wait(timeout=10)
        try:
            if operation == "undo":
                service.undo_latest_renewal(uid)
            elif index == 0 and operation == "update_vs_confirm":
                service.update(uid, SubscriptionUpdate(renewal_date=reviewed))
            elif index == 0:
                service.delete(uid)
            else:
                service.confirm_renewal(uid, RenewalConfirmation(scheduled_date=subscription.renewal_date))
            return "ok"
        except RenewalConflictError:
            return "conflict"
        except SubscriptionNotFoundError:
            return "notfound"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = sorted(executor.map(run, range(2)))
    if operation == "undo":
        assert outcomes == ["conflict", "ok"]
        assert service.list_all()[0].renewal_date == date(2025, 1, 31)
        assert service.list_renewals(uid) == []
    elif operation == "update_vs_confirm":
        assert outcomes in (["conflict", "ok"], ["ok", "ok"])
        assert service.list_all()[0].renewal_date == reviewed
        history = service.list_renewals(uid)
        assert len(history) == (2 if outcomes == ["ok", "ok"] else 1)
        assert len({row.scheduled_date for row in history}) == len(history)
        with pytest.raises(RenewalConflictError, match="schedule changed"):
            service.undo_latest_renewal(uid)
    else:
        assert outcomes == ["conflict", "ok"]
        assert len(service.list_all()) == 1
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM renewals WHERE subscription_id=:id"), {"id": uid}) == 2


@pytest.mark.parametrize("operation", ["confirm", "undo"])
def test_sql_failure_rolls_back_history_and_schedule_with_sanitized_error(subscription_app, operation):
    service, client, engine = subscription_app
    subscription = already_paid(service)
    uid = str(subscription.subscription_id)
    before = (service.list_all(), service.list_renewals(uid))

    def fail_second_write(connection, cursor, statement, parameters, context, executemany):
        prefix = "UPDATE subscriptions" if operation == "confirm" else "DELETE FROM renewals"
        if statement.startswith(prefix):
            raise IntegrityError(statement, parameters, RuntimeError("private-driver-detail"))

    event.listen(engine, "before_cursor_execute", fail_second_write)
    try:
        if operation == "confirm":
            response = client.post(f"/subscriptions/{uid}/renewals", json={
                "scheduled_date": subscription.renewal_date.isoformat(),
            })
        else:
            response = client.post(f"/subscriptions/{uid}/renewals/undo")
        assert response.status_code == 500
        assert response.json() == {"detail": "Internal server error"}
        assert "private-driver-detail" not in response.text
    finally:
        event.remove(engine, "before_cursor_execute", fail_second_write)
    assert (service.list_all(), service.list_renewals(uid)) == before


def test_unpaid_delete_racing_first_confirmation_never_erases_a_payment(subscription_app):
    service, _, engine = subscription_app
    subscription = service.create(SubscriptionCreate(
        name='Carrera inicial', cost=Decimal('10.00'), billing_cycle=BillingCycle.monthly,
        renewal_date=today_in_lima() + timedelta(days=1),
    ))
    uid = str(subscription.subscription_id)
    start = Barrier(2)
    def write(index):
        start.wait(timeout=10)
        try:
            if index == 0:
                service.delete(uid)
                return 'deleted'
            service.confirm_renewal(uid, RenewalConfirmation(scheduled_date=subscription.renewal_date))
            return 'confirmed'
        except (RenewalConflictError, SubscriptionNotFoundError):
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = sorted(executor.map(write, range(2)))
    with engine.connect() as connection:
        payments = connection.scalar(text('SELECT count(*) FROM renewals WHERE subscription_id=:id'), {'id':uid})
    if 'confirmed' in outcomes:
        assert outcomes == ['confirmed', 'conflict']
        assert len(service.list_all()) == 1 and payments == 1
    else:
        assert outcomes == ['conflict', 'deleted']
        assert service.list_all() == [] and payments == 0
