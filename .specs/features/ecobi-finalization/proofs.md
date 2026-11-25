# ecobi-finalization proofs

**HEAD**: bd00502
**Tree**: clean
**Shell**: C:/Program Files/Git\bin\bash.exe
**Result**: 43 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run launcher / test_c21_windows_launcher_and_bootstrap_lifecycle PASSED` | pass |
| C1 | `run root-launcher / test_root_start_script_reaches_launcher_in_isolated_project_root PASSED` | pass |
| C1 | `run launcher-bind / test_launcher_rejects_network_bind_hosts_before_startup PASSED` | pass |
| C2 | `run local-ai / 5 passed` | pass |
| C2 | `run ollama-bootstrap / 21 passed` | pass |
| C3 | `run flows / test_c22_scheduled_connector_sync_and_concurrency_lock PASSED` | pass |
| C4 | `run flows / test_c23_scheduled_hmac_backup_retention_and_restore_trial PASSED` | pass |
| C5 | `run flows / test_c24_multiproject_dashboard_consolidation_and_rbac PASSED` | pass |
| C6 | `run onboarding / contextual guides cover all twelve existing views` | pass |
| C6 | `run onboarding / stored onboarding preferences are versioned and non-sensitive` | pass |
| C6 | `run onboarding / welcome and tour preserve non-modal keyboard navigation while help remains modal` | pass |
| C7 | `run shell / test_application_shell_loads_onboarding_controller PASSED` | pass |
| C7 | `run shell / test_onboarding_controller_is_served_as_local_static_asset PASSED` | pass |
| C7 | `run shell / test_quick_demo_session_uses_analyst_role PASSED` | pass |
| C8 | `run flows / test_corrupted_file_rejected_cleanly PASSED` | pass |
| C8 | `run flows / test_canonical_mapping_save_and_reapply PASSED` | pass |
| C9 | `run flows / test_simulation_outputs_separated_and_bounds_validated PASSED` | pass |
| C10 | `run flows / test_auth_session_lgpd_consent_and_401 PASSED` | pass |
| C10 | `run flows / test_pii_masking_and_lgpd_cascade_purge PASSED` | pass |
| C11 | `run quality / test_quality_mapping_table_keeps_accessible_labels_inside_scrollport PASSED` | pass |
| C11 | `run quality / test_pbip_deduplicates_repeated_analyses_preserving_source_period_rows PASSED` | pass |
| C12 | `run flows / test_financial_esg_deterministic_and_credit_separation PASSED` | pass |
| C13 | `run flows / test_assistant_api_endpoint PASSED` | pass |
| C14 | `run flows / test_temporal_split_and_insufficient_history PASSED` | pass |
| C15 | `run flows / test_rejected_analysis_blocks_powerbi_generation PASSED` | pass |
| C16 | `run flows / test_pbip_pbir_generation_and_reconciliation PASSED` | pass |
| C16 | `run quality / test_pbip_queryrefs_match_model_tables_and_m_promotes_headers PASSED` | pass |
| C17 | `run flows / test_scheduler_dispatches_persisted_due_job_once PASSED` | pass |
| C18 | `run suite / 93 passed` | pass |
| C19 | `run onboarding / general tour controls navigate only existing views, issue no controller-owned fetches, and pe` | pass |
| C19 | `run onboarding / general tour uses real navigation without business writes or project changes` | pass |
| C20 | `run api-e2e / test_api_journey_persists_project_import_quality_analysis_validation_and_powerbi PASSED` | pass |
| C21 | `run api-e2e / test_failed_reupload_with_existing_filename_preserves_dataset_file PASSED` | pass |
| C21 | `run reupload-collision / test_concurrent_same_filename_ingests_use_distinct_storage_paths PASSED` | pass |
| C22 | `run api-e2e / test_upload_under_tight_host_ram_and_clean_rollback_when_exhausted PASSED` | pass |
| C23 | `run root-launcher / test_start_ecobi_accepts_python_3_11_plus_and_checks_declared_imports PASSED` | pass |
| C23 | `run root-launcher / test_root_start_script_serves_health_and_onboarding_then_shuts_down_cleanly PASSED` | pass |
| C24 | `run resilience / 7 passed` | pass |
| Build | `node --check frontend/app.js` | pass |
| Build | `node --check frontend/onboarding.js` | pass |
| Build | `.venv/Scripts/python.exe -m compileall -q backend scripts` | pass |
| Build | `.venv/Scripts/python.exe -m json.tool audit-results.json > /dev/null` | pass |
| Build | `git diff --check` | pass |

## Output

`Run launcher` - exit 0

```
cachedir: .pytest_cache
rootdir: C:\Users\Pichau\Downloads\EcoBI
plugins: asyncio-1.5.0, anyio-4.9.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 11 items / 10 deselected / 1 selected

