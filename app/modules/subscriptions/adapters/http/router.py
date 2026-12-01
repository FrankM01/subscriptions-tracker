from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status

from app.shared.http.auth import get_current_user
from app.modules.subscriptions.adapters.http.schemas import (
    ErrorResponse,
    RenewalAlert,
    RenewalConfirmation,
    RenewalEntry,
    Subscription,
    SubscriptionCreate,
    SubscriptionUpdate,
    SummaryResponse,
)
from app.modules.subscriptions.application.service import SubscriptionService

router = APIRouter(
    prefix="/subscriptions",
    tags=["subscriptions"],
    dependencies=[Depends(get_current_user)],
)

def get_service(request: Request) -> SubscriptionService:
    return request.app.state.subscription_service


# NOTE: Order is critical — static paths (/summary, /alerts) must come before
# parameterised paths (/{subscription_id}) so FastAPI does not treat the literal
# strings "summary" and "alerts" as UUID path parameters.

@router.get(
    "/summary",
    response_model=SummaryResponse,
    responses={500: {"model": ErrorResponse}},
)
def get_summary(service: SubscriptionService = Depends(get_service)) -> SummaryResponse:
    return service.get_summary()


@router.get(
    "/alerts",
    response_model=list[RenewalAlert],
    responses={500: {"model": ErrorResponse}},
)
def get_alerts(service: SubscriptionService = Depends(get_service)) -> list[RenewalAlert]:
    return service.get_alerts()


@router.post(
    "",
    response_model=Subscription,
    status_code=status.HTTP_201_CREATED,
    responses={500: {"model": ErrorResponse}},
)
def create_subscription(data: SubscriptionCreate, service: SubscriptionService = Depends(get_service)) -> Subscription:
    return service.create(data)


@router.get(
    "",
    response_model=list[Subscription],
    responses={500: {"model": ErrorResponse}},
)
def list_subscriptions(service: SubscriptionService = Depends(get_service)) -> list[Subscription]:
    return service.list_all()


@router.get(
    "/{subscription_id}/renewals",
    response_model=list[RenewalEntry],
    responses={
        404: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def list_subscription_renewals(subscription_id: UUID, service: SubscriptionService = Depends(get_service)) -> list[RenewalEntry]:
    return service.list_renewals(str(subscription_id))


@router.post(
    "/{subscription_id}/renewals",
    response_model=RenewalEntry,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"description": "Request validation error"},
        500: {"model": ErrorResponse},
    },
)
def confirm_subscription_renewal(
    subscription_id: UUID, data: RenewalConfirmation,
    service: SubscriptionService = Depends(get_service),
) -> RenewalEntry:
    return service.confirm_renewal(str(subscription_id), data)


@router.post(
    "/{subscription_id}/renewals/undo",
    response_model=Subscription,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def undo_subscription_renewal(subscription_id: UUID, service: SubscriptionService = Depends(get_service)) -> Subscription:
    return service.undo_latest_renewal(str(subscription_id))


@router.put(
    "/{subscription_id}",
    response_model=Subscription,
    responses={
        404: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def update_subscription(subscription_id: UUID, data: SubscriptionUpdate, service: SubscriptionService = Depends(get_service)) -> Subscription:
    return service.update(str(subscription_id), data)


@router.delete(
    "/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def delete_subscription(subscription_id: UUID, service: SubscriptionService = Depends(get_service)) -> Response:
    service.delete(str(subscription_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
