"""Composition root for independent application instances."""

from contextlib import asynccontextmanager
from pathlib import Path

from app.modules.balance.application.service import BalanceService
from app.modules.balance.adapters.persistence.store import SqlAlchemyBalanceStore
from app.modules.balance.adapters.http.router import router as balance_router
from app.modules.income.adapters.persistence.cashflow import cashflow_total as income_cashflow
from app.modules.subscriptions.adapters.persistence.cashflow import cashflow_total as subscriptions_cashflow
from app.modules.utilities.adapters.persistence.cashflow import cashflow_total as utilities_cashflow
from app.modules.debts.adapters.persistence.cashflow import cashflow_total as debts_cashflow
from app.modules.expenses.adapters.persistence.cashflow import cashflow_total as expenses_cashflow

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from app.modules.debts.adapters.persistence.store import SqlAlchemyDebtStore
from app.modules.expenses.adapters.persistence.store import SqlAlchemyExpenseStore
from app.modules.subscriptions.adapters.persistence.store import SqlAlchemySubscriptionStore
from app.modules.utilities.adapters.persistence.store import SqlAlchemyUtilityStore
from app.modules.income.adapters.persistence.store import SqlAlchemyIncomeStore
from app.modules.income.application.service import IncomeService
from app.modules.income.adapters.http.router import (
    router as incomes_router, categories_router as income_categories_router, accounts_router as income_accounts_router,
)
from app.shared.http.auth_router import router as auth_router
from app.modules.debts.adapters.http.router import router as debts_router
from app.modules.expenses.adapters.http.router import categories_router, router as expenses_router
from app.modules.subscriptions.adapters.http.router import router as subscriptions_router
from app.modules.utilities.adapters.http.router import router as utilities_router
from app.modules.debts.application.service import DebtService
from app.modules.expenses.application.service import ExpenseService
from app.modules.subscriptions.application.service import SubscriptionService
from app.modules.utilities.application.service import UtilityService
from app.shared.http.errors import register_error_handlers
from app.shared.http.frontend import mount_frontend
from app.shared.infrastructure.database import PROJECT_ROOT, make_engine


def create_app(*, engine: Engine | None = None,
               frontend_distribution: Path | None = None) -> FastAPI:
    """Build an app; an injected Engine belongs to the caller and is never disposed here."""
    owns_engine = engine is None
    database_engine = make_engine() if engine is None else engine

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if owns_engine:
                database_engine.dispose()

    try:
        app = FastAPI(title="Subscriptions Tracker", version="1.0.0", lifespan=lifespan)
        app.state.engine = database_engine
        app.state.subscription_service = SubscriptionService(SqlAlchemySubscriptionStore(database_engine))
        app.state.utility_service = UtilityService(SqlAlchemyUtilityStore(database_engine))
        app.state.debt_service = DebtService(SqlAlchemyDebtStore(database_engine))
        app.state.expense_service = ExpenseService(SqlAlchemyExpenseStore(database_engine))
        app.state.income_service = IncomeService(SqlAlchemyIncomeStore(database_engine))
        app.state.balance_service = BalanceService(SqlAlchemyBalanceStore(database_engine, {
            "income": income_cashflow,
            "subscriptions": subscriptions_cashflow,
            "utilities": utilities_cashflow,
            "debts": debts_cashflow,
            "expenses": expenses_cashflow,
        }))
        register_error_handlers(app)
        for router in (auth_router, subscriptions_router, utilities_router, debts_router,
                       expenses_router, categories_router, incomes_router, income_categories_router, income_accounts_router, balance_router):
            app.include_router(router)
        distribution = frontend_distribution if frontend_distribution is not None else PROJECT_ROOT / "frontend" / "dist"
        mount_frontend(app, distribution)
        return app
    except Exception:
        if owns_engine:
            database_engine.dispose()
        raise
