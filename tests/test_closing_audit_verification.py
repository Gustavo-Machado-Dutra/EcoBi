"""Testes complementares de fechamento: Escopo 2 SIN MCTI por período,
ausência comprovada de data leakage, persistência de governança pós-reinicialização e Power BI.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import database
from backend import main
from backend.services import (
    analytics,
    data_quality,
    powerbi_generator,
    predictive,
    sin_emission_factors,
    validation_engine,
)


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
# 1. Correção Metodológica Escopo 2 (SIN MCTI Mensal, Alternativa Anual & Metadados)
# ============================================================================

@pytest.mark.skipif(not (REF_DIR / "FactOperacoesMensais.csv").exists(), reason="FactOperacoesMensais.csv ausente.")
def test_scope2_sin_monthly_factors_recalculation_and_catalog_metadata(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Verifica schema exato (15 colunas = 5 estruturais + 10 metadados), 14 chaves de catálogo e recálculo mensal 2024-2025."""
    with database.get_db_context() as conn:
        pragma_cols = {
            row[1] if isinstance(row, tuple) else row["name"]
            for row in conn.execute("PRAGMA table_info(emission_factors);").fetchall()
        }
    expected_db_cols = {
        "id",
        "scope",
        "category",
        "unit",
        "created_at",
        "valid_period",
        "factor_value",
        "original_unit",
        "normalized_unit",
        "normalized_factor_value",
        "source",
        "obtained_at",
        "version",
        "methodology",
        "granularity",
    }
    assert pragma_cols == expected_db_cols
    assert len(pragma_cols) == 15

    catalog_records = sin_emission_factors.build_official_sin_emission_factors()
    assert len(catalog_records) == 37  # 12 (2024) + 12 (2025) + 10 (2026 jan-out) + 3 anuais (2023-2025)
    assert set(catalog_records[0].keys()) == expected_db_cols - {"created_at"}
    assert len(catalog_records[0].keys()) == 14

    ef_resp = client.get("/api/emission-factors", headers=auth_headers)
    assert ef_resp.status_code == 200
    factors = ef_resp.json()["factors"]
    sin_2024_01 = next(f for f in factors if f["valid_period"] == "2024-01")
    for required_col in (
        "valid_period",
        "factor_value",
        "original_unit",
        "normalized_unit",
        "normalized_factor_value",
        "source",
        "obtained_at",
        "version",
        "methodology",
        "granularity",
    ):
        assert sin_2024_01.get(required_col) not in (None, ""), f"Atributo ausente: {required_col}"
    assert sin_2024_01["factor_value"] == 0.0421
    assert sin_2024_01["original_unit"] == "tCO2/MWh"
    assert sin_2024_01["normalized_unit"] == "tCO2/kWh"

    # Garante que 2023 (0.0385) não está rotulado para 2024
    assert not any(
        str(f.get("valid_period")) == "2024" and float(f.get("factor_value", 0)) in (0.0385, 0.0000385)
        for f in factors
    )

    pid = _create_project(client, auth_headers, "Escopo 2 SIN Mensal MCTI")
    ds_id = _upload_csv_bytes(
        client, auth_headers, pid, "FactOperacoesMensais.csv", (REF_DIR / "FactOperacoesMensais.csv").read_bytes()
    )["dataset"]["id"]

    res = analytics.run_financial_esg_analysis(pid, ds_id)
    esg = res["esg_kpis"]
    annual = {a["ano"]: a for a in res["annual_summary"]}

    assert esg["scope2_co2e_tons"] == 49.5196
    assert annual["2024"]["scope2_co2e_tons"] == 25.1998
    assert annual["2025"]["scope2_co2e_tons"] == 24.3197
    assert esg["total_gross_emissions_co2e_tons"] == 1157.479
    assert esg["carbon_intensity_kg_per_brl_revenue"] == 0.0403
    assert esg["credits_to_gross_emissions_ratio_pct"] == 79.64
    assert res["ghg_reconciliation"]["reported"]["scope2_co2e_tons"] == 38014.9

    val = validation_engine.validate_analysis(pid, res["analysis_id"])
    assert val["status"] == "APROVADO_COM_RESSALVAS"
    pbi = powerbi_generator.generate_pbip_project(pid, [res["analysis_id"]], "SIN Mensal Reconciliado")
    assert abs(pbi["reconciliation"]["scope2_co2e_tons"] - 49.5196) < 1e-4
    assert abs(pbi["reconciliation"]["total_gross_emissions_co2e_tons"] - 1157.479) < 1e-4


