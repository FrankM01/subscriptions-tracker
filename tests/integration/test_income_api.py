"""Income API, real storage, rollback and concurrent writers on both engines."""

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
from app.modules.income.adapters.persistence.store import SqlAlchemyIncomeStore
from app.modules.income.application.service import IncomeService
from app.modules.income.domain.errors import IncomeConflictError
from app.modules.income.domain.models import IncomeCategoryCreate, IncomeCategoryUpdate, IncomeCreate, IncomeUpdate
from app.shared.http.auth import get_current_user
from app.shared.infrastructure.database import PROJECT_ROOT, make_engine


@pytest.fixture(params=["sqlite", "postgresql"])
def income_app(request, tmp_path, monkeypatch):
    admin = engine = None
    schema = "test_income_api_" + uuid4().hex
    if request.param == "postgresql":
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
        command.upgrade(Config(str(PROJECT_ROOT / "alembic.ini")), "head")
        engine = make_engine(url)
        app = create_app(engine=engine, frontend_distribution=tmp_path / "no-build")
        app.state.income_service = IncomeService(SqlAlchemyIncomeStore(engine), clock=lambda: date(2026, 11, 30))
        app.dependency_overrides[get_current_user] = lambda: {"sub": "income-test"}
        with TestClient(app) as client:
            yield app, client, engine
    finally:
        if engine is not None: engine.dispose()
        if admin is not None:
            with admin.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            admin.dispose()


def payload(client, **changes):
    category = next(row for row in client.get('/income-categories').json() if row['name'] == 'Sueldo')
    account = next(row for row in client.get('/income-accounts').json() if row['name'] == 'BCP')
    return {"amount": "3000", "received_date": "2026-11-13", "category_id": category['category_id'],
            "account_id": account['account_id'], "source": "Empleador", **changes}


def create(client, **changes):
    response = client.post('/incomes', json=payload(client, **changes))
    assert response.status_code == 201, response.text
    return response.json()


