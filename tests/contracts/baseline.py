"""Deterministic contract capture; never connects to a database."""

import json
from pathlib import Path
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql, sqlite

from app import db_models  # noqa: F401 - register all persisted records
from app.shared.infrastructure.database import Base


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASELINES = Path(__file__).with_name("fixtures")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def schema_contract(dialect_name: str) -> dict[str, Any]:
    dialect = {"sqlite": sqlite.dialect, "postgresql": postgresql.dialect}[dialect_name]()
    tables = []
    for table in sorted(Base.metadata.tables.values(), key=lambda item: item.name):
        columns = [{
            "name": column.name,
            "type": str(column.type.compile(dialect=dialect)),
            "nullable": column.nullable,
            "autoincrement": column.autoincrement,
            "server_default": str(column.server_default.arg.compile(dialect=dialect))
            if column.server_default is not None else None,
        } for column in table.columns]
        constraints = []
        for constraint in table.constraints:
            if isinstance(constraint, CheckConstraint):
                constraints.append({"kind": "check", "name": constraint.name,
                                    "sql": str(constraint.sqltext)})
            elif isinstance(constraint, UniqueConstraint):
                constraints.append({"kind": "unique", "name": constraint.name,
                                    "columns": list(constraint.columns.keys())})
            elif isinstance(constraint, ForeignKeyConstraint):
                constraints.append({
                    "kind": "foreign_key", "name": constraint.name,
                    "columns": list(constraint.columns.keys()),
                    "references": [element.target_fullname for element in constraint.elements],
                    "ondelete": constraint.ondelete, "onupdate": constraint.onupdate,
                    "deferrable": constraint.deferrable, "initially": constraint.initially,
                })
        tables.append({
            "name": table.name, "columns": columns,
            "primary_key": {"name": table.primary_key.name,
                            "columns": list(table.primary_key.columns.keys())},
            "constraints": sorted(constraints, key=canonical_json),
            "indexes": sorted([{
                "name": index.name, "unique": index.unique,
                "expressions": [str(item.compile(dialect=dialect)) for item in index.expressions],
            } for index in table.indexes], key=canonical_json),
        })
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    scripts = ScriptDirectory.from_config(config)
    return {"dialect": dialect_name, "alembic_heads": sorted(scripts.get_heads()), "tables": tables}