@pytest.mark.skipif(not (REF_DIR / "FactOperacoesMensais.csv").exists(), reason="FactOperacoesMensais.csv ausente.")
def test_scope2_annual_fallback_caveat_and_no_2023_default_for_future_years(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Sem fatores mensais usa alternativa anual do mesmo ano com ressalva; sem fator no ano, não inventa 2023."""
    pid = _create_project(client, auth_headers, "SIN Fallback Anual e Futuro")
    ds_id = _upload_csv_bytes(
        client, auth_headers, pid, "FactOperacoesMensais.csv", (REF_DIR / "FactOperacoesMensais.csv").read_bytes()
    )["dataset"]["id"]

    # Remove fatores mensais (YYYY-MM) no banco isolado de teste para forçar alternativa anual 0.0545 (2024) e 0.0461 (2025)
    with database.get_db_context() as conn:
        conn.execute("DELETE FROM emission_factors WHERE granularity = 'monthly';")

    res_fb = analytics.run_financial_esg_analysis(pid, ds_id, emissions_mode="activity_based")
    esg_fb = res_fb["esg_kpis"]
    annual_fb = {a["ano"]: a for a in res_fb["annual_summary"]}
    assert esg_fb["scope2_co2e_tons"] == 49.3949
    assert annual_fb["2024"]["scope2_co2e_tons"] == 25.1463
    assert annual_fb["2025"]["scope2_co2e_tons"] == 24.2486
    assert len(res_fb["indicators"]["scope2_emissions"]["warnings"]) >= 1
    assert any("alternativa metodológica anual" in lim.lower() for lim in res_fb["limitations"])

    val_fb = validation_engine.validate_analysis(pid, res_fb["analysis_id"])
    rules_fb = {r["rule"]: r for r in val_fb["rules_checked"]}
    assert rules_fb["REG-ESG-03"]["status"] == "WARNING"
    assert val_fb["status"] == "APROVADO_COM_RESSALVAS"

    # Ano futuro (2027) sem fator SIN cadastrado NÃO reutiliza 2023 (0.0385) nem inventa valor
    future_csv = (
        "Periodo,ReceitaLiquida,EnergiaKwh\n"
        "2027-01,100000,10000\n"
        "2027-02,105000,12000\n"
    ).encode("utf-8")
    ds_fut = _upload_csv_bytes(client, auth_headers, pid, "futuro_sem_fator.csv", future_csv)["dataset"]["id"]
    res_fut = analytics.run_financial_esg_analysis(pid, ds_fut)
    assert res_fut["esg_kpis"]["scope2_co2e_tons"] is None
    assert res_fut["indicators"]["scope2_emissions"]["status"] == "incomplete"
    assert "2027-01" in (res_fut["indicators"]["scope2_emissions"].get("reason") or "")


# ============================================================================
# 2. Comprovação Adversarial de Ausência de Data Leakage Preditivo
# ============================================================================

def test_predictive_causal_isolation_against_extreme_future_spike_and_entities(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Injeção de pico extremo futuro (1e12) e múltiplas entidades não influenciam períodos anteriores."""
    pid = _create_project(client, auth_headers, "Anti-Leakage Adversarial")

    base_rows = []
    spike_rows = []
    for i in range(24):
        per = f"{2024 + (i // 12)}-{(i % 12) + 1:02d}"
        rev = 100000.0 + i * 3500.0
        eng = 40000.0 + i * 400.0
        base_rows.append(f"{per},{rev},{eng}")
        if i == 23:
            spike_rows.append(f"{per},{1e12},{1e12}")
        else:
            spike_rows.append(f"{per},{rev},{eng}")

    ds_base = _upload_csv_bytes(
        client, auth_headers, pid, "serie_base.csv", ("Periodo,ReceitaLiquida,EnergiaKwh\n" + "\n".join(base_rows) + "\n").encode("utf-8")
    )["dataset"]["id"]
    ds_spike = _upload_csv_bytes(
        client, auth_headers, pid, "serie_pico_futuro.csv", ("Periodo,ReceitaLiquida,EnergiaKwh\n" + "\n".join(spike_rows) + "\n").encode("utf-8")
    )["dataset"]["id"]

    pred_base = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_base,
        target_column="ReceitaLiquida",
        time_column="Periodo",
        feature_columns=["EnergiaKwh"],
    )
    pred_spike = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_spike,
        target_column="ReceitaLiquida",
        time_column="Periodo",
        feature_columns=["EnergiaKwh"],
    )

    # Folds de treino/validação e previsões anteriores ao ponto extremo final permanecem idênticos bit a bit
    assert pred_base["backtest_folds"] == pred_spike["backtest_folds"]
    assert pred_base["test_predictions"][:-1] == pred_spike["test_predictions"][:-1]

    # Datas brasileiras fora de ordem cronológica são ordenadas corretamente antes de split/lags
    unsorted_rows = [
        f"01/{(i % 12) + 1:02d}/{2024 + (i // 12)},{100000.0 + i * 2500.0}"
        for i in range(18)
    ]
    reversed_rows = list(reversed(unsorted_rows))
    ds_br = _upload_csv_bytes(
        client, auth_headers, pid, "datas_br_desordenadas.csv", ("Periodo,ReceitaLiquida\n" + "\n".join(reversed_rows) + "\n").encode("utf-8")
    )["dataset"]["id"]
    pred_br = predictive.run_predictive_analysis(pid, ds_br, target_column="ReceitaLiquida", time_column="Periodo")
    assert pred_br["status"] == "completed"
    # Primeiras 2 datas cronológicas (01/01/2024 e 01/02/2024) alimentam lag_1/lag_2; treino começa em 01/03/2024
    assert pred_br["temporal_split"]["train_start"] == "01/03/2024"
    assert pred_br["temporal_split"]["test_end"] == "01/06/2025"

    # Múltiplas entidades: isolamento estrito garante que pico de Filial B não vaze para Filial A
    multi_rows = []
    for i in range(16):
        per = f"{2024 + (i // 12)}-{(i % 12) + 1:02d}"
        multi_rows.append(f"{per},Filial A,{50000.0 + i * 1000.0}")
        multi_rows.append(f"{per},Filial B,{999999999.0 + i * 10000.0}")
    ds_ent = _upload_csv_bytes(
        client, auth_headers, pid, "multi_entidades.csv", ("Periodo,UnidadeOperacional,ReceitaLiquida\n" + "\n".join(multi_rows) + "\n").encode("utf-8")
    )["dataset"]["id"]
    pred_ent = predictive.run_predictive_analysis(
        pid,
        ds_ent,
        target_column="ReceitaLiquida",
        time_column="Periodo",
        entity_column="unidade_operacional",
        entity_value="Filial A",
    )
    assert pred_ent["status"] == "completed"
    assert all(p["predicted_value"] < 200000.0 for p in pred_ent["forecast"])


