"""Check the complete registry in a fresh interpreter, without creating the app."""
import subprocess
import sys


def test_registry_is_complete_idempotent_and_connection_free():
    result = subprocess.run([sys.executable, "-c", '''
import sys
import sqlalchemy
from sqlalchemy.engine import Engine

def forbidden(*args, **kwargs):
    raise AssertionError("Registry must not create engines or connect")

sqlalchemy.create_engine = forbidden
Engine.connect = forbidden
from app.orm_registry import register_orm_models
from app.shared.infrastructure.database import Base
assert not Base.metadata.tables
metadata = register_orm_models()
assert metadata is Base.metadata
assert register_orm_models() is metadata
assert set(metadata.tables) == {
    "subscriptions", "renewals", "utilities", "utility_entries", "debts", "debt_installments",
    "expense_categories", "expense_subcategories", "expenses",
    "income_accounts", "income_categories", "incomes",
}
assert "app.bootstrap" not in sys.modules
assert "app.main" not in sys.modules
assert "fastapi" not in sys.modules
'''], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
