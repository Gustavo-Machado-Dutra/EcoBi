"""EcoBI Intelligence - Motor Analítico Determinístico Financeiro & ESG (GHG Protocol).

Executa cálculos matemáticos auditáveis e reprodutíveis:
- KPIs Financeiros: Faturamento Bruto/Líquido, Deduções, Custos Fixos/Variáveis, Margens e ROI.
- KPIs Operacionais: Unidades Vendidas, Ticket Médio, Eficiência e Taxa de Logística Reversa.
- KPIs ESG e GHG Protocol: Escopos 1, 2 e 3 segregados, intensidade de carbono e taxa de reciclagem.
- REGRA INVIOLÁVEL: Créditos de carbono NUNCA abatem emissões brutas geradas (segregação estrita).
- Rastreabilidade total: fatores de emissão oficiais vinculados e série mensal cronológica.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend import config
from backend import database
from backend.services.data_quality import AUTO_FIELD_SYNONYMS, _to_float_series, load_dataset_dataframe

logger = logging.getLogger("ecobi.analytics")

ENGINE_VERSION = "2.0.0"

# Mapeamento heurístico padrão para colunas canônicas (centralizado em data_quality.AUTO_FIELD_SYNONYMS)
DEFAULT_AUTO_MAPPING: Dict[str, str] = dict(AUTO_FIELD_SYNONYMS)


def _resolve_canonical_dataframe(df: pd.DataFrame, dataset_id: str) -> pd.DataFrame:
    """Normaliza o DataFrame para conter os nomes canônicos do EcoBI.

    Aplica primeiro os overrides persistidos em `dataset_mappings` e, subsidiariamente,
    o auto-mapeamento heurístico por nomes padronizados.
    """
    persisted_mapping = database.get_dataset_mapping(dataset_id)
    rename_dict: Dict[str, str] = {}

    for col in df.columns:
        col_str = str(col).strip()
        col_lower = col_str.lower()

        # Prioridade 1: Mapeamento explícito salvo pelo usuário
        if col_str in persisted_mapping:
            rename_dict[col_str] = persisted_mapping[col_str]
        elif col_lower in persisted_mapping:
            rename_dict[col_str] = persisted_mapping[col_lower]
        # Prioridade 2: Auto-mapeamento por correspondência direta
        elif col_lower in DEFAULT_AUTO_MAPPING:
            rename_dict[col_str] = DEFAULT_AUTO_MAPPING[col_lower]

    canonical_df = df.rename(columns=rename_dict).copy()
    return canonical_df


def _resolve_user_id(actor: Optional[str]) -> Optional[str]:
    """Resolve o id do usuário caso o ator seja um ID ou username válido no SQLite."""
    if not actor:
        return None
    try:
        u = database.get_user_by_id(actor)
        if u:
            return str(u["id"])
        u_name = database.get_user_by_username(actor)
        if u_name:
            return str(u_name["id"])
    except Exception:
        pass
    return None


def run_financial_esg_analysis(
    project_id: str,
    dataset_id: str,
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
    actor: str = "system",
) -> Dict[str, Any]:
    """Executa a consolidação analítica e cálculo determinístico dos KPIs Financeiros e ESG.

    Retorna dicionário estruturado com:
    - financial_kpis
    - operational_kpis
    - esg_kpis (Escopo 1, Escopo 2 e Escopo 3 segregados)
    - emission_factors_used
    - anomalies (identificadas sem descarte silencioso de registros)
    - monthly_series
    - Registro em analyses e audit_logs
    """
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    if record["project_id"] != project_id:
        raise ValueError(f"O dataset '{dataset_id}' não pertence ao projeto '{project_id}'.")

    raw_df = load_dataset_dataframe(record)
    df = _resolve_canonical_dataframe(raw_df, dataset_id)
    df["_source_row_id"] = range(len(df))

    # Filtragem temporal opcional
    if "periodo" in df.columns:
        if period_start:
            df = df[df["periodo"].astype(str) >= str(period_start)]
        if period_end:
            df = df[df["periodo"].astype(str) <= str(period_end)]
        df = df.sort_values(by="periodo").reset_index(drop=True)

    if len(df) == 0:
        raise ValueError("Nenhum registro encontrado no intervalo temporal selecionado.")

    # Verificação de compatibilidade real com os motores Financeiro/ESG
    fin_trigger_cols = {"receita_bruta", "custo_fixo", "custo_variavel", "despesas_operacionais"}
    esg_trigger_cols = {
        "energia_kwh",
        "combustivel_litros",
        "residuos_gerados_kg",
        "consumo_agua_m3",
        "volume_total_entregas_un",
        "transporte_tkm",
    }

    def _present_numeric_series(col_name: str) -> Tuple[bool, pd.Series]:
        if col_name not in df.columns:
            return False, pd.Series(np.nan, index=df.index, dtype=float)
        parsed = _to_float_series(df[col_name])
        has_valid = bool(parsed.notna().any())
        return has_valid, parsed

    has_rec_bruta, s_rec_bruta = _present_numeric_series("receita_bruta")
    has_imp_dev, s_imp_dev = _present_numeric_series("impostos_devolucoes")
    has_custo_fixo, s_custo_fixo = _present_numeric_series("custo_fixo")
    has_custo_var, s_custo_var = _present_numeric_series("custo_variavel")
    has_desp_op, s_desp_op = _present_numeric_series("despesas_operacionais")
    has_unidades, s_unidades = _present_numeric_series("unidades_vendidas")
    has_qtd_prod, s_qtd_prod = _present_numeric_series("quantidade_produzida")

    has_energia, s_energia = _present_numeric_series("energia_kwh")
    has_agua, s_agua = _present_numeric_series("consumo_agua_m3")
    has_combustivel, s_combustivel = _present_numeric_series("combustivel_litros")
    has_transp_tkm, s_transp_tkm = _present_numeric_series("transporte_tkm")
    has_mat_prima, s_mat_prima = _present_numeric_series("materia_prima_kg")
    has_res_ger, s_res_ger = _present_numeric_series("residuos_gerados_kg")
    has_res_rec, s_res_rec = _present_numeric_series("residuos_reciclados_kg")
    has_log_rev, s_log_rev = _present_numeric_series("devolucoes_logistica_reversa_un")
    has_entregas, s_entregas = _present_numeric_series("volume_total_entregas_un")
    has_creditos, s_creditos = _present_numeric_series("creditos_carbono_tco2e")

    present_flags = {
        "receita_bruta": has_rec_bruta,
        "custo_fixo": has_custo_fixo,
        "custo_variavel": has_custo_var,
        "despesas_operacionais": has_desp_op,
        "energia_kwh": has_energia,
        "combustivel_litros": has_combustivel,
        "residuos_gerados_kg": has_res_ger,
        "consumo_agua_m3": has_agua,
        "volume_total_entregas_un": has_entregas,
        "transporte_tkm": has_transp_tkm,
    }
    if not any(present_flags[c] for c in (fin_trigger_cols | esg_trigger_cols)):
        raise ValueError(
            "Dataset incompatível com os motores Financeiro/ESG: nenhuma coluna de negócio válida "
            "(receita, custos, energia, combustível, água, resíduos ou entregas) foi identificada. "
            "Revise o mapeamento canônico na tela Qualidade & Schema."
        )

    # Carregamento estrito de fatores de emissão cadastrados no banco (sem invenção de valores)
    db_factors = database.list_emission_factors()
    factors_by_cat = {f["category"]: f for f in db_factors}
    factor_diesel = factors_by_cat.get("Combustíveis Fósseis")
    factor_elec = factors_by_cat.get("Energia Elétrica")
    factor_transp = factors_by_cat.get("Transporte Rodoviário Carga")

    # Identificação de anomalias sem descarte de registros
    anomalies: List[Dict[str, Any]] = []
    unavailable_indicators: List[Dict[str, Any]] = []
    limitations: List[str] = []

    # Detecção de anomalias nas colunas presentes
    for idx, row in df.iterrows():
        per = str(row.get("periodo", f"linha_{idx}"))
        if has_rec_bruta:
            rb = s_rec_bruta.iloc[idx]
            if pd.notnull(rb) and rb < 0:
                anomalies.append({"periodo": per, "type": "RECEITA_NEGATIVA", "value": float(rb)})
        if has_energia:
            eng = s_energia.iloc[idx]
            if pd.notnull(eng) and eng < 0:
                anomalies.append({"periodo": per, "type": "ENERGIA_NEGATIVA", "value": float(eng)})
        if has_combustivel:
            comb = s_combustivel.iloc[idx]
            if pd.notnull(comb) and comb < 0:
                anomalies.append({"periodo": per, "type": "COMBUSTIVEL_NEGATIVO", "value": float(comb)})
        if has_res_ger and has_res_rec:
            rg = s_res_ger.iloc[idx]
            rr = s_res_rec.iloc[idx]
            if pd.notnull(rg) and pd.notnull(rr) and rr > rg:
                anomalies.append({"periodo": per, "type": "RECICLADO_MAIOR_QUE_GERADO", "gerado": float(rg), "reciclado": float(rr)})

    # ========================================================================
    # 1. KPIs Financeiros Consolidados (sem inventar zeros para campos ausentes)
    # ========================================================================
    receita_bruta_total: Optional[float] = round(float(s_rec_bruta.sum(skipna=True)), 2) if has_rec_bruta else None
    impostos_devolucoes_total: Optional[float] = round(float(s_imp_dev.sum(skipna=True)), 2) if has_imp_dev else None
    if has_rec_bruta:
        imp_ded = float(impostos_devolucoes_total or 0.0)
        receita_liquida_total: Optional[float] = round(float(receita_bruta_total - imp_ded), 2)
        if not has_imp_dev:
            unavailable_indicators.append({
                "indicator": "impostos_devolucoes_total",
                "domain": "financial",
                "missing_columns": ["impostos_devolucoes"],
                "reason": "Coluna de impostos/devoluções ausente; receita líquida igualada à receita bruta.",
            })
            limitations.append("Deduções/impostos não informados na base; receita líquida igualada à receita bruta.")
    else:
        receita_liquida_total = None
        unavailable_indicators.append({
            "indicator": "receita_bruta_total",
            "domain": "financial",
            "missing_columns": ["receita_bruta"],
            "reason": "Coluna 'receita_bruta' ausente no dataset.",
        })

    custo_fixo_total: Optional[float] = round(float(s_custo_fixo.sum(skipna=True)), 2) if has_custo_fixo else None
    custo_variavel_total: Optional[float] = round(float(s_custo_var.sum(skipna=True)), 2) if has_custo_var else None
    despesas_operacionais_total: Optional[float] = round(float(s_desp_op.sum(skipna=True)), 2) if has_desp_op else None

    has_any_cost = has_custo_fixo or has_custo_var or has_desp_op
    custo_total: Optional[float] = (
        round(
            float(custo_fixo_total or 0.0)
            + float(custo_variavel_total or 0.0)
            + float(despesas_operacionais_total or 0.0),
            2,
        )
        if has_any_cost
        else None
    )
    if not has_any_cost:
        unavailable_indicators.append({
            "indicator": "custo_total",
            "domain": "financial",
            "missing_columns": ["custo_fixo", "custo_variavel", "despesas_operacionais"],
            "reason": "Nenhuma coluna de custos ou despesas mapeada.",
        })

    if receita_liquida_total is not None and custo_total is not None:
        lucro_operacional_total: Optional[float] = round(float(receita_liquida_total - custo_total), 2)
    else:
        lucro_operacional_total = None
        unavailable_indicators.append({
            "indicator": "lucro_operacional_total",
            "domain": "financial",
            "missing_columns": [c for c in ("receita_bruta", "custo_fixo", "custo_variavel") if not present_flags.get(c, False)],
            "reason": "Requer receita e custos válidos para apuração contábil.",
        })

    margem_bruta_pct: Optional[float] = (
        round(((receita_liquida_total - float(custo_variavel_total)) / receita_liquida_total) * 100.0, 2)
        if (receita_liquida_total is not None and receita_liquida_total > 0 and custo_variavel_total is not None)
        else None
    )
    margem_liquida_pct: Optional[float] = (
        round((lucro_operacional_total / receita_liquida_total) * 100.0, 2)
        if (lucro_operacional_total is not None and receita_liquida_total is not None and receita_liquida_total > 0)
        else None
    )
    roi_operacional_pct: Optional[float] = (
        round((lucro_operacional_total / custo_total) * 100.0, 2)
        if (lucro_operacional_total is not None and custo_total is not None and custo_total > 0)
        else None
    )

    expense_composition: Optional[Dict[str, Any]] = None
    if has_any_cost and custo_total and custo_total > 0:
        expense_composition = {
            "custo_fixo_pct": round(((custo_fixo_total or 0.0) / custo_total) * 100.0, 2) if has_custo_fixo else None,
            "custo_variavel_pct": round(((custo_variavel_total or 0.0) / custo_total) * 100.0, 2) if has_custo_var else None,
            "despesas_operacionais_pct": round(((despesas_operacionais_total or 0.0) / custo_total) * 100.0, 2) if has_desp_op else None,
        }

    financial_kpis = {
        "receita_bruta_total": receita_bruta_total,
        "impostos_devolucoes_total": impostos_devolucoes_total,
        "receita_liquida_total": receita_liquida_total,
        "custo_fixo_total": custo_fixo_total,
        "custo_variavel_total": custo_variavel_total,
        "despesas_operacionais_total": despesas_operacionais_total,
        "custo_total": custo_total,
        "lucro_operacional_total": lucro_operacional_total,
        "margem_bruta_pct": margem_bruta_pct,
        "margem_liquida_pct": margem_liquida_pct,
        "roi_operacional_pct": roi_operacional_pct,
        "expense_composition": expense_composition,
    }

    # ========================================================================
    # 2. KPIs Operacionais Consolidados
    # ========================================================================
    unidades_vendidas_total: Optional[float] = round(float(s_unidades.sum(skipna=True)), 2) if has_unidades else None
    quantidade_produzida_total: Optional[float] = round(float(s_qtd_prod.sum(skipna=True)), 2) if has_qtd_prod else None
    ticket_medio: Optional[float] = (
        round(receita_bruta_total / unidades_vendidas_total, 2)
        if (receita_bruta_total is not None and unidades_vendidas_total is not None and unidades_vendidas_total > 0)
        else None
    )
    eficiencia_operacional: Optional[float] = (
        round(receita_liquida_total / custo_total, 4)
        if (receita_liquida_total is not None and custo_total is not None and custo_total > 0)
        else None
    )
    devolucoes_logistica_reversa_total: Optional[float] = round(float(s_log_rev.sum(skipna=True)), 2) if has_log_rev else None
    volume_total_entregas_total: Optional[float] = round(float(s_entregas.sum(skipna=True)), 2) if has_entregas else None
    taxa_logistica_reversa_pct: Optional[float] = (
        round((devolucoes_logistica_reversa_total / volume_total_entregas_total) * 100.0, 2)
        if (devolucoes_logistica_reversa_total is not None and volume_total_entregas_total is not None and volume_total_entregas_total > 0)
        else None
    )

    operational_kpis = {
        "unidades_vendidas_total": unidades_vendidas_total,
        "quantidade_produzida_total": quantidade_produzida_total,
        "ticket_medio": ticket_medio,
        "eficiencia_operacional": eficiencia_operacional,
        "devolucoes_logistica_reversa_total": devolucoes_logistica_reversa_total,
        "volume_total_entregas_total": volume_total_entregas_total,
        "taxa_logistica_reversa_pct": taxa_logistica_reversa_pct,
    }

    # ========================================================================
    # 3. KPIs ESG e GHG Protocol (Escopos 1, 2 e 3 Segregados, Fatores Reais)
    # ========================================================================
    energia_total_kwh: Optional[float] = round(float(s_energia.sum(skipna=True)), 2) if has_energia else None
    agua_total_m3: Optional[float] = round(float(s_agua.sum(skipna=True)), 2) if has_agua else None
    combustivel_total_litros: Optional[float] = round(float(s_combustivel.sum(skipna=True)), 2) if has_combustivel else None
    materia_prima_total_kg: Optional[float] = round(float(s_mat_prima.sum(skipna=True)), 2) if has_mat_prima else None
    residuos_gerados_kg: Optional[float] = round(float(s_res_ger.sum(skipna=True)), 2) if has_res_ger else None
    residuos_reciclados_kg: Optional[float] = round(float(s_res_rec.sum(skipna=True)), 2) if has_res_rec else None
    residuos_aterro_kg: Optional[float] = (
        round(max(0.0, residuos_gerados_kg - residuos_reciclados_kg), 2)
        if (residuos_gerados_kg is not None and residuos_reciclados_kg is not None)
        else None
    )

    taxa_reciclagem_pct: Optional[float] = (
        round((residuos_reciclados_kg / residuos_gerados_kg) * 100.0, 2)
        if (residuos_gerados_kg is not None and residuos_reciclados_kg is not None and residuos_gerados_kg > 0)
        else None
    )

    intensidade_energetica_kwh_por_mil_brl: Optional[float] = (
        round(energia_total_kwh / (receita_liquida_total / 1000.0), 3)
        if (energia_total_kwh is not None and receita_liquida_total is not None and receita_liquida_total > 0)
        else None
    )

    prod_denominator = quantidade_produzida_total if (quantidade_produzida_total and quantidade_produzida_total > 0) else unidades_vendidas_total
    eficiencia_energetica_kwh_por_un: Optional[float] = (
        round(energia_total_kwh / prod_denominator, 4)
        if (energia_total_kwh is not None and prod_denominator is not None and prod_denominator > 0)
        else None
    )
    agua_por_unidade_m3: Optional[float] = (
        round(agua_total_m3 / prod_denominator, 4)
        if (agua_total_m3 is not None and prod_denominator is not None and prod_denominator > 0)
        else None
    )
    rejeitos_por_unidade_kg: Optional[float] = (
        round(residuos_aterro_kg / prod_denominator, 4)
        if (residuos_aterro_kg is not None and prod_denominator is not None and prod_denominator > 0)
        else None
    )

    emission_factors_used: List[Dict[str, Any]] = []
    ghg_inventory: List[Dict[str, Any]] = []

    # Escopo 1: Combustão móvel de combustível fóssil
    scope1_co2e_tons: Optional[float] = None
    factor_diesel_val: Optional[float] = None
    if has_combustivel:
        if factor_diesel is not None:
            factor_diesel_val = float(factor_diesel["factor_value"])
            scope1_co2e_tons = round(combustivel_total_litros * factor_diesel_val, 4)
            emission_factors_used.append(factor_diesel)
            ghg_inventory.append({
                "scope": "Escopo 1",
                "activity": "Combustão de combustíveis fósseis",
                "quantity": combustivel_total_litros,
                "original_unit": "L",
                "converted_quantity": combustivel_total_litros,
                "converted_unit": "L",
                "factor_value": factor_diesel_val,
                "factor_unit": factor_diesel["unit"],
                "factor_source": factor_diesel["source"],
                "factor_version": factor_diesel["version"],
                "valid_period": factor_diesel["valid_period"],
                "emissions_tco2e": scope1_co2e_tons,
                "status": "calculated",
            })
        else:
            ghg_inventory.append({
                "scope": "Escopo 1",
                "activity": "Combustão de combustíveis fósseis",
                "quantity": combustivel_total_litros,
                "original_unit": "L",
                "status": "pending_factor",
                "emissions_tco2e": None,
                "reason": "Fator de emissão para 'Combustíveis Fósseis' ausente no cadastro.",
            })
            limitations.append("Escopo 1 pendente: fator de emissão para Combustíveis Fósseis não cadastrado.")
    else:
        unavailable_indicators.append({
            "indicator": "scope1_co2e_tons",
            "domain": "esg",
            "missing_columns": ["combustivel_litros"],
            "reason": "Coluna de consumo de combustível ausente no dataset.",
        })

    # Escopo 2: Eletricidade adquirida do SIN
    scope2_co2e_tons: Optional[float] = None
    factor_elec_val: Optional[float] = None
    if has_energia:
        if factor_elec is not None:
            factor_elec_val = float(factor_elec["factor_value"])
            scope2_co2e_tons = round(energia_total_kwh * factor_elec_val, 4)
            emission_factors_used.append(factor_elec)
            ghg_inventory.append({
                "scope": "Escopo 2",
                "activity": "Energia elétrica adquirida (SIN)",
                "quantity": energia_total_kwh,
                "original_unit": "kWh",
                "converted_quantity": energia_total_kwh,
                "converted_unit": "kWh",
                "factor_value": factor_elec_val,
                "factor_unit": factor_elec["unit"],
                "factor_source": factor_elec["source"],
                "factor_version": factor_elec["version"],
                "valid_period": factor_elec["valid_period"],
                "emissions_tco2e": scope2_co2e_tons,
                "status": "calculated",
            })
        else:
            ghg_inventory.append({
                "scope": "Escopo 2",
                "activity": "Energia elétrica adquirida (SIN)",
                "quantity": energia_total_kwh,
                "original_unit": "kWh",
                "status": "pending_factor",
                "emissions_tco2e": None,
                "reason": "Fator de emissão para 'Energia Elétrica' ausente no cadastro.",
            })
            limitations.append("Escopo 2 pendente: fator de emissão para Energia Elétrica não cadastrado.")
    else:
        unavailable_indicators.append({
            "indicator": "scope2_co2e_tons",
            "domain": "esg",
            "missing_columns": ["energia_kwh"],
            "reason": "Coluna de consumo de energia elétrica ausente no dataset.",
        })

    # Escopo 3: Transporte rodoviário (direto via transporte_tkm ou proxy documentada de entregas)
    scope3_co2e_tons: Optional[float] = None
    factor_transp_val: Optional[float] = None
    scope3_uses_proxy = False
    if has_transp_tkm or has_entregas:
        if factor_transp is not None:
            factor_transp_val = float(factor_transp["factor_value"])
            if has_transp_tkm:
                tkm_total = float(s_transp_tkm.sum(skipna=True))
                orig_qty = round(tkm_total, 2)
                orig_unit = "t.km"
            else:
                tkm_total = float(volume_total_entregas_total or 0.0) * 0.1
                orig_qty = volume_total_entregas_total
                orig_unit = "entregas (proxy 0.1 t.km/entrega)"
                scope3_uses_proxy = True
                limitations.append("Escopo 3 calculado com fator de conversão estimado de 0,1 t.km por entrega na ausência de coluna direta 'transporte_tkm'.")
            scope3_co2e_tons = round(tkm_total * factor_transp_val, 4)
            emission_factors_used.append(factor_transp)
            ghg_inventory.append({
                "scope": "Escopo 3",
                "activity": "Transporte rodoviário de carga",
                "quantity": orig_qty,
                "original_unit": orig_unit,
                "converted_quantity": round(tkm_total, 2),
                "converted_unit": "t.km",
                "factor_value": factor_transp_val,
                "factor_unit": factor_transp["unit"],
                "factor_source": factor_transp["source"],
                "factor_version": factor_transp["version"],
                "valid_period": factor_transp["valid_period"],
                "proxy_used": scope3_uses_proxy,
                "emissions_tco2e": scope3_co2e_tons,
                "status": "calculated",
            })
        else:
            ghg_inventory.append({
                "scope": "Escopo 3",
                "activity": "Transporte rodoviário de carga",
                "status": "pending_factor",
                "emissions_tco2e": None,
                "reason": "Fator de emissão para 'Transporte Rodoviário Carga' ausente no cadastro.",
            })
            limitations.append("Escopo 3 pendente: fator de emissão para Transporte Rodoviário Carga não cadastrado.")
    else:
        unavailable_indicators.append({
            "indicator": "scope3_co2e_tons",
            "domain": "esg",
            "missing_columns": ["transporte_tkm", "volume_total_entregas_un"],
            "reason": "Nenhuma coluna de transporte ou entregas logísticas mapeada.",
        })

    available_scopes = [val for val in (scope1_co2e_tons, scope2_co2e_tons, scope3_co2e_tons) if val is not None]
    total_gross_emissions_co2e_tons: Optional[float] = (
        round(sum(available_scopes), 4) if available_scopes else None
    )

    # Créditos de carbono adquiridos / aposentados (mantidos estritamente SEPARADOS)
    carbon_credits_acquired_tco2e: Optional[float] = (
        round(float(s_creditos.sum(skipna=True)), 4) if has_creditos else None
    )

    net_reference_after_credits_tco2e: Optional[float] = (
        max(0.0, round(total_gross_emissions_co2e_tons - float(carbon_credits_acquired_tco2e or 0.0), 4))
        if (total_gross_emissions_co2e_tons is not None and carbon_credits_acquired_tco2e is not None)
        else None
    )

    carbon_intensity_kg_per_brl_revenue: Optional[float] = (
        round((total_gross_emissions_co2e_tons * 1000.0) / receita_liquida_total, 4)
        if (total_gross_emissions_co2e_tons is not None and receita_liquida_total is not None and receita_liquida_total > 0)
        else None
    )

    esg_kpis = {
        "energia_total_kwh": energia_total_kwh,
        "intensidade_energetica_kwh_por_mil_brl": intensidade_energetica_kwh_por_mil_brl,
        "eficiencia_energetica_kwh_por_un": eficiencia_energetica_kwh_por_un,
        "agua_total_m3": agua_total_m3,
        "agua_por_unidade_m3": agua_por_unidade_m3,
        "combustivel_total_litros": combustivel_total_litros,
        "materia_prima_total_kg": materia_prima_total_kg,
        "residuos_gerados_kg": residuos_gerados_kg,
        "residuos_reciclados_kg": residuos_reciclados_kg,
        "residuos_aterro_kg": residuos_aterro_kg,
        "rejeitos_por_unidade_kg": rejeitos_por_unidade_kg,
        "taxa_reciclagem_pct": taxa_reciclagem_pct,
        "scope1_co2e_tons": scope1_co2e_tons,
        "scope2_co2e_tons": scope2_co2e_tons,
        "scope3_co2e_tons": scope3_co2e_tons,
        "total_gross_emissions_co2e_tons": total_gross_emissions_co2e_tons,
        "carbon_credits_acquired_tco2e": carbon_credits_acquired_tco2e,
        "net_reference_after_credits_tco2e": net_reference_after_credits_tco2e,
        "carbon_intensity_kg_per_brl_revenue": carbon_intensity_kg_per_brl_revenue,
        "esg_governance_rule": (
            "REGRA INVIOLÁVEL GHG PROTOCOL: 'carbon_credits_acquired_tco2e' mantido "
            "estritamente separado de 'total_gross_emissions_co2e_tons'."
        ),
    }

    # ========================================================================
    # 4. Série Mensal Cronológica
    # ========================================================================
    monthly_series: List[Dict[str, Any]] = []
    for idx, row in df.iterrows():
        per = str(row.get("periodo", f"M{idx+1:02d}"))
        rb = float(s_rec_bruta.iloc[idx]) if (has_rec_bruta and pd.notnull(s_rec_bruta.iloc[idx])) else (0.0 if has_rec_bruta else None)
        imp = float(s_imp_dev.iloc[idx]) if (has_imp_dev and pd.notnull(s_imp_dev.iloc[idx])) else (0.0 if has_imp_dev else None)
        rl = float(rb - (imp or 0.0)) if rb is not None else None
        cf = float(s_custo_fixo.iloc[idx]) if (has_custo_fixo and pd.notnull(s_custo_fixo.iloc[idx])) else (0.0 if has_custo_fixo else None)
        cv = float(s_custo_var.iloc[idx]) if (has_custo_var and pd.notnull(s_custo_var.iloc[idx])) else (0.0 if has_custo_var else None)
        desp = float(s_desp_op.iloc[idx]) if (has_desp_op and pd.notnull(s_desp_op.iloc[idx])) else (0.0 if has_desp_op else None)
        ct = float((cf or 0.0) + (cv or 0.0) + (desp or 0.0)) if has_any_cost else None
        lucro = float(rl - ct) if (rl is not None and ct is not None) else None
        m_liq = round((lucro / rl * 100.0), 2) if (lucro is not None and rl is not None and rl > 0) else None

        eng = float(s_energia.iloc[idx]) if (has_energia and pd.notnull(s_energia.iloc[idx])) else (0.0 if has_energia else None)
        comb = float(s_combustivel.iloc[idx]) if (has_combustivel and pd.notnull(s_combustivel.iloc[idx])) else (0.0 if has_combustivel else None)
        rg = float(s_res_ger.iloc[idx]) if (has_res_ger and pd.notnull(s_res_ger.iloc[idx])) else (0.0 if has_res_ger else None)
        rr = float(s_res_rec.iloc[idx]) if (has_res_rec and pd.notnull(s_res_rec.iloc[idx])) else (0.0 if has_res_rec else None)
        t_rec = round((rr / rg * 100.0), 2) if (rg is not None and rr is not None and rg > 0) else None

        m_sc1 = round(comb * factor_diesel_val, 4) if (comb is not None and factor_diesel_val is not None) else None
        m_sc2 = round(eng * factor_elec_val, 4) if (eng is not None and factor_elec_val is not None) else None
        if has_transp_tkm and factor_transp_val is not None:
            tkm_m = float(s_transp_tkm.iloc[idx]) if pd.notnull(s_transp_tkm.iloc[idx]) else 0.0
            m_sc3: Optional[float] = round(tkm_m * factor_transp_val, 4)
        elif has_entregas and factor_transp_val is not None:
            entregas_m = float(s_entregas.iloc[idx]) if pd.notnull(s_entregas.iloc[idx]) else 0.0
            m_sc3 = round(entregas_m * 0.1 * factor_transp_val, 4)
        else:
            m_sc3 = None

        row_scopes = [x for x in (m_sc1, m_sc2, m_sc3) if x is not None]
        m_gross = round(sum(row_scopes), 4) if row_scopes else None
        m_cred = round(float(s_creditos.iloc[idx]) if pd.notnull(s_creditos.iloc[idx]) else 0.0, 4) if has_creditos else None

        monthly_series.append({
            "periodo": per,
            "source_row_id": int(row.get("_source_row_id", idx)),
            "receita_bruta": round(rb, 2) if rb is not None else None,
            "impostos_devolucoes": round(imp, 2) if imp is not None else None,
            "receita_liquida": round(rl, 2) if rl is not None else None,
            "custo_fixo": round(cf, 2) if cf is not None else None,
            "custo_variavel": round(cv, 2) if cv is not None else None,
            "despesas_operacionais": round(desp, 2) if desp is not None else None,
            "custo_total": round(ct, 2) if ct is not None else None,
            "lucro_operacional": round(lucro, 2) if lucro is not None else None,
            "margem_liquida_pct": m_liq,
            "energia_kwh": round(eng, 2) if eng is not None else None,
            "combustivel_litros": round(comb, 2) if comb is not None else None,
            "residuos_gerados_kg": round(rg, 2) if rg is not None else None,
            "residuos_reciclados_kg": round(rr, 2) if rr is not None else None,
            "residuos_taxa_reciclagem_pct": t_rec,
            "scope1_co2e_tons": m_sc1,
            "scope2_co2e_tons": m_sc2,
            "scope3_co2e_tons": m_sc3,
            "total_gross_emissions_co2e_tons": m_gross,
            "creditos_carbono_tco2e": m_cred,
        })

    # Desempenho por unidade operacional quando coluna existir
    unit_breakdown: List[Dict[str, Any]] = []
    if "unidade_operacional" in df.columns:
        df_units = df.copy()
        df_units["_unit_name"] = df_units["unidade_operacional"].fillna("Não informada").astype(str)
        df_units["_rb"] = s_rec_bruta if has_rec_bruta else np.nan
        df_units["_eng"] = s_energia if has_energia else np.nan
        for unit_name, grp in df_units.groupby("_unit_name"):
            unit_breakdown.append({
                "unidade_operacional": unit_name,
                "records_count": int(len(grp)),
                "receita_bruta_total": round(float(grp["_rb"].sum(skipna=True)), 2) if has_rec_bruta else None,
                "energia_total_kwh": round(float(grp["_eng"].sum(skipna=True)), 2) if has_energia else None,
            })

    calculated_at = database.utc_now_iso()
    period_labels = [str(m["periodo"]) for m in monthly_series if m.get("periodo")]
    period_analyzed = {
        "start": period_labels[0] if period_labels else period_start,
        "end": period_labels[-1] if period_labels else period_end,
        "periods_count": len(monthly_series),
    }

    indicator_metadata = {
        "receita_liquida_total": {"formula": "receita_bruta - impostos_devolucoes", "unit": "BRL", "source_columns": ["receita_bruta", "impostos_devolucoes"]},
        "lucro_operacional_total": {"formula": "receita_liquida - (custo_fixo + custo_variavel + despesas_operacionais)", "unit": "BRL", "source_columns": ["receita_bruta", "custo_fixo", "custo_variavel", "despesas_operacionais"]},
        "margem_liquida_pct": {"formula": "(lucro_operacional / receita_liquida) * 100", "unit": "%", "source_columns": ["receita_bruta", "custo_fixo", "custo_variavel"]},
        "scope1_co2e_tons": {"formula": "combustivel_litros * factor_diesel", "unit": "tCO2e", "source_columns": ["combustivel_litros"]},
        "scope2_co2e_tons": {"formula": "energia_kwh * factor_eletricidade", "unit": "tCO2e", "source_columns": ["energia_kwh"]},
        "scope3_co2e_tons": {"formula": "(transporte_tkm | entregas * 0.1) * factor_transporte", "unit": "tCO2e", "source_columns": ["transporte_tkm", "volume_total_entregas_un"]},
        "total_gross_emissions_co2e_tons": {"formula": "scope1 + scope2 + scope3 (sem abatimento de créditos)", "unit": "tCO2e", "source_columns": ["combustivel_litros", "energia_kwh", "transporte_tkm", "volume_total_entregas_un"]},
    }

    traceability = {
        "project_id": project_id,
        "dataset_id": dataset_id,
        "dataset_filename": record.get("filename"),
        "dataset_sha256": record.get("file_hash"),
        "period_analyzed": period_analyzed,
        "calculated_at": calculated_at,
        "engine_version": ENGINE_VERSION,
    }

    # ========================================================================
    # 5. Persistência em Analyses e Logs de Auditoria
    # ========================================================================
    result_payload = {
        "financial_kpis": financial_kpis,
        "operational_kpis": operational_kpis,
        "esg_kpis": esg_kpis,
        "ghg_inventory": ghg_inventory,
        "emission_factors_used": emission_factors_used,
        "unit_breakdown": unit_breakdown,
        "indicator_metadata": indicator_metadata,
        "unavailable_indicators": unavailable_indicators,
        "limitations": limitations,
        "anomalies": anomalies,
        "monthly_series": monthly_series,
        "records_count": len(df),
        "traceability": traceability,
    }

    rec_str = f"R$ {receita_liquida_total:,.2f}" if receita_liquida_total is not None else "Indisponível"
    emiss_str = f"{total_gross_emissions_co2e_tons:,.2f} tCO2e" if total_gross_emissions_co2e_tons is not None else "Indisponível"
    cred_str = f"{carbon_credits_acquired_tco2e:,.2f} tCO2e" if carbon_credits_acquired_tco2e is not None else "Não informado"

    analysis_record = database.create_analysis(
        project_id=project_id,
        analysis_type="financial_esg",
        prompt_text="Cálculo determinístico oficial de KPIs Financeiros e Emissões ESG (GHG Protocol)",
        model_name="deterministic_analytics_engine",
        dataset_id=dataset_id,
        parameters={
            "period_start": period_start,
            "period_end": period_end,
            "dataset_rows": len(df),
            "engine_version": ENGINE_VERSION,
        },
        result=result_payload,
        explanation=(
            f"Análise financeira e ambiental consolidada sobre {len(df)} registros. "
            f"Receita Líquida: {rec_str}; Emissões Brutas: {emiss_str}; "
            f"Créditos de Carbono: {cred_str} (segregados)."
        ),
        status="COMPLETED",
        created_by=_resolve_user_id(actor),
    )

    database.log_audit(
        actor=actor,
        action="FINANCIAL_ESG_ANALYSIS_COMPLETED",
        resource_type="analysis",
        resource_id=analysis_record["id"],
        project_id=project_id,
        details={
            "dataset_id": dataset_id,
            "dataset_sha256": record.get("file_hash"),
            "engine_version": ENGINE_VERSION,
            "receita_liquida": receita_liquida_total,
            "lucro_operacional": lucro_operacional_total,
            "emissoes_brutas_tco2e": total_gross_emissions_co2e_tons,
            "anomalias_detectadas": len(anomalies),
            "indicadores_indisponiveis": len(unavailable_indicators),
        },
    )

    proj_info = database.get_project(project_id) or {}
    sector_name = str(proj_info.get("sector") or "Varejo")
    sector_ref = config.get_sector_benchmark(sector_name)
    carbon_per_1m_brl: Optional[float] = (
        round(total_gross_emissions_co2e_tons / (receita_liquida_total / 1_000_000.0), 4)
        if (total_gross_emissions_co2e_tons is not None and receita_liquida_total is not None and receita_liquida_total > 0)
        else None
    )
    sector_benchmark_comparison = {
        "sector": sector_ref["sector"],
        "reference_source": sector_ref["reference_source"],
        "net_margin_vs_target_pct": round(margem_liquida_pct - float(sector_ref["target_net_margin_pct"]), 2) if margem_liquida_pct is not None else None,
        "recycling_vs_target_pct": round(taxa_reciclagem_pct - float(sector_ref["target_recycling_rate_pct"]), 2) if taxa_reciclagem_pct is not None else None,
        "carbon_intensity_tco2e_per_1m_brl": carbon_per_1m_brl,
        "max_carbon_intensity_tco2e_per_1m_brl": sector_ref["max_carbon_intensity_tco2e_per_1m_brl"],
        "within_carbon_benchmark": (carbon_per_1m_brl <= float(sector_ref["max_carbon_intensity_tco2e_per_1m_brl"])) if carbon_per_1m_brl is not None else None,
        "benchmark_targets": sector_ref,
    }

    return {
        "analysis_id": analysis_record["id"],
        "project_id": project_id,
        "dataset_id": dataset_id,
        "status": "COMPLETED",
        "financial_kpis": financial_kpis,
        "operational_kpis": operational_kpis,
        "esg_kpis": esg_kpis,
        "ghg_inventory": ghg_inventory,
        "unit_breakdown": unit_breakdown,
        "indicator_metadata": indicator_metadata,
        "unavailable_indicators": unavailable_indicators,
        "limitations": limitations,
        "traceability": traceability,
        "sector_benchmark_comparison": sector_benchmark_comparison,
        "emission_factors_used": emission_factors_used,
        "anomalies": anomalies,
        "monthly_series": monthly_series,
        "created_at": analysis_record["created_at"],
    }
