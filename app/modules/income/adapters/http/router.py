"""Authenticated income movements, catalogs and monthly analysis."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.modules.income.adapters.http.schemas import IncomeCreate, IncomeUpdate
from app.modules.income.application.service import IncomeService
from app.modules.income.domain.models import (
    Income, IncomeAccount, IncomeCategory, IncomeCategoryCreate, IncomeCategoryUpdate,
    IncomeFilters, IncomeMonthlySummary, IncomePage, IncomeState,
)
from app.shared.http.auth import get_current_user
from app.shared.http.schemas import ErrorResponse

ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 500: {"model": ErrorResponse},
}
router = APIRouter(prefix="/incomes", tags=["incomes"], dependencies=[Depends(get_current_user)], responses=ERRORS)
categories_router = APIRouter(prefix="/income-categories", tags=["income-categories"], dependencies=[Depends(get_current_user)], responses=ERRORS)
accounts_router = APIRouter(prefix="/income-accounts", tags=["income-accounts"], dependencies=[Depends(get_current_user)], responses=ERRORS)


def get_service(request: Request) -> IncomeService:
    return request.app.state.income_service


def get_filters(
    year: int = Query(ge=1900, le=9999), month: int = Query(ge=1, le=12),
    category_id: UUID | None = None, account_id: UUID | None = None,
    search: str = Query(default="", max_length=200),
) -> IncomeFilters:
    return IncomeFilters(year=year, month=month, category_id=category_id, account_id=account_id, search=search)


@accounts_router.get("", response_model=list[IncomeAccount])
def list_accounts(service: IncomeService = Depends(get_service)) -> list[IncomeAccount]:
    return service.list_accounts()


@categories_router.get("", response_model=list[IncomeCategory])
def list_categories(service: IncomeService = Depends(get_service)) -> list[IncomeCategory]:
    return service.list_categories()


@categories_router.post("", response_model=IncomeCategory, status_code=status.HTTP_201_CREATED)
def create_category(data: IncomeCategoryCreate, service: IncomeService = Depends(get_service)) -> IncomeCategory:
    return service.create_category(data)


@categories_router.patch("/{category_id}", response_model=IncomeCategory)
def update_category(category_id: UUID, data: IncomeCategoryUpdate, service: IncomeService = Depends(get_service)) -> IncomeCategory:
    return service.update_category(str(category_id), data)


@router.post("", response_model=Income, status_code=status.HTTP_201_CREATED)
def create_income(data: IncomeCreate, service: IncomeService = Depends(get_service)) -> Income:
    return service.create(data)


@router.get("", response_model=IncomePage)
def list_incomes(
    filters: IncomeFilters = Depends(get_filters), state: IncomeState = "active",
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    service: IncomeService = Depends(get_service),
) -> IncomePage:
    return service.list_all(filters, state, limit, offset)


@router.get("/summary", response_model=IncomeMonthlySummary)
def get_summary(filters: IncomeFilters = Depends(get_filters), service: IncomeService = Depends(get_service)) -> IncomeMonthlySummary:
    return service.get_summary(filters)


@router.get("/{income_id}", response_model=Income)
def get_income(income_id: UUID, service: IncomeService = Depends(get_service)) -> Income:
    return service.get(str(income_id))


@router.patch("/{income_id}", response_model=Income)
def update_income(income_id: UUID, data: IncomeUpdate, service: IncomeService = Depends(get_service)) -> Income:
    return service.update(str(income_id), data)


@router.post("/{income_id}/void", response_model=Income)
def void_income(income_id: UUID, service: IncomeService = Depends(get_service)) -> Income:
    return service.void(str(income_id))


@router.post("/{income_id}/restore", response_model=Income)
def restore_income(income_id: UUID, service: IncomeService = Depends(get_service)) -> Income:
    return service.restore(str(income_id))
