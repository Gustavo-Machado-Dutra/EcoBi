from __future__ import annotations

from fastapi.testclient import TestClient


def test_application_shell_loads_onboarding_controller(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert '/static/onboarding.js' in response.text
    assert 'btn-open-onboarding' in response.text
    assert 'btn-open-onboarding-sidebar' in response.text


def test_onboarding_controller_is_served_as_local_static_asset(client: TestClient) -> None:
    response = client.get("/static/onboarding.js")

    assert response.status_code == 200
    assert 'function createApi()' in response.text
    assert 'view-scheduler' in response.text


def test_demo_triggers_removed_and_session_defaults_to_analyst(client: TestClient) -> None:
    shell = client.get("/")
    assert shell.status_code == 200
    for forbidden_id in (
        "btn-quick-demo-session",
        "btn-run-guided-demo",
        "btn-load-sample-piloto",
        "btn-load-sample-adverso",
        "btn-load-sample-curto",
        "btn-sim-preset-green",
        "btn-sync-watched-samples",
        "Carlos Silva",
        "carlos.silva@ecovarejo.com.br",
    ):
        assert forbidden_id not in shell.text

    app_js = client.get("/static/app.js")
    assert app_js.status_code == 200
    for forbidden_marker in (
        "btn-quick-demo-session",
        "btn-run-guided-demo",
        "btn-load-sample-piloto",
        "btn-sync-watched-samples",
        "loadSampleDataset",
        "Carlos Silva",
    ):
        assert forbidden_marker not in app_js.text

    marker = 'document.getElementById("form-session-auth")'
    start = app_js.text.index(marker)
    snippet = app_js.text[start : start + 400]
    assert '"analyst"' in snippet
    assert '"admin"' not in snippet


def test_import_view_wires_batch_import_controller_and_multiple_input(client: TestClient) -> None:
    shell = client.get("/")
    assert shell.status_code == 200
    assert '/static/batch_import.js' in shell.text
    assert 'id="dataset-file-input"' in shell.text
    assert 'multiple' in shell.text
    assert 'id="import-queue-list"' in shell.text

    batch_js = client.get("/static/batch_import.js")
    assert batch_js.status_code == 200
    assert "createBatchImportController" in batch_js.text
