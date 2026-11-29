"""Testes determinísticos da auditoria completa de algoritmos, unidades GHG Protocol,
agregação anual/multi-projeto, remoção de leakage preditivo e exportação Power BI.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import database
from backend.services import analytics, data_quality, multiproject, powerbi_generator, predictive, validation_engine


def _resolve_reference_sheets_dir() -> Path:
    runtime_root = Path(__file__).resolve().parents[1] / "data" / "runtime"
    if runtime_root.exists():
        for cand in sorted(runtime_root.glob("proj_*")):
            if (cand / "FactOperacoesMensais.csv").exists():
                return cand
    return runtime_root / "proj_3fa5f5486a5d"


REF_DIR = _resolve_reference_sheets_dir()


def _create_project(client: TestClient, auth_headers: Dict[str, str], name: str) -> str:
    resp = client.post(
        "/api/projects",
        json={"name": name, "sector": "Varejo", "currency": "BRL"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


def _upload_csv_bytes(
    client: TestClient,
    auth_headers: Dict[str, str],
    project_id: str,
    filename: str,
    content: bytes,
) -> Dict[str, Any]:
    resp = client.post(
        f"/api/projects/{project_id}/datasets/upload",
        files={"file": (filename, content, "text/csv")},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


# ============================================================================
# 1. Identidades Financeiras, Agregação Anual vs Média Simples & Zero-Denom
# ============================================================================

def test_financial_identities_annual_summary_and_zero_denominator_protection(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Confirma margem por agregação de somas brutas (nunca média simples) e proteção por zero."""
    pid = _create_project(client, auth_headers, "Auditoria Financeira Anual")
    # 2024: soma lucro = 10 + 40 = 50, soma RL = 100 + 200 = 300 -> agg = 16.67% (média simples = (10+20)/2 = 15.00%)
    # 2025: soma lucro = 60 + 20 = 80, soma RL = 200 + 200 = 400 -> agg = 20.00% (média simples = (30+10)/2 = 20.00%)
    # Total: 130 / 700 = 18.57%
    csv_bytes = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoFixo,CustoVariavel,CustoTotal,LucroOperacional\n"
        "2024-01,110.00,10.00,100.00,40.00,50.00,90.00,10.00\n"
        "2024-02,220.00,20.00,200.00,60.00,100.00,160.00,40.00\n"
        "2025-01,220.00,20.00,200.00,60.00,80.00,140.00,60.00\n"
        "2025-02,220.00,20.00,200.00,80.00,100.00,180.00,20.00\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "fin_anual.csv", csv_bytes)["dataset"]["id"]

    res = analytics.run_financial_esg_analysis(pid, ds_id)
    fin = res["financial_kpis"]
    assert fin["receita_bruta_total"] == 770.0
    assert fin["receita_liquida_total"] == 700.0
    assert fin["custo_total"] == 570.0
    assert fin["lucro_operacional_total"] == 130.0
    assert fin["margem_operacional_pct"] == 18.57
    assert fin["margem_liquida_pct"] == 18.57

    annual = {row["ano"]: row for row in res["annual_summary"]}
    assert annual["2024"]["receita_liquida"] == 300.0
    assert annual["2024"]["lucro_operacional"] == 50.0
    assert annual["2024"]["margem_operacional_pct"] == 16.67
    assert annual["2025"]["margem_operacional_pct"] == 20.0

    # Zero denominator: receita_liquida = 0 não gera divisão por zero
    pid_z = _create_project(client, auth_headers, "Auditoria Zero Denom")
    zero_csv = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoFixo,CustoVariavel,CustoTotal,LucroOperacional\n"
        "2025-01,100.0,100.0,0.0,10.0,0.0,10.0,-10.0\n"
        "2025-02,50.0,50.0,0.0,10.0,0.0,10.0,-10.0\n"
    ).encode("utf-8")
    ds_z = _upload_csv_bytes(client, auth_headers, pid_z, "fin_zero.csv", zero_csv)["dataset"]["id"]
    res_z = analytics.run_financial_esg_analysis(pid_z, ds_z)
    assert res_z["financial_kpis"]["margem_operacional_pct"] is None
    assert res_z["indicators"]["operating_margin_pct"]["status"] == "unavailable"