def summary(client, **changes):
    response = client.get('/incomes/summary', params={"year": 2026, "month": 11, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def test_lifecycle_catalog_history_and_persistence(income_app):
    app, client, engine = income_app
    income = create(client)
    assert income['amount'] == '3000.00' and not income['is_voided']
    iid, cid = income['income_id'], income['category_id']
    assert client.patch('/income-categories/'+cid, json={"is_active": False}).status_code == 200
    assert client.post('/incomes', json=payload(client)).status_code == 409
    assert client.patch('/incomes/'+iid, json={"source": None, "notes": "Corregido", "amount": "3200.10"}).status_code == 200
    assert client.post('/incomes/'+iid+'/void').status_code == 200
    assert summary(client)['total_amount'] == '0.00'
    assert client.post('/incomes/'+iid+'/void').status_code == 409
    assert client.patch('/incomes/'+iid, json={"amount": "1"}).status_code == 409
    assert client.post('/incomes/'+iid+'/restore').status_code == 200
    assert client.post('/incomes/'+iid+'/restore').status_code == 409
    assert summary(client)['total_amount'] == '3200.10'
    assert summary(client)['categories'][0]['category_name'] == 'Sueldo'
    engine.dispose()
    assert client.get('/incomes/'+iid).json()['notes'] == 'Corregido'
    assert client.get('/incomes/'+iid).json()['source'] is None
    assert client.patch('/income-categories/'+cid, json={"name": "Sueldo neto", "is_active": True}).status_code == 200
    assert summary(client)['categories'][0]['category_name'] == 'Sueldo neto'
    assert app.state.income_service.list_accounts()


def test_filters_pagination_exact_totals_and_month_changes(income_app):
    _, client, _ = income_app
    first = create(client, amount="0.10", source="Cliente 100%_A", received_date="2026-11-01")
    cash = next(row for row in client.get('/income-accounts').json() if row['name'] == 'Efectivo')
    other = client.post('/income-categories', json={"name": "  Trabajo   EXTRA "}).json()
    create(client, amount="0.20", account_id=cash['account_id'], category_id=other['category_id'], source="Cliente", received_date="2026-11-02")
    create(client, amount="100", received_date="2026-10-31")
    create(client, amount="0.30", received_date="2026-10-01")
    assert summary(client)['total_amount'] == '0.30'
    assert summary(client)['comparison']['previous_amount'] == '0.30'  # October 31 is outside equal elapsed days.
    assert summary(client, account_id=cash['account_id'])['total_amount'] == '0.20'
    assert summary(client, category_id=other['category_id'])['total_amount'] == '0.20'
    assert summary(client, search='100%_')['total_amount'] == '0.10'
    params = {"year": 2026, "month": 11, "limit": 1}
    page = client.get('/incomes', params=params).json()
    assert page['total_count'] == 2 and len(page['items']) == 1
    assert page['items'][0]['received_date'] == '2026-11-02'
    assert client.get('/incomes', params={**params, "offset": 50}).json()['total_count'] == 2
    assert client.get('/incomes', params={**params, "offset": 50}).json()['items'] == []
    assert client.patch('/incomes/'+first['income_id'], json={"received_date": "2026-10-01"}).status_code == 200
    assert summary(client)['total_amount'] == '0.20'
    assert summary(client)['comparison']['previous_amount'] == '0.40'
    assert client.post('/incomes/'+first['income_id']+'/void').status_code == 200
    assert client.get('/incomes', params={"year": 2026, "month": 10, "state": "voided"}).json()['total_count'] == 1
    assert client.get('/incomes', params={"year": 2026, "month": 10, "state": "all"}).json()['total_count'] == 3


@pytest.mark.parametrize('changes', [{"amount": "0"}, {"amount": "1.001"}, {"received_date": "1899-12-31"},
                                      {"received_date": "9999-12-31"}, {"account_id": None}, {"currency": "USD"}])
def test_invalid_commands_do_not_write(income_app, changes):
    _, client, _ = income_app
    assert client.post('/incomes', json=payload(client, **changes)).status_code == 422
    assert summary(client)['count'] == 0


def test_missing_references_duplicate_names_and_invalid_queries(income_app):
    _, client, _ = income_app
    assert client.post('/incomes', json=payload(client, account_id=str(uuid4()))).status_code == 404
    assert client.post('/incomes', json=payload(client, category_id=str(uuid4()))).status_code == 404
    assert client.get('/incomes/'+str(uuid4())).status_code == 404
    assert client.post('/income-categories', json={"name": "  sueldo "}).status_code == 409
    category = client.post('/income-categories', json={"name": "Extra"}).json()
    assert client.patch('/income-categories/'+category['category_id'], json={"name": "SUELDO"}).status_code == 409
    for params in ({}, {"year": 2026, "month": 13}, {"year": 9999, "month": 1},
                   {"year": 2026, "month": 11, "state": "bad"}, {"year": 2026, "month": 11, "limit": 201}):
        assert client.get('/incomes', params=params).status_code == 422
    assert client.get('/incomes/summary', params={"year": 9999, "month": 1}).status_code == 422


def test_authentication_is_required_and_invalid_token_rejected(income_app, monkeypatch):
    app, client, _ = income_app
    app.dependency_overrides.clear()
    monkeypatch.setenv('SUBSCRIPTIONS_ENV', 'local')
    for key, value in {
        'KEYCLOAK_PUBLIC_URL': 'https://identity.example.test', 'KEYCLOAK_REALM': 'test',
        'KEYCLOAK_WEB_CLIENT_ID': 'web', 'KEYCLOAK_ISSUER_URL': 'https://identity.example.test/realms/test',
        'KEYCLOAK_JWKS_URL': 'https://identity.example.test/keys', 'KEYCLOAK_API_AUDIENCE': 'api',
    }.items():
        monkeypatch.setenv(key, value)
    for path in ('/incomes', '/income-categories', '/income-accounts', '/incomes/summary?year=2026&month=11'):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401


@pytest.mark.parametrize('operation', ['void', 'restore', 'fields', 'rename', 'duplicate', 'archive_create', 'edit_void'])
def test_concurrent_writes_are_serializable(income_app, operation):
    app, client, _ = income_app
    service = app.state.income_service
    original = create(client)
    iid, cid = original['income_id'], original['category_id']
    other = service.create_category(IncomeCategoryCreate(name="Otro"))
    if operation == 'restore': service.void(iid)
    creation = IncomeCreate.model_validate(payload(client))
    barrier = Barrier(2)

    def run(index):
        barrier.wait(timeout=10)
        try:
            if operation == 'void': service.void(iid)
            elif operation == 'restore': service.restore(iid)
            elif operation == 'fields': service.update(iid, IncomeUpdate(amount=Decimal('10')) if index == 0 else IncomeUpdate(source='Nuevo'))
            elif operation == 'rename': service.update_category(cid, IncomeCategoryUpdate(name='Renombrado') if index == 0 else IncomeCategoryUpdate(is_active=False))
            elif operation == 'duplicate': service.update_category(cid if index == 0 else str(other.category_id), IncomeCategoryUpdate(name='Igual'))
            elif operation == 'edit_void':
                if index == 0: service.void(iid)
                else: service.update(iid, IncomeUpdate(amount=Decimal('10')))
            elif index == 0: service.update_category(cid, IncomeCategoryUpdate(is_active=False))
            else: service.create(creation)
            return 'ok'
        except IncomeConflictError:
            return 'conflict'

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, range(2)))
    final = service.get(iid)
    if operation in ('void', 'restore', 'duplicate'):
        assert sorted(results) == ['conflict', 'ok']
        if operation != 'duplicate': assert final.is_voided == (operation == 'void')
    elif operation == 'fields':
        assert results == ['ok', 'ok'] and final.amount == 10 and final.source == 'Nuevo'
    elif operation == 'rename':
        category = next(row for row in service.list_categories() if str(row.category_id) == cid)
        assert results == ['ok', 'ok'] and category.name == 'Renombrado' and not category.is_active
    elif operation == 'edit_void':
        assert results[0] == 'ok' and final.is_voided
        assert final.amount == (10 if results[1] == 'ok' else 3000)
    else:
        assert results[0] == 'ok' and results[1] in ('ok', 'conflict')
        assert summary(client)['count'] == (2 if results[1] == 'ok' else 1)


