"""Testes completos de upload múltiplo, validação, duplicidade, isolamento e resiliência."""

from __future__ import annotations

import asyncio
import io
import json
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import config, database, memory_guard
from backend.services import data_quality


def _create_project(client: TestClient, headers: Dict[str, str], name: str = "Projeto Batch") -> str:
    resp = client.post(
        "/api/projects",
        json={"name": name, "sector": "Varejo", "currency": "BRL"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _make_xlsx_bytes(rows: List[Dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    return buf.getvalue()


def test_import_policy_endpoint_returns_limits_and_formats(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    resp = client.get("/api/system/import-policy", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed_extensions"] == [".csv", ".xlsx"]
    assert data["max_file_size_mb"] == config.MAX_UPLOAD_FILE_SIZE_MB
    assert data["max_batch_files"] == config.MAX_BATCH_UPLOAD_FILES
    assert data["max_concurrency"] == config.MAX_UPLOAD_CONCURRENCY
    assert data["supports_cancellation"] is True


def test_single_upload_returns_import_meta_and_preserves_contract(
    client: TestClient, auth_headers: Dict[str, str], sample_paths: Dict[str, Path]
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Single Regression")
    with sample_paths["piloto"].open("rb") as f:
        resp = client.post(
            f"/api/projects/{project_id}/datasets/upload",
            files={"file": ("piloto_single.csv", f, "text/csv")},
            headers=auth_headers,
        )
    assert resp.status_code == 201, resp.text
    payload = resp.json()
    assert payload["dataset"]["filename"] == "piloto_single.csv"
    assert payload["quality_report"]["dataset_id"] == payload["dataset"]["id"]
    assert payload["import_meta"]["status"] == "completed"
    assert payload["import_meta"]["import_id"].startswith("imp_")


def test_batch_upload_valid_csv_latin1_and_xlsx(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Batch CSV XLSX")
    csv_utf8 = "periodo,receita_bruta,custo_fixo\n2025-01,120000,30000\n2025-02,135000,31000\n".encode("utf-8")
    csv_latin1 = "periodo;receita_bruta;observacoes\n2025-03;140000;Operação São Paulo\n".encode("latin1")
    xlsx_bytes = _make_xlsx_bytes([
        {"periodo": "2025-04", "receita_bruta": 150000.0, "custo_fixo": 32000.0},
        {"periodo": "2025-05", "receita_bruta": 162000.0, "custo_fixo": 32500.0},
    ])

    resp = client.post(
        f"/api/projects/{project_id}/datasets/upload-batch",
        files=[
            ("files", ("vendas_utf8.csv", csv_utf8, "text/csv")),
            ("files", ("vendas_latin1.csv", csv_latin1, "text/csv")),
            ("files", ("vendas_abril.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["summary"] == {
        "total": 3,
        "completed": 3,
        "rejected": 0,
        "duplicate": 0,
        "failed": 0,
        "cancelled": 0,
    }
    assert [r["status"] for r in body["results"]] == ["completed", "completed", "completed"]
    assert len(database.list_datasets(project_id)) == 3


def test_batch_upload_partial_success_with_invalid_and_legacy_xls_files(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Parcial")
    valid_csv = b"periodo,receita_bruta\n2025-01,1000\n"
    fake_csv_exe = b"MZ\x90\x00\x03\x00\x00\x00binary_payload"
    legacy_xls = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1legacy_xls"

    resp = client.post(
        f"/api/projects/{project_id}/datasets/upload-batch",
        files=[
            ("files", ("bom.csv", valid_csv, "text/csv")),
            ("files", ("disfarcado.csv", fake_csv_exe, "text/csv")),
            ("files", ("legado.xls", legacy_xls, "application/vnd.ms-excel")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 207, resp.text
    body = resp.json()
    assert body["summary"]["total"] == 3
    assert body["summary"]["completed"] == 1
    assert body["summary"]["rejected"] == 2
    assert body["results"][0]["status"] == "completed"
    assert body["results"][1]["status"] == "rejected"
    assert body["results"][1]["error_code"] == "MALFORMED_CSV"
    assert body["results"][2]["status"] == "rejected"
    assert body["results"][2]["error_code"] == "UNSUPPORTED_FORMAT"
    assert ".xlsx" in body["results"][2]["guidance"].lower()

    datasets = database.list_datasets(project_id)
    assert len(datasets) == 1
    assert datasets[0]["filename"] == "bom.csv"
    assert len(list((config.DATA_DIR / project_id).iterdir())) == 1


def test_batch_upload_individual_processing_failure_does_not_abort_batch(
    client: TestClient, auth_headers: Dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Falha Isolada")
    original_profile = data_quality.profile_dataset_quality

    def flaky_profile(*, project_id: str, dataset_id: str, actor: str = "system") -> Dict[str, Any]:
        ds = database.get_dataset(dataset_id)
        if ds and ds["filename"] == "falha_no_perfil.csv":
            raise RuntimeError("Erro simulado durante perfilamento")
        return original_profile(project_id=project_id, dataset_id=dataset_id, actor=actor)

    monkeypatch.setattr(data_quality, "profile_dataset_quality", flaky_profile)

    resp = client.post(
        f"/api/projects/{project_id}/datasets/upload-batch",
        files=[
            ("files", ("ok_1.csv", b"periodo,receita_bruta\n2025-01,100\n", "text/csv")),
            ("files", ("falha_no_perfil.csv", b"periodo,receita_bruta\n2025-02,200\n", "text/csv")),
            ("files", ("ok_2.csv", b"periodo,receita_bruta\n2025-03,300\n", "text/csv")),
        ],
        headers=auth_headers,
    )
    assert resp.status_code == 207, resp.text
    body = resp.json()
    assert body["summary"]["completed"] == 2
    assert body["summary"]["failed"] == 1
    assert body["results"][0]["status"] == "completed"
    assert body["results"][1]["status"] == "failed"
    assert body["results"][2]["status"] == "completed"

    datasets = database.list_datasets(project_id)
    assert {d["filename"] for d in datasets} == {"ok_1.csv", "ok_2.csv"}
    assert len(list((config.DATA_DIR / project_id).iterdir())) == 2


def test_duplicate_sha256_blocked_while_same_filename_different_content_allowed(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Duplicidade")
    content_a = b"periodo,receita_bruta\n2025-01,5000\n"
    content_b = b"periodo,receita_bruta\n2025-02,7500\n"

    first = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("relatorio.csv", content_a, "text/csv")},
        headers=auth_headers,
    )
    assert first.status_code == 201

    # Mesmo conteúdo com nome diferente -> bloqueado (409)
    dup_resp = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("relatorio_copia.csv", content_a, "text/csv")},
        headers=auth_headers,
    )
    assert dup_resp.status_code == 409
    dup_body = dup_resp.json()
    assert dup_body["error_code"] == "DUPLICATE_DATASET"
    assert dup_body["existing_dataset"]["filename"] == "relatorio.csv"

    # Mesmo nome com conteúdo diferente -> aceito (201)
    diff_content = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("relatorio.csv", content_b, "text/csv")},
        headers=auth_headers,
    )
    assert diff_content.status_code == 201
    assert diff_content.json()["dataset"]["storage_path"] != first.json()["dataset"]["storage_path"]

    # Confirmação explícita com duplicate_policy=allow -> aceito (201)
    explicit_allow = client.post(
        f"/api/projects/{project_id}/datasets/upload?duplicate_policy=allow",
        files={"file": ("relatorio_copia.csv", content_a, "text/csv")},
        headers=auth_headers,
    )
    assert explicit_allow.status_code == 201
    assert len(database.list_datasets(project_id)) == 3

    audits = database.list_audit_logs(project_id=project_id, limit=50)
    assert any(a["action"] == "DATASET_DUPLICATE_BLOCKED" for a in audits)


def test_file_size_limit_and_batch_count_limit(
    client: TestClient, auth_headers: Dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Limites")
    monkeypatch.setattr(config, "get_max_upload_file_bytes", lambda: 100)

    oversize_csv = ("periodo,receita_bruta\n" + ("2025-01,1000\n" * 20)).encode("utf-8")
    resp_413 = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("grande.csv", oversize_csv, "text/csv")},
        headers=auth_headers,
    )
    assert resp_413.status_code == 413
    assert resp_413.json()["error_code"] == "FILE_TOO_LARGE"

    monkeypatch.setattr(config, "MAX_BATCH_UPLOAD_FILES", 2)
    small_csv = b"periodo,receita_bruta\n2025-01,10\n"
    resp_batch_limit = client.post(
        f"/api/projects/{project_id}/datasets/upload-batch",
        files=[
            ("files", ("a.csv", small_csv, "text/csv")),
            ("files", ("b.csv", small_csv, "text/csv")),
            ("files", ("c.csv", small_csv, "text/csv")),
        ],
        headers=auth_headers,
    )
    assert resp_batch_limit.status_code == 400
    assert "excede o limite máximo" in resp_batch_limit.json()["detail"].lower()


def test_project_isolation_and_viewer_rbac(
    client: TestClient,
    auth_headers: Dict[str, str],
    viewer_headers: Dict[str, str],
) -> None:
    proj_a = _create_project(client, auth_headers, "Projeto A")
    proj_b = _create_project(client, auth_headers, "Projeto B")
    shared_csv = b"periodo,receita_bruta\n2025-01,9999\n"

    up_a = client.post(
        f"/api/projects/{proj_a}/datasets/upload",
        files={"file": ("mesmo.csv", shared_csv, "text/csv")},
        headers=auth_headers,
    )
    assert up_a.status_code == 201

    # Mesmo conteúdo em outro projeto deve ser permitido (isolamento entre projetos)
    up_b = client.post(
        f"/api/projects/{proj_b}/datasets/upload",
        files={"file": ("mesmo.csv", shared_csv, "text/csv")},
        headers=auth_headers,
    )
    assert up_b.status_code == 201
    assert len(database.list_datasets(proj_a)) == 1
    assert len(database.list_datasets(proj_b)) == 1

    # Viewer não pode fazer upload individual ou em lote
    viewer_single = client.post(
        f"/api/projects/{proj_a}/datasets/upload",
        files={"file": ("v.csv", shared_csv, "text/csv")},
        headers=viewer_headers,
    )
    viewer_batch = client.post(
        f"/api/projects/{proj_a}/datasets/upload-batch",
        files=[("files", ("v.csv", shared_csv, "text/csv"))],
        headers=viewer_headers,
    )
    assert viewer_single.status_code == 403
    assert viewer_batch.status_code == 403


def test_xlsx_security_zip_slip_xxe_macro_and_path_traversal_filename(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Segurança XLSX")

    # 1. Zip Slip inside .xlsx
    zip_slip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_slip_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("../../evil.txt", "escape")
    resp_slip = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("slip.xlsx", zip_slip_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )
    assert resp_slip.status_code == 400
    assert resp_slip.json()["error_code"] == "XLSX_ZIP_SLIP"

    # 2. XXE payload inside .xlsx XML
    xxe_buf = io.BytesIO()
    with zipfile.ZipFile(xxe_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><Types/>')
        zf.writestr("xl/workbook.xml", "<workbook/>")
    resp_xxe = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("xxe.xlsx", xxe_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )
    assert resp_xxe.status_code == 400
    assert resp_xxe.json()["error_code"] == "XLSX_XXE_BLOCKED"

    # 3. Path traversal filename sanitized safely into project directory
    traversal_resp = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": ("../../seguro_nome.csv", b"periodo,receita_bruta\n2025-01,100\n", "text/csv")},
        headers=auth_headers,
    )
    assert traversal_resp.status_code == 201
    ds = traversal_resp.json()["dataset"]
    assert ds["filename"] == "seguro_nome.csv"
    assert Path(ds["storage_path"]).resolve().parent == (config.DATA_DIR / project_id).resolve()


def test_upload_concurrency_slot_bounds_parallel_workers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "MAX_UPLOAD_CONCURRENCY", 2)
    lock = threading.Lock()
    active = 0
    max_seen = 0

    def work(_: int) -> None:
        nonlocal active, max_seen
        with memory_guard.acquire_upload_slot():
            with lock:
                active += 1
                max_seen = max(max_seen, active)
            time.sleep(0.05)
            with lock:
                active -= 1

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(work, range(6)))

    assert max_seen <= 2


def test_memory_limit_and_interruption_handling_in_batch(
    client: TestClient, auth_headers: Dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = _create_project(client, auth_headers, "Projeto Interrupção e Memória")
    from backend import main as backend_main

    # 1. Simula interrupção após o primeiro arquivo do lote
    call_count = 0

    async def fake_stream_process(**kwargs: Any) -> Dict[str, Any]:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return await original_stream(**kwargs)
        raise asyncio.CancelledError("Cliente desconectado")

    original_stream = backend_main._stream_and_process_upload
    monkeypatch.setattr(backend_main, "_stream_and_process_upload", fake_stream_process)

    resp_cancel = client.post(
        f"/api/projects/{project_id}/datasets/upload-batch",
        files=[
            ("files", ("primeiro.csv", b"periodo,receita_bruta\n2025-01,10\n", "text/csv")),
            ("files", ("segundo.csv", b"periodo,receita_bruta\n2025-02,20\n", "text/csv")),
            ("files", ("terceiro.csv", b"periodo,receita_bruta\n2025-03,30\n", "text/csv")),
        ],
        headers=auth_headers,
    )
    assert resp_cancel.status_code == 207
    cancel_body = resp_cancel.json()
    assert cancel_body["summary"]["completed"] == 1
    assert cancel_body["summary"]["cancelled"] == 2
    assert [r["status"] for r in cancel_body["results"]] == ["completed", "cancelled", "cancelled"]
    assert len(database.list_datasets(project_id)) == 1

    # 2. Simula esgotamento de memória -> 503 sem apagar o dataset anterior
    monkeypatch.setattr(backend_main, "_stream_and_process_upload", original_stream)
    monkeypatch.setattr(
        memory_guard,
        "get_memory_status",
        lambda: {
            "ecobi_ram_used_mb": 8150.0,
            "ecobi_ram_budget_mb": 8192.0,
            "ecobi_ram_usage_percentage": 99.5,
            "host_total_ram_mb": 16384.0,
            "host_available_ram_mb": 10.0,
            "ollama_rss_mb": 0.0,
            "memory_alert_level": "CRITICAL",
            "can_run_heavy_analysis": False,
        },
    )

    resp_oom = client.post(
        f"/api/projects/{project_id}/datasets/upload-batch",
        files=[("files", ("sem_ram.csv", b"periodo,receita_bruta\n2025-04,40\n", "text/csv"))],
        headers=auth_headers,
    )
    assert resp_oom.status_code == 503
    assert len(database.list_datasets(project_id)) == 1
