# ADR-004: Multi-tenancy and PostgreSQL row-level security

- Status: accepted
- Date: 2026-07-16

## Context

Tenant isolation must survive a missing application predicate and pooled connection reuse while
retaining a modular-monolith deployment and transactional consistency.

## Decision

Use a shared PostgreSQL database. Tenant-owned rows carry `organization_id`; organizations are
scoped by their own `id`. Application repositories require immutable `TenantContext`. Transactions
apply parameterized, transaction-local `app.current_organization_id` and `app.current_user_id`
settings through `set_config(..., true)`. Forced RLS policies use safe `current_setting(..., true)`
handling, so missing context returns no tenant rows.

Application authorization and active user/membership checks remain mandatory; RLS is defence in
depth, not the permission system. The API connects as fixed role `truefox_app`, which is explicitly
`NOSUPERUSER` and `NOBYPASSRLS`. Alembic uses a separately configured privileged migration URL.
Repositories cannot disable row security.

`identity.users` is global but protected by controlled user/platform-operation context. Tenant
tables are `tenancy.organizations`, `tenancy.memberships`, tenant audit rows, and tenant outbox rows.
The narrowly defined security-definer organization-list function provides cross-tenant principal
discovery while filtering active user, membership, and organization state. It exposes no member
directory.

## Consequences

Every tenant transaction must set context, and transaction boundaries are security boundaries.
Cross-tenant ORM, direct SQL, missing-context, concurrent-request, and pool-reuse tests are release
blocking. Administrative diagnostics and migrations must use the privileged path deliberately and
must never be reused for the running API.
