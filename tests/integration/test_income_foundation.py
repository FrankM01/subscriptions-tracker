"""Additive income migration and storage constraints on both supported engines."""

import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DataError, IntegrityError

from app.shared.infrastructure.database import DEFAULT_DATABASE_PATH, make_engine


@pytest.fixture(params=["sqlite", "postgres"])
def income_database(request, tmp_path, monkeypatch):
    admin = engine = None
    schema = "test_income_foundation_" + uuid4().hex
    if request.param == "postgres":
        configured = os.getenv("SUBSCRIPTIONS_TEST_POSTGRES_URL")
        if not configured:
            pytest.skip("set SUBSCRIPTIONS_TEST_POSTGRES_URL")
        admin = make_engine(configured)
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        url = make_url(configured).update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    else:
        url = f"sqlite:///{tmp_path / 'income.db'}"
    try:
        monkeypatch.setenv("SUBSCRIPTIONS_DATABASE_URL", url)
        config = Config(str(DEFAULT_DATABASE_PATH.parent.parent / "alembic.ini"))
        command.upgrade(config, "c48d19a20f65")
        engine = make_engine(url)
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO subscriptions (subscription_id,name,cost_cents,billing_cycle,renewal_date,anchor_day) VALUES ('prior','Streaming',1990,'monthly','2026-12-13',13)"))
            connection.execute(text("INSERT INTO renewals (subscription_id,scheduled_date,paid_date,paid_amount_cents,resulting_renewal_date,resulting_billing_cycle,resulting_anchor_day) VALUES ('prior','2026-11-13','2026-11-12',2050,'2026-12-13','monthly',13)"))
            connection.execute(text("INSERT INTO utilities (utility_id,name) VALUES ('prior','Luz')"))
            connection.execute(text("INSERT INTO utility_entries (entry_id,utility_id,year,month,amount_cents) VALUES ('prior','prior',2026,11,1234)"))
            connection.execute(text("INSERT INTO debts (debt_id,name,creditor,installment_amount_cents,total_installments,previously_paid_installments,first_due_date) VALUES ('prior','Préstamo','Persona',1000,2,1,'2026-11-13')"))
            connection.execute(text("INSERT INTO debt_installments (installment_id,debt_id,number,amount_cents,due_date) VALUES ('prior','prior',2,1000,'2026-11-13')"))
            category = connection.scalar(text("SELECT category_id FROM expense_categories WHERE name='Alimentación'"))
            connection.execute(text("INSERT INTO expenses (expense_id,description,quantity_millis,total_amount_cents,expense_date,category_id) VALUES ('prior','Almuerzo',1000,800,'2026-11-13',:category)"), {"category": category})
        command.upgrade(config, "head")
        yield engine, config
    finally:
        if engine is not None:
            engine.dispose()
        if admin is not None:
            with admin.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            admin.dispose()


def catalog(connection):
    return {name: connection.execute(text(f'SELECT * FROM {name} ORDER BY 1')).all()
            for name in ("income_accounts", "income_categories")}


def assert_previous(connection):
    for table, column, expected in [
        ("subscriptions", "cost_cents", 1990), ("renewals", "paid_amount_cents", 2050),
        ("utility_entries", "amount_cents", 1234), ("debt_installments", "amount_cents", 1000),
        ("expenses", "total_amount_cents", 800),
    ]:
        assert connection.scalar(text(f'SELECT {column} FROM {table}')) == expected


def test_migration_is_additive_seeded_once_and_reversible(income_database):
    engine, config = income_database
    command.check(config)
    with engine.connect() as connection:
        seeded = catalog(connection)
        assert {row.name for row in seeded['income_accounts']} == {"Efectivo", "BCP"}
        assert {row.name for row in seeded['income_categories']} == {"Sueldo", "Trabajos independientes", "Bonos y gratificaciones", "Otros ingresos"}
        assert connection.scalar(text('SELECT count(*) FROM incomes')) == 0
        assert_previous(connection)
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert catalog(connection) == seeded
    command.downgrade(config, "c48d19a20f65")
    with engine.connect() as connection:
        assert_previous(connection)
        assert not {"incomes", "income_accounts", "income_categories"} & set(inspect(connection).get_table_names())
    command.upgrade(config, "head")
    command.check(config)
    with engine.connect() as connection:
        assert catalog(connection) == seeded
        assert_previous(connection)


INSERT = text("INSERT INTO incomes (income_id,amount_cents,received_date,category_id,account_id,source,notes) VALUES (:id,:amount,:received,:category,:account,:source,:notes)")


def payload(connection):
    return {"id": str(uuid4()), "amount": 2010, "received": "2026-11-13", "source": None, "notes": None,
            "category": connection.scalar(text("SELECT category_id FROM income_categories WHERE name='Sueldo'")),
            "account": connection.scalar(text("SELECT account_id FROM income_accounts WHERE name='BCP'"))}


@pytest.mark.parametrize('changes', [
    {"amount": 0}, {"amount": -1}, {"amount": 1000000000},
    {"received": "1899-12-31"}, {"category": "missing"}, {"account": "missing"},
    {"source": "a" * 201}, {"notes": "a" * 2001},
])
def test_database_rejects_invalid_income(income_database, changes):
    engine, _ = income_database
    with engine.connect() as connection:
        values = {**payload(connection), **changes}
    with pytest.raises((IntegrityError, DataError)), engine.begin() as connection:
        connection.execute(INSERT, values)


def test_exact_storage_archive_void_and_restrictive_references(income_database):
    engine, _ = income_database
    with engine.begin() as connection:
        values = payload(connection)
        connection.execute(INSERT, values)
        connection.execute(INSERT, {**values, 'id': str(uuid4()), 'amount': 1})
        connection.execute(text("UPDATE income_categories SET is_active=false WHERE category_id=:category"), values)
        connection.execute(text("UPDATE incomes SET is_voided=true WHERE income_id=:id"), values)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT sum(amount_cents) FROM incomes")) == 2011
        assert connection.scalar(text("SELECT sum(amount_cents) FROM incomes WHERE NOT is_voided")) == 1
    for table, column, key in [('income_categories', 'category_id', 'category'), ('income_accounts', 'account_id', 'account')]:
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(text(f'DELETE FROM {table} WHERE {column}=:{key}'), values)
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("INSERT INTO income_categories (category_id,name,name_key) VALUES (:id,'Duplicado','sueldo')"), {'id': str(uuid4())})
    with engine.begin() as connection:
        connection.execute(text("UPDATE incomes SET is_voided=false WHERE income_id=:id"), values)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT sum(amount_cents) FROM incomes WHERE NOT is_voided")) == 2011
