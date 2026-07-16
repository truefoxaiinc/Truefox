from typing import Protocol, cast
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.tenancy.domain.entities import Membership, Organization
from app.modules.tenancy.domain.errors import TenancyConflictError
from app.modules.tenancy.persistence.mappings import (
    membership_to_domain,
    membership_to_model,
    organization_row_to_domain,
    organization_to_domain,
    organization_to_model,
)
from app.modules.tenancy.persistence.models import MembershipModel, OrganizationModel
from app.platform.tenancy import TenantContext
from app.platform.tenancy.context import apply_principal_context, apply_tenant_context


class TenantRepository:
    def __init__(self, session: AsyncSession, context: TenantContext) -> None:
        self.session = session
        self.context = context

    async def prepare(self) -> None:
        await apply_tenant_context(self.session, self.context)

    def add_organization(self, entity: Organization) -> None:
        self.session.add(organization_to_model(entity))

    def add_membership(self, entity: Membership) -> None:
        self.session.add(membership_to_model(entity))

    async def get_organization(self) -> Organization | None:
        model = await self.session.get(OrganizationModel, self.context.organization_id)
        return organization_to_domain(model) if model else None

    async def get_principal_membership(self) -> Membership | None:
        model = await self.session.scalar(
            select(MembershipModel).where(
                MembershipModel.organization_id == self.context.organization_id,
                MembershipModel.user_id == self.context.principal_user_id,
            )
        )
        return membership_to_domain(model) if model else None

    async def get_membership_by_user(self, user_id: UUID) -> Membership | None:
        model = await self.session.scalar(
            select(MembershipModel).where(
                MembershipModel.organization_id == self.context.organization_id,
                MembershipModel.user_id == user_id,
            )
        )
        return membership_to_domain(model) if model else None

    async def update_membership(self, entity: Membership, expected_version: int) -> None:
        result = cast(
            RowcountResult,
            await self.session.execute(
                update(MembershipModel)
                .where(MembershipModel.id == entity.id, MembershipModel.version == expected_version)
                .values(
                    status=entity.status.value,
                    activated_at=entity.activated_at,
                    suspended_at=entity.suspended_at,
                    revoked_at=entity.revoked_at,
                    updated_at=entity.updated_at,
                    version=entity.version,
                )
            ),
        )
        if result.rowcount != 1:
            raise TenancyConflictError("membership was concurrently modified")

    async def update_organization(self, entity: Organization, expected_version: int) -> None:
        result = cast(
            RowcountResult,
            await self.session.execute(
                update(OrganizationModel)
                .where(
                    OrganizationModel.id == entity.id, OrganizationModel.version == expected_version
                )
                .values(
                    status=entity.status.value,
                    suspended_at=entity.suspended_at,
                    updated_at=entity.updated_at,
                    version=entity.version,
                )
            ),
        )
        if result.rowcount != 1:
            raise TenancyConflictError("organization was concurrently modified")


class PrincipalOrganizationQuery:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_active(
        self, user_id: UUID, after_id: UUID | None, limit: int
    ) -> list[Organization]:
        await apply_principal_context(self.session, user_id)
        rows = await self.session.execute(
            text("SELECT * FROM tenancy.list_principal_organizations(:after_id, :limit)"),
            {"after_id": after_id, "limit": limit},
        )
        return [organization_row_to_domain(row._mapping) for row in rows]


class RowcountResult(Protocol):
    rowcount: int
