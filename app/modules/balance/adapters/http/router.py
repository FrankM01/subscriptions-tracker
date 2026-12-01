from typing import Any
from fastapi import APIRouter, Depends, Query, Request

from app.modules.balance.application.service import BalanceService
from app.modules.balance.domain.models import BalanceSummary
from app.shared.http.auth import get_current_user
from app.shared.http.schemas import ErrorResponse

ERRORS: dict[int | str, dict[str, Any]] = {500: {'model': ErrorResponse}}
router = APIRouter(prefix='/balance', tags=['balance'], dependencies=[Depends(get_current_user)])


def get_service(request: Request) -> BalanceService:
    return request.app.state.balance_service


@router.get('/summary', response_model=BalanceSummary, responses=ERRORS)
def summary(year: int = Query(ge=1900, le=9999), month: int = Query(ge=1, le=12),
            service: BalanceService = Depends(get_service)) -> BalanceSummary:
    return service.summary(year, month)
