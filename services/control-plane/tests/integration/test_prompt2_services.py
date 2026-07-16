import asyncio
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.modules.audit.recorder import record_audit
from app.modules.identity.application.commands import CreateOrLinkIdentity, DisableIdentity
from app.modules.identity.application.services import IdentityService
from app.modules.identity.domain.errors import IdentityConflictError
from app.modules.tenancy.application.commands import (
    ChangeMembership,
    CreateOrganization,
    CreatePendingMembership,
)
from app.modules.tenancy.application.services import OrganizationService
from app.modules.tenancy.domain.entities import Organization
from app.modules.tenancy.domain.enums import MembershipStatus
from app.modules.tenancy.domain.errors import TenancyConflictError
from app.modules.tenancy.persistence.models import OrganizationModel
from app.modules.tenancy.persistence.repository import TenantRepository
from app.platform.identity import Principal
from app.platform.messaging.outbox.recorder import record_outbox
from app.platform.tenancy import TenantContext
from app.platform.tenancy.context import apply_tenant_context
from tests.fixtures.database import admin_database_url, application_settings


@pytest_asyncio.fixture
async def clean_database() -> None:
    engine = create_async_engine(admin_database_url())
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE messaging.outbox_messages, audit.audit_records, "
                "tenancy.memberships, tenancy.organizations, identity.users CASCADE"
            )
        )
    await engine.dispose()


async def create_identity(session_factory: async_sessionmaker[AsyncSession], subject: str) -> UUID:
    async with session_factory() as session:
        identity = await IdentityService(session).create_or_link(
            CreateOrLinkIdentity(
                issuer="https://issuer.example",
                subject=subject,
                email=f"{subject}@example.com",
                display_name=subject,
                correlation_id=f"create-{subject}",
            )
        )
    return identity.id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_identity_organization_membership_audit_and_outbox_are_atomic(
    clean_database: None,
) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = await create_identity(factory, "creator")
    actor = Principal(
        user_id, "https://issuer.example", "creator", "create-org", is_platform_admin=True
    )
    async with factory() as session:
        organization = await OrganizationService(session).create_organization(
            CreateOrganization(actor, "acme-security", "Acme Security", "create-org")
        )
    admin = create_async_engine(admin_database_url())
    async with admin.connect() as connection:
        membership_status = await connection.scalar(
            text(
                "SELECT status FROM tenancy.memberships "
                "WHERE organization_id=:organization AND user_id=:user"
            ),
            {"organization": organization.id, "user": user_id},
        )
        audit_actions = set(
            (await connection.execute(text("SELECT action FROM audit.audit_records"))).scalars()
        )
        outbox_types = set(
            (
                await connection.execute(text("SELECT event_type FROM messaging.outbox_messages"))
            ).scalars()
        )
        payloads = (
            (await connection.execute(text("SELECT payload FROM messaging.outbox_messages")))
            .scalars()
            .all()
        )
        correlations = set(
            (
                await connection.execute(text("SELECT correlation_id FROM audit.audit_records"))
            ).scalars()
        )
    await admin.dispose()
    await engine.dispose()
    assert membership_status == "active"
    assert {
        "identity.user.created",
        "tenancy.organization.created",
        "tenancy.membership.created",
    } <= audit_actions
    assert {
        "identity.user.created.v1",
        "tenancy.organization.created.v1",
        "tenancy.membership.created.v1",
    } <= outbox_types
    assert all("email" not in payload and "subject" not in payload for payload in payloads)
    assert {"create-creator", "create-org"} <= correlations


@pytest.mark.integration
@pytest.mark.asyncio
async def test_identity_external_key_requires_explicit_idempotency(clean_database: None) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    command = CreateOrLinkIdentity("issuer", "subject", None, None, "identity-conflict")
    async with factory() as session:
        first = await IdentityService(session).create_or_link(command)
    async with factory() as session:
        with pytest.raises(IdentityConflictError):
            await IdentityService(session).create_or_link(command)
    async with factory() as session:
        linked = await IdentityService(session).create_or_link(
            CreateOrLinkIdentity("issuer", "subject", None, None, "identity-link", idempotent=True)
        )
    await engine.dispose()
    assert linked.id == first.id


