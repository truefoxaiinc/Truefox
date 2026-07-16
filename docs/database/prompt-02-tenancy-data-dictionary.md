# Prompt 2 identity and tenancy data dictionary

## Classification and ownership

| Schema/table | Classification | Tenant ownership | Mutation model |
|---|---|---|---|
| `identity.users` | confidential global identity | Global; controlled user/platform context | Optimistic versioning |
| `tenancy.organizations` | tenant master | `id` is tenant identifier | Optimistic versioning, forced RLS |
| `tenancy.memberships` | confidential access relationship | `organization_id` | Optimistic versioning, forced RLS |
| `audit.audit_records` | security audit | Nullable `organization_id`; null is platform scope | Append-only to application role |
| `messaging.outbox_messages` | internal integration metadata | Nullable `organization_id` | Insert-only foundation; no publisher yet |

## Columns and lifecycle constraints

### `identity.users`

Native UUIDv7 `id`; nonblank `issuer` and `subject`; nullable display `email`, indexed
`normalized_email`, and `display_name`; status `active`, `disabled`, or `deleted`; UTC-aware
`created_at`, `updated_at`, and nullable `disabled_at`; positive optimistic `version`. `(issuer,
subject)` is unique. Disabled status requires `disabled_at`. Email is not unique and never links an
identity by itself. Active rows require `disabled_at IS NULL`; disabled rows require the timestamp.
Passwords, tokens, and MFA material are prohibited.

### `tenancy.organizations`

UUIDv7 `id`; globally unique lowercase `slug` constrained to 3–63 alphanumeric/hyphen characters;
nonblank `name`; status `active`, `suspended`, or `closed`; UTC timestamps; nullable
`suspended_at`; positive `version`. Active rows require no suspension timestamp; suspended rows
require it. Closed rows may preserve historical suspension evidence. Primary-key and unique slug
indexes support lookup.

### `tenancy.memberships`

UUIDv7 `id`; required foreign keys `organization_id` and `user_id`; unique pair; status `pending`,
`active`, `suspended`, or `revoked`; UTC lifecycle timestamps; positive `version`. Active,
suspended, and revoked states require their corresponding timestamp. User/status and
organization/status indexes support access and listing queries. Pending rows have no lifecycle
timestamps; active rows require only activation; suspended rows preserve activation and require
suspension; revoked rows require revocation and may retain prior history. No role or permission
columns exist. Suspended-to-active restoration is not implemented in Prompt 2.

### `audit.audit_records`

UUIDv7 `id`; nullable tenant and actor IDs; action, resource type and optional resource UUID;
nullable JSONB before/after state; required correlation ID and UTC occurrence; JSONB metadata with
empty-object default. Application grants exclude update and delete. Audit state must be curated and
must not blindly copy request bodies or unrestricted personal profiles.

### `messaging.outbox_messages`

UUIDv7 `id`; nullable tenant; event and aggregate identifiers; schema version; non-sensitive JSONB
payload; UTC occurrence/creation/publication timestamps; attempt count and bounded last error.
Indexes support unpublished and tenant/time scans. Prompt 2 creates records transactionally but has
no publisher, queue, stream, or consumer.

## RLS and retention

All five tables have enabled and forced RLS. Tenant policies compare rows to transaction-local
settings with missing-value safety and an HMAC signature. Global identity and platform-scoped
audit/outbox operations use signed transaction-local platform context. Retention is
not yet automated: identity/tenancy records are retained for lifecycle history; audit and outbox
retention requires a future approved policy and must not be inferred by workers in Prompt 2.
