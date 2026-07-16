import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from app.modules.tenancy.domain.enums import MembershipStatus, OrganizationStatus
from app.modules.tenancy.domain.errors import InvalidMembershipTransitionError
from app.platform.identifiers import new_uuid7

_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def normalize_slug(value: str) -> str:
    slug = value.strip().lower()
    if not 3 <= len(slug) <= 63 or not _SLUG_PATTERN.fullmatch(slug):
        raise ValueError("slug must be 3-63 lowercase letters, numbers, or single hyphens")
    return slug


@dataclass(frozen=True, slots=True)
class Organization:
    id: UUID
    slug: str
    name: str
    status: OrganizationStatus
    created_at: datetime
    updated_at: datetime
    suspended_at: datetime | None
    version: int

    @classmethod
    def create(cls, slug: str, name: str) -> "Organization":
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("organization name must not be blank")
        now = datetime.now(UTC)
        return cls(
            new_uuid7(),
            normalize_slug(slug),
            normalized_name,
            OrganizationStatus.ACTIVE,
            now,
            now,
            None,
            1,
        )

    def suspend(self, occurred_at: datetime | None = None) -> "Organization":
        if self.status is OrganizationStatus.CLOSED:
            raise ValueError("closed organization cannot be suspended")
        if self.status is OrganizationStatus.SUSPENDED:
            return self
        at = occurred_at or datetime.now(UTC)
        return replace(
            self,
            status=OrganizationStatus.SUSPENDED,
            suspended_at=at,
            updated_at=at,
            version=self.version + 1,
        )


@dataclass(frozen=True, slots=True)
class Membership:
    id: UUID
    organization_id: UUID
    user_id: UUID
    status: MembershipStatus
    created_at: datetime
    updated_at: datetime
    activated_at: datetime | None
    suspended_at: datetime | None
    revoked_at: datetime | None
    version: int

    @classmethod
    def create_pending(cls, organization_id: UUID, user_id: UUID) -> "Membership":
        now = datetime.now(UTC)
        return cls(
            new_uuid7(),
            organization_id,
            user_id,
            MembershipStatus.PENDING,
            now,
            now,
            None,
            None,
            None,
            1,
        )

    @classmethod
    def create_active(cls, organization_id: UUID, user_id: UUID) -> "Membership":
        now = datetime.now(UTC)
        return cls(
            new_uuid7(),
            organization_id,
            user_id,
            MembershipStatus.ACTIVE,
            now,
            now,
            now,
            None,
            None,
            1,
        )

    def activate(self, occurred_at: datetime | None = None) -> "Membership":
        if self.status is MembershipStatus.ACTIVE:
            return self
        if self.status is not MembershipStatus.PENDING:
            raise InvalidMembershipTransitionError(f"cannot activate {self.status} membership")
        at = occurred_at or datetime.now(UTC)
        return replace(
            self,
            status=MembershipStatus.ACTIVE,
            activated_at=at,
            updated_at=at,
            version=self.version + 1,
        )

    def suspend(self, occurred_at: datetime | None = None) -> "Membership":
        if self.status is not MembershipStatus.ACTIVE:
            raise InvalidMembershipTransitionError(f"cannot suspend {self.status} membership")
        at = occurred_at or datetime.now(UTC)
        return replace(
            self,
            status=MembershipStatus.SUSPENDED,
            suspended_at=at,
            updated_at=at,
            version=self.version + 1,
        )

    def revoke(self, occurred_at: datetime | None = None) -> "Membership":
        if self.status is MembershipStatus.REVOKED:
            return self
        at = occurred_at or datetime.now(UTC)
        return replace(
            self,
            status=MembershipStatus.REVOKED,
            revoked_at=at,
            updated_at=at,
            version=self.version + 1,
        )
