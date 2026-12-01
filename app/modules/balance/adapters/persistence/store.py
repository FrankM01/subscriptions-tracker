"""Compose injected module-owned projections into one consistent SQL statement."""
from collections.abc import Callable, Mapping
from datetime import date

from sqlalchemy import literal, union_all
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql import Select

from app.shared.domain.errors import StorageError


class SqlAlchemyBalanceStore:
    def __init__(self, engine: Engine, projections: Mapping[str, Callable[[date, date], Select]]) -> None:
        self._engine, self._projections = engine, projections

    def totals(self, start: date, end: date) -> dict[str, int]:
        statements = []
        for name, projection in self._projections.items():
            query = projection(start, end).subquery()
            statements.append(query.select().with_only_columns(literal(name).label('source'), query.c.amount_cents))
        try:
            with self._engine.connect() as connection:
                return {name: int(amount) for name, amount in connection.execute(union_all(*statements))}
        except SQLAlchemyError as error:
            raise StorageError("No se pudo calcular el saldo del mes. Inténtalo nuevamente.") from error
