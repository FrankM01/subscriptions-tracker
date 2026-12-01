"""Income command contracts and time policies without HTTP/ORM dependencies."""

from datetime import date
from decimal import Decimal
import subprocess
import sys
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.income.domain.models import IncomeCategoryCreate, IncomeCategoryUpdate, IncomeCreate, IncomeUpdate
from app.modules.income.domain.policies import comparison_periods, validate_received_date
from app.modules.income.adapters.http import schemas


def payload(**changes):
    return {"amount": "20.10", "category_id": str(uuid4()), "account_id": str(uuid4()), **changes}


def test_exact_amount_optional_text_and_historical_reception(monkeypatch):
    monkeypatch.setattr(schemas, "today_in_lima", lambda: date(2026, 11, 30))
    command = schemas.IncomeCreate.model_validate(payload(
        received_date="1900-01-01", source="  Cliente  ", notes="  ",
    ))
    assert command.amount == Decimal("20.10")
    assert command.source == "Cliente" and command.notes is None
    assert command.model_dump(mode="json")["amount"] == "20.10"
    assert IncomeCreate.model_validate(payload(amount="9999999.99")).amount == Decimal("9999999.99")


@pytest.mark.parametrize("changes", [
    {"amount": "0"}, {"amount": "-1"}, {"amount": "0.001"}, {"amount": "10000000"},
    {"amount": "NaN"}, {"amount": "Infinity"}, {"amount": None},
    {"category_id": None}, {"account_id": "bad"}, {"source": "a" * 201},
    {"notes": "a" * 2001}, {"currency": "USD"}, {"is_voided": True},
])
def test_create_rejects_invalid_inputs(changes):
    with pytest.raises(ValidationError):
        IncomeCreate.model_validate(payload(**changes))


@pytest.mark.parametrize("value", ["1899-12-31", "2026-12-01"])
def test_http_rejects_invalid_dates_in_create_and_patch(monkeypatch, value):
    monkeypatch.setattr(schemas, "today_in_lima", lambda: date(2026, 11, 30))
    with pytest.raises(ValidationError):
        schemas.IncomeCreate.model_validate(payload(received_date=value))
    with pytest.raises(ValidationError):
        schemas.IncomeUpdate.model_validate({"received_date": value})


@pytest.mark.parametrize("changes", [{}, {"amount": None}, {"category_id": None},
                                        {"account_id": None}, {"received_date": None}, {"is_voided": True}])
def test_patch_rejects_empty_or_required_null(changes):
    with pytest.raises(ValidationError):
        IncomeUpdate.model_validate(changes)


def test_patch_can_clear_optional_text_without_erasing_unspecified_fields():
    command = IncomeUpdate(source=None, notes="  ")
    assert command.model_dump(exclude_unset=True) == {"source": None, "notes": None}
    assert IncomeCategoryCreate(name="  Trabajos   extra  ").name == "Trabajos extra"
    for values in ({}, {"name": " "}, {"name": None}, {"is_active": None}, {"is_active": "false"}):
        with pytest.raises(ValidationError):
            IncomeCategoryUpdate.model_validate(values)


@pytest.mark.parametrize("year,month,today,expected", [
    (2026, 11, date(2026, 11, 30), (date(2026, 11, 1), date(2026, 11, 30), date(2026, 10, 1), date(2026, 10, 30))),
    (2026, 3, date(2026, 3, 31), (date(2026, 3, 1), date(2026, 3, 31), date(2026, 2, 1), date(2026, 2, 28))),
    (2024, 3, date(2024, 3, 30), (date(2024, 3, 1), date(2024, 3, 30), date(2024, 2, 1), date(2024, 2, 29))),
    (2026, 2, date(2026, 11, 30), (date(2026, 2, 1), date(2026, 2, 28), date(2026, 1, 1), date(2026, 1, 31))),
    (2026, 1, date(2026, 1, 10), (date(2026, 1, 1), date(2026, 1, 10), date(2025, 12, 1), date(2025, 12, 10))),
    (1900, 1, date(2026, 11, 30), (date(1900, 1, 1), date(1900, 1, 31), None, None)),
])
def test_comparison_periods(year, month, today, expected):
    assert comparison_periods(year, month, today) == expected


def test_date_policy_uses_explicit_clock_and_rejects_future_month():
    assert validate_received_date(date(2026, 11, 30), date(2026, 11, 30)) == date(2026, 11, 30)
    with pytest.raises(ValueError):
        validate_received_date(date(2026, 12, 1), date(2026, 11, 30))
    with pytest.raises(ValueError):
        comparison_periods(2026, 12, date(2026, 11, 30))


def test_core_imports_without_frameworks():
    code = '''
import sys
class RejectFrameworks:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fastapi', 'sqlalchemy'}:
            raise AssertionError(fullname)
sys.meta_path.insert(0, RejectFrameworks())
from app.modules.income.application.ports import IncomeStore
from app.modules.income.application.service import IncomeService
from app.modules.income.domain.models import IncomeCreate
from app.modules.income.domain.policies import comparison_periods
'''
    result = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
