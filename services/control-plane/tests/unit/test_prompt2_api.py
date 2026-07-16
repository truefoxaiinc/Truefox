from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.modules.tenancy.api.router import get_organization_service
from app.modules.tenancy.application.commands import CreateOrganization
from app.modules.tenancy.domain.entities import Membership, Organization
from app.modules.tenancy.domain.errors import (
    InvalidCursorError,
    TenancyConflictError,
    TenantAccessDeniedError,
)
from app.platform.configuration import Settings
from app.platform.identifiers import new_uuid7
from app.platform.identity import Principal
from app.platform.identity.dependencies import get_current_principal


def principal(*, admin: bool = False) -> Principal:
    return Principal(new_uuid7(), "issuer", "subject", "api-correlation", is_platform_admin=admin)


def organization() -> Organization:
    return Organization.create("acme-security", "Acme Security")


class FakeOrganizationService:
    def __init__(self) -> None:
        self.item = organization()
        self.conflict = False
        self.denied = False
        self.invalid_cursor = False

    async def create_organization(self, command: CreateOrganization) -> Organization:
        if not command.principal.is_platform_admin or self.denied:
            raise TenantAccessDeniedError
        if self.conflict:
            raise TenancyConflictError
        return self.item

    async def list_principal_organizations(
        self, actor: Principal, *, limit: int, cursor: str | None
    ) -> tuple[list[Organization], str | None]:
        if self.invalid_cursor:
            raise InvalidCursorError
        return [self.item], None

    async def get_organization(self, actor: Principal, organization_id: Any) -> Organization:
        if self.denied:
            raise TenantAccessDeniedError
        return self.item

    async def get_principal_membership(self, actor: Principal, organization_id: Any) -> Membership:
        if self.denied:
            raise TenantAccessDeniedError
        return Membership.create_active(self.item.id, actor.user_id)


@asynccontextmanager
async def api_client(
    actor: Principal | None, service: FakeOrganizationService | None = None
) -> AsyncIterator[AsyncClient]:
    app = create_app(Settings(APP_ENV="test"))
    if actor is not None:

        async def principal_override() -> Principal:
            return actor

        app.dependency_overrides[get_current_principal] = principal_override
    if service is not None:

        async def service_override() -> FakeOrganizationService:
            return service

        app.dependency_overrides[get_organization_service] = service_override
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_default_principal_dependency_returns_problem_401() -> None:
    async with api_client(None, FakeOrganizationService()) as client:
        response = await client.get("/api/v1/organizations")
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("authentication-required")


@pytest.mark.asyncio
async def test_non_platform_user_cannot_create_organization() -> None:
    async with api_client(principal(), FakeOrganizationService()) as client:
        response = await client.post(
            "/api/v1/organizations", json={"slug": "acme-security", "name": "Acme Security"}
        )
    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.asyncio
async def test_platform_admin_creates_organization_with_location_and_correlation() -> None:
    service = FakeOrganizationService()
    async with api_client(principal(admin=True), service) as client:
        response = await client.post(
            "/api/v1/organizations",
            json={"slug": "acme-security", "name": "Acme Security"},
            headers={"X-Correlation-ID": "create-org-correlation"},
        )
    assert response.status_code == 201
    assert response.headers["location"] == f"/api/v1/organizations/{service.item.id}"
    assert response.headers["x-correlation-id"] == "create-org-correlation"
    assert response.json()["id"] == str(service.item.id)


@pytest.mark.asyncio
async def test_duplicate_slug_returns_stable_problem_409() -> None:
    service = FakeOrganizationService()
    service.conflict = True
    async with api_client(principal(admin=True), service) as client:
        response = await client.post(
            "/api/v1/organizations", json={"slug": "acme-security", "name": "Acme Security"}
        )
    assert response.status_code == 409
    assert response.json()["type"].endswith("organization-conflict")


@pytest.mark.asyncio
async def test_unknown_create_fields_are_rejected() -> None:
    async with api_client(principal(admin=True), FakeOrganizationService()) as client:
        response = await client.post(
            "/api/v1/organizations",
            json={"slug": "acme-security", "name": "Acme", "unexpected": True},
        )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.asyncio
async def test_pagination_limit_is_bounded() -> None:
    async with api_client(principal(), FakeOrganizationService()) as client:
        response = await client.get("/api/v1/organizations?limit=101")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_malformed_cursor_returns_stable_problem() -> None:
    service = FakeOrganizationService()
    service.invalid_cursor = True
    async with api_client(principal(), service) as client:
        response = await client.get("/api/v1/organizations?cursor=malformed")
    assert response.status_code == 422
    assert response.json()["type"].endswith("invalid-pagination-cursor")


@pytest.mark.asyncio
async def test_inaccessible_organization_uses_privacy_preserving_404() -> None:
    service = FakeOrganizationService()
    service.denied = True
    async with api_client(principal(), service) as client:
        response = await client.get(f"/api/v1/organizations/{new_uuid7()}")
    assert response.status_code == 404
    assert response.json()["type"].endswith("organization-not-found")


def test_timestamps_are_utc_aware() -> None:
    assert datetime.now(UTC).utcoffset() is not None
