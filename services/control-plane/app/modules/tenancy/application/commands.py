from dataclasses import dataclass
from uuid import UUID

from app.platform.identity import Principal
from app.platform.tenancy import TenantContext


@dataclass(frozen=True, slots=True)
class CreateOrganization:
    principal: Principal
    slug: str
    name: str
    correlation_id: str
    system_created: bool = False


@dataclass(frozen=True, slots=True)
class CreatePendingMembership:
    context: TenantContext
    target_user_id: UUID


@dataclass(frozen=True, slots=True)
class ChangeMembership:
    context: TenantContext
    target_user_id: UUID
