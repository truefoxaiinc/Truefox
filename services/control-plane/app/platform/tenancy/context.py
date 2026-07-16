import hashlib
import hmac
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.platform.configuration import get_settings


@dataclass(frozen=True, slots=True)
class TenantContext:
    organization_id: UUID
    principal_user_id: UUID
    correlation_id: str


async def apply_tenant_context(session: AsyncSession, context: TenantContext) -> None:
    signature = _sign(f"tenant:{context.principal_user_id}:{context.organization_id}")
    await session.execute(
        text("SELECT set_config('app.current_organization_id', :organization_id, true)"),
        {"organization_id": str(context.organization_id)},
    )
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(context.principal_user_id)},
    )
    await session.execute(
        text("SELECT set_config('app.context_signature', :signature, true)"),
        {"signature": signature},
    )


async def apply_principal_context(session: AsyncSession, principal_user_id: UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(principal_user_id)},
    )
    await session.execute(
        text("SELECT set_config('app.context_signature', :signature, true)"),
        {"signature": _sign(f"principal:{principal_user_id}")},
    )


async def apply_platform_context(
    session: AsyncSession, principal_user_id: UUID | None = None
) -> None:
    actor = str(principal_user_id) if principal_user_id is not None else "system"
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": "" if principal_user_id is None else actor},
    )
    await session.execute(text("SELECT set_config('app.platform_operation', 'true', true)"))
    await session.execute(
        text("SELECT set_config('app.context_signature', :signature, true)"),
        {"signature": _sign(f"platform:{actor}")},
    )


def _sign(payload: str) -> str:
    secret = get_settings().RLS_CONTEXT_SECRET.get_secret_value().encode()
    key = hashlib.sha256(secret).digest()
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