@pytest.mark.integration
@pytest.mark.asyncio
async def test_disable_identity_records_audit_and_outbox(clean_database: None) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = await create_identity(factory, "disable-user")
    async with factory() as session:
        disabled = await IdentityService(session).disable(
            DisableIdentity(user_id, None, "disable-correlation")
        )
    admin = create_async_engine(admin_database_url())
    async with admin.connect() as connection:
        audit_correlation = await connection.scalar(
            text(
                "SELECT correlation_id FROM audit.audit_records "
                "WHERE action='identity.user.disabled'"
            )
        )
        event_type = await connection.scalar(
            text(
                "SELECT event_type FROM messaging.outbox_messages "
                "WHERE aggregate_id=:id AND event_type='identity.user.disabled.v1'"
            ),
            {"id": user_id},
        )
    await admin.dispose()
    await engine.dispose()
    assert disabled.status.value == "disabled"
    assert audit_correlation == "disable-correlation"
    assert event_type == "identity.user.disabled.v1"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_duplicate_slug_race_creates_exactly_one_organization(clean_database: None) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = await create_identity(factory, "slug-race")
    actor = Principal(user_id, "issuer", "slug-race", "slug-race", is_platform_admin=True)

    async def create() -> object:
        async with factory() as session:
            try:
                return await OrganizationService(session).create_organization(
                    CreateOrganization(actor, "race-organization", "Race Organization", "slug-race")
                )
            except TenancyConflictError as exc:
                return exc

    results = await asyncio.gather(create(), create())
    admin = create_async_engine(admin_database_url())
    async with admin.connect() as connection:
        count = await connection.scalar(
            text("SELECT count(*) FROM tenancy.organizations WHERE slug='race-organization'")
        )
    await admin.dispose()
    await engine.dispose()
    assert count == 1
    assert sum(isinstance(result, TenancyConflictError) for result in results) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_membership_lifecycle_records_audit_and_outbox(clean_database: None) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = await create_identity(factory, "membership-actor")
    target_id = await create_identity(factory, "membership-target")
    actor = Principal(actor_id, "issuer", "membership-actor", "membership", is_platform_admin=True)
    async with factory() as session:
        organization = await OrganizationService(session).create_organization(
            CreateOrganization(actor, "membership-org", "Membership Org", "membership")
        )
    context = TenantContext(organization.id, actor_id, "membership")
    async with factory() as session:
        pending = await OrganizationService(session).create_pending_membership(
            CreatePendingMembership(context, target_id)
        )
    async with factory() as session:
        active = await OrganizationService(session).activate_membership(
            ChangeMembership(context, target_id)
        )
    async with factory() as session:
        suspended = await OrganizationService(session).suspend_membership(
            ChangeMembership(context, target_id)
        )
    async with factory() as session:
        revoked = await OrganizationService(session).revoke_membership(
            ChangeMembership(context, target_id)
        )
    await engine.dispose()
    assert [pending.status, active.status, suspended.status, revoked.status] == [
        MembershipStatus.PENDING,
        MembershipStatus.ACTIVE,
        MembershipStatus.SUSPENDED,
        MembershipStatus.REVOKED,
    ]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_duplicate_membership_race_creates_exactly_one_membership(
    clean_database: None,
) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = await create_identity(factory, "membership-race-actor")
    target_id = await create_identity(factory, "membership-race-target")
    actor = Principal(actor_id, "issuer", "membership-race-actor", "race", is_platform_admin=True)
    async with factory() as session:
        organization = await OrganizationService(session).create_organization(
            CreateOrganization(actor, "membership-race", "Membership Race", "race")
        )
    context = TenantContext(organization.id, actor_id, "race")

    async def create() -> object:
        async with factory() as session:
            try:
                return await OrganizationService(session).create_pending_membership(
                    CreatePendingMembership(context, target_id)
                )
            except TenancyConflictError as exc:
                return exc

    results = await asyncio.gather(create(), create())
    await engine.dispose()
    assert sum(isinstance(result, TenancyConflictError) for result in results) == 1


