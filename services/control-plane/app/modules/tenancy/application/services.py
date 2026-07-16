from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.recorder import record_audit
from app.modules.identity.domain.enums import UserStatus
from app.modules.identity.persistence.repository import IdentityRepository
from app.modules.tenancy.application.commands import (
    ChangeMembership,
    CreateOrganization,
    CreatePendingMembership,
)
from app.modules.tenancy.application.queries import decode_cursor, encode_cursor
from app.modules.tenancy.domain.entities import Membership, Organization
from app.modules.tenancy.domain.enums import MembershipStatus, OrganizationStatus
from app.modules.tenancy.domain.errors import TenancyConflictError, TenantAccessDeniedError
from app.modules.tenancy.persistence.repository import PrincipalOrganizationQuery, TenantRepository
from app.platform.identity import Principal
from app.platform.messaging.outbox.recorder import record_outbox
from app.platform.tenancy import TenantContext
from app.platform.tenancy.context import apply_platform_context


class OrganizationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_organization(self, command: CreateOrganization) -> Organization:
        if not command.principal.is_platform_admin:
            raise TenantAccessDeniedError("platform administrator access required")
        organization = Organization.create(command.slug, command.name)
        context = TenantContext(organization.id, command.principal.user_id, command.correlation_id)
        try:
            async with self.session.begin():
                await apply_platform_context(self.session, command.principal.user_id)
                repository = TenantRepository(self.session, context)
                identity = await IdentityRepository(self.session).get_by_id(
                    command.principal.user_id
                )
                if identity is None or identity.status is not UserStatus.ACTIVE:
                    raise TenantAccessDeniedError("active identity required")
                repository.add_organization(organization)
                await self.session.flush()
                record_audit(
                    self.session,
                    organization_id=organization.id,
                    actor_user_id=command.principal.user_id,
                    action="tenancy.organization.created",
                    resource_type="organization",
                    resource_id=organization.id,
                    correlation_id=command.correlation_id,
                    after_state={"slug": organization.slug, "status": organization.status.value},
                )
                record_outbox(
                    self.session,
                    organization_id=organization.id,
                    event_type="tenancy.organization.created.v1",
                    aggregate_type="organization",
                    aggregate_id=organization.id,
                    correlation_id=command.correlation_id,
                    state={"slug": organization.slug, "status": organization.status.value},
                )
                if not command.system_created:
                    membership = Membership.create_active(
                        organization.id, command.principal.user_id
                    )
                    repository.add_membership(membership)
                    self._record_membership_mutation(
                        membership, "created", command.principal.user_id, command.correlation_id
                    )
                await self.session.flush()
            return organization
        except IntegrityError as exc:
            raise TenancyConflictError("organization slug already exists") from exc

    async def list_principal_organizations(
        self, principal: Principal, *, limit: int, cursor: str | None
    ) -> tuple[list[Organization], str | None]:
        after_id = decode_cursor(cursor)
        async with self.session.begin():
            rows = await PrincipalOrganizationQuery(self.session).list_active(
                principal.user_id, after_id, limit + 1
            )
        has_more = len(rows) > limit
        items = rows[:limit]
        return items, encode_cursor(items[-1].id) if has_more and items else None

    async def get_organization(self, principal: Principal, organization_id: UUID) -> Organization:
        context = TenantContext(organization_id, principal.user_id, principal.correlation_id)
        async with self.session.begin():
            repository = TenantRepository(self.session, context)
            if principal.is_platform_admin:
                await apply_platform_context(self.session, principal.user_id)
            else:
                await repository.prepare()
            identity = await IdentityRepository(self.session).get_by_id(principal.user_id)
            organization = await repository.get_organization()
            membership = await repository.get_principal_membership()
            if identity is None or identity.status is not UserStatus.ACTIVE or organization is None:
                raise TenantAccessDeniedError("organization not found")
            if principal.is_platform_admin:
                return organization
            if organization.status is not OrganizationStatus.ACTIVE:
                raise TenantAccessDeniedError("organization not found")
            if membership is None or membership.status is not MembershipStatus.ACTIVE:
                raise TenantAccessDeniedError("organization not found")
            return organization

    async def get_principal_membership(
        self, principal: Principal, organization_id: UUID
    ) -> Membership:
        context = TenantContext(organization_id, principal.user_id, principal.correlation_id)
        async with self.session.begin():
            repository = TenantRepository(self.session, context)
            await repository.prepare()
            identity = await IdentityRepository(self.session).get_by_id(principal.user_id)
            organization = await repository.get_organization()
            membership = await repository.get_principal_membership()
            if (
                identity is None
                or identity.status is not UserStatus.ACTIVE
                or organization is None
                or organization.status is not OrganizationStatus.ACTIVE
                or membership is None
                or membership.status is not MembershipStatus.ACTIVE
            ):
                raise TenantAccessDeniedError("membership not found")
            return membership

    async def create_pending_membership(self, command: CreatePendingMembership) -> Membership:
        try:
            async with self.session.begin():
                repository = TenantRepository(self.session, command.context)
                await repository.prepare()
                await apply_platform_context(self.session, command.context.principal_user_id)
                identity = await IdentityRepository(self.session).get_by_id(command.target_user_id)
                if identity is None:
                    raise TenantAccessDeniedError("target identity not found")
                membership = Membership.create_pending(
                    command.context.organization_id, command.target_user_id
                )
                repository.add_membership(membership)
                self._record_membership_mutation(
                    membership,
                    "created",
                    command.context.principal_user_id,
                    command.context.correlation_id,
                )
                await self.session.flush()
                return membership
        except IntegrityError as exc:
            raise TenancyConflictError("membership already exists") from exc

    async def activate_membership(self, command: ChangeMembership) -> Membership:
        return await self._transition_membership(command, "activate")

    async def suspend_membership(self, command: ChangeMembership) -> Membership:
        return await self._transition_membership(command, "suspend")

    async def revoke_membership(self, command: ChangeMembership) -> Membership:
        return await self._transition_membership(command, "revoke")

    async def suspend_organization(self, context: TenantContext) -> Organization:
        async with self.session.begin():
            repository = TenantRepository(self.session, context)
            await repository.prepare()
            organization = await repository.get_organization()
            if organization is None:
                raise TenantAccessDeniedError("organization not found")
            suspended = organization.suspend()
            await repository.update_organization(suspended, organization.version)
            record_audit(
                self.session,
                organization_id=organization.id,
                actor_user_id=context.principal_user_id,
                action="tenancy.organization.suspended",
                resource_type="organization",
                resource_id=organization.id,
                correlation_id=context.correlation_id,
                before_state={"status": organization.status.value},
                after_state={"status": suspended.status.value},
            )
            record_outbox(
                self.session,
                organization_id=organization.id,
                event_type="tenancy.organization.suspended.v1",
                aggregate_type="organization",
                aggregate_id=organization.id,
                correlation_id=context.correlation_id,
                state={"status": suspended.status.value},
            )
            return suspended

    async def _transition_membership(
        self, command: ChangeMembership, transition: str
    ) -> Membership:
        async with self.session.begin():
            repository = TenantRepository(self.session, command.context)
            await repository.prepare()
            membership = await repository.get_membership_by_user(command.target_user_id)
            if membership is None:
                raise TenantAccessDeniedError("membership not found")
            if transition == "activate":
                changed = membership.activate()
            elif transition == "suspend":
                changed = membership.suspend()
            elif transition == "revoke":
                changed = membership.revoke()
            else:
                raise ValueError("unsupported membership transition")
            await repository.update_membership(changed, membership.version)
            self._record_membership_mutation(
                changed,
                transition.removesuffix("e") + "ed",
                command.context.principal_user_id,
                command.context.correlation_id,
                before_status=membership.status.value,
            )
            return changed

    def _record_membership_mutation(
        self,
        membership: Membership,
        action: str,
        actor_user_id: UUID,
        correlation_id: str,
        before_status: str | None = None,
    ) -> None:
        record_audit(
            self.session,
            organization_id=membership.organization_id,
            actor_user_id=actor_user_id,
            action=f"tenancy.membership.{action}",
            resource_type="membership",
            resource_id=membership.id,
            correlation_id=correlation_id,
            before_state={"status": before_status} if before_status else None,
            after_state={"status": membership.status.value},
        )
        record_outbox(
            self.session,
            organization_id=membership.organization_id,
            event_type=f"tenancy.membership.{action}.v1",
            aggregate_type="membership",
            aggregate_id=membership.id,
            correlation_id=correlation_id,
            state={"user_id": str(membership.user_id), "status": membership.status.value},
        )