# ============================================================================
# 3. Persistência da Governança em Banco, API, Reinicialização e Power BI
# ============================================================================

def test_governance_persistence_across_all_four_states_restart_and_powerbi(
    client: TestClient, auth_headers: Dict[str, str], sample_paths: Dict[str, Path]
) -> None:
    """Valida todos os 4 estados de governança, bloqueio Power BI no REJEITADO e persistência após restart."""
    pid = _create_project(client, auth_headers, "Governanca Completa e Restart")

    # 1. COMPLETA -> APROVADO (todas as dimensões canônicas presentes, 0 indisponíveis)
    comp_rows = "\n".join(
        f"2025-{m:02d},200000,20000,180000,50000,70000,120000,60000,1000,5000,10000,120,1000,200,2000,1500,500,50,1000,5.0"
        for m in range(1, 7)
    )
    csv_comp = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoFixo,CustoVariavel,CustoTotal,LucroOperacional,"
        "UnidadesVendidas,QuantidadeProduzida,EnergiaKwh,ConsumoAguaM3,CombustivelLitros,TransporteTkm,"
        "ResiduosGeradosKg,ResiduosRecicladosKg,ResiduosAterroKg,DevolucoesLogisticaReversaUn,VolumeTotalEntregasUn,CreditosCarbonoTCO2e\n"
        + comp_rows
        + "\n"
    ).encode("utf-8")
    ds_comp = _upload_csv_bytes(
        client, auth_headers, pid, "completo_todas_colunas.csv", csv_comp
    )["dataset"]["id"]
    an_comp = analytics.run_financial_esg_analysis(pid, ds_comp)
    val_comp = validation_engine.validate_analysis(pid, an_comp["analysis_id"])
    assert an_comp["analysis_status"] == "complete"
    assert val_comp["status"] == "APROVADO"
    assert val_comp["validation_completeness"] == "COMPLETA"
    pbi_comp = powerbi_generator.generate_pbip_project(pid, [an_comp["analysis_id"]], "Export Completa")
    assert pbi_comp["validation_status"] == "APROVADO"

    # 2. PARCIAL -> APROVADO (sem água nem produção, mas sem falhas nem ressalvas)
    ds_part = _upload_csv_bytes(
        client, auth_headers, pid, "ecobi_varejo_piloto.csv", sample_paths["piloto"].read_bytes()
    )["dataset"]["id"]
    an_part = analytics.run_financial_esg_analysis(pid, ds_part)
    val_part = validation_engine.validate_analysis(pid, an_part["analysis_id"])
    assert an_part["analysis_status"] == "partial"
    assert val_part["status"] == "APROVADO"
    assert val_part["validation_completeness"] == "PARCIAL"
    pbi_part = powerbi_generator.generate_pbip_project(pid, [an_part["analysis_id"]], "Export Parcial")
    assert pbi_part["validation_status"] == "APROVADO"

    # 3. COM_RESSALVAS -> APROVADO_COM_RESSALVAS (Escopo 2 1000x auto + Escopo 3 sem entregas)
    cav_rows = "\n".join(
        f"2025-{m:02d},150000,15000,135000,40000,60000,100000,35000,10000,1000,2.68,385.0,0.40,388.08,1.0,0"
        for m in range(1, 7)
    )
    csv_cav = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ReceitaLiquida,CustoFixo,CustoVariavel,CustoTotal,LucroOperacional,"
        "EnergiaKwh,CombustivelLitros,Scope1CO2eTons,Scope2CO2eTons,Scope3CO2eTons,TotalGrossEmissionsCO2eTons,CreditosCarbonoTCO2e,VolumeTotalEntregasUn\n"
        + cav_rows
        + "\n"
    ).encode("utf-8")
    ds_cav = _upload_csv_bytes(client, auth_headers, pid, "ressalvas.csv", csv_cav)["dataset"]["id"]
    an_cav = analytics.run_financial_esg_analysis(pid, ds_cav, emissions_mode="auto")
    val_cav = validation_engine.validate_analysis(pid, an_cav["analysis_id"])
    assert val_cav["status"] == "APROVADO_COM_RESSALVAS"
    assert val_cav["validation_completeness"] == "COM_RESSALVAS"
    assert len(val_cav["caveats"]) >= 2
    pbi_cav = powerbi_generator.generate_pbip_project(pid, [an_cav["analysis_id"]], "Export Ressalvas")
    with open(Path(pbi_cav["bundle_path"]) / "data" / "DimValidacao.csv", encoding="utf-8") as f:
        dim_val_rows = list(csv.DictReader(f))
    assert dim_val_rows[0]["StatusValidacao"] == "APROVADO_COM_RESSALVAS"
    assert dim_val_rows[0]["Ressalvas"] != "Nenhuma"

    # 4. REJEITADA -> REJEITADO (modo reported bruto mantendo erro 1000x -> bloqueia Power BI)
    an_rej = analytics.run_financial_esg_analysis(pid, ds_cav, emissions_mode="reported")
    val_rej = validation_engine.validate_analysis(pid, an_rej["analysis_id"])
    assert val_rej["status"] == "REJEITADO"
    assert val_rej["validation_completeness"] == "REJEITADA"
    assert val_rej["can_publish_to_powerbi"] is False
    with pytest.raises(Exception):
        powerbi_generator.generate_pbip_project(pid, [an_rej["analysis_id"]], "Export Bloqueado")

    # Simula reinicialização completa da aplicação abrindo novo TestClient no mesmo banco SQLite
    database.init_db()
    with TestClient(main.app, base_url="http://127.0.0.1:8000", headers={"Origin": "http://127.0.0.1:8000"}) as fresh_client:
        list_resp = fresh_client.get(f"/api/projects/{pid}/validations", headers=auth_headers)
        assert list_resp.status_code == 200
        by_aid = {v["analysis_id"]: v for v in list_resp.json()["validations"]}

        assert by_aid[an_comp["analysis_id"]]["validation_completeness"] == "COMPLETA"
        assert by_aid[an_part["analysis_id"]]["validation_completeness"] == "PARCIAL"
        assert by_aid[an_cav["analysis_id"]]["validation_completeness"] == "COM_RESSALVAS"
        assert by_aid[an_cav["analysis_id"]]["caveats"] == val_cav["caveats"]
        assert by_aid[an_rej["analysis_id"]]["validation_completeness"] == "REJEITADA"
        assert by_aid[an_rej["analysis_id"]]["can_publish_to_powerbi"] is False


