# Prompt 02 acceptance matrix

Prompt 2 evidence is grouped below. Cross-tenant tests are marked both `integration` and `security`
and use the real non-superuser PostgreSQL application role.

| Requirement | Exact evidence |
|---|---|
| UUIDv7 validity, ordering, pre-persistence ownership | `test_uuid7_is_valid_version_seven_and_time_sortable`; `test_prompt2_entities_receive_uuid7_before_persistence` |
| Slug/email normalization and invalid slug rejection | `test_slug_normalization`; `test_invalid_slug_rejection`; `test_email_normalization_without_global_linking` |
| Identity external-key uniqueness/idempotency | `test_identity_external_key_requires_explicit_idempotency` |
| Membership transition matrix and revoked denial | `test_membership_transition_matrix`; `test_revoked_membership_cannot_reactivate`; `test_pending_membership_cannot_be_suspended`; `test_membership_lifecycle_records_audit_and_outbox` |
| Disabled user and inactive membership denial | `test_inactive_membership_or_user_is_denied_immediately` |
| Optimistic concurrency | `test_optimistic_membership_update_detects_stale_version` |
| Audit correlation and non-sensitive outbox | `test_identity_organization_membership_audit_and_outbox_are_atomic` |
| Audit/outbox/business atomic rollback | `test_business_audit_and_outbox_roll_back_together` |
| Duplicate slug and membership races | `test_duplicate_slug_race_creates_exactly_one_organization`; `test_duplicate_membership_race_creates_exactly_one_membership` |
| Default authentication behavior | `test_default_principal_dependency_returns_problem_401` |
| Admin create, 201, Location, conflict, correlation | `test_platform_admin_creates_organization_with_location_and_correlation`; `test_duplicate_slug_returns_stable_problem_409`; `test_prompt2_organization_api_with_real_postgresql` |
| Unknown fields, bounded limit, safe cursor | `test_unknown_create_fields_are_rejected`; `test_pagination_limit_is_bounded`; `test_malformed_cursor_returns_stable_problem` |
| Oversized cursor rejected before decoding | `test_oversized_cursor_is_rejected_before_decoding` |
| Privacy-preserving inaccessible tenant response | `test_inaccessible_organization_uses_privacy_preserving_404` |
| Principal list/get/current-membership API | `test_prompt2_organization_api_with_real_postgresql` |
| RLS own read and omitted-WHERE defence | `test_tenant_a_reads_only_own_organization_through_orm_and_unscoped_sql` |
| RLS cross-tenant insert/update/delete | `test_tenant_a_cannot_insert_update_or_delete_tenant_b` |
| Missing context, transaction cleanup, pooled reuse | `test_omitted_context_returns_no_tenant_rows`; `test_tenant_context_does_not_leak_through_pool_reuse` |
| Concurrent tenant isolation | `test_concurrent_tenant_transactions_remain_isolated` |
| Application role cannot bypass forced RLS | `test_application_role_has_no_rls_bypass_and_all_sensitive_tables_force_rls` |
| Forged/tampered context and malformed settings fail closed | `test_forged_or_tampered_session_context_fails_closed` |
| Runtime DDL/role/key access denied; audit/outbox append-only | `test_runtime_role_lacks_ddl_role_and_security_key_privileges`; `test_runtime_role_cannot_enumerate_identity_or_mutate_append_only_records` |
| Rollback/exception pool cleanup | `test_context_clears_after_rollback_and_exception` |
| Database lifecycle consistency | `test_database_rejects_inconsistent_lifecycle_timestamps` |
| Suspended organization policy and platform-admin visibility | `test_suspended_organization_denies_member_but_remains_visible_to_platform_admin` |
| Migration upgrade/downgrade/re-upgrade and one head | `test_prompt2_migration_upgrade_downgrade_reupgrade_and_single_head` |
| OpenAPI deterministic drift and route allowlist | `test_committed_openapi_matches_generated_application_contract`; `test_openapi_exposes_only_intended_prompt2_operations` |
| Repository/domain architecture boundaries | `test_tenant_repository_requires_non_optional_tenant_context`; `test_domain_modules_do_not_import_fastapi_or_sqlalchemy`; `test_identity_and_tenancy_do_not_import_later_business_modules` |
| No runtime schema creation, RLS disable, or auth bypass | `test_no_runtime_schema_creation_rls_disable_or_debug_principal_bypass` |
| Representative index availability | `test_representative_tenancy_queries_use_available_indexes` |
| Prompt 1 health, errors, logging, lifecycle | Existing Prompt 1 unit and integration suites remain unchanged and included in full `pytest`. |
