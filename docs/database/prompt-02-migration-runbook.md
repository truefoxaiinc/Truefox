# Prompt 2 migration runbook

## Prechecks

1. Confirm `prompt-01-pass` is the deployment baseline and the working release has one Alembic head.
2. Back up PostgreSQL and verify restore procedures.
3. Confirm fixed role `truefox_app` exists as
   `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS`.
4. Configure `MIGRATION_DATABASE_URL` separately from the API `DATABASE_URL`.
5. Configure a high-entropy `RLS_CONTEXT_SECRET` separately from both database passwords.
6. Run `uv lock --check`, static checks, migration round-trip, and cross-tenant security tests.

## Upgrade

```sh
docker compose exec -T control-plane alembic upgrade head
docker compose exec -T control-plane alembic current
docker compose exec -T control-plane alembic heads
```

The migration creates four schemas, five tables, constraints/indexes, least-privilege grants, a
controlled principal-organization query function, forced RLS policies, and signed-context
hardening. Migration `0003` rewrites no customer rows but validates existing lifecycle timestamp
constraints; invalid legacy rows must be corrected before deployment.

## Verification SQL

```sql
SELECT version_num FROM alembic_version;
SELECT schemaname, tablename, rowsecurity, forcerowsecurity
FROM pg_tables
WHERE schemaname IN ('identity','tenancy','audit','messaging');
SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname='truefox_app';
SELECT schemaname, tablename, policyname FROM pg_policies
WHERE schemaname IN ('identity','tenancy','audit','messaging');
```

As `truefox_app`, verify unscoped and unsigned forged-context queries return zero rows. Use the
application context API to establish signed transaction-local context and verify only the selected
tenant is visible. Commit and confirm all settings are absent on pooled reuse.

## Rollback and forward-fix policy

Downgrade is permitted only for an empty development/test database. It drops all Prompt 2 data:

```sh
alembic downgrade 0001_initial_empty
alembic upgrade head
```

Production prefers a forward fix. After customer data exists, schema evolution must use
expand/migrate/contract: add compatible structures, backfill with observable resumable work, switch
read/write paths, and remove obsolete structures only in a later release. Never downgrade through
data-bearing Prompt 2 tables.

## Post-deployment

Verify API health/readiness, non-root container identity, default unauthenticated HTTP 401, forced
RLS with the application role, audit/outbox atomicity, one Alembic head, and no unexpected public
OpenAPI operations.