def test_scope2_sin_2026_partial_catalog_and_incomplete_unpublished_months(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Atualiza somente jan-out/2026 verificados em Inventario_2026_janout.xlsx; nov/dez/anual 2026 ficam incompletos."""
    expected_2026 = {
        "2026-01": 0.0458,
        "2026-02": 0.0490,
        "2026-03": 0.0486,
        "2026-04": 0.0331,
        "2026-05": 0.0312,
        "2026-06": 0.0453,
        "2026-07": 0.0517,
        "2026-08": 0.0471,
        "2026-09": 0.0462,
        "2026-10": 0.0493,
    }
    ef_resp = client.get("/api/emission-factors", headers=auth_headers)
    assert ef_resp.status_code == 200
    by_period = {f["valid_period"]: f for f in ef_resp.json()["factors"] if f.get("category") == "Energia Elétrica"}

    for period, val in expected_2026.items():
        assert period in by_period, f"Período oficial 2026 ausente: {period}"
        assert by_period[period]["factor_value"] == val
        assert by_period[period]["original_unit"] == "tCO2/MWh"
        assert by_period[period]["version"] == "MCTI-SIN-2026-mensal-jan-out"

    assert "2026-11" not in by_period
    assert "2026-12" not in by_period
    assert "2026" not in by_period

    pid = _create_project(client, auth_headers, "SIN 2026 Parcial")

    # 2026-01 e 2026-10 (10.000 kWh cada): (10 * 0.0458) + (10 * 0.0493) = 0.951 tCO2e
    ds_pub = _upload_csv_bytes(
        client,
        auth_headers,
        pid,
        "sin_2026_jan_out.csv",
        b"Periodo,ReceitaLiquida,EnergiaKwh\n2026-01,100000,10000\n2026-10,120000,10000\n",
    )["dataset"]["id"]
    res_pub = analytics.run_financial_esg_analysis(pid, ds_pub)
    assert res_pub["indicators"]["scope2_emissions"]["status"] == "calculated"
    assert res_pub["esg_kpis"]["scope2_co2e_tons"] == pytest.approx(0.951, abs=1e-6)

    # Inclusão de 2026-11 (ainda não publicado) mantém o indicador como incompleto sem inventar fallback
    ds_unpub = _upload_csv_bytes(
        client,
        auth_headers,
        pid,
        "sin_2026_com_novembro.csv",
        b"Periodo,ReceitaLiquida,EnergiaKwh\n2026-10,120000,10000\n2026-11,130000,10000\n",
    )["dataset"]["id"]
    res_unpub = analytics.run_financial_esg_analysis(pid, ds_unpub)
    assert res_unpub["esg_kpis"]["scope2_co2e_tons"] is None
    assert res_unpub["indicators"]["scope2_emissions"]["status"] == "incomplete"
    assert "2026-11" in (res_unpub["indicators"]["scope2_emissions"].get("reason") or "")


@pytest.mark.skipif(not (REF_DIR / "FactOperacoesMensais.csv").exists(), reason="FactOperacoesMensais.csv ausente.")
def test_scope2_and_total_gross_0001_difference_is_pure_rounding() -> None:
    """Comprova com precisão float64 que as diferenças de 0,0001 decorrem exclusivamente de arredondamento para 4 casas."""
    df = pd.read_csv(REF_DIR / "FactOperacoesMensais.csv")
    factors_24_25 = {
        **sin_emission_factors.MCTI_SIN_MONTHLY_FACTORS_2024,
        **sin_emission_factors.MCTI_SIN_MONTHLY_FACTORS_2025,
    }

    s2_by_year = {"2024": 0.0, "2025": 0.0}
    gross_by_year = {"2024": 0.0, "2025": 0.0}
    for row in df.to_dict(orient="records"):
        period = str(row["Periodo"])[:7]
        year = period[:4]
        s1 = float(row["Scope1CO2eTons"])
        s3 = float(row["Scope3CO2eTons"])
        kwh = float(row["EnergiaKwh"])
        s2 = (kwh / 1000.0) * factors_24_25[period]
        s2_by_year[year] += s2
        gross_by_year[year] += s1 + s2 + s3

    s2_tot_raw = s2_by_year["2024"] + s2_by_year["2025"]
    gross_tot_raw = gross_by_year["2024"] + gross_by_year["2025"]

    # Subtotais exibidos (4 casas) vs soma exata float64
    assert round(s2_by_year["2024"], 4) == 25.1998
    assert round(s2_by_year["2025"], 4) == 24.3197
    assert round(s2_tot_raw, 4) == 49.5196
    assert abs((round(s2_by_year["2024"], 4) + round(s2_by_year["2025"], 4)) - round(s2_tot_raw, 4)) == pytest.approx(0.0001, abs=1e-9)
    assert abs((s2_by_year["2024"] + s2_by_year["2025"]) - s2_tot_raw) < 1e-12

    assert round(gross_by_year["2024"], 4) == 615.4391
    assert round(gross_by_year["2025"], 4) == 542.0398
    assert round(gross_tot_raw, 4) == 1157.479
    assert abs((round(gross_by_year["2024"], 4) + round(gross_by_year["2025"], 4)) - round(gross_tot_raw, 4)) == pytest.approx(0.0001, abs=1e-9)
    assert abs((gross_by_year["2024"] + gross_by_year["2025"]) - gross_tot_raw) < 1e-12
