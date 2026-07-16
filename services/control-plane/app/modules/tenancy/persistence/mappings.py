from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy.engine import RowMapping

from app.modules.tenancy.domain.entities import Membership, Organization
from app.modules.tenancy.domain.enums import MembershipStatus, OrganizationStatus
from app.modules.tenancy.persistence.models import MembershipModel, OrganizationModel


def organization_to_domain(model: OrganizationModel) -> Organization:
    return Organization(
        model.id,
        model.slug,
        model.name,
        OrganizationStatus(model.status),
        model.created_at,
        model.updated_at,
        model.suspended_at,
        model.version,
    )


def organization_row_to_domain(row: RowMapping) -> Organization:
    return Organization(
        id=cast(UUID, row["id"]),
        slug=cast(str, row["slug"]),
        name=cast(str, row["name"]),
        status=OrganizationStatus(cast(str, row["status"])),
        created_at=cast(datetime, row["created_at"]),
        updated_at=cast(datetime, row["updated_at"]),
        suspended_at=cast(datetime | None, row["suspended_at"]),
        version=cast(int, row["version"]),
    )


def organization_to_model(entity: Organization) -> OrganizationModel:
    return OrganizationModel(
        id=entity.id,
        slug=entity.slug,
        name=entity.name,
        status=entity.status.value,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
        suspended_at=entity.suspended_at,
        version=entity.version,
    )


def membership_to_domain(model: MembershipModel) -> Membership:
    return Membership(
        model.id,
        model.organization_id,
        model.user_id,
        MembershipStatus(model.status),
        model.created_at,
        model.updated_at,
        model.activated_at,
        model.suspended_at,
        model.revoked_at,
        model.version,
    )


def membership_to_model(entity: Membership) -> MembershipModel:
    return MembershipModel(
        id=entity.id,
        organization_id=entity.organization_id,
        user_id=entity.user_id,
        status=entity.status.value,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
        activated_at=entity.activated_at,
        suspended_at=entity.suspended_at,
        revoked_at=entity.revoked_at,
        version=entity.version,
    )
