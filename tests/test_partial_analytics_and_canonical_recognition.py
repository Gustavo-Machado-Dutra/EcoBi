"""Testes determinísticos do motor Financeiro & ESG parcial, reconhecimento inteligente
de cabeçalhos e compatibilidade isolada com as 5 planilhas corporativas EcoBI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend import database
from backend.services import analytics, data_quality, validation_engine


def _resolve_reference_sheets_dir() -> Path:
    runtime_root = Path(__file__).resolve().parents[1] / "data" / "runtime"
    if runtime_root.exists():
        for cand in sorted(runtime_root.glob("proj_*")):
            if (cand / "FactOperacoesMensais.csv").exists():
                return cand
    return runtime_root / "proj_3fa5f5486a5d"


FIVE_SHEETS_DIR = _resolve_reference_sheets_dir()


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
# 1. Testes de Reconhecimento Inteligente & Normalização de Cabeçalhos
# ============================================================================

def test_canonical_header_normalization_pascal_camel_snake_accents_pt_en() -> None:
    """Reconhece ReceitaBruta, ReceitaLiquida, CustoFixo, EnergiaKwh, CombustivelLitros,
    ResiduosGeradosKg, Scope1CO2eTons e variações PascalCase/camelCase/snake_case/acentos/EN."""
    headers = [
        "Periodo",
        "ReceitaBruta",
        "ReceitaLiquida",
        "CustoFixo",
        "EnergiaKwh",
        "CombustivelLitros",
        "ResiduosGeradosKg",
        "Scope1CO2eTons",
        "Scope2CO2eTons",
        "Scope3CO2eTons",
        "TotalGrossEmissionsCO2eTons",
        "CreditosCarbonoTCO2e",
    ]
    res = data_quality.resolve_dataset_columns(headers)
    c2s = res["canonical_to_source"]
    assert res["ambiguities"] == []
    assert c2s["periodo"] == "Periodo"
    assert c2s["receita_bruta"] == "ReceitaBruta"
    assert c2s["receita_liquida"] == "ReceitaLiquida"
    assert c2s["custo_fixo"] == "CustoFixo"
    assert c2s["energia_kwh"] == "EnergiaKwh"
    assert c2s["combustivel_litros"] == "CombustivelLitros"
    assert c2s["residuos_gerados_kg"] == "ResiduosGeradosKg"
    assert c2s["scope1_co2e_tons"] == "Scope1CO2eTons"
    assert c2s["scope2_co2e_tons"] == "Scope2CO2eTons"
    assert c2s["scope3_co2e_tons"] == "Scope3CO2eTons"
    assert c2s["total_gross_emissions_co2e_tons"] == "TotalGrossEmissionsCO2eTons"
    assert c2s["creditos_carbono_tco2e"] == "CreditosCarbonoTCO2e"

    # Equivalência semântica entre convenções PT e EN
    variants = [
        ("ReceitaBruta", "receita_bruta"),
        ("receita_bruta", "receita_bruta"),
        ("Receita Bruta", "receita_bruta"),
        ("receita bruta", "receita_bruta"),
        ("gross_revenue", "receita_bruta"),
        ("Receita Líquida (R$)", "receita_liquida"),
        ("net_revenue", "receita_liquida"),
        ("fixedCost", "custo_fixo"),
        ("energy_kwh", "energia_kwh"),
        ("fuel_liters", "combustivel_litros"),
        ("waste_generated_kg", "residuos_gerados_kg"),
        ("scope1_emissions_tco2e", "scope1_co2e_tons"),
        ("Consumo Água m³", "consumo_agua_m3"),
    ]
    for raw_col, expected_canon in variants:
        single = data_quality.resolve_dataset_columns(["Periodo", raw_col])
        assert single["canonical_to_source"].get(expected_canon) == raw_col, f"Falha em '{raw_col}'"

    assert data_quality.extract_header_unit("EnergiaKwh") == "kWh"
    assert data_quality.extract_header_unit("CombustivelLitros") == "L"
    assert data_quality.extract_header_unit("ResiduosGeradosKg") == "kg"
    assert data_quality.extract_header_unit("CreditosCarbonoTCO2e") == "tCO2e"


# ============================================================================
# 2. Testes de Análise Parcial (12 cenários obrigatórios)
# ============================================================================

def test_partial_analysis_financial_only_and_environmental_only(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Dataset apenas financeiro e dataset apenas ambiental executam parcialmente sem bloquear."""
    pid = _create_project(client, auth_headers, "Parcial Fin e ESG")

    # 1. Apenas financeiro (PascalCase)
    fin_csv = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,CustoFixo,CustoVariavel\n"
        "2025-01,100000.0,10000.0,30000.0,40000.0\n"
        "2025-02,120000.0,12000.0,30000.0,45000.0\n"
    ).encode("utf-8")
    ds_fin = _upload_csv_bytes(client, auth_headers, pid, "so_financeiro.csv", fin_csv)["dataset"]["id"]
    resp_fin = client.post(
        f"/api/projects/{pid}/analyze/financial-esg",
        json={"dataset_id": ds_fin},
        headers=auth_headers,
    )
    assert resp_fin.status_code == 200, resp_fin.text
    data_fin = resp_fin.json()
    assert data_fin["analysis_status"] == "partial"
    assert data_fin["financial_kpis"]["receita_bruta_total"] == 220000.0
    assert data_fin["financial_kpis"]["receita_liquida_total"] == 198000.0
    assert data_fin["financial_kpis"]["lucro_operacional_total"] == 53000.0
    assert data_fin["indicators"]["energy_consumption"]["status"] == "unavailable"
    assert data_fin["indicators"]["water_consumption"]["status"] == "unavailable"

    # 2. Apenas ambiental (sem receita ou custos)
    esg_csv = (
        "Periodo,EnergiaKwh,CombustivelLitros,ResiduosGeradosKg,ResiduosRecicladosKg\n"
        "2025-01,10000.0,500.0,1000.0,750.0\n"
        "2025-02,12000.0,600.0,1200.0,960.0\n"
    ).encode("utf-8")
    ds_esg = _upload_csv_bytes(client, auth_headers, pid, "so_ambiental.csv", esg_csv)["dataset"]["id"]
    resp_esg = client.post(
        f"/api/projects/{pid}/analyze/financial-esg",
        json={"dataset_id": ds_esg},
        headers=auth_headers,
    )
    assert resp_esg.status_code == 200, resp_esg.text
    data_esg = resp_esg.json()
    assert data_esg["analysis_status"] == "partial"
    assert data_esg["financial_kpis"]["receita_bruta_total"] is None
    assert data_esg["indicators"]["gross_revenue"]["status"] == "unavailable"
    assert data_esg["esg_kpis"]["energia_total_kwh"] == 22000.0
    assert data_esg["esg_kpis"]["combustivel_total_litros"] == 1100.0
    assert data_esg["esg_kpis"]["taxa_reciclagem_pct"] == 77.73
    assert data_esg["esg_kpis"]["scope1_co2e_tons"] > 0
    assert data_esg["esg_kpis"]["scope2_co2e_tons"] > 0


