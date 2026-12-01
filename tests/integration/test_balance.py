"""Real cross-module cash flow, with shared contract on SQLite and PostgreSQL."""
from datetime import date

import pytest
from sqlalchemy import event

from app.modules.balance.application.service import BalanceService
from app.shared.domain.errors import InvalidOperationError
from tests.integration.test_income_api import income_app, create


def checked(client, method, path, body=None, expected=200):
    response = client.request(method, path, json=body) if body is not None else client.request(method, path)
    assert response.status_code == expected, response.text
    return response.json() if response.content else None


def report(client, month=11):
    return checked(client, 'GET', f'/balance/summary?year=2026&month={month}')


def seed(client):
    income = create(client, amount='3000')
    subscription = checked(client, 'POST', '/subscriptions', {
        'name': 'Suscripción', 'cost': '100', 'billing_cycle': 'monthly', 'renewal_date': '2026-11-01',
        'initial_payment': {'paid_date': '2026-11-13', 'paid_amount': '100'},
    }, 201)
    uid = checked(client, 'POST', '/utilities', {'name': 'Luz'}, 201)['utility_id']
    entry = checked(client, 'POST', f'/utilities/{uid}/entries', {
        'year': 2026, 'month': 10, 'amount': '150', 'paid_date': '2026-11-13',
    }, 201)
    checked(client, 'POST', f'/utilities/{uid}/entries', {'year': 2026, 'month': 11, 'amount': '900'}, 201)
    cid = checked(client, 'GET', '/expense-categories')[0]['category_id']
    expense = checked(client, 'POST', '/expenses', {
        'description': 'Compra', 'total_amount': '200', 'expense_date': '2026-11-13', 'category_id': cid,
    }, 201)
    debt = checked(client, 'POST', '/debts', {
        'name': 'Préstamo', 'creditor': 'Persona', 'installment_amount': '50', 'total_installments': 3,
        'previously_paid_installments': 1, 'first_due_date': '2026-10-13',
    }, 201)
    did, iid = debt['debt_id'], debt['installments'][0]['installment_id']
    checked(client, 'POST', f'/debts/{did}/installments/{iid}/confirm', {'paid_date': '2026-11-13'})
    return income, subscription, uid, entry, expense, did, iid


def test_actual_payments_archive_and_snapshot(income_app):
    _, client, engine = income_app
    income, sub, uid, entry, expense, did, iid = seed(client)
    statements = []
    def capture(*args): statements.append(args[2])
    event.listen(engine, 'before_cursor_execute', capture)
    try:
        result = report(client)
    finally:
        event.remove(engine, 'before_cursor_execute', capture)
    assert len([s for s in statements if s.lstrip().upper().startswith('SELECT')]) == 1
    assert {k: result[k] for k in ('income_amount','subscriptions_amount','utilities_amount','expenses_amount','debts_amount','outflow_amount','available_amount')} == {
        'income_amount':'3000.00', 'subscriptions_amount':'100.00','utilities_amount':'150.00',
        'expenses_amount':'200.00','debts_amount':'50.00','outflow_amount':'500.00','available_amount':'2500.00',
    }
    assert report(client, 10)['outflow_amount'] == '0.00'
    checked(client, 'PUT', '/subscriptions/'+sub['subscription_id'], {'is_active': False})
    checked(client, 'PATCH', '/utilities/'+uid, {'is_active': False})
    checked(client, 'PATCH', '/debts/'+did, {'is_active': False})
    assert report(client) == result
    response = client.delete('/subscriptions/'+sub['subscription_id'])
    assert response.status_code == 409
    assert 'Archívala' in response.json()['detail']
    assert report(client) == result


def test_corrections_reversals_restore_and_cross_month(income_app):
    _, client, _ = income_app
    income, sub, uid, entry, expense, did, iid = seed(client)
    checked(client, 'POST', '/expenses/'+expense['expense_id']+'/void')
    assert report(client)['available_amount'] == '2700.00'
    checked(client, 'POST', '/expenses/'+expense['expense_id']+'/restore')
    checked(client, 'PATCH', '/expenses/'+expense['expense_id'], {'expense_date':'2026-10-31', 'total_amount':'200.10'})
    assert report(client)['available_amount'] == '2700.00'
    assert report(client,10)['available_amount'] == '-200.10'
    checked(client, 'POST', f'/utilities/{uid}/entries/{entry["entry_id"]}/undo')
    assert report(client)['available_amount'] == '2850.00'
    checked(client, 'POST', f'/utilities/{uid}/entries/{entry["entry_id"]}/confirm', {'paid_date':'2026-11-14','amount':'150.01'})
    checked(client, 'POST', f'/debts/{did}/installments/{iid}/undo')
    assert report(client)['available_amount'] == '2749.99'
    checked(client, 'POST', '/subscriptions/'+sub['subscription_id']+'/renewals/undo')
    assert report(client)['available_amount'] == '2849.99'
    checked(client, 'DELETE', '/subscriptions/'+sub['subscription_id'], expected=204)
    checked(client, 'POST', '/incomes/'+income['income_id']+'/void')
    assert report(client)['available_amount'] == '-150.01'
    checked(client, 'POST', '/incomes/'+income['income_id']+'/restore')
    checked(client, 'PATCH', '/incomes/'+income['income_id'], {'received_date':'2026-10-31', 'amount':'0.10'})
    assert report(client,10)['available_amount'] == '-200.00'
    assert report(client)['available_amount'] == '-150.01'


def test_empty_auth_validation_and_storage_failure(income_app):
    app, client, engine = income_app
    assert report(client)['available_amount'] == '0.00'
    for query in ('year=1899&month=1','year=2026&month=13','year=9999&month=12','month=1'):
        assert client.get('/balance/summary?'+query).status_code == 422
    def fail(*args):
        from sqlalchemy.exc import OperationalError
        raise OperationalError('private SQL', {}, Exception('private credentials'))
    event.listen(engine, 'before_cursor_execute', fail)
    try:
        response = client.get('/balance/summary?year=2026&month=11')
        assert response.status_code == 500 and 'private' not in response.text
    finally:
        event.remove(engine, 'before_cursor_execute', fail)
    app.dependency_overrides.clear()
    assert client.get('/balance/summary?year=2026&month=11').status_code == 401


def test_clock_month_end_and_no_carry():
    class Store:
        periods = []
        def totals(self, start, end):
            self.periods.append((start, end))
            return dict(income=10,subscriptions=0,utilities=0,expenses=20,debts=0)
    store = Store()
    service = BalanceService(store, clock=lambda: date(2024,3,13))
    assert service.summary(2024,2).available_amount.as_tuple().exponent == -2
    assert store.periods[-1] == (date(2024,2,1),date(2024,2,29))
    assert service.summary(2024,3).available_amount == service.summary(2024,2).available_amount
    assert store.periods[-2][1] == date(2024,3,13)
    with pytest.raises(InvalidOperationError): service.summary(2024,4)
    assert service.summary(1900,1).start_date == date(1900,1,1)