@pytest.mark.parametrize('operation', ['create', 'update', 'void', 'restore', 'category'])
def test_failed_commit_rolls_back_and_sanitizes_error(income_app, operation):
    _, client, engine = income_app
    income = create(client)
    iid = income['income_id']
    if operation == 'restore': client.post('/incomes/'+iid+'/void')
    before = client.get('/incomes/'+iid).json()
    data = payload(client)
    categories = client.get('/income-categories').json()

    def fail_commit(connection):
        raise OperationalError('secret database query', {}, Exception('password should not leak'))

    event.listen(engine, 'commit', fail_commit)
    try:
        if operation == 'create': response = client.post('/incomes', json=data)
        elif operation == 'update': response = client.patch('/incomes/'+iid, json={"amount": "99"})
        elif operation == 'category': response = client.post('/income-categories', json={"name": "Falla"})
        else: response = client.post('/incomes/'+iid+'/'+operation)
        assert response.status_code == 500
        assert response.json() == {"detail": "No se pudo acceder a los ingresos."}
    finally:
        event.remove(engine, 'commit', fail_commit)
    assert client.get('/incomes/'+iid).json() == before
    assert client.get('/income-categories').json() == categories
    assert client.get('/incomes', params={"year": 2026, "month": 11, "state": "all"}).json()['total_count'] == 1


def test_signed_tokens_validate_signature_audience_and_expiry(income_app, monkeypatch):
    import time
    from types import SimpleNamespace

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from app.shared.http import auth

    app, client, _ = income_app
    data = payload(client)
    app.dependency_overrides.clear()
    monkeypatch.setenv('SUBSCRIPTIONS_ENV', 'local')
    settings = auth.KeycloakSettings(public_url='https://identity.example.test', realm='test', web_client_id='web',
                                     issuer_url='https://identity.example.test/realms/test',
                                     jwks_url='https://identity.example.test/keys', api_audience='api')
    monkeypatch.setattr(auth, 'get_keycloak_settings', lambda: settings)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, '_get_jwks_client', lambda _: SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=key.public_key()),
    ))
    now = int(time.time())
    claims = {'sub': 'income-user', 'iss': settings.issuer_url, 'aud': 'api', 'iat': now, 'exp': now + 300}
    def headers(changes=None, signing_key=None):
        token = jwt.encode({**claims, **(changes or {})}, signing_key or key, algorithm='RS256', headers={'kid': 'test'})
        return {'Authorization': 'Bearer '+token}
    assert client.post('/incomes', json=data, headers=headers()).status_code == 201
    for path in ('/incomes?year=2026&month=11', '/income-categories', '/income-accounts', '/incomes/summary?year=2026&month=11'):
        assert client.get(path, headers=headers()).status_code == 200
        assert client.get(path, headers=headers({'aud': 'wrong'})).status_code == 401
        assert client.get(path, headers=headers({'exp': now-10})).status_code == 401
        assert client.get(path, headers=headers({'iss': 'https://wrong.example.test'})).status_code == 401
    wrong_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert client.post('/incomes', json=data, headers=headers(signing_key=wrong_key)).status_code == 401
    assert client.get('/incomes/summary?year=2026&month=11', headers=headers()).json()['count'] == 1
