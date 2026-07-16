from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CreateOrLinkIdentity:
    issuer: str
    subject: str
    email: str | None
    display_name: str | None
    correlation_id: str
    idempotent: bool = False


@dataclass(frozen=True, slots=True)
class DisableIdentity:
    user_id: UUID
    actor_user_id: UUID | None
    correlation_id: str
