from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from app.modules.identity.domain.enums import UserStatus
from app.platform.identifiers import new_uuid7


def normalize_email(email: str | None) -> tuple[str | None, str | None]:
    if email is None:
        return None, None
    display = email.strip()
    if not display:
        return None, None
    return display, display.casefold()


@dataclass(frozen=True, slots=True)
class UserIdentity:
    id: UUID
    issuer: str
    subject: str
    email: str | None
    normalized_email: str | None
    display_name: str | None
    status: UserStatus
    created_at: datetime
    updated_at: datetime
    disabled_at: datetime | None
    version: int

    @classmethod
    def create(
        cls, issuer: str, subject: str, email: str | None = None, display_name: str | None = None
    ) -> "UserIdentity":
        normalized_issuer = issuer.strip()
        normalized_subject = subject.strip()
        if not normalized_issuer or not normalized_subject:
            raise ValueError("issuer and subject must not be blank")
        safe_email, normalized_email = normalize_email(email)
        now = datetime.now(UTC)
        return cls(
            id=new_uuid7(),
            issuer=normalized_issuer,
            subject=normalized_subject,
            email=safe_email,
            normalized_email=normalized_email,
            display_name=display_name.strip() if display_name and display_name.strip() else None,
            status=UserStatus.ACTIVE,
            created_at=now,
            updated_at=now,
            disabled_at=None,
            version=1,
        )

    def disable(self, occurred_at: datetime | None = None) -> "UserIdentity":
        if self.status is UserStatus.DISABLED:
            return self
        if self.status is UserStatus.DELETED:
            raise ValueError("deleted identity cannot be disabled")
        at = occurred_at or datetime.now(UTC)
        return replace(
            self,
            status=UserStatus.DISABLED,
            disabled_at=at,
            updated_at=at,
            version=self.version + 1,
        )
