"""Replace forgeable tenant GUCs with signed transaction-local RLS context.

Revision ID: 0003_signed_rls_context
Revises: 0002_identity_tenancy_rls
"""

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_signed_rls_context"
down_revision: str | None = "0002_identity_tenancy_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    context_secret = op.get_context().config.attributes.get("rls_context_secret")
    if not isinstance(context_secret, str) or not context_secret:
        raise RuntimeError("RLS_CONTEXT_SECRET is required for migration 0003")
    key_hex = hashlib.sha256(context_secret.encode()).hexdigest()

    op.execute("CREATE SCHEMA IF NOT EXISTS security")
    op.execute("ALTER SCHEMA security OWNER TO truefox_security_owner")
    op.execute("REVOKE ALL ON SCHEMA security FROM PUBLIC")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA security")
    op.execute(
        """
        CREATE TABLE security.rls_context_key (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            key_hex text NOT NULL CHECK (length(key_hex) = 64)
        )
        """
    )
    op.get_bind().execute(
        sa.text("INSERT INTO security.rls_context_key (singleton, key_hex) VALUES (true, :key)"),
        {"key": key_hex},
    )
    op.execute("REVOKE ALL ON security.rls_context_key FROM PUBLIC, truefox_app")
    op.execute("ALTER TABLE security.rls_context_key OWNER TO truefox_security_owner")
    op.execute(
        """
        CREATE FUNCTION security.safe_setting_uuid(setting_name text)
        RETURNS uuid
        LANGUAGE plpgsql STABLE
        SET search_path = pg_catalog
        AS $function$
        DECLARE value text;
        BEGIN
            value := pg_catalog.current_setting(setting_name, true);
            IF value IS NULL OR value = '' THEN
                RETURN NULL;
            END IF;
            RETURN value::uuid;
        EXCEPTION WHEN invalid_text_representation THEN
            RETURN NULL;
        END
        $function$
        """
    )
    op.execute(
        """
        CREATE FUNCTION security.context_signature_valid(kind text)
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, security
        AS $function$
            SELECT coalesce(
                pg_catalog.current_setting('app.context_signature', true) =
                pg_catalog.encode(
                    security.hmac(
                        pg_catalog.convert_to(
                            CASE kind
                                WHEN 'tenant' THEN
                                    'tenant:' ||
                                    pg_catalog.current_setting('app.current_user_id', true) ||
                                    ':' ||
                                    pg_catalog.current_setting(
                                        'app.current_organization_id', true
                                    )
                                WHEN 'principal' THEN
                                    'principal:' ||
                                    pg_catalog.current_setting('app.current_user_id', true)
                                WHEN 'platform' THEN
                                    'platform:' ||
                                    coalesce(
                                        nullif(
                                            pg_catalog.current_setting(
                                                'app.current_user_id', true
                                            ),
                                            ''
                                        ),
                                        'system'
                                    )
                                ELSE NULL
                            END,
                            'UTF8'
                        ),
                        pg_catalog.decode(k.key_hex, 'hex'),
                        'sha256'
                    ),
                    'hex'
                ),
                false
            )
            FROM security.rls_context_key AS k
            WHERE k.singleton
        $function$
        """
    )
    op.execute(
        """
        CREATE FUNCTION security.tenant_access_valid()
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, security, identity, tenancy
        AS $function$
            SELECT security.context_signature_valid('tenant')
               AND EXISTS (
                    SELECT 1
                    FROM identity.users AS u
                    JOIN tenancy.memberships AS m ON m.user_id = u.id
                    JOIN tenancy.organizations AS o ON o.id = m.organization_id
                    WHERE u.id = security.safe_setting_uuid('app.current_user_id')
                      AND o.id = security.safe_setting_uuid(
                          'app.current_organization_id'
                      )
                      AND u.status = 'active'
                      AND m.status = 'active'
                      AND o.status = 'active'
               )
        $function$
        """
    )
    for signature in (
        "security.safe_setting_uuid(text)",
        "security.context_signature_valid(text)",
        "security.tenant_access_valid()",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"ALTER FUNCTION {signature} OWNER TO truefox_security_owner")
    op.execute("GRANT USAGE ON SCHEMA identity, tenancy TO truefox_security_owner")
    op.execute(
        "GRANT SELECT ON identity.users, tenancy.organizations, "
        "tenancy.memberships TO truefox_security_owner"
    )
    op.execute("GRANT USAGE ON SCHEMA security TO truefox_app")
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "security.safe_setting_uuid(text), "
        "security.context_signature_valid(text), "
        "security.tenant_access_valid() TO truefox_app"
    )
    _strengthen_lifecycle_constraints()


