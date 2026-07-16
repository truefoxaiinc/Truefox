# Prompt 2R security review

Status: remediated and pending final validation.

## Threat model and security invariants

The protected assets are global identities, tenant organizations and memberships, append-only
audit records, transactional outbox messages, and the database roles that own or access them.
Attackers considered include buggy repository code, direct SQL executed with the runtime
credential, malicious cursor input, pooled-connection context leakage, concurrent updates, and
search-path or security-definer abuse.

Release-blocking invariants are:

- a global identity alone grants no tenant access;
- tenant access requires an active identity, active membership, active organization, and signed
  transaction-local context;
- missing, malformed, forged, or modified context fails closed;
- commit, rollback, exception, and pooled reuse clear context;
- the runtime role cannot bypass RLS, assume the migration role, perform DDL, access the RLS
  signing key, or update/delete audit and outbox rows;
- ordinary API registration remains limited to the four Prompt 2 organization operations;
- business, audit, and outbox state commit or roll back together.

## Principal finding and remediation

Migration `0002` trusted freely writable custom PostgreSQL settings. A holder of the runtime
database credential could set arbitrary tenant/user values or `app.platform_operation=true`.
Migration `0003_signed_rls_context` replaces that trust with HMAC-SHA256 signatures. The API holds
`RLS_CONTEXT_SECRET`; PostgreSQL stores only its SHA-256-derived HMAC key in
`security.rls_context_key`, to which `truefox_app` has no privileges. Raw GUCs remain transaction
local but are authorization inputs only when their signature verifies.

## Effective policy catalogue

All listed tables have both RLS and `FORCE ROW LEVEL SECURITY`.

| Table | Policy | Command | USING | WITH CHECK | Missing/forged context |
|---|---|---|---|---|---|
| `identity.users` | `users_select` | SELECT | own signed tenant/principal identity or signed platform context | n/a | zero rows |
| `identity.users` | `users_insert` | INSERT | n/a | signed platform context | denied |
| `identity.users` | `users_update` | UPDATE | signed platform context | signed platform context | denied |
| `tenancy.organizations` | `organizations_select` | SELECT | active tenant access for current organization or signed platform context | n/a | zero rows |
| `tenancy.organizations` | `organizations_insert` | INSERT | n/a | signed platform context | denied |
| `tenancy.organizations` | `organizations_update` | UPDATE | active tenant access or signed platform context | same tenant identifier or signed platform context | denied |
| `tenancy.memberships` | `memberships_select` | SELECT | active tenant access or signed platform context | n/a | zero rows |
| `tenancy.memberships` | `memberships_insert` | INSERT | n/a | active tenant access or signed platform context | denied |
| `tenancy.memberships` | `memberships_update` | UPDATE | active tenant access or signed platform context | tenant key unchanged or signed platform context | denied |
| `audit.audit_records` | `audit_records_select` | SELECT | active tenant access; platform scope for null tenant | n/a | zero rows |
| `audit.audit_records` | `audit_records_insert` | INSERT | n/a | signed matching tenant or signed platform context | denied |
| `messaging.outbox_messages` | `outbox_messages_select` | SELECT | active tenant access; platform scope for null tenant | n/a | zero rows |
| `messaging.outbox_messages` | `outbox_messages_insert` | INSERT | n/a | signed matching tenant or signed platform context | denied |

There are no DELETE policies. Runtime DELETE grants were revoked. Runtime UPDATE grants do not
exist for audit or outbox.

## Security-definer review

`tenancy.list_principal_organizations(uuid, integer)` remains `SECURITY DEFINER` because ordinary
RLS cannot discover multiple organizations before selecting a tenant. It derives the user from
signed principal context, uses no dynamic SQL, returns only organization fields, filters active
user/membership/organization state, clamps its limit, and fixes `search_path` to
`pg_catalog, security, identity, tenancy`. All references are schema-qualified. EXECUTE is revoked
from PUBLIC and granted only to `truefox_app`; the runtime role cannot alter or replace it.

Helper functions also use fixed search paths. They are owned by the membership-free,
`NOLOGIN` role `truefox_security_owner`. That role has `BYPASSRLS` solely to prevent recursive
policy evaluation inside the forced-RLS access-check function; it has no superuser, database,
replication, role-creation, or login capability and the runtime role cannot assume it. The secret
table and security schema have PUBLIC access revoked; the runtime role receives only schema USAGE
and EXECUTE on the three narrow helper functions required by policy evaluation.

## Context lifecycle

Application code signs `tenant:user:organization`, `principal:user`, or `platform:actor` and sets
the signature and identifiers with parameterized `set_config(..., true)`. Tests prove cleanup after
commit, rollback, exception, concurrent tenant transactions, and pooled reuse. Modifying any signed
field without recomputing the unavailable signature produces zero visible rows.

## Residual boundaries

The signing secret is an application infrastructure secret, not an end-user authentication
credential. Compromise of the full API process can obtain it; compromise of only the runtime
database credential cannot. Production must keep migration credentials out of the long-running API
and rotate `RLS_CONTEXT_SECRET` through a reviewed migration that updates the stored derived key.
