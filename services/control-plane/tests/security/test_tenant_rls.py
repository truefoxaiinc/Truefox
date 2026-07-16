import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.modules.tenancy.application.services import OrganizationService
from app.modules.tenancy.domain.errors import TenantAccessDeniedError
from app.platform.identifiers import new_uuid7
from app.platform.identity import Principal
from app.platform.tenancy import TenantContext
from app.platform.tenancy.context import apply_tenant_context
from tests.fixtures.database import admin_database_url, application_settings


@dataclass(frozen=True, slots=True)
class SeededTenants:
    organization_a: UUID
    organization_b: UUID
    user_a: UUID
    user_b: UUID
    membership_a: UUID
    membership_b: UUID


@pytest_asyncio.fixture
async def seeded_tenants() -> SeededTenants:
    admin = create_async_engine(admin_database_url())
    seed = SeededTenants(*(new_uuid7() for _ in range(6)))
    now = datetime.now(UTC)
    async with admin.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE messaging.outbox_messages, audit.audit_records, "
                "tenancy.memberships, tenancy.organizations, identity.users CASCADE"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO identity.users "
                "(id,issuer,subject,status,created_at,updated_at,version) VALUES "
                "(:ua,'issuer','user-a','active',:now,:now,1),"
                "(:ub,'issuer','user-b','active',:now,:now,1)"
            ),
            {"ua": seed.user_a, "ub": seed.user_b, "now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO tenancy.organizations "
                "(id,slug,name,status,created_at,updated_at,version) VALUES "
                "(:oa,'organization-a','Organization A','active',:now,:now,1),"
                "(:ob,'organization-b','Organization B','active',:now,:now,1)"
            ),
            {"oa": seed.organization_a, "ob": seed.organization_b, "now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO tenancy.memberships "
                "(id,organization_id,user_id,status,created_at,updated_at,activated_at,version) "
                "VALUES (:ma,:oa,:ua,'active',:now,:now,:now,1),"
                "(:mb,:ob,:ub,'active',:now,:now,:now,1)"
            ),
            {
                "ma": seed.membership_a,
                "mb": seed.membership_b,
                "oa": seed.organization_a,
                "ob": seed.organization_b,
                "ua": seed.user_a,
                "ub": seed.user_b,
                "now": now,
            },
        )
    await admin.dispose()
    return seed