def test_partial_analysis_combined_missing_water_and_production(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Dataset com finanças + ESG sem água e sem quantidade produzida calcula tudo o que é possível."""
    pid = _create_project(client, auth_headers, "Fin ESG Sem Agua Prod")
    csv_bytes = (
        "Periodo,ReceitaBruta,ReceitaLiquida,CustoTotal,LucroOperacional,EnergiaKwh,ResiduosGeradosKg,ResiduosRecicladosKg\n"
        "2025-01,500000,450000,320000,130000,25000,2000,1500\n"
        "2025-02,550000,495000,340000,155000,26000,2200,1760\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "fin_esg_sem_agua.csv", csv_bytes)["dataset"]["id"]
    res = analytics.run_financial_esg_analysis(pid, ds_id)

    assert res["analysis_status"] == "partial"
    assert res["indicators"]["gross_revenue"]["status"] == "calculated"
    assert res["indicators"]["net_revenue"]["value"] == 945000.0
    assert res["indicators"]["energy_consumption"]["value"] == 51000.0
    assert res["indicators"]["recycling_rate_pct"]["value"] == 77.62
    assert res["indicators"]["water_consumption"]["status"] == "unavailable"
    assert res["indicators"]["production_quantity"]["status"] == "unavailable"
    assert res["indicators"]["water_per_unit_produced"]["status"] == "unavailable"
    assert res["indicators"]["energy_per_unit_produced"]["status"] == "unavailable"
    assert res["indicators"]["emissions_per_unit_produced"]["status"] == "unavailable"
    assert res["esg_kpis"]["agua_total_m3"] is None
    assert res["esg_kpis"]["energia_por_unidade_produzida_kwh"] is None


def test_partial_analysis_missing_emission_factors_does_not_block_other_indicators(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Ausência de fatores de emissão no banco marca apenas Escopos como incomplete sem bloquear finanças/energia."""
    pid = _create_project(client, auth_headers, "Sem Fatores DB")
    csv_bytes = (
        "Periodo,ReceitaBruta,CustoFixo,EnergiaKwh,CombustivelLitros\n"
        "2025-01,100000,40000,10000,500\n"
        "2025-02,110000,40000,11000,550\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "sem_fatores.csv", csv_bytes)["dataset"]["id"]

    # Remove fatores no banco temporário isolado do teste
    with database.get_db_context() as conn:
        conn.execute("DELETE FROM emission_factors;")

    res = analytics.run_financial_esg_analysis(pid, ds_id)
    assert res["analysis_status"] == "partial"
    assert res["financial_kpis"]["receita_bruta_total"] == 210000.0
    assert res["esg_kpis"]["energia_total_kwh"] == 21000.0
    assert res["esg_kpis"]["combustivel_total_litros"] == 1050.0
    assert res["indicators"]["scope1_emissions"]["status"] == "incomplete"
    assert res["indicators"]["scope2_emissions"]["status"] == "incomplete"
    assert res["esg_kpis"]["scope1_co2e_tons"] is None


def test_reported_ghg_mode_no_double_counting_and_reconciliation(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Modo 1 usa emissões informadas sem somar atividades novamente; Modo 2 e reconciliação funcionam separados."""
    pid = _create_project(client, auth_headers, "Dual GHG Mode")
    csv_bytes = (
        "Periodo,ReceitaLiquida,EnergiaKwh,CombustivelLitros,Scope1CO2eTons,Scope2CO2eTons,Scope3CO2eTons,TotalGrossEmissionsCO2eTons,CreditosCarbonoTCO2e\n"
        "2025-01,200000,10000,1000,2.68,0.385,0.50,3.565,1.0\n"
        "2025-02,220000,10000,1000,2.68,0.385,0.50,3.565,1.0\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "ghg_dual.csv", csv_bytes)["dataset"]["id"]

    res_rep = analytics.run_financial_esg_analysis(pid, ds_id, emissions_mode="auto")
    assert res_rep["ghg_calculation_mode"] == "reported"
    assert res_rep["esg_kpis"]["scope1_co2e_tons"] == 5.36
    assert res_rep["esg_kpis"]["scope2_co2e_tons"] == 0.77
    assert res_rep["esg_kpis"]["scope3_co2e_tons"] == 1.0
    assert res_rep["esg_kpis"]["total_gross_emissions_co2e_tons"] == 7.13
    # Créditos separados jamais abatidos
    assert res_rep["esg_kpis"]["carbon_credits_acquired_tco2e"] == 2.0
    assert res_rep["ghg_reconciliation"] is not None
    assert res_rep["ghg_reconciliation"]["reported"]["total_gross_emissions_co2e_tons"] == 7.13

    res_act = analytics.run_financial_esg_analysis(pid, ds_id, emissions_mode="activity_based")
    assert res_act["ghg_calculation_mode"] == "activity_based"
    assert res_act["esg_kpis"]["scope1_co2e_tons"] == 5.36
    # 2025-01 (10 MWh * 0.0237) + 2025-02 (10 MWh * 0.0248) = 0.4850 tCO2e
    assert res_act["esg_kpis"]["scope2_co2e_tons"] == 0.485


def test_real_zeros_and_null_preservation_and_div_by_zero_protection(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Preserva 0.0 real (com alerta), preserva None para células vazias, e evita divisão por zero."""
    pid = _create_project(client, auth_headers, "Zeros e Nulos")
    csv_bytes = (
        "Periodo,ReceitaBruta,ImpostosDevolucoes,ResiduosGeradosKg,ResiduosRecicladosKg,DevolucoesLogisticaReversaUn,VolumeTotalEntregasUn\n"
        "2025-01,100000,10000,0.0,0.0,0.0,0.0\n"
        "2025-02,,12000,0.0,0.0,0.0,0.0\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "zeros_nulos.csv", csv_bytes)["dataset"]["id"]
    res = analytics.run_financial_esg_analysis(pid, ds_id)

    # Zero real preservado com ressalva
    assert res["operational_kpis"]["volume_total_entregas_total"] == 0.0
    assert res["operational_kpis"]["devolucoes_logistica_reversa_total"] == 0.0
    assert res["indicators"]["delivered_volume"]["status"] == "calculated"
    assert res["indicators"]["delivered_volume"]["value"] == 0.0
    assert len(res["indicators"]["delivered_volume"]["warnings"]) >= 1

    # Divisão por zero evitada
    assert res["operational_kpis"]["taxa_logistica_reversa_pct"] is None
    assert res["indicators"]["reverse_logistics_rate_pct"]["status"] == "unavailable"
    assert res["esg_kpis"]["taxa_reciclagem_pct"] is None

    # Célula vazia preservada como None (jamais 0.0!)
    assert res["monthly_series"][0]["receita_bruta"] == 100000.0
    assert res["monthly_series"][1]["receita_bruta"] is None


def test_ambiguous_columns_detected_and_not_silently_merged(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Colunas ambíguas geram alerta de ambiguidade e não sobrescrevem silenciosamente."""
    pid = _create_project(client, auth_headers, "Ambiguo")
    csv_bytes = (
        "Periodo,ReceitaBruta,Faturamento,EnergiaKwh\n"
        "2025-01,100000,98000,5000\n"
        "2025-02,110000,108000,5200\n"
    ).encode("utf-8")
    ds_id = _upload_csv_bytes(client, auth_headers, pid, "ambiguo.csv", csv_bytes)["dataset"]["id"]

    dict_resp = client.get(
        f"/api/projects/{pid}/datasets/dictionary?dataset_id={ds_id}",
        headers=auth_headers,
    )
    assert dict_resp.status_code == 200
    ambigs = dict_resp.json()["ambiguities"]
    assert any(a["canonical_field"] == "receita_bruta" for a in ambigs)

    # Energia ainda é calculada parcialmente; receita_bruta não foi escolhida arbitrariamente
    res = analytics.run_financial_esg_analysis(pid, ds_id)
    assert res["indicators"]["energy_consumption"]["status"] == "calculated"
    assert res["indicators"]["gross_revenue"]["status"] == "unavailable"
    assert len(res["ambiguities"]) >= 1


def test_dimension_only_and_incompatible_datasets_explain_cause(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """DimCalendario e tabela totalmente incompatível orientam o usuário sem quebrar silenciosamente."""
    pid = _create_project(client, auth_headers, "Dimensao e Incompativel")
    cal_csv = (
        "Periodo,Ano,Mes,NomeMes,AnoMes\n"
        "2024-01,2024,1,Jan,2024-01\n"
        "2024-02,2024,2,Fev,2024-02\n"
    ).encode("utf-8")
    ds_cal = _upload_csv_bytes(client, auth_headers, pid, "DimCalendario.csv", cal_csv)["dataset"]["id"]

    resp_cal = client.post(
        f"/api/projects/{pid}/analyze/financial-esg",
        json={"dataset_id": ds_cal},
        headers=auth_headers,
    )
    assert resp_cal.status_code == 400
    assert "dimensão temporal" in resp_cal.json()["detail"].lower()

    bad_csv = "Codigo,SetorNome,Nota\nX1,Admin,Sem valores\n".encode("utf-8")
    ds_bad = _upload_csv_bytes(client, auth_headers, pid, "incompativel.csv", bad_csv)["dataset"]["id"]
    resp_bad = client.post(
        f"/api/projects/{pid}/analyze/financial-esg",
        json={"dataset_id": ds_bad},
        headers=auth_headers,
    )
    assert resp_bad.status_code == 400
    assert "incompatível" in resp_bad.json()["detail"].lower()


def test_relationship_validation_prevents_cartesian_multiplication_and_table_mixing() -> None:
    """Valida cardinalidade N:1 FactOperacoesMensais->DimCalendario e bloqueia mistura de tabelas."""
    fact_df = pd.DataFrame({"Periodo": ["2024-01", "2024-02"], "ReceitaBruta": [100.0, 200.0]})
    cal_df = pd.DataFrame({"Periodo": ["2024-01", "2024-02", "2024-03"], "Ano": [2024, 2024, 2024]})
    dup_cal_df = pd.DataFrame({"Periodo": ["2024-01", "2024-01"], "Ano": [2024, 2024]})
    prev_df = pd.DataFrame({"Periodo": ["2024-01", "2024-02"], "ValorPrevisto": [110.0, 210.0]})

    ok_rel = data_quality.validate_dataset_relationship(
        fact_df, cal_df, "operational_fact", "calendar_dimension"
    )
    assert ok_rel["valid"] is True
    assert ok_rel["join_allowed"] is True
    assert ok_rel["cardinality"] == "1:1"

    bad_dup = data_quality.validate_dataset_relationship(
        fact_df, dup_cal_df, "operational_fact", "calendar_dimension"
    )
    assert bad_dup["join_allowed"] is False

    bad_mix = data_quality.validate_dataset_relationship(
        fact_df, prev_df, "operational_fact", "forecast_fact"
    )
    assert bad_mix["valid"] is False
    assert bad_mix["join_allowed"] is False


# ============================================================================
# 3. Validação Integrada Isolada com as 5 Planilhas Reais Fornecidas
# ============================================================================

@pytest.mark.skipif(not FIVE_SHEETS_DIR.exists(), reason="Planilhas de referência não localizadas.")
def test_isolated_five_spreadsheets_compatibility_and_validation(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Importa as planilhas reais em projeto temporário isolado e valida todos os critérios da Seção 15."""
    pid = _create_project(client, auth_headers, "Validacao Planilhas Isolada")

    expected_roles = {
        "FactOperacoesMensais.csv": "operational_fact",
        "DimCalendario.csv": "calendar_dimension",
        "FactPrevisoes.csv": "forecast_fact",
        "FactSimulacoes.csv": "simulation_fact",
        "DimValidacao.csv": "validation_dimension",
    }
    uploaded_ids: Dict[str, str] = {}
    for fname in expected_roles:
        fpath = FIVE_SHEETS_DIR / fname
        if fpath.exists():
            res_up = _upload_csv_bytes(client, auth_headers, pid, fname, fpath.read_bytes())
            uploaded_ids[fname] = res_up["dataset"]["id"]

    assert "FactOperacoesMensais.csv" in uploaded_ids
    assert "DimCalendario.csv" in uploaded_ids

    # Verifica papéis e relacionamentos seguros entre as planilhas disponíveis
    rels_resp = client.get(f"/api/projects/{pid}/datasets/relationships", headers=auth_headers)
    assert rels_resp.status_code == 200
    rels = rels_resp.json()
    roles_by_name = {d["filename"]: d["role"] for d in rels["datasets"]}
    for fname in uploaded_ids:
        assert roles_by_name[fname] == expected_roles[fname]
    assert rels["recommended_financial_esg_filename"] == "FactOperacoesMensais.csv"
    assert any(
        r["relationship_type"] == "FACT_TO_CALENDAR" and r["join_allowed"] is True
        for r in rels["relationships"]
    )

    # Previsões, simulações e validações permanecem isoladas (não executam como histórico realizado)
    for blocked_name in ("DimCalendario.csv", "FactPrevisoes.csv", "FactSimulacoes.csv", "DimValidacao.csv"):
        if blocked_name in uploaded_ids:
            blocked_resp = client.post(
                f"/api/projects/{pid}/analyze/financial-esg",
                json={"dataset_id": uploaded_ids[blocked_name]},
                headers=auth_headers,
            )
            assert blocked_resp.status_code == 400

    # Dicionário de FactOperacoesMensais.csv: 6 módulos e prontidão por indicador
    fact_id = uploaded_ids["FactOperacoesMensais.csv"]
    dict_resp = client.get(
        f"/api/projects/{pid}/datasets/dictionary?dataset_id={fact_id}",
        headers=auth_headers,
    )
    assert dict_resp.status_code == 200
    dict_data = dict_resp.json()
    assert dict_data["table_role"]["role"] == "operational_fact"
    assert dict_data["readiness"]["financial"]["ready"] is True
    assert dict_data["readiness"]["esg"]["ready"] is True
    assert dict_data["readiness"]["ghg_protocol"]["ready"] is True
    assert dict_data["readiness"]["predictive"]["ready"] is True
    assert dict_data["readiness"]["simulation"]["ready"] is True
    assert dict_data["readiness"]["powerbi"]["ready"] is True
    ind_sit = {i["indicator"]: i["status"] for i in dict_data["indicator_readiness"]}
    assert ind_sit["Receita bruta"] == "Pronto"
    assert ind_sit["Emissões GEE"] == "Pronto, sujeito à validação"
    assert ind_sit["Consumo de água"] == "Indisponível"
    assert ind_sit["Produção total"] == "Indisponível"

    # Execução completa do motor Financeiro & ESG sobre FactOperacoesMensais.csv
    fin_resp = client.post(
        f"/api/projects/{pid}/analyze/financial-esg",
        json={"dataset_id": fact_id},
        headers=auth_headers,
    )
    assert fin_resp.status_code == 200, fin_resp.text
    res = fin_resp.json()

    assert res["records_used"] == 24
    assert res["period"]["start"] == "2024-01"
    assert res["period"]["end"] == "2025-12"
    assert res["analysis_status"] == "partial"
    assert res["ghg_calculation_mode"] == "reported"

    # Conferência exata dos totais da planilha original
    df_fact = pd.read_csv(FIVE_SHEETS_DIR / "FactOperacoesMensais.csv")
    fin = res["financial_kpis"]
    esg = res["esg_kpis"]
    op = res["operational_kpis"]

    assert abs(fin["receita_bruta_total"] - round(float(df_fact["ReceitaBruta"].sum()), 2)) < 0.05
    assert abs(fin["receita_liquida_total"] - round(float(df_fact["ReceitaLiquida"].sum()), 2)) < 0.05
    assert abs(fin["custo_total"] - round(float(df_fact["CustoTotal"].sum()), 2)) < 0.05
    assert abs(fin["lucro_operacional_total"] - round(float(df_fact["LucroOperacional"].sum()), 2)) < 0.05

    assert abs(esg["energia_total_kwh"] - round(float(df_fact["EnergiaKwh"].sum()), 2)) < 0.05
    assert abs(esg["combustivel_total_litros"] - round(float(df_fact["CombustivelLitros"].sum()), 2)) < 0.05
    assert abs(esg["residuos_gerados_kg"] - round(float(df_fact["ResiduosGeradosKg"].sum()), 2)) < 0.05
    assert abs(esg["residuos_reciclados_kg"] - round(float(df_fact["ResiduosRecicladosKg"].sum()), 2)) < 0.05
    assert abs(esg["residuos_aterro_kg"] - round(float(df_fact["ResiduosAterroKg"].sum()), 2)) < 0.05

    # Escopos 1, 2 (recalculado pelos fatores mensais MCTI SIN 2024/2025), 3 e bruto sem abatimento
    from backend.services.sin_emission_factors import resolve_sin_factor_for_period

    db_factors = database.list_emission_factors()
    expected_s1 = round(float(df_fact["Scope1CO2eTons"].sum()), 4)
    expected_s2_raw = round(float(df_fact["Scope2CO2eTons"].sum()), 4)
    expected_s2_norm = round(
        sum(
            (float(r["EnergiaKwh"]) / 1000.0)
            * float(resolve_sin_factor_for_period(r["Periodo"], db_factors)["factor_tco2_mwh"])
            for _, r in df_fact.iterrows()
        ),
        4,
    )
    expected_s3 = round(float(df_fact["Scope3CO2eTons"].sum()), 4)
    expected_gross_norm = round(expected_s1 + expected_s2_norm + expected_s3, 4)

    assert abs(esg["scope1_co2e_tons"] - expected_s1) < 1e-3
    assert abs(esg["scope2_co2e_tons"] - expected_s2_norm) < 1e-4
    assert esg["scope2_unit_normalized"] is True
    assert abs(esg["scope3_co2e_tons"] - expected_s3) < 1e-3
    assert abs(esg["total_gross_emissions_co2e_tons"] - expected_gross_norm) < 1e-4
    assert abs(esg["carbon_credits_acquired_tco2e"] - round(float(df_fact["CreditosCarbonoTCO2e"].sum()), 4)) < 1e-3
    assert esg["credits_to_gross_emissions_ratio_pct"] == 79.64
    assert abs(res["ghg_reconciliation"]["reported"]["scope2_co2e_tons"] - expected_s2_raw) < 1e-3

    # Água e produção indisponíveis (não inventadas)
    assert esg["agua_total_m3"] is None
    assert esg["agua_por_unidade_m3"] is None
    assert esg["energia_por_unidade_produzida_kwh"] is None
    assert esg["emissoes_por_unidade_produzida_tco2e"] is None
    assert res["indicators"]["water_consumption"]["status"] == "unavailable"
    assert res["indicators"]["production_quantity"]["status"] == "unavailable"

    # Entregas e logística reversa preservam zeros reais informados
    assert op["devolucoes_logistica_reversa_total"] == 0.0
    assert op["volume_total_entregas_total"] == 0.0
    assert op["taxa_logistica_reversa_pct"] is None
    assert res["indicators"]["delivered_volume"]["status"] == "calculated"
    assert len(res["indicators"]["delivered_volume"]["warnings"]) >= 1

    # Proveniência preserva nomes originais da planilha
    assert res["indicators"]["gross_revenue"]["source_columns"] == ["ReceitaBruta"]
    assert res["indicators"]["energy_consumption"]["source_columns"] == ["EnergiaKwh"]

    # Validação determinística associada não rejeita a análise
    assert res["validation"]["status"] in ("APROVADO", "APROVADO_COM_RESSALVAS")
    assert res["validation"]["can_publish_to_powerbi"] is True
