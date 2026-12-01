"""A1 guards: HTTP/schema compatibility and authentication on every business route."""

import json
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.shared.http.auth import get_current_user
from app.main import app
from tests.contracts.baseline import BASELINES, canonical_json, schema_contract


HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}


def test_openapi_matches_pre_refactor_contract():
    # Invalidate FastAPI's cache so a previously generated schema cannot mask changes.
    app.openapi_schema = None
    assert canonical_json(app.openapi()) == (BASELINES / "openapi.json").read_text()


@pytest.mark.parametrize("dialect", ["sqlite", "postgresql"])
def test_metadata_matches_pre_refactor_contract(dialect):
    assert canonical_json(schema_contract(dialect)) == (BASELINES / f"schema-{dialect}.json").read_text()


BUSINESS_OPERATIONS = [
    (method, path)
    for path, operations in json.loads((BASELINES / "openapi.json").read_text())["paths"].items()
    for method in operations if method in HTTP_METHODS
]


@pytest.mark.parametrize(("method", "path"), BUSINESS_OPERATIONS,
                         ids=[f"{method.upper()} {path}" for method, path in BUSINESS_OPERATIONS])
def test_business_operation_requires_authentication(method, path, monkeypatch):
    monkeypatch.setenv("SUBSCRIPTIONS_ENV", "local")
    monkeypatch.delitem(app.dependency_overrides, get_current_user)
    # Valid identifiers/query values reach authentication without needing stored data.
    concrete = path
    for name in ("subscription_id", "utility_id", "entry_id", "debt_id", "installment_id",
                 "expense_id", "category_id", "subcategory_id", "income_id"):
        concrete = concrete.replace("{" + name + "}", str(UUID(int=1)))
    assert "{" not in concrete, f"Add a valid sample for new path parameter: {path}"
    with TestClient(app) as client:
        response = client.request(method.upper(), concrete, params={"year": 2026, "month": 11})
    assert response.status_code == 401
    assert response.json() == {"detail": "Se requiere autenticación."}
    assert response.headers["WWW-Authenticate"] == "Bearer"
