from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class TenantContext:
    organization_id: UUID
    principal_user_id: UUID
    correlation_id: str


async def apply_tenant_context(session: AsyncSession, context: TenantContext) -> None:
    await session.execute(
        text("SELECT set_config('app.current_organization_id', :organization_id, true)"),
        {"organization_id": str(context.organization_id)},
    )
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(context.principal_user_id)},
    )