def _strengthen_lifecycle_constraints() -> None:
    op.execute(
        """
        DO $block$
        DECLARE constraint_name text;
        BEGIN
            SELECT c.conname INTO constraint_name
            FROM pg_catalog.pg_constraint AS c
            JOIN pg_catalog.pg_class AS t ON t.oid = c.conrelid
            JOIN pg_catalog.pg_namespace AS n ON n.oid = t.relnamespace
            WHERE n.nspname = 'identity' AND t.relname = 'users'
              AND c.conname LIKE '%disabled_timestamp_consistent';
            EXECUTE format(
                'ALTER TABLE identity.users DROP CONSTRAINT %I', constraint_name
            );
        END
        $block$
        """
    )
    op.execute(
        "ALTER TABLE identity.users ADD CONSTRAINT "
        "ck_users_disabled_timestamp_consistent CHECK ("
        "(status = 'active' AND disabled_at IS NULL) OR "
        "(status = 'disabled' AND disabled_at IS NOT NULL) OR "
        "status = 'deleted')"
    )
    op.execute(
        """
        DO $block$
        DECLARE constraint_name text;
        BEGIN
            SELECT c.conname INTO constraint_name
            FROM pg_catalog.pg_constraint AS c
            JOIN pg_catalog.pg_class AS t ON t.oid = c.conrelid
            JOIN pg_catalog.pg_namespace AS n ON n.oid = t.relnamespace
            WHERE n.nspname = 'tenancy' AND t.relname = 'organizations'
              AND c.conname LIKE '%suspended_timestamp_c%';
            EXECUTE format(
                'ALTER TABLE tenancy.organizations DROP CONSTRAINT %I',
                constraint_name
            );
        END
        $block$
        """
    )
    op.execute(
        "ALTER TABLE tenancy.organizations ADD CONSTRAINT "
        "ck_organizations_suspended_timestamp_consistent CHECK ("
        "(status = 'active' AND suspended_at IS NULL) OR "
        "(status = 'suspended' AND suspended_at IS NOT NULL) OR "
        "status = 'closed')"
    )
    op.execute(
        """
        DO $block$
        DECLARE constraint_name text;
        BEGIN
            FOR constraint_name IN
                SELECT c.conname
                FROM pg_catalog.pg_constraint AS c
                JOIN pg_catalog.pg_class AS t ON t.oid = c.conrelid
                JOIN pg_catalog.pg_namespace AS n ON n.oid = t.relnamespace
                WHERE n.nspname = 'tenancy' AND t.relname = 'memberships'
                  AND (
                    c.conname LIKE '%activated_timestamp_consistent'
                    OR c.conname LIKE '%suspended_timestamp_consistent'
                    OR c.conname LIKE '%revoked_timestamp_consistent'
                  )
            LOOP
                EXECUTE format(
                    'ALTER TABLE tenancy.memberships DROP CONSTRAINT %I',
                    constraint_name
                );
            END LOOP;
        END
        $block$
        """
    )
    op.execute(
        "ALTER TABLE tenancy.memberships ADD CONSTRAINT "
        "ck_memberships_lifecycle_timestamps_consistent CHECK ("
        "(status = 'pending' AND activated_at IS NULL "
        "AND suspended_at IS NULL AND revoked_at IS NULL) OR "
        "(status = 'active' AND activated_at IS NOT NULL "
        "AND suspended_at IS NULL AND revoked_at IS NULL) OR "
        "(status = 'suspended' AND activated_at IS NOT NULL "
        "AND suspended_at IS NOT NULL AND revoked_at IS NULL) OR "
        "(status = 'revoked' AND revoked_at IS NOT NULL))"
    )

    for schema, table, policy in (
        ("identity", "users", "users_controlled_access"),
        ("tenancy", "organizations", "organizations_tenant_isolation"),
        ("tenancy", "memberships", "memberships_tenant_isolation"),
        ("audit", "audit_records", "audit_records_tenant_isolation"),
        ("messaging", "outbox_messages", "outbox_messages_tenant_isolation"),
    ):
        op.execute(f"DROP POLICY {policy} ON {schema}.{table}")

    op.execute("REVOKE DELETE ON tenancy.organizations, tenancy.memberships FROM truefox_app")

    op.execute(
        """
        CREATE POLICY users_select ON identity.users FOR SELECT
        USING (
            (
                id = security.safe_setting_uuid('app.current_user_id')
                AND (
                    security.context_signature_valid('tenant')
                    OR security.context_signature_valid('principal')
                )
            )
            OR security.context_signature_valid('platform')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_insert ON identity.users FOR INSERT
        WITH CHECK (security.context_signature_valid('platform'))
        """
    )
    op.execute(
        """
        CREATE POLICY users_update ON identity.users FOR UPDATE
        USING (security.context_signature_valid('platform'))
        WITH CHECK (security.context_signature_valid('platform'))
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_select ON tenancy.organizations FOR SELECT
        USING (
            (
                id = security.safe_setting_uuid('app.current_organization_id')
                AND security.tenant_access_valid()
            )
            OR security.context_signature_valid('platform')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_insert ON tenancy.organizations FOR INSERT
        WITH CHECK (security.context_signature_valid('platform'))
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_update ON tenancy.organizations FOR UPDATE
        USING (
            (
                id = security.safe_setting_uuid('app.current_organization_id')
                AND security.tenant_access_valid()
            )
            OR security.context_signature_valid('platform')
        )
        WITH CHECK (
            id = security.safe_setting_uuid('app.current_organization_id')
            OR security.context_signature_valid('platform')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_select ON tenancy.memberships FOR SELECT
        USING (
            (
                organization_id =
                    security.safe_setting_uuid('app.current_organization_id')
                AND security.tenant_access_valid()
            )
            OR security.context_signature_valid('platform')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_insert ON tenancy.memberships FOR INSERT
        WITH CHECK (
            (
                organization_id =
                    security.safe_setting_uuid('app.current_organization_id')
                AND security.tenant_access_valid()
            )
            OR security.context_signature_valid('platform')
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_update ON tenancy.memberships FOR UPDATE
        USING (
            (
                organization_id =
                    security.safe_setting_uuid('app.current_organization_id')
                AND security.tenant_access_valid()
            )
            OR security.context_signature_valid('platform')
        )
        WITH CHECK (
            organization_id =
                security.safe_setting_uuid('app.current_organization_id')
            OR security.context_signature_valid('platform')
        )
        """
    )
    for schema, table in (("audit", "audit_records"), ("messaging", "outbox_messages")):
        op.execute(
            f"""
            CREATE POLICY {table}_select ON {schema}.{table} FOR SELECT
            USING (
                (
                    organization_id =
                        security.safe_setting_uuid('app.current_organization_id')
                    AND security.tenant_access_valid()
                )
                OR (
                    organization_id IS NULL
                    AND security.context_signature_valid('platform')
                )
            )
            """
        )
        op.execute(
            f"""
            CREATE POLICY {table}_insert ON {schema}.{table} FOR INSERT
            WITH CHECK (
                (
                    organization_id =
                        security.safe_setting_uuid('app.current_organization_id')
                    AND security.context_signature_valid('tenant')
                )
                OR security.context_signature_valid('platform')
            )
            """
        )

    op.execute("DROP FUNCTION tenancy.list_principal_organizations(uuid,uuid,integer)")
    op.execute(
        """
        CREATE FUNCTION tenancy.list_principal_organizations(
            p_after_id uuid, p_limit integer
        )
        RETURNS TABLE (
            id uuid, slug varchar, name varchar, status varchar,
            created_at timestamptz, updated_at timestamptz,
            suspended_at timestamptz, version integer
        )
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, security, identity, tenancy
        AS $function$
            SELECT o.id, o.slug, o.name, o.status, o.created_at, o.updated_at,
                   o.suspended_at, o.version
            FROM tenancy.organizations AS o
            JOIN tenancy.memberships AS m ON m.organization_id = o.id
            JOIN identity.users AS u ON u.id = m.user_id
            WHERE security.context_signature_valid('principal')
              AND u.id = security.safe_setting_uuid('app.current_user_id')
              AND u.status = 'active'
              AND m.status = 'active'
              AND o.status = 'active'
              AND (p_after_id IS NULL OR o.id > p_after_id)
            ORDER BY o.id
            LIMIT LEAST(GREATEST(p_limit, 1), 101)
        $function$
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION tenancy.list_principal_organizations(uuid,integer) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "tenancy.list_principal_organizations(uuid,integer) TO truefox_app"
    )
    op.execute(
        "ALTER FUNCTION tenancy.list_principal_organizations(uuid,integer) "
        "OWNER TO truefox_security_owner"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "tenancy.list_principal_organizations(uuid,integer) TO truefox_app"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION tenancy.list_principal_organizations(uuid,integer)")
    for schema, table in (
        ("identity", "users"),
        ("tenancy", "organizations"),
        ("tenancy", "memberships"),
        ("audit", "audit_records"),
        ("messaging", "outbox_messages"),
    ):
        policies = {
            ("identity", "users"): ("users_select", "users_insert", "users_update"),
            ("tenancy", "organizations"): (
                "organizations_select",
                "organizations_insert",
                "organizations_update",
            ),
            ("tenancy", "memberships"): (
                "memberships_select",
                "memberships_insert",
                "memberships_update",
            ),
            ("audit", "audit_records"): (
                "audit_records_select",
                "audit_records_insert",
            ),
            ("messaging", "outbox_messages"): (
                "outbox_messages_select",
                "outbox_messages_insert",
            ),
        }[(schema, table)]
        for policy in policies:
            op.execute(f"DROP POLICY {policy} ON {schema}.{table}")

    op.execute(
        """
        CREATE POLICY users_controlled_access ON identity.users
        USING (
            id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            OR current_setting('app.platform_operation', true) = 'true'
        )
        WITH CHECK (
            id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            OR current_setting('app.platform_operation', true) = 'true'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY organizations_tenant_isolation ON tenancy.organizations
        USING (
            id = NULLIF(
                current_setting('app.current_organization_id', true), ''
            )::uuid
        )
        WITH CHECK (
            id = NULLIF(
                current_setting('app.current_organization_id', true), ''
            )::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_tenant_isolation ON tenancy.memberships
        USING (
            organization_id = NULLIF(
                current_setting('app.current_organization_id', true), ''
            )::uuid
        )
        WITH CHECK (
            organization_id = NULLIF(
                current_setting('app.current_organization_id', true), ''
            )::uuid
        )
        """
    )
    for schema, table in (("audit", "audit_records"), ("messaging", "outbox_messages")):
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {schema}.{table}
            USING (
                organization_id = NULLIF(
                    current_setting('app.current_organization_id', true), ''
                )::uuid
                OR (
                    organization_id IS NULL
                    AND current_setting('app.platform_operation', true) = 'true'
                )
            )
            WITH CHECK (
                organization_id = NULLIF(
                    current_setting('app.current_organization_id', true), ''
                )::uuid
                OR (
                    organization_id IS NULL
                    AND current_setting('app.platform_operation', true) = 'true'
                )
            )
            """
        )
    op.execute(
        """
        CREATE FUNCTION tenancy.list_principal_organizations(
            p_user_id uuid, p_after_id uuid, p_limit integer
        )
        RETURNS TABLE (
            id uuid, slug varchar, name varchar, status varchar,
            created_at timestamptz, updated_at timestamptz,
            suspended_at timestamptz, version integer
        )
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
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION tenancy.list_principal_organizations(uuid,uuid,integer) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "tenancy.list_principal_organizations(uuid,uuid,integer) TO truefox_app"
    )
    op.execute("GRANT DELETE ON tenancy.organizations, tenancy.memberships TO truefox_app")
    op.execute("ALTER TABLE identity.users DROP CONSTRAINT ck_users_disabled_timestamp_consistent")
    op.execute(
        "ALTER TABLE identity.users ADD CONSTRAINT "
        "ck_users_disabled_timestamp_consistent CHECK ("
        "(status = 'disabled' AND disabled_at IS NOT NULL) OR status <> 'disabled')"
    )
    op.execute(
        "ALTER TABLE tenancy.organizations "
        "DROP CONSTRAINT ck_organizations_suspended_timestamp_consistent"
    )
    op.execute(
        "ALTER TABLE tenancy.organizations ADD CONSTRAINT "
        "ck_organizations_suspended_timestamp_consistent CHECK ("
        "(status = 'suspended' AND suspended_at IS NOT NULL) OR status <> 'suspended')"
    )
    op.execute(
        "ALTER TABLE tenancy.memberships "
        "DROP CONSTRAINT ck_memberships_lifecycle_timestamps_consistent"
    )
    op.execute(
        "ALTER TABLE tenancy.memberships ADD CONSTRAINT "
        "ck_memberships_activated_timestamp_consistent CHECK ("
        "(status = 'active' AND activated_at IS NOT NULL) OR status <> 'active')"
    )
    op.execute(
        "ALTER TABLE tenancy.memberships ADD CONSTRAINT "
        "ck_memberships_suspended_timestamp_consistent CHECK ("
        "(status = 'suspended' AND suspended_at IS NOT NULL) OR status <> 'suspended')"
    )
    op.execute(
        "ALTER TABLE tenancy.memberships ADD CONSTRAINT "
        "ck_memberships_revoked_timestamp_consistent CHECK ("
        "(status = 'revoked' AND revoked_at IS NOT NULL) OR status <> 'revoked')"
    )
    op.execute("DROP FUNCTION security.tenant_access_valid()")
    op.execute("DROP FUNCTION security.context_signature_valid(text)")
    op.execute("DROP FUNCTION security.safe_setting_uuid(text)")
    op.execute("DROP TABLE security.rls_context_key")
    op.execute("DROP EXTENSION pgcrypto")
    op.execute("DROP SCHEMA security")
