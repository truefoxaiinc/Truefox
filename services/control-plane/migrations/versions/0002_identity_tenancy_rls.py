"""Add global identity, tenancy, audit, outbox, and forced RLS.

Revision ID: 0002_identity_tenancy_rls
Revises: 0001_initial_empty
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_identity_tenancy_rls"
down_revision: str | None = "0001_initial_empty"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for schema in ("identity", "tenancy", "audit", "messaging"):
        op.execute(sa.text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.String(512), nullable=False),
        sa.Column("subject", sa.String(512), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("normalized_email", sa.String(320)),
        sa.Column("display_name", sa.String(255)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("disabled_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("btrim(issuer) <> ''", name="ck_users_issuer_not_blank"),
        sa.CheckConstraint("btrim(subject) <> ''", name="ck_users_subject_not_blank"),
        sa.CheckConstraint(
            "status IN ('active','disabled','deleted')", name="ck_users_status_valid"
        ),
        sa.CheckConstraint(
            "(status = 'disabled' AND disabled_at IS NOT NULL) OR status <> 'disabled'",
            name="ck_users_disabled_timestamp_consistent",
        ),
        sa.CheckConstraint("version >= 1", name="ck_users_version_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("issuer", "subject", name="uq_users_issuer_subject"),
        schema="identity",
    )
    op.create_index(
        "ix_identity_users_normalized_email", "users", ["normalized_email"], schema="identity"
    )

    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("suspended_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("slug = lower(slug)", name="ck_organizations_slug_lowercase"),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(slug) BETWEEN 3 AND 63",
            name="ck_organizations_slug_format",
        ),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_organizations_name_not_blank"),
        sa.CheckConstraint(
            "status IN ('active','suspended','closed')", name="ck_organizations_status_valid"
        ),
        sa.CheckConstraint(
            "(status = 'suspended' AND suspended_at IS NOT NULL) OR status <> 'suspended'",
            name="ck_organizations_suspended_timestamp_consistent",
        ),
        sa.CheckConstraint("version >= 1", name="ck_organizations_version_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_organizations"),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
        schema="tenancy",
    )
    op.create_table(
        "memberships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("suspended_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint(
            "status IN ('pending','active','suspended','revoked')",
            name="ck_memberships_status_valid",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND activated_at IS NOT NULL) OR status <> 'active'",
            name="ck_memberships_activated_timestamp_consistent",
        ),
        sa.CheckConstraint(
            "(status = 'suspended' AND suspended_at IS NOT NULL) OR status <> 'suspended'",
            name="ck_memberships_suspended_timestamp_consistent",
        ),
        sa.CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL) OR status <> 'revoked'",
            name="ck_memberships_revoked_timestamp_consistent",
        ),
        sa.CheckConstraint("version >= 1", name="ck_memberships_version_positive"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["tenancy.organizations.id"],
            name="fk_memberships_organization_id_organizations",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["identity.users.id"], name="fk_memberships_user_id_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_memberships"),
        sa.UniqueConstraint(
            "organization_id", "user_id", name="uq_memberships_organization_id_user_id"
        ),
        schema="tenancy",
    )
    op.create_index(
        "ix_tenancy_memberships_user_status", "memberships", ["user_id", "status"], schema="tenancy"
    )
    op.create_index(
        "ix_tenancy_memberships_organization_status",
        "memberships",
        ["organization_id", "status"],
        schema="tenancy",
    )

    op.create_table(
        "audit_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid()),
        sa.Column("actor_user_id", sa.Uuid()),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.Uuid()),
        sa.Column("before_state", postgresql.JSONB()),
        sa.Column("after_state", postgresql.JSONB()),
        sa.Column("correlation_id", sa.String(128), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_records"),
        schema="audit",
    )
    op.create_index(
        "ix_audit_records_organization_occurred",
        "audit_records",
        ["organization_id", "occurred_at"],
        schema="audit",
    )
    op.create_table(
        "outbox_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid()),
        sa.Column("event_type", sa.String(128), nullable=False),
        sa.Column("aggregate_type", sa.String(64), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(1024)),
        sa.PrimaryKeyConstraint("id", name="pk_outbox_messages"),
        schema="messaging",
    )
    op.create_index(
        "ix_outbox_messages_unpublished",
        "outbox_messages",
        ["published_at", "created_at"],
        schema="messaging",
    )
    op.create_index(
        "ix_outbox_messages_organization",
        "outbox_messages",
        ["organization_id", "created_at"],
        schema="messaging",
    )

    _configure_security()


def _configure_security() -> None:
    op.execute("GRANT USAGE ON SCHEMA identity, tenancy, audit, messaging TO truefox_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON identity.users TO truefox_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE "
        "ON tenancy.organizations, tenancy.memberships TO truefox_app"
    )
    op.execute(
        "GRANT SELECT, INSERT ON audit.audit_records, messaging.outbox_messages TO truefox_app"
    )
    for table in (
        "identity.users",
        "tenancy.organizations",
        "tenancy.memberships",
        "audit.audit_records",
        "messaging.outbox_messages",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY users_controlled_access ON identity.users
        USING (id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
               OR current_setting('app.platform_operation', true) = 'true')
        WITH CHECK (id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                    OR current_setting('app.platform_operation', true) = 'true')
    """)
    op.execute("""
        CREATE POLICY organizations_tenant_isolation ON tenancy.organizations
        USING (id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid)
        WITH CHECK (id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid)
    """)
    for table in ("memberships",):
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON tenancy.{table}
            USING (organization_id = NULLIF(
                current_setting('app.current_organization_id', true), '')::uuid)
            WITH CHECK (organization_id = NULLIF(
                current_setting('app.current_organization_id', true), '')::uuid)
        """)
    for schema, table in (("audit", "audit_records"), ("messaging", "outbox_messages")):
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON {schema}.{table}
            USING (organization_id = NULLIF(
                current_setting('app.current_organization_id', true), '')::uuid
                OR (organization_id IS NULL
                    AND current_setting('app.platform_operation', true) = 'true'))
            WITH CHECK (organization_id = NULLIF(
                current_setting('app.current_organization_id', true), '')::uuid
                OR (organization_id IS NULL
                    AND current_setting('app.platform_operation', true) = 'true'))
        """)
    op.execute("""
        CREATE FUNCTION tenancy.list_principal_organizations(
            p_user_id uuid, p_after_id uuid, p_limit integer)
        RETURNS TABLE (
            id uuid, slug varchar, name varchar, status varchar,
            created_at timestamptz, updated_at timestamptz,
            suspended_at timestamptz, version integer)
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, identity, tenancy
        AS $function$
            SELECT o.id, o.slug, o.name, o.status, o.created_at, o.updated_at,
                   o.suspended_at, o.version
            FROM tenancy.organizations AS o
            JOIN tenancy.memberships AS m ON m.organization_id = o.id
            JOIN identity.users AS u ON u.id = m.user_id
            WHERE u.id = p_user_id AND u.status = 'active'
              AND m.status = 'active' AND o.status = 'active'
              AND (p_after_id IS NULL OR o.id > p_after_id)
            ORDER BY o.id
            LIMIT LEAST(GREATEST(p_limit, 1), 101)
        $function$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION tenancy.list_principal_organizations(uuid,uuid,integer) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "tenancy.list_principal_organizations(uuid,uuid,integer) TO truefox_app"
    )
    op.execute(
        "COMMENT ON TABLE audit.audit_records IS "
        "'Append-only audit trail; application role cannot update or delete records'"
    )
    op.execute(
        "COMMENT ON TABLE messaging.outbox_messages IS "
        "'Transactional outbox only; Prompt 2 has no publisher or consumer'"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS tenancy.list_principal_organizations(uuid,uuid,integer)")
    op.drop_table("outbox_messages", schema="messaging")
    op.drop_table("audit_records", schema="audit")
    op.drop_table("memberships", schema="tenancy")
    op.drop_table("organizations", schema="tenancy")
    op.drop_table("users", schema="identity")
    for schema in ("messaging", "audit", "tenancy", "identity"):
        op.execute(sa.text(f'DROP SCHEMA IF EXISTS "{schema}"'))
