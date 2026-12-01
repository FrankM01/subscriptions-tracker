"""Guard import boundaries, including relative and nested imports."""

from pathlib import Path

import pytest

from scripts.check_architecture import find_violations


APP_ROOT = Path(__file__).resolve().parents[2] / "app"


def test_existing_shared_and_modular_code_respects_boundaries():
    assert find_violations(APP_ROOT) == []


@pytest.mark.parametrize(("path", "source"), [
    ("modules/debts/domain/rules.py", "from fastapi import HTTPException"),
    ("modules/debts/application/pay.py", "from sqlalchemy.orm import Session"),
    ("modules/debts/domain/rules.py", "from ..application import ports"),
    ("modules/debts/application/pay.py", "from ..adapters.persistence import Repository"),
    ("modules/debts/domain/rules.py", "from app import repositories"),
    ("modules/debts/domain/rules.py", "from app.modules.utilities.domain import Utility"),
    ("modules/debts/adapters/http/router.py", "from app.modules.utilities.adapters import repository"),
    ("shared/domain/dates.py", "def operation():\n    import httpx"),
    ("shared/infrastructure/database.py", "from app.models import subscription"),
    ("shared/http/errors.py", "from app.services import debt_service"),
    ("modules/debts/domain/__init__.py", "from ..adapters import persistence"),
])
def test_prohibited_imports_are_rejected(tmp_path, path, source):
    root = tmp_path / "app"
    file = root / path
    file.parent.mkdir(parents=True)
    file.write_text(source)
    assert len(find_violations(root)) == 1


def test_valid_ports_domain_and_adapters_can_import_their_dependencies(tmp_path):
    sources = {
        "modules/debts/domain/rules.py": "from decimal import Decimal\nfrom pydantic import BaseModel\nfrom app.shared.domain.errors import ConflictError",
        "modules/debts/application/pay.py": "from typing import Protocol\nfrom ..domain import rules\nfrom . import ports",
        "modules/debts/adapters/persistence/repository.py": "from sqlalchemy.orm import Session\nfrom ...application import ports\nfrom app.shared.infrastructure.database import Base",
        "modules/debts/domain/__init__.py": "from .rules import Debt",
    }
    for path, source in sources.items():
        file = tmp_path / "app" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source)
    assert find_violations(tmp_path / "app") == []
