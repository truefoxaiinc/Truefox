# Prompt 01 acceptance matrix

Status: verified by Prompt 1R. Integration-marked tests require the local Compose dependencies;
all other tests are isolated from Docker.

| # | Acceptance requirement | Exact automated evidence |
|---:|---|---|
| 1 | Live endpoint returns 200 | `test_live_response_and_generated_correlation_id` |
| 2 | Live response contains service and version | `test_live_response_and_generated_correlation_id` |
| 3 | Every response contains `X-Correlation-ID` | `test_every_response_contains_correlation_id`, `test_validation_errors_are_problem_json`, `test_unexpected_errors_are_sanitized` |
| 4 | Valid supplied correlation ID is preserved | `test_valid_correlation_id_is_preserved` |
| 5 | Missing correlation ID is generated | `test_live_response_and_generated_correlation_id` |
| 6 | Unsafe or oversized correlation ID is handled safely | `test_unsafe_correlation_id_is_replaced`, `test_oversized_correlation_id_is_replaced` |
| 7 | Validation errors use `application/problem+json` | `test_validation_errors_are_problem_json` |
| 8 | Unexpected errors do not leak stack traces | `test_unexpected_errors_are_sanitized` |
| 9 | Ready returns 200 with healthy dependencies | `test_ready_when_all_dependencies_are_healthy`, `test_compose_dependencies_and_readiness` |
| 10 | Ready returns 503 with unavailable dependency | `test_ready_is_sanitized_when_dependency_is_unavailable`, `test_ready_times_out_slow_dependency` |
| 11 | Database sessions close correctly | `test_database_session_closes_and_rolls_back` |
| 12 | Production rejects weak or missing secrets | `test_production_rejects_development_secrets` |
| 13 | Logs do not expose configured secrets | `test_settings_and_logs_mask_secrets`, `test_logging_redacts_embedded_urls_passwords_and_correlation_id` |

## Additional Prompt 1R evidence

| Review requirement | Exact automated evidence |
|---|---|
| Concurrent correlation context isolation | `test_correlation_context_isolated_between_concurrent_requests` |
| Correlation context cleanup | `test_correlation_context_is_cleared_after_request` |
| Readiness dependency timeout | `test_ready_times_out_slow_dependency` |
| Readiness response sanitization | `test_ready_is_sanitized_when_dependency_is_unavailable` |
| Import/application construction without infrastructure connection | `test_application_import_and_construction_do_not_initialize_infrastructure` |
| Partial startup cleanup | `test_partial_startup_failure_closes_initialized_resources` |
| Production permits explicit private/on-prem endpoints | `test_production_accepts_explicit_private_on_premises_endpoints` |
| Real PostgreSQL, Redis, and private bucket readiness | `test_compose_dependencies_and_readiness` |
