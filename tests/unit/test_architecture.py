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


@pytest.mark.parametrize(("path", "source"), [
    ("modules/debts/adapters/http/router.py", "from app.bootstrap import create_app"),
    ("modules/debts/application/service.py", "from app.operations import sqlite_to_postgres"),
    ("shared/http/auth_router.py", "from app.modules.debts.application import service"),
    ("shared/infrastructure/backup.py", "from app.orm_registry import register_orm_models"),
    ("main.py", "from app.modules.debts.application import service"),
    ("operations/migrate.py", "from app.bootstrap import create_app"),
    ("modules/debts/domain/rules.py", "import importlib as loader\nloader.import_module('fastapi')"),
    ("modules/debts/domain/rules.py", "from importlib import import_module as load\nload('app.models.debt')"),
    ("modules/debts/application/pay.py", "__import__('sqlalchemy')"),
    ("modules/debts/domain/rules.py", "import importlib\nimportlib.import_module(name)"),
    ("modules/debts/domain/rules.py", "import importlib\nimportlib.import_module('.rules', package_variable)"),
])
def test_final_boundaries_and_dynamic_imports_are_checked(tmp_path, path, source):
    file = tmp_path / "app" / path
    file.parent.mkdir(parents=True)
    file.write_text(source)
    assert find_violations(tmp_path / "app")


@pytest.mark.parametrize("directory", ["scripts", "tests", "migrations"])
@pytest.mark.parametrize("statement", [
    "from app.models.subscription import Subscription",
    "from app import db_models",
    "import app.database",
    "from importlib import import_module\nimport_module('app.services.debt_service')",
])
def test_consumers_cannot_reintroduce_retired_imports(tmp_path, directory, statement):
    (tmp_path / "app").mkdir()
    folder = tmp_path / directory
    folder.mkdir()
    (folder / "consumer.py").write_text(statement)
    assert any("retired import" in error for error in find_violations(tmp_path / "app"))


@pytest.mark.parametrize("dynamic", [False, True])
def test_cycles_report_the_resolved_closed_path(tmp_path, dynamic):
    folder = tmp_path / "app" / "modules" / "debts" / "domain"
    folder.mkdir(parents=True)
    (folder / "one.py").write_text("from .two import value")
    (folder / "two.py").write_text(
        "import importlib\nimportlib.import_module('.one', 'app.modules.debts.domain')" if dynamic
        else "from .three import value")
    if not dynamic:
        (folder / "three.py").write_text("from .one import value")
    violations = find_violations(tmp_path / "app")
    assert len(violations) == 1
    assert violations[0].startswith("dependency cycle: app.modules.debts.domain.one -> ")
    assert violations[0].endswith(" -> app.modules.debts.domain.one")


def test_valid_composition_and_operations_have_no_import_side_effects(tmp_path):
    sources = {
        "main.py": "from app.bootstrap import create_app",
        "bootstrap.py": "from app.shared.http.auth_router import router\nfrom app.modules.debts.application.service import DebtService",
        "orm_registry.py": "def register():\n    from app.modules.debts.adapters.persistence import records",
        "operations/migrate.py": "from app.orm_registry import register\nfrom app.modules.debts.adapters.persistence.records import DebtRecord\nfrom app.shared.infrastructure.backup import validate_database",
        "modules/debts/application/service.py": "from .ports import Store\nfrom ..domain.models import Debt",
        "modules/debts/application/ports.py": "from typing import Protocol\nfrom ..domain.models import Debt",
        "modules/debts/domain/models.py": "raise RuntimeError('checker must not execute this source')",
    }
    for name, source in sources.items():
        file = tmp_path / "app" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source)
    assert find_violations(tmp_path / "app") == []


def test_retired_sources_cannot_survive_as_empty_facades(tmp_path):
    file = tmp_path / "app" / "database.py"
    file.parent.mkdir()
    file.write_text('"""Unused old facade."""')
    assert find_violations(tmp_path / "app") == ["app.database: retired source location"]


@pytest.mark.parametrize("path", ["legacy.py", "modules/debts/misc.py", "shared/misc.py", "operations_old.py"])
def test_unclassified_source_locations_are_rejected(tmp_path, path):
    file = tmp_path / "app" / path
    file.parent.mkdir(parents=True)
    file.write_text('"""Unexpected application source."""')
    assert any("unclassified source" in item for item in find_violations(tmp_path / "app"))


def test_application_cannot_depend_on_test_or_runner_helpers(tmp_path):
    file = tmp_path / "app" / "modules" / "debts" / "adapters" / "helper.py"
    file.parent.mkdir(parents=True)
    file.write_text("from tests.helpers import temporary_repository\nfrom scripts.backup_db import main")
    assert len(find_violations(tmp_path / "app")) == 2


def test_type_checking_imports_cannot_hide_cycles(tmp_path):
    folder = tmp_path / "app" / "modules" / "debts" / "domain"
    folder.mkdir(parents=True)
    (folder / "one.py").write_text("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from .two import Value")
    (folder / "two.py").write_text("from .one import Value")
    assert any("dependency cycle:" in item for item in find_violations(tmp_path / "app"))
