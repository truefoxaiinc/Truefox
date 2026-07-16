# Prompt 2R acceptance matrix

| Review invariant or attack | Durable evidence |
|---|---|
| Runtime role attributes and forced RLS | `test_application_role_has_no_rls_bypass_and_all_sensitive_tables_force_rls` plus catalogue SQL in the review report |
| Missing context fails closed | `test_omitted_context_returns_no_tenant_rows` |
| Forged platform/user/tenant settings fail closed | `test_forged_or_tampered_session_context_fails_closed` |
| Signed context cannot be retargeted | `test_forged_or_tampered_session_context_fails_closed` |
| Malformed UUID settings fail safely | `test_forged_or_tampered_session_context_fails_closed` |
| ORM and direct SQL cross-tenant reads denied | `test_tenant_a_reads_only_own_organization_through_orm_and_unscoped_sql` |
| Cross-tenant insert/update/delete denied | `test_tenant_a_cannot_insert_update_or_delete_tenant_b` |
| Active user, membership, and organization required | `test_inactive_membership_or_user_is_denied_immediately`; `test_suspended_organization_denies_member_but_remains_visible_to_platform_admin` |
| Commit/pool reuse cleanup | `test_tenant_context_does_not_leak_through_pool_reuse` |
| Rollback and exception cleanup | `test_context_clears_after_rollback_and_exception` |
| Concurrent tenants remain isolated | `test_concurrent_tenant_transactions_remain_isolated` |
| Identity enumeration restricted | `test_runtime_role_cannot_enumerate_identity_or_mutate_append_only_records` |
| Audit/outbox UPDATE and DELETE denied | `test_runtime_role_cannot_enumerate_identity_or_mutate_append_only_records` |
| Runtime DDL, secret-key read, and SET ROLE denied | `test_runtime_role_lacks_ddl_role_and_security_key_privileges` |
| Invalid lifecycle timestamps rejected by PostgreSQL | `test_database_rejects_inconsistent_lifecycle_timestamps` |
| Business/audit/outbox atomic rollback | `test_business_audit_and_outbox_roll_back_together` |
| Optimistic stale update conflict | `test_optimistic_membership_update_detects_stale_version` |
| Duplicate slug and membership races | `test_duplicate_slug_race_creates_exactly_one_organization`; `test_duplicate_membership_race_creates_exactly_one_membership` |
| Revoked membership cannot reactivate | `test_revoked_membership_cannot_reactivate` |
| No public restore route | OpenAPI route allowlist in `test_openapi_exposes_only_intended_prompt2_operations` |
| Oversized and malformed cursor denial | `test_oversized_cursor_is_rejected_before_decoding`; `test_malformed_cursor_returns_stable_problem` |
| OpenAPI deterministic and drift checked | `test_openapi_generation_is_byte_deterministic`; `test_committed_openapi_matches_generated_application_contract` |
| One migration head and empty-database round trip | `test_prompt2_migration_upgrade_downgrade_reupgrade_and_single_head` |
| Production starts without migration URL | Prompt 1 settings tests plus optional `MIGRATION_DATABASE_URL`; final production configuration validation |
| Default authentication fails closed | `test_default_principal_dependency_returns_problem_401` |
| Exactly four Prompt 2 operations | `test_openapi_exposes_only_intended_prompt2_operations` |
| Domain/infrastructure boundaries | `test_domain_modules_do_not_import_fastapi_or_sqlalchemy`; architecture suite |