def app_engine(*, pool_size: int = 5) -> AsyncEngine:
    return create_async_engine(
        application_settings().DATABASE_URL.get_secret_value(), pool_size=pool_size
    )


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_application_role_has_no_rls_bypass_and_all_sensitive_tables_force_rls() -> None:
    admin = create_async_engine(admin_database_url())
    async with admin.connect() as connection:
        role = (
            await connection.execute(
                text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
                    "FROM pg_roles WHERE rolname='truefox_app'"
                )
            )
        ).one()
        policies = (
            await connection.execute(
                text(
                    "SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                    "WHERE n.nspname IN ('identity','tenancy','audit','messaging') "
                    "AND c.relname IN ('users','organizations','memberships',"
                    "'audit_records','outbox_messages')"
                )
            )
        ).all()
    await admin.dispose()
    assert tuple(role) == (False, False, False, False)
    assert len(policies) == 5
    assert all(row.relrowsecurity and row.relforcerowsecurity for row in policies)


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_tenant_a_reads_only_own_organization_through_orm_and_unscoped_sql(
    seeded_tenants: SeededTenants,
) -> None:
    engine = app_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        context = TenantContext(
            seeded_tenants.organization_a, seeded_tenants.user_a, "rls-own-read"
        )
        await apply_tenant_context(session, context)
        rows = (await session.execute(text("SELECT id FROM tenancy.organizations"))).scalars().all()
        other = await session.scalar(
            text("SELECT id FROM tenancy.organizations WHERE id=:id"),
            {"id": seeded_tenants.organization_b},
        )
    await engine.dispose()
    assert rows == [seeded_tenants.organization_a]
    assert other is None


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_tenant_a_cannot_insert_update_or_delete_tenant_b(
    seeded_tenants: SeededTenants,
) -> None:
    engine = app_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        with pytest.raises(DBAPIError):
            async with session.begin():
                await apply_tenant_context(
                    session,
                    TenantContext(
                        seeded_tenants.organization_a, seeded_tenants.user_a, "rls-write"
                    ),
                )
                await session.execute(
                    text(
                        "INSERT INTO tenancy.memberships "
                        "(id,organization_id,user_id,status,created_at,updated_at,version) "
                        "VALUES (:id,:organization,:user,'pending',now(),now(),1)"
                    ),
                    {
                        "id": new_uuid7(),
                        "organization": seeded_tenants.organization_b,
                        "user": seeded_tenants.user_a,
                    },
                )
        async with session.begin():
            await apply_tenant_context(
                session,
                TenantContext(seeded_tenants.organization_a, seeded_tenants.user_a, "rls-write"),
            )
            await session.execute(
                text("UPDATE tenancy.organizations SET name='blocked' WHERE id=:id"),
                {"id": seeded_tenants.organization_b},
            )
            await session.execute(
                text("DELETE FROM tenancy.organizations WHERE id=:id"),
                {"id": seeded_tenants.organization_b},
            )
    await engine.dispose()
    admin = create_async_engine(admin_database_url())
    async with admin.connect() as connection:
        name = await connection.scalar(
            text("SELECT name FROM tenancy.organizations WHERE id=:id"),
            {"id": seeded_tenants.organization_b},
        )
    await admin.dispose()
    assert name == "Organization B"


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_omitted_context_returns_no_tenant_rows(seeded_tenants: SeededTenants) -> None:
    engine = app_engine()
    async with engine.connect() as connection:
        rows = (await connection.execute(text("SELECT id FROM tenancy.organizations"))).all()
    await engine.dispose()
    assert rows == []


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_tenant_context_does_not_leak_through_pool_reuse(
    seeded_tenants: SeededTenants,
) -> None:
    engine = app_engine(pool_size=1)
    factory = async_sessionmaker(engine)
    async with factory() as session, session.begin():
        await apply_tenant_context(
            session,
            TenantContext(seeded_tenants.organization_a, seeded_tenants.user_a, "pool-one"),
        )
        assert await session.scalar(text("SELECT count(*) FROM tenancy.organizations")) == 1
    async with factory() as session, session.begin():
        assert await session.scalar(text("SELECT count(*) FROM tenancy.organizations")) == 0
        setting = await session.scalar(
            text("SELECT current_setting('app.current_organization_id', true)")
        )
    await engine.dispose()
    assert setting in (None, "")


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_concurrent_tenant_transactions_remain_isolated(
    seeded_tenants: SeededTenants,
) -> None:
    engine = app_engine()
    factory = async_sessionmaker(engine)

    async def visible(organization_id: UUID, user_id: UUID) -> list[UUID]:
        async with factory() as session, session.begin():
            await apply_tenant_context(
                session, TenantContext(organization_id, user_id, "concurrent")
            )
            return list(
                (await session.execute(text("SELECT id FROM tenancy.organizations"))).scalars()
            )

    tenant_a, tenant_b = await asyncio.gather(
        visible(seeded_tenants.organization_a, seeded_tenants.user_a),
        visible(seeded_tenants.organization_b, seeded_tenants.user_b),
    )
    await engine.dispose()
    assert tenant_a == [seeded_tenants.organization_a]
    assert tenant_b == [seeded_tenants.organization_b]


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
@pytest.mark.parametrize("inactive_state", ["pending", "suspended", "revoked", "disabled"])
async def test_inactive_membership_or_user_is_denied_immediately(
    seeded_tenants: SeededTenants, inactive_state: str
) -> None:
    admin = create_async_engine(admin_database_url())
    async with admin.begin() as connection:
        if inactive_state == "disabled":
            await connection.execute(
                text("UPDATE identity.users SET status='disabled', disabled_at=now() WHERE id=:id"),
                {"id": seeded_tenants.user_a},
            )
        else:
            if inactive_state == "pending":
                statement = text(
                    "UPDATE tenancy.memberships SET status='pending', activated_at=NULL "
                    "WHERE id=:id"
                )
            elif inactive_state == "suspended":
                statement = text(
                    "UPDATE tenancy.memberships SET status='suspended', suspended_at=now() "
                    "WHERE id=:id"
                )
            else:
                statement = text(
                    "UPDATE tenancy.memberships SET status='revoked', revoked_at=now() WHERE id=:id"
                )
            await connection.execute(statement, {"id": seeded_tenants.membership_a})
    await admin.dispose()

    engine = app_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    actor = Principal(seeded_tenants.user_a, "issuer", "user-a", "immediate-denial")
    async with factory() as session:
        with pytest.raises(TenantAccessDeniedError):
            await OrganizationService(session).get_organization(
                actor, seeded_tenants.organization_a
            )
    await engine.dispose()


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.asyncio
async def test_suspended_organization_denies_member_but_remains_visible_to_platform_admin(
    seeded_tenants: SeededTenants,
) -> None:
    engine = app_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    context = TenantContext(
        seeded_tenants.organization_a, seeded_tenants.user_a, "suspend-organization"
    )
    async with factory() as session:
        suspended = await OrganizationService(session).suspend_organization(context)
    member = Principal(seeded_tenants.user_a, "issuer", "user-a", "suspended")
    administrator = Principal(
        seeded_tenants.user_a, "issuer", "user-a", "suspended", is_platform_admin=True
    )
    async with factory() as session:
        with pytest.raises(TenantAccessDeniedError):
            await OrganizationService(session).get_organization(
                member, seeded_tenants.organization_a
            )
    async with factory() as session:
        visible = await OrganizationService(session).get_organization(
            administrator, seeded_tenants.organization_a
        )
    await engine.dispose()
    assert suspended.status.value == "suspended"
    assert visible.id == seeded_tenants.organization_a