tests/test_phase4_packaging_scheduler_multiproject.py::test_c21_windows_launcher_and_bootstrap_lifecycle PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================= 1 passed, 10 deselected, 1 warning in 6.93s =================
```

`Run root-launcher` - exit 0

```
plugins: asyncio-1.5.0, anyio-4.9.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 3 items

tests/test_root_launcher.py::test_root_start_script_reaches_launcher_in_isolated_project_root PASSED [ 33%]
tests/test_root_launcher.py::test_start_ecobi_accepts_python_3_11_plus_and_checks_declared_imports PASSED [ 66%]
tests/test_root_launcher.py::test_root_start_script_serves_health_and_onboarding_then_shuts_down_cleanly PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 3 passed, 1 warning in 35.09s ========================
```

`Run launcher-bind` - exit 0

```
cachedir: .pytest_cache
rootdir: C:\Users\Pichau\Downloads\EcoBI
plugins: asyncio-1.5.0, anyio-4.9.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 10 items / 9 deselected / 1 selected

tests/test_local_network_security.py::test_launcher_rejects_network_bind_hosts_before_startup PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================= 1 passed, 9 deselected, 1 warning in 2.14s ==================
```

`Run local-ai` - exit 0

```
collecting ... collected 11 items / 6 deselected / 5 selected

tests/test_phase4_packaging_scheduler_multiproject.py::test_c25_local_ollama_readiness_accepts_only_installed_default_model PASSED [ 20%]
tests/test_phase4_packaging_scheduler_multiproject.py::test_c25_local_ollama_readiness_uses_fallback_when_model_is_missing PASSED [ 40%]
tests/test_phase4_packaging_scheduler_multiproject.py::test_c25_local_ollama_readiness_rejects_unapproved_destination PASSED [ 60%]
tests/test_phase4_packaging_scheduler_multiproject.py::test_c25_local_ollama_connection_failure_uses_fallback PASSED [ 80%]
tests/test_phase4_packaging_scheduler_multiproject.py::test_c25_external_ai_is_blocked_by_default PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================= 5 passed, 6 deselected, 1 warning in 4.05s ==================
```

`Run ollama-bootstrap` - exit 0

```
tests/test_ollama_bootstrap.py::test_empty_installer_and_download_error_are_rejected_cleanly PASSED [ 71%]
tests/test_ollama_bootstrap.py::test_low_disk_space_blocks_install_or_pull_cleanly PASSED [ 76%]
tests/test_ollama_bootstrap.py::test_http_api_probe_failure_or_missing_model_in_api_falls_back PASSED [ 80%]
tests/test_ollama_bootstrap.py::test_auto_approve_skips_prompts_and_completes_install_and_pull PASSED [ 85%]
tests/test_ollama_bootstrap.py::test_default_listener_filter_allows_absent_port_without_error PASSED [ 90%]
tests/test_ollama_bootstrap.py::test_installed_ollama_with_missing_model_pulls_model_without_reinstalling PASSED [ 95%]
tests/test_ollama_bootstrap.py::test_server_failing_to_start_falls_back_cleanly PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================= 21 passed, 1 warning in 32.49s ========================
```

`Run flows` - exit 0

```
tests/test_powerbi_generator.py::test_pbip_queryrefs_match_model_tables_and_m_promotes_headers PASSED [ 83%]
tests/test_security_memory_api.py::test_auth_session_lgpd_consent_and_401 PASSED [ 86%]
tests/test_security_memory_api.py::test_project_isolation_and_duplicate_conflict PASSED [ 89%]
tests/test_security_memory_api.py::test_pii_masking_and_lgpd_cascade_purge PASSED [ 91%]
tests/test_security_memory_api.py::test_memory_budget_psutil_and_9b_gate PASSED [ 94%]
tests/test_security_memory_api.py::test_legacy_user_token_authenticates_protected_route_and_rejects_invalid_tokens PASSED [ 97%]
tests/test_security_memory_api.py::test_session_expiration_and_revocation_remain_enforced PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 37 passed, 1 warning in 135.47s (0:02:15) ==================
```

`Run onboarding` - exit 0

```
✔ general guide covers all 18 documented topics in 5 chapters and module targets (2.6176ms)
✔ contextual guides cover all twelve existing views (2.3882ms)
✔ stored onboarding preferences are versioned and non-sensitive (0.4477ms)
✔ welcome and tour preserve non-modal keyboard navigation while help remains modal (1.2435ms)
✔ tour spotlight and panel remain within the viewport after resize (3.1935ms)
✔ general tour controls navigate only existing views, issue no controller-owned fetches, and persist completion (1.8169ms)
✔ general tour uses real navigation without business writes or project changes (12.7129ms)
ℹ tests 7
ℹ suites 0
ℹ pass 7
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 149.5085
```

`Run shell` - exit 0

```
plugins: asyncio-1.5.0, anyio-4.9.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 3 items

