# ADR-004: Multi-tenancy and PostgreSQL row-level security

- Status: accepted
- Date: 2026-07-16

## Context

Tenant isolation must survive a missing application predicate and pooled connection reuse while
retaining a modular-monolith deployment and transactional consistency.

## Decision

Use a shared PostgreSQL database. Tenant-owned rows carry `organization_id`; organizations are
scoped by their own `id`. Application repositories require immutable `TenantContext`. Transactions
apply parameterized, transaction-local `app.current_organization_id`, `app.current_user_id`, and
`app.context_signature` settings through `set_config(..., true)`. Migration `0003` signs context
with an application-held secret and stores only its derived HMAC key in a locked database schema.
Forced RLS policies validate the signature and safely parse settings, so missing, malformed,
forged, or retargeted context returns no tenant rows.

Application authorization and active user/membership checks remain mandatory; RLS is defence in
depth, not the permission system. The API connects as fixed role `truefox_app`, which is explicitly
`NOSUPERUSER` and `NOBYPASSRLS`. Alembic uses a separately configured privileged migration URL.
Repositories cannot disable row security.

`identity.users` is global but protected by signed user/platform-operation context. Tenant
tables are `tenancy.organizations`, `tenancy.memberships`, tenant audit rows, and tenant outbox rows.
The narrowly defined security-definer organization-list function provides cross-tenant principal
discovery while deriving the principal from signed context and filtering active user, membership,
and organization state. It exposes no member directory.

## Consequences

Every tenant transaction must set context, and transaction boundaries are security boundaries.
Cross-tenant ORM, direct SQL, missing-context, concurrent-request, and pool-reuse tests are release
blocking. Administrative diagnostics and migrations must use the privileged path deliberately and
must never be reused for the running API.
