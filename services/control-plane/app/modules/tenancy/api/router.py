from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_database_session
from app.api.errors import ApplicationError, ProblemDetail
from app.modules.tenancy.api.schemas import (
    CreateOrganizationRequest,
    MembershipResponse,
    OrganizationPageResponse,
    OrganizationResponse,
)
from app.modules.tenancy.application.commands import CreateOrganization
from app.modules.tenancy.application.services import OrganizationService
from app.modules.tenancy.domain.errors import (
    InvalidCursorError,
    TenancyConflictError,
    TenantAccessDeniedError,
)
from app.platform.identity import Principal
from app.platform.identity.dependencies import get_current_principal

router = APIRouter(prefix="/organizations", tags=["organizations"])


async def get_organization_service(
    session: Annotated[AsyncSession, Depends(get_database_session)],
) -> OrganizationService:
    return OrganizationService(session)


PrincipalDependency = Annotated[Principal, Depends(get_current_principal)]
ServiceDependency = Annotated[OrganizationService, Depends(get_organization_service)]


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ProblemDetail},
        403: {"model": ProblemDetail},
        409: {"model": ProblemDetail},
        422: {"model": ProblemDetail},
    },
)
async def create_organization(
    body: CreateOrganizationRequest,
    request: Request,
    response: Response,
    principal: PrincipalDependency,
    service: ServiceDependency,
) -> OrganizationResponse:
    try:
        organization = await service.create_organization(
            CreateOrganization(
                principal=principal,
                slug=body.slug,
                name=body.name,
                correlation_id=request.state.correlation_id,
            )
        )
    except TenantAccessDeniedError as exc:
        raise _problem(403, "Access denied", "platform-administrator-required") from exc
    except TenancyConflictError as exc:
        raise _problem(409, "Organization conflict", "organization-conflict") from exc
    response.headers["Location"] = f"/api/v1/organizations/{organization.id}"
    return OrganizationResponse.from_domain(organization)


@router.get("", response_model=OrganizationPageResponse)
async def list_organizations(
    principal: PrincipalDependency,
    service: ServiceDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
) -> OrganizationPageResponse:
    try:
        organizations, next_cursor = await service.list_principal_organizations(
            principal, limit=limit, cursor=cursor
        )
    except InvalidCursorError as exc:
        raise _problem(422, "Invalid cursor", "invalid-pagination-cursor") from exc
    return OrganizationPageResponse(
        items=[OrganizationResponse.from_domain(item) for item in organizations],
        next_cursor=next_cursor,
    )


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    organization_id: UUID,
    principal: PrincipalDependency,
    service: ServiceDependency,
) -> OrganizationResponse:
    try:
        organization = await service.get_organization(principal, organization_id)
    except TenantAccessDeniedError as exc:
        raise _problem(404, "Organization not found", "organization-not-found") from exc
    return OrganizationResponse.from_domain(organization)


@router.get("/{organization_id}/membership", response_model=MembershipResponse)
async def get_principal_membership(
    organization_id: UUID,
    principal: PrincipalDependency,
    service: ServiceDependency,
) -> MembershipResponse:
    try:
        membership = await service.get_principal_membership(principal, organization_id)
    except TenantAccessDeniedError as exc:
        raise _problem(404, "Membership not found", "membership-not-found") from exc
    return MembershipResponse.from_domain(membership)


def _problem(status_code: int, title: str, identifier: str) -> ApplicationError:
    return ApplicationError(
        title=title,
        detail=title,
        status=status_code,
        error_type=f"https://truefox.example/problems/{identifier}",
    )