def test_multiproject_overview_weights_margin_by_net_revenue(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Margem consolidada multi-projeto deve usar receita_liquida como ponderador (nunca receita_bruta)."""
    p1 = _create_project(client, auth_headers, "MP Projeto A")
    p2 = _create_project(client, auth_headers, "MP Projeto B")

    ds1 = _upload_csv_bytes(
        client,
        auth_headers,
        p1,
        "p1.csv",
        (
            "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoTotal,LucroOperacional\n"
            "2025-01,1000.0,500.0,500.0,400.0,100.0\n"
        ).encode("utf-8"),
    )["dataset"]["id"]
    ds2 = _upload_csv_bytes(
        client,
        auth_headers,
        p2,
        "p2.csv",
        (
            "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoTotal,LucroOperacional\n"
            "2025-01,1000.0,0.0,1000.0,600.0,400.0\n"
        ).encode("utf-8"),
    )["dataset"]["id"]

    analytics.run_financial_esg_analysis(p1, ds1)
    analytics.run_financial_esg_analysis(p2, ds2)

    overview = multiproject.get_multiproject_overview()
    totals = overview["consolidated_totals"]
    # lucro_total = 100 + 400 = 500; receita_liquida_total = 500 + 1000 = 1500 -> 33.33% (se usasse bruta seria 25.0%)
    assert totals["receita_liquida_total"] == 1500.0
    assert totals["lucro_operacional_total"] == 500.0
    assert totals["margem_operacional_ponderada_pct"] == 33.33


# ============================================================================
# 2. Auditoria Crítica GHG Escopo 2 (1.000x), Escopo 3 & Créditos Separados
# ============================================================================

def test_scope2_1000x_scale_normalization_auto_vs_raw_reported_rejection(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Modo 'auto' detecta e normaliza escala 1.000x do Escopo 2 com ressalva; modo 'reported' bruto falha REG-ESG-04."""
    pid = _create_project(client, auth_headers, "GHG 1000x Test")
    # 10.000 kWh * 0.0000385 = 0.385 tCO2e; base informada com erro 1000x = 385.0 (kgCO2e/MWh)
    csv_bytes = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoFixo,CustoVariavel,CustoTotal,LucroOperacional,"
        "EnergiaKwh,CombustivelLitros,Scope1CO2eTons,Scope2CO2eTons,Scope3CO2eTons,TotalGrossEmissionsCO2eTons,CreditosCarbonoTCO2e,VolumeTotalEntregasUn\n"
        "2025-01,200000,20000,180000,50000,80000,130000,50000,10000,1000,2.68,385.0,0.50,388.18,1.50,0\n"
        "2025-02,220000,22000,198000,50000,90000,140000,58000,10000,1000,2.68,385.0,0.50,388.18,1.50,0\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "ghg_1000x.csv", csv_bytes)["dataset"]["id"]

    # 1. Modo auto: corrige 770.0 -> 0.4850 tCO2e (SIN MCTI 2025-01=0.0237, 2025-02=0.0248); total = 6.8450
    res_auto = analytics.run_financial_esg_analysis(pid, ds_id, emissions_mode="auto")
    esg_a = res_auto["esg_kpis"]
    assert esg_a["scope1_co2e_tons"] == 5.36
    assert esg_a["scope2_co2e_tons"] == 0.485
    assert esg_a["scope2_unit_normalized"] is True
    assert esg_a["scope3_co2e_tons"] == 1.0
    assert esg_a["total_gross_emissions_co2e_tons"] == 6.845
    assert esg_a["carbon_credits_acquired_tco2e"] == 3.0
    assert esg_a["credits_to_gross_emissions_ratio_pct"] == round((3.0 / 6.845) * 100.0, 2)
    assert res_auto["ghg_reconciliation"]["scope2_unit_scale_anomaly_1000x"] is True
    assert res_auto["ghg_reconciliation"]["reported"]["scope2_co2e_tons"] == 770.0
    assert len(res_auto["indicators"]["scope2_emissions"]["warnings"]) >= 1
    assert len(res_auto["indicators"]["scope3_emissions"]["warnings"]) >= 1

    val_auto = validation_engine.validate_analysis(pid, res_auto["analysis_id"])
    rules_auto = {r["rule"]: r for r in val_auto["rules_checked"]}
    assert rules_auto["REG-ESG-04"]["status"] == "WARNING"
    assert rules_auto["REG-ESG-05"]["status"] == "WARNING"
    assert val_auto["status"] == "APROVADO_COM_RESSALVAS"
    assert val_auto["validation_completeness"] == "COM_RESSALVAS"
    assert val_auto["can_publish_to_powerbi"] is True

    # 2. Modo 'reported' forçado: preserva bruto 770.0 e Validation Engine REJEITA via REG-ESG-04
    res_raw = analytics.run_financial_esg_analysis(pid, ds_id, emissions_mode="reported")
    assert res_raw["esg_kpis"]["scope2_co2e_tons"] == 770.0
    assert res_raw["esg_kpis"]["scope2_unit_normalized"] is False
    val_raw = validation_engine.validate_analysis(pid, res_raw["analysis_id"])
    rules_raw = {r["rule"]: r for r in val_raw["rules_checked"]}
    assert rules_raw["REG-ESG-04"]["status"] == "FAILED"
    assert val_raw["status"] == "REJEITADO"
    assert val_raw["validation_completeness"] == "REJEITADA"
    assert val_raw["can_publish_to_powerbi"] is False


# ============================================================================
# 3. Leakage Preditivo (.bfill removido) & Auditoria de FactPrevisoes
# ============================================================================

def test_predictive_exogenous_lags_do_not_backfill_future_values(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Variáveis exógenas com NaN inicial não devem usar bfill() para evitar data leakage."""
    import inspect

    src = inspect.getsource(predictive.run_predictive_analysis)
    assert ".bfill(" not in src

    pid = _create_project(client, auth_headers, "Predictive Anti-Leakage")
    rows = []
    for i in range(14):
        per = f"{2024 + (i // 12)}-{(i % 12) + 1:02d}"
        rev = 100000 + i * 2500
        # Primeiros 7 meses sem EnergiaKwh; se houvesse bfill() seriam preenchidos com 9999 do futuro
        eng = "" if i < 7 else str(9999 + i * 100)
        rows.append(f"{per},{rev},{eng}")
    csv_bytes = ("Periodo,ReceitaLiquida,EnergiaKwh\n" + "\n".join(rows) + "\n").encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "pred_no_bfill.csv", csv_bytes)["dataset"]["id"]

    res = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_id,
        time_column="Periodo",
        target_column="ReceitaLiquida",
        feature_columns=["EnergiaKwh"],
    )
    # Sem bfill(), apenas linhas 8..13 (6 pontos < 8) são válidas após lag_1 — sem vazamento do futuro
    assert res["status"] == "failed"
    assert res["data_sufficiency"]["available_points"] < 8


@pytest.mark.skipif(not (REF_DIR / "FactPrevisoes.csv").exists(), reason="FactPrevisoes.csv não encontrado.")
def test_reference_csvs_audit_fact_previsoes_and_annual_margins(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Audita FactOperacoesMensais.csv (2024/2025 anuais + Escopo 2 normalizado) e FactPrevisoes.csv."""
    df_prev = pd.read_csv(REF_DIR / "FactPrevisoes.csv")
    role = data_quality.classify_dataset_role(list(df_prev.columns), df=df_prev, filename="FactPrevisoes.csv")
    assert role["role"] == "forecast_fact"
    fa = role["forecast_audit"]
    assert fa["total_rows"] == 42
    assert fa["exact_duplicates_count"] == 18
    assert fa["repeated_period_target_count"] == 30
    assert fa["distinct_model_signatures"] == 3
    assert fa["bounds_ordered"] is True
    assert fa["all_beat_baseline"] is True
    assert fa["ambiguity_detected"] is True

    pid = _create_project(client, auth_headers, "Auditoria 4 Planilhas Exatas")
    ds_id = _upload_csv_bytes(
        client, auth_headers, pid, "FactOperacoesMensais.csv", (REF_DIR / "FactOperacoesMensais.csv").read_bytes()
    )["dataset"]["id"]
    res = analytics.run_financial_esg_analysis(pid, ds_id)

    annual = {a["ano"]: a for a in res["annual_summary"]}
    assert annual["2024"]["margem_operacional_pct"] == 18.98
    assert annual["2025"]["margem_operacional_pct"] == 22.28
    assert res["financial_kpis"]["margem_operacional_pct"] == 20.73
    assert res["esg_kpis"]["scope1_co2e_tons"] == 1095.5036
    assert res["esg_kpis"]["scope2_co2e_tons"] == 49.5196
    assert res["esg_kpis"]["scope3_co2e_tons"] == 12.4558
    assert res["esg_kpis"]["total_gross_emissions_co2e_tons"] == 1157.479
    assert res["esg_kpis"]["carbon_credits_acquired_tco2e"] == 921.76
    assert res["esg_kpis"]["credits_to_gross_emissions_ratio_pct"] == 79.64


# ============================================================================
# 4. Power BI Export: IdAnalise, Modelo, Ressalvas reais e Reconciliação
# ============================================================================

def test_powerbi_export_preserves_normalized_esg_aterro_and_real_validation_caveats(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Power BI bundle exporta IdAnalise/Modelo em FactPrevisoes, ResiduosAterroKg real e Ressalvas reais."""
    pid = _create_project(client, auth_headers, "Audit PowerBI Export")
    rows_pbi = []
    for idx in range(18):
        per = f"{2024 + (idx // 12)}-{(idx % 12) + 1:02d}"
        rb = 100000 + idx * 3000
        imp = 10000 + idx * 300
        rl = rb - imp
        cf = 30000
        cv = 40000 + idx * 1000
        ct = cf + cv
        lucro = rl - ct
        rows_pbi.append(
            f"{per},{rb},{imp},{rl},{cf},{cv},{ct},{lucro},10000,1000,5000,1800,2.68,385.0,0.40,388.08,1.0,0"
        )
    csv_bytes = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoFixo,CustoVariavel,CustoTotal,LucroOperacional,"
        "EnergiaKwh,CombustivelLitros,ResiduosGeradosKg,ResiduosAterroKg,"
        "Scope1CO2eTons,Scope2CO2eTons,Scope3CO2eTons,TotalGrossEmissionsCO2eTons,CreditosCarbonoTCO2e,VolumeTotalEntregasUn\n"
        + "\n".join(rows_pbi)
        + "\n"
    )

    ds_id = _upload_csv_bytes(client, auth_headers, pid, "pbi_norm.csv", csv_bytes.encode("utf-8"))["dataset"]["id"]
    fin_res = analytics.run_financial_esg_analysis(pid, ds_id)
    val_fin = validation_engine.validate_analysis(pid, fin_res["analysis_id"])
    assert val_fin["status"] == "APROVADO_COM_RESSALVAS"

    pred_res = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_id,
        time_column="Periodo",
        target_column="ReceitaLiquida",
        forecast_horizon=3,
    )
    val_pred = validation_engine.validate_analysis(pid, pred_res["analysis_id"])
    assert val_pred["status"] in ("APROVADO", "APROVADO_COM_RESSALVAS")

    pbi = powerbi_generator.generate_pbip_project(
        project_id=pid,
        analysis_ids=[fin_res["analysis_id"], pred_res["analysis_id"]],
        report_title="Audit PowerBI Export",
    )
    data_dir = Path(pbi["bundle_path"]) / "data"

    # Reconciliação de séries mensais com Scope 2 normalizado e ResiduosAterroKg preservado (1800 != 5000-3000)
    with open(data_dir / "FactOperacoesMensais.csv", encoding="utf-8") as f:
        ops_rows = list(csv.DictReader(f))
    assert len(ops_rows) == 18
    assert float(ops_rows[0]["ResiduosAterroKg"]) == 1800.0
    assert abs(sum(float(r["TotalGrossEmissionsCO2eTons"]) for r in ops_rows) - fin_res["esg_kpis"]["total_gross_emissions_co2e_tons"]) < 1e-3

    # FactPrevisoes tem IdAnalise e Modelo
    with open(data_dir / "FactPrevisoes.csv", encoding="utf-8") as f:
        prev_reader = csv.DictReader(f)
        assert "IdAnalise" in prev_reader.fieldnames
        assert "Modelo" in prev_reader.fieldnames
        prev_rows = list(prev_reader)
    assert len(prev_rows) == 3
    assert all(r["IdAnalise"] == pred_res["analysis_id"] for r in prev_rows)

    # DimValidacao traz ressalvas reais em Ressalvas (não apenas "[]")
    with open(data_dir / "DimValidacao.csv", encoding="utf-8") as f:
        val_rows = {r["IdAnalise"]: r for r in csv.DictReader(f)}
    assert "escala" in val_rows[fin_res["analysis_id"]]["Ressalvas"].lower() or "escopo 3" in val_rows[fin_res["analysis_id"]]["Ressalvas"].lower()
