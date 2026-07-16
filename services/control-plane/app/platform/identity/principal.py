from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: UUID
    issuer: str
    subject: str
    correlation_id: str
    authentication_time: datetime | None = None
    authentication_methods: tuple[str, ...] = ()
    is_platform_admin: bool = False
