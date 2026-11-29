"""Testes end-to-end de operação real (sem dados de demonstração ou fallbacks artificiais)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from fastapi.testclient import TestClient

from backend.services import llm_agent


ROOT = Path(__file__).resolve().parents[1]


def _create_project(client: TestClient, auth_headers: Dict[str, str], name: str = "Operação Real S.A.") -> str:
    resp = client.post(
        "/api/projects",
        json={"name": name, "sector": "Indústria e Logística", "currency": "BRL", "retention_days": 365},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


def _upload_csv(
    client: TestClient,
    auth_headers: Dict[str, str],
    project_id: str,
    filename: str,
    csv_content: str,
) -> Dict[str, Any]:
    resp = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": (filename, csv_content.encode("utf-8"), "text/csv")},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def test_clean_empty_initial_state_and_demo_removal(client: TestClient, auth_headers: Dict[str, str]) -> None:
    assert not (ROOT / "samples").exists()
    assert not (ROOT / "scripts" / "seed_demo_data.py").exists()

    projects_resp = client.get("/api/projects", headers=auth_headers)
    assert projects_resp.status_code == 200
    assert projects_resp.json()["projects"] == []

    factors_resp = client.get("/api/emission-factors", headers=auth_headers)
    assert factors_resp.status_code == 200
    factors = factors_resp.json()["factors"]
    assert len(factors) >= 4

    project_id = _create_project(client, auth_headers)
    sample_endpoint_resp = client.post(
        f"/api/projects/{project_id}/datasets/load-sample",
        json={"sample_name": "piloto"},
        headers=auth_headers,
    )
    assert sample_endpoint_resp.status_code == 404


def test_dictionary_and_partial_financial_only_dataset_preserves_none_esg(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Financeiro Parcial Ltda")
    csv_data = (
        "periodo,receita_bruta,impostos_devolucoes,custo_fixo,custo_variavel\n"
        "2026-01,100000,10000,25000,30000\n"
        "2026-02,120000,12000,25000,35000\n"
        "2026-03,140000,14000,25000,40000\n"
    )
    uploaded = _upload_csv(client, auth_headers, project_id, "financeiro_real.csv", csv_data)
    dataset_id = uploaded["dataset"]["id"]

    dict_resp = client.get(
        f"/api/projects/{project_id}/datasets/dictionary?dataset_id={dataset_id}",
        headers=auth_headers,
    )
    assert dict_resp.status_code == 200
    dict_payload = dict_resp.json()
    assert dict_payload["readiness"]["financial"]["ready"] is True
    assert dict_payload["readiness"]["esg"]["ready"] is False
    assert dict_payload["readiness"]["predictive"]["ready"] is False

    fin_resp = client.post(
        f"/api/projects/{project_id}/analyze/financial-esg",
        json={"dataset_id": dataset_id},
        headers=auth_headers,
    )
    assert fin_resp.status_code == 200, fin_resp.text
    fin_data = fin_resp.json()

    assert fin_data["financial_kpis"]["receita_bruta_total"] == 360000.0
    assert fin_data["financial_kpis"]["receita_liquida_total"] == 324000.0
    assert fin_data["esg_kpis"]["scope1_co2e_tons"] is None
    assert fin_data["esg_kpis"]["scope2_co2e_tons"] is None
    assert fin_data["esg_kpis"]["scope3_co2e_tons"] is None
    assert fin_data["esg_kpis"]["total_gross_emissions_co2e_tons"] is None
    assert len(fin_data["unavailable_indicators"]) >= 3

    vals = client.get(f"/api/projects/{project_id}/validations", headers=auth_headers).json()["validations"]
    assert any(v["status"] != "REJEITADO" for v in vals)


def test_incompatible_dataset_rejected_on_financial_esg_analysis(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Incompativel S.A.")
    csv_data = (
        "codigo_item,categoria_texto,observacoes\n"
        "A01,Matéria administrativa,Sem métricas\n"
        "A02,Log interno,Registro textual\n"
    )
    uploaded = _upload_csv(client, auth_headers, project_id, "somente_texto.csv", csv_data)
    dataset_id = uploaded["dataset"]["id"]

    dict_resp = client.get(
        f"/api/projects/{project_id}/datasets/dictionary?dataset_id={dataset_id}",
        headers=auth_headers,
    )
    assert dict_resp.status_code == 200
    assert dict_resp.json()["readiness"]["financial"]["ready"] is False
    assert dict_resp.json()["readiness"]["esg"]["ready"] is False

    bad_resp = client.post(
        f"/api/projects/{project_id}/analyze/financial-esg",
        json={"dataset_id": dataset_id},
        headers=auth_headers,
    )
    assert bad_resp.status_code == 400


def test_environmental_metrics_water_raw_materials_direct_tkm_and_credit_isolation(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Industria Limpa S.A.")
    csv_data = (
        "periodo,receita_bruta,impostos_devolucoes,custo_fixo,custo_variavel,energia_kwh,combustivel_litros,consumo_agua_m3,materia_prima_kg,transporte_tkm,residuos_gerados_kg,residuos_reciclados_kg,creditos_carbono_tco2e\n"
        "2026-01,200000,20000,40000,50000,10000,500,120,2500,4000,600,450,5.0\n"
        "2026-02,220000,22000,40000,55000,12000,600,130,2700,5000,700,560,6.0\n"
    )
    uploaded = _upload_csv(client, auth_headers, project_id, "industrial_esg.csv", csv_data)
    dataset_id = uploaded["dataset"]["id"]

    res = client.post(
        f"/api/projects/{project_id}/analyze/financial-esg",
        json={"dataset_id": dataset_id},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    payload = res.json()

    esg = payload["esg_kpis"]
    assert esg["agua_total_m3"] == 250.0
    assert esg["materia_prima_total_kg"] == 5200.0
    assert esg["scope1_co2e_tons"] > 0
    assert esg["scope2_co2e_tons"] > 0
    assert esg["scope3_co2e_tons"] > 0
    expected_gross = round(esg["scope1_co2e_tons"] + esg["scope2_co2e_tons"] + esg["scope3_co2e_tons"], 4)
    assert abs(esg["total_gross_emissions_co2e_tons"] - expected_gross) <= 0.005
    # Créditos não devem abater as emissões brutas
    assert esg["carbon_credits_acquired_tco2e"] == 11.0
    assert esg["total_gross_emissions_co2e_tons"] != expected_gross - 11.0


def test_predictive_short_series_rejected_and_zero_targets_mape_safe(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "PredReal S.A.")
    short_csv = (
        "periodo,receita_bruta\n"
        "2026-01,1000\n"
        "2026-02,1100\n"
        "2026-03,1200\n"
        "2026-04,1300\n"
    )
    short_ds = _upload_csv(client, auth_headers, project_id, "curta.csv", short_csv)["dataset"]["id"]
    short_resp = client.post(
        f"/api/projects/{project_id}/analyze/predictive",
        json={"dataset_id": short_ds, "target_column": "receita_bruta", "time_column": "periodo"},
        headers=auth_headers,
    )
    assert short_resp.status_code == 200, short_resp.text
    short_data = short_resp.json()
    assert short_data["status"] == "failed"
    assert short_data["data_sufficiency"]["sufficient"] is False
    assert short_data["forecast"] == []

    # Série de 16 períodos contendo zeros no holdout não deve gerar inf/NaN em MAPE
    rows = ["periodo,receita_bruta,unidades_vendidas"]
    for idx in range(1, 17):
        period = f"2025-{idx:02d}" if idx <= 12 else f"2026-{idx - 12:02d}"
        val = 0.0 if idx in (13, 15) else float(1000 + idx * 50)
        rows.append(f"{period},{val},{10 + idx}")

    zero_ds = _upload_csv(client, auth_headers, project_id, "zeros_reais.csv", "\n".join(rows) + "\n")["dataset"]["id"]
    pred_resp = client.post(
        f"/api/projects/{project_id}/analyze/predictive",
        json={"dataset_id": zero_ds, "target_column": "receita_bruta", "time_column": "periodo", "model_type": "ridge"},
        headers=auth_headers,
    )
    assert pred_resp.status_code == 200, pred_resp.text
    metrics = pred_resp.json()["metrics"]
    assert metrics["mape_excluded_zeros"] >= 1
    assert metrics["model_wape"] is not None


def test_simulation_snapshot_water_waste_and_scenario_history_endpoint(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Simulador Real Ltda")
    csv_data = (
        "periodo,receita_bruta,custo_fixo,custo_variavel,energia_kwh,combustivel_litros,consumo_agua_m3,residuos_gerados_kg,residuos_reciclados_kg\n"
        "2026-01,100000,20000,30000,5000,200,100,400,200\n"
        "2026-02,110000,20000,32000,5200,210,110,420,210\n"
    )
    ds_id = _upload_csv(client, auth_headers, project_id, "sim_base.csv", csv_data)["dataset"]["id"]
    base = client.post(
        f"/api/projects/{project_id}/analyze/financial-esg",
        json={"dataset_id": ds_id},
        headers=auth_headers,
    ).json()

    sim_resp = client.post(
        f"/api/projects/{project_id}/simulate",
        json={
            "base_analysis_id": base["analysis_id"],
            "dataset_id": ds_id,
            "cost_reduction_pct": 10.0,
            "electricity_reduction_pct": 20.0,
            "water_reduction_pct": 15.0,
            "waste_reduction_pct": 25.0,
        },
        headers=auth_headers,
    )
    assert sim_resp.status_code == 200, sim_resp.text
    sim_data = sim_resp.json()
    assert sim_data["is_hypothetical"] is True
    assert sim_data["baseline_snapshot"]["base_analysis_id"] == base["analysis_id"]
    assert sim_data["baseline_snapshot"]["available_parameters"]["water_reduction_pct"] is True
    assert sim_data["baseline_snapshot"]["available_parameters"]["waste_reduction_pct"] is True
    assert sim_data["simulated_scenario"]["projected_water_m3"] is not None
    assert sim_data["simulated_scenario"]["projected_water_m3"] < sim_data["historical_values"]["agua_total_m3"]
    assert (
        sim_data["simulated_scenario"]["projected_waste_generated_kg"]
        < sim_data["historical_values"]["residuos_gerados_kg"]
    )
    assert sim_data["deltas"]["emissions_delta_tco2e"] < 0

    history_resp = client.get(f"/api/projects/{project_id}/simulations", headers=auth_headers)
    assert history_resp.status_code == 200
    assert history_resp.json()["count"] == 1
    assert history_resp.json()["simulations"][0]["simulation_id"] == sim_data["simulation_id"]


def test_llm_tool_router_never_fabricates_fallback_values(client: TestClient, auth_headers: Dict[str, str]) -> None:
    project_id = _create_project(client, auth_headers, "LLM Honesto S.A.")
    res = llm_agent.validate_and_execute_tool(
        project_id=project_id,
        tool_name="simulate_scenario",
        arguments={
            "project_id": project_id,
            "base_analysis_id": "anal_inexistente",
            "parameter_variations": {"cost_reduction_pct": 10.0},
        },
        actor="qa@ecobi.local",
    )
    assert str(res.get("status", "")).upper() in ("ERROR", "FAILED")
    assert res.get("simulation_id") != "sim_fallback_01"
    serialized = json.dumps(res)
    assert "1000000" not in serialized

    tools_called, answer = llm_agent._deterministic_local_router(
        project_id=project_id,
        message="Resuma a receita e emissões do projeto",
        dataset_id=None,
        actor="qa@ecobi.local",
    )
    assert isinstance(tools_called, list)
    assert "1000000" not in answer


def test_powerbi_export_includes_provenance_metadata_and_scoped_measures(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    project_id = _create_project(client, auth_headers, "Export Real BI")
    csv_data = (
        "periodo,receita_bruta,custo_fixo,custo_variavel\n"
        "2026-01,80000,20000,25000\n"
        "2026-02,95000,20000,28000\n"
    )
    ds_id = _upload_csv(client, auth_headers, project_id, "bi_real.csv", csv_data)["dataset"]["id"]
    fin = client.post(
        f"/api/projects/{project_id}/analyze/financial-esg",
        json={"dataset_id": ds_id},
        headers=auth_headers,
    ).json()

    pbi = client.post(
        f"/api/projects/{project_id}/powerbi/generate",
        json={"report_title": "Painel Corporativo Auditado", "analysis_ids": [fin["analysis_id"]]},
        headers=auth_headers,
    )
    assert pbi.status_code in (200, 201), pbi.text
    pbi_data = pbi.json()
    metadata_path = Path(pbi_data["bundle_dir"]) / "metadata.json"
    assert metadata_path.exists()
    meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert meta["source_datasets"][0]["dataset_id"] == ds_id
    assert "WAPE Modelo %" not in pbi_data.get("measures_included", [])