tests/test_finalization_frontend.py::test_application_shell_loads_onboarding_controller PASSED [ 33%]
tests/test_finalization_frontend.py::test_onboarding_controller_is_served_as_local_static_asset PASSED [ 66%]
tests/test_finalization_frontend.py::test_quick_demo_session_uses_analyst_role PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 3 passed, 1 warning in 2.64s =========================
```

`Run quality` - exit 0

```
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 4 items

tests/test_quality_overflow.py::test_quality_mapping_table_keeps_accessible_labels_inside_scrollport PASSED [ 25%]
tests/test_powerbi_generator.py::test_pbip_pbir_generation_and_reconciliation PASSED [ 50%]
tests/test_powerbi_generator.py::test_pbip_deduplicates_repeated_analyses_preserving_source_period_rows PASSED [ 75%]
tests/test_powerbi_generator.py::test_pbip_queryrefs_match_model_tables_and_m_promotes_headers PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 4 passed, 1 warning in 16.82s ========================
```

`Run suite` - exit 0

```
tests/test_security_memory_api.py::test_memory_budget_psutil_and_9b_gate PASSED [ 93%]
tests/test_security_memory_api.py::test_legacy_user_token_authenticates_protected_route_and_rejects_invalid_tokens PASSED [ 94%]
tests/test_security_memory_api.py::test_session_expiration_and_revocation_remain_enforced PASSED [ 95%]
tests/test_simulation.py::test_simulation_outputs_separated_and_bounds_validated PASSED [ 96%]
tests/test_validation_engine.py::test_rejected_analysis_blocks_powerbi_generation PASSED [ 97%]
tests/test_validation_engine.py::test_carbon_credit_offsetting_violation_triggers_rejection PASSED [ 98%]
tests/test_validation_engine.py::test_mathematical_discrepancy_triggers_rejection PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 93 passed, 1 warning in 328.09s (0:05:28) ==================
```

`Run api-e2e` - exit 0

```
plugins: asyncio-1.5.0, anyio-4.9.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 3 items

tests/test_finalization_e2e.py::test_failed_reupload_with_existing_filename_preserves_dataset_file PASSED [ 33%]
tests/test_finalization_e2e.py::test_api_journey_persists_project_import_quality_analysis_validation_and_powerbi PASSED [ 66%]
tests/test_finalization_e2e.py::test_upload_under_tight_host_ram_and_clean_rollback_when_exhausted PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 3 passed, 1 warning in 25.51s ========================
```

`Run reupload-collision` - exit 0

```
cachedir: .pytest_cache
rootdir: C:\Users\Pichau\Downloads\EcoBI
plugins: asyncio-1.5.0, anyio-4.9.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 6 items / 5 deselected / 1 selected

tests/test_data_quality.py::test_concurrent_same_filename_ingests_use_distinct_storage_paths PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================= 1 passed, 5 deselected, 1 warning in 2.80s ==================
```

`Run resilience` - exit 0

```
tests/test_resilience_recovery.py::test_launcher_rejects_port_occupied_by_other_service PASSED [ 14%]
tests/test_resilience_recovery.py::test_launcher_detects_running_ecobi_and_avoids_duplicate_process PASSED [ 28%]
tests/test_resilience_recovery.py::test_launcher_fails_safely_on_corrupted_sqlite_and_recovers_after_replace PASSED [ 42%]
tests/test_resilience_recovery.py::test_ensure_environment_raises_on_locked_sqlite PASSED [ 57%]
tests/test_resilience_recovery.py::test_wait_for_readiness_requires_both_health_and_frontend_root PASSED [ 71%]
tests/test_resilience_recovery.py::test_assistant_falls_back_on_ollama_500_oom_and_ignores_http_proxy PASSED [ 85%]
tests/test_resilience_recovery.py::test_connectors_xlsx_watched_directory_and_postgresql_redaction_on_missing_driver PASSED [100%]

============================== warnings summary ===============================
.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\Pichau\Downloads\EcoBI\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 7 passed, 1 warning in 24.97s ========================
```
