from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.database.base import Base
from app.platform.identifiers import new_uuid7


class OrganizationModel(Base):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("slug"),
        CheckConstraint("slug = lower(slug)", name="slug_lowercase"),
        CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(slug) BETWEEN 3 AND 63",
            name="slug_format",
        ),
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("status IN ('active', 'suspended', 'closed')", name="status_valid"),
        CheckConstraint(
            "(status = 'active' AND suspended_at IS NULL) OR "
            "(status = 'suspended' AND suspended_at IS NOT NULL) OR status = 'closed'",
            name="suspended_timestamp_consistent",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        {"schema": "tenancy"},
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    slug: Mapped[str] = mapped_column(String(63), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class MembershipModel(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id"),
        CheckConstraint(
            "status IN ('pending', 'active', 'suspended', 'revoked')", name="status_valid"
        ),
        CheckConstraint(
            "(status = 'pending' AND activated_at IS NULL "
            "AND suspended_at IS NULL AND revoked_at IS NULL) OR "
            "(status = 'active' AND activated_at IS NOT NULL "
            "AND suspended_at IS NULL AND revoked_at IS NULL) OR "
            "(status = 'suspended' AND activated_at IS NOT NULL "
            "AND suspended_at IS NOT NULL AND revoked_at IS NULL) OR "
            "(status = 'revoked' AND revoked_at IS NOT NULL)",
            name="lifecycle_timestamps_consistent",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_tenancy_memberships_user_status", "user_id", "status"),
        Index("ix_tenancy_memberships_organization_status", "organization_id", "status"),
        {"schema": "tenancy"},
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid7)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("tenancy.organizations.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("identity.users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
