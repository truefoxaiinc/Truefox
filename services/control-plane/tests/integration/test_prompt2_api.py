from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.main import create_app
from app.modules.identity.application.commands import CreateOrLinkIdentity
from app.modules.identity.application.services import IdentityService
from app.platform.identity import Principal
from app.platform.identity.dependencies import get_current_principal
from tests.fixtures.database import admin_database_url, application_settings


@pytest.mark.integration
@pytest.mark.asyncio
async def test_prompt2_organization_api_with_real_postgresql() -> None:
    admin = create_async_engine(admin_database_url())
    async with admin.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE messaging.outbox_messages, audit.audit_records, "
                "tenancy.memberships, tenancy.organizations, identity.users CASCADE"
            )
        )
    app_engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(app_engine, expire_on_commit=False)
    async with factory() as session:
        identity = await IdentityService(session).create_or_link(
            CreateOrLinkIdentity("issuer", "api-admin", None, "API Admin", "api-seed")
        )
    actor = Principal(identity.id, "issuer", "api-admin", "api-test", is_platform_admin=True)

    async def principal_override() -> Principal:
        return actor

    application = create_app(application_settings())
    application.dependency_overrides[get_current_principal] = principal_override
    async with application.router.lifespan_context(application):
        transport = ASGITransport(app=application, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post(
                "/api/v1/organizations",
                json={"slug": "api-organization", "name": "API Organization"},
                headers={"X-Correlation-ID": "api-create"},
            )
            duplicate = await client.post(
                "/api/v1/organizations",
                json={"slug": "api-organization", "name": "Duplicate"},
            )
            listed = await client.get("/api/v1/organizations")
            organization_id = UUID(created.json()["id"])
            fetched = await client.get(f"/api/v1/organizations/{organization_id}")
            membership = await client.get(f"/api/v1/organizations/{organization_id}/membership")

    assert created.status_code == 201
    assert created.headers["location"] == f"/api/v1/organizations/{organization_id}"
    assert created.headers["x-correlation-id"] == "api-create"
    assert duplicate.status_code == 409
    assert duplicate.headers["content-type"].startswith("application/problem+json")
    assert [item["id"] for item in listed.json()["items"]] == [str(organization_id)]
    assert fetched.status_code == 200
    assert membership.status_code == 200
    assert membership.json()["user_id"] == str(identity.id)
    await app_engine.dispose()
    await admin.dispose()
