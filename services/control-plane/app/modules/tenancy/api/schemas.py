from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.tenancy.domain.entities import Membership, Organization


class CreateOrganizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=3, max_length=63, examples=["acme-security"])
    name: str = Field(min_length=1, max_length=255, examples=["Acme Security"])


class OrganizationResponse(BaseModel):
    id: UUID
    slug: str
    name: str
    status: str
    created_at: datetime
    updated_at: datetime
    version: int

    @classmethod
    def from_domain(cls, organization: Organization) -> "OrganizationResponse":
        return cls(
            id=organization.id,
            slug=organization.slug,
            name=organization.name,
            status=organization.status.value,
            created_at=organization.created_at,
            updated_at=organization.updated_at,
            version=organization.version,
        )


class OrganizationPageResponse(BaseModel):
    items: list[OrganizationResponse]
    next_cursor: str | None


class MembershipResponse(BaseModel):
    id: UUID
    organization_id: UUID
    user_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime
    activated_at: datetime | None
    version: int

    @classmethod
    def from_domain(cls, membership: Membership) -> "MembershipResponse":
        return cls(
            id=membership.id,
            organization_id=membership.organization_id,
            user_id=membership.user_id,
            status=membership.status.value,
            created_at=membership.created_at,
            updated_at=membership.updated_at,
            activated_at=membership.activated_at,
            version=membership.version,
        )
