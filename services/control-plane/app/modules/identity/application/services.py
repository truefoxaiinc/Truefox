from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.recorder import record_audit
from app.modules.identity.application.commands import CreateOrLinkIdentity, DisableIdentity
from app.modules.identity.domain.entities import UserIdentity
from app.modules.identity.domain.errors import IdentityConflictError, IdentityInactiveError
from app.modules.identity.persistence.repository import IdentityRepository
from app.platform.messaging.outbox.recorder import record_outbox


class IdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_or_link(self, command: CreateOrLinkIdentity) -> UserIdentity:
        try:
            async with self.session.begin():
                await self._enable_platform_operation()
                repository = IdentityRepository(self.session)
                issuer, subject = command.issuer.strip(), command.subject.strip()
                existing = await repository.get_by_external_identity(issuer, subject)
                if existing:
                    if command.idempotent:
                        return existing
                    raise IdentityConflictError("external identity already exists")
                identity = UserIdentity.create(issuer, subject, command.email, command.display_name)
                repository.add(identity)
                record_audit(
                    self.session,
                    organization_id=None,
                    actor_user_id=None,
                    action="identity.user.created",
                    resource_type="user",
                    resource_id=identity.id,
                    correlation_id=command.correlation_id,
                    after_state={"status": identity.status.value},
                )
                record_outbox(
                    self.session,
                    organization_id=None,
                    event_type="identity.user.created.v1",
                    aggregate_type="user",
                    aggregate_id=identity.id,
                    correlation_id=command.correlation_id,
                    state={"status": identity.status.value},
                )
                await self.session.flush()
                return identity
        except IntegrityError as exc:
            raise IdentityConflictError("external identity already exists") from exc

    async def disable(self, command: DisableIdentity) -> UserIdentity:
        async with self.session.begin():
            await self._enable_platform_operation()
            repository = IdentityRepository(self.session)
            identity = await repository.get_by_id(command.user_id)
            if identity is None:
                raise IdentityInactiveError("identity not found")
            disabled = identity.disable()
            await repository.update(disabled, identity.version)
            record_audit(
                self.session,
                organization_id=None,
                actor_user_id=command.actor_user_id,
                action="identity.user.disabled",
                resource_type="user",
                resource_id=identity.id,
                correlation_id=command.correlation_id,
                before_state={"status": identity.status.value},
                after_state={"status": disabled.status.value},
            )
            record_outbox(
                self.session,
                organization_id=None,
                event_type="identity.user.disabled.v1",
                aggregate_type="user",
                aggregate_id=identity.id,
                correlation_id=command.correlation_id,
                state={"status": disabled.status.value},
            )
            return disabled

    async def _enable_platform_operation(self) -> None:
        await self.session.execute(
            text("SELECT set_config('app.platform_operation', :enabled, true)"),
            {"enabled": "true"},
        )