@pytest.mark.integration
@pytest.mark.asyncio
async def test_optimistic_membership_update_detects_stale_version(clean_database: None) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = await create_identity(factory, "optimistic-actor")
    target_id = await create_identity(factory, "optimistic-target")
    actor = Principal(actor_id, "issuer", "optimistic-actor", "optimistic", is_platform_admin=True)
    async with factory() as session:
        organization = await OrganizationService(session).create_organization(
            CreateOrganization(actor, "optimistic-org", "Optimistic Org", "optimistic")
        )
    context = TenantContext(organization.id, actor_id, "optimistic")
    async with factory() as session:
        await OrganizationService(session).create_pending_membership(
            CreatePendingMembership(context, target_id)
        )

    first_session, second_session = factory(), factory()
    await first_session.begin()
    await second_session.begin()
    first_repository = TenantRepository(first_session, context)
    second_repository = TenantRepository(second_session, context)
    await first_repository.prepare()
    await second_repository.prepare()
    first = await first_repository.get_membership_by_user(target_id)
    second = await second_repository.get_membership_by_user(target_id)
    assert first is not None and second is not None
    await first_repository.update_membership(first.activate(), first.version)
    await first_session.commit()
    with pytest.raises(TenancyConflictError):
        await second_repository.update_membership(second.activate(), second.version)
    await second_session.rollback()
    await first_session.close()
    await second_session.close()
    await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_business_audit_and_outbox_roll_back_together(clean_database: None) -> None:
    engine = create_async_engine(application_settings().DATABASE_URL.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    organization = Organization.create("rollback-org", "Rollback Org")
    context = TenantContext(organization.id, organization.id, "rollback-correlation")
    async with factory() as session:
        with pytest.raises(RuntimeError, match="force rollback"):
            async with session.begin():
                await apply_tenant_context(session, context)
                session.add(
                    OrganizationModel(
                        id=organization.id,
                        slug=organization.slug,
                        name=organization.name,
                        status=organization.status.value,
                        created_at=organization.created_at,
                        updated_at=organization.updated_at,
                        suspended_at=None,
                        version=1,
                    )
                )
                record_audit(
                    session,
                    organization_id=organization.id,
                    actor_user_id=None,
                    action="tenancy.organization.created",
                    resource_type="organization",
                    resource_id=organization.id,
                    correlation_id=context.correlation_id,
                )
                record_outbox(
                    session,
                    organization_id=organization.id,
                    event_type="tenancy.organization.created.v1",
                    aggregate_type="organization",
                    aggregate_id=organization.id,
                    correlation_id=context.correlation_id,
                    state={"status": "active"},
                )
                await session.flush()
                raise RuntimeError("force rollback")
    admin = create_async_engine(admin_database_url())
    async with admin.connect() as connection:
        organization_count = await connection.scalar(
            text("SELECT count(*) FROM tenancy.organizations WHERE id=:id"),
            {"id": organization.id},
        )
        audit_count = await connection.scalar(
            text("SELECT count(*) FROM audit.audit_records WHERE resource_id=:id"),
            {"id": organization.id},
        )
        outbox_count = await connection.scalar(
            text("SELECT count(*) FROM messaging.outbox_messages WHERE aggregate_id=:id"),
            {"id": organization.id},
        )
    await admin.dispose()
    await engine.dispose()
    assert (organization_count, audit_count, outbox_count) == (0, 0, 0)
