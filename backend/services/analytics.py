"""EcoBI Intelligence - Motor Analítico Determinístico Financeiro & ESG (GHG Protocol).

Executa cálculos matemáticos auditáveis e reprodutíveis com arquitetura de indicadores independentes:
- Análises parciais ou completas: calcula todos os indicadores cujas dependências estejam disponíveis
  e marca individualmente como indisponíveis/incompletos apenas os que não possuem base.
- Reconhecimento inteligente de cabeçalhos (PascalCase, camelCase, snake_case, acentos, PT/EN) e
  preservação dos nomes originais na proveniência.
- Preservação estrita entre zero real (0.0) e dado ausente (None / NaN).
- Modo duplo de GHG Protocol sem dupla contagem:
  * Modo 1 ('reported'): emissões já informadas no dataset.
  * Modo 2 ('activity_based'): cálculo determinístico por atividades e fatores cadastrados.
- REGRA INVIOLÁVEL: Créditos de carbono NUNCA abatem emissões brutas geradas (segregação estrita).
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend import config
from backend import database
from backend.services import data_quality
from backend.services.sin_emission_factors import resolve_sin_factor_for_period
from backend.services.data_quality import (
    AUTO_FIELD_SYNONYMS,
    CANONICAL_DATA_DICTIONARY,
    _to_float_series,
    classify_dataset_role,
    load_dataset_dataframe,
    resolve_dataset_columns,
)

logger = logging.getLogger("ecobi.analytics")

ENGINE_VERSION = "2.1.0"

# Mapeamento heurístico padrão para colunas canônicas (centralizado em data_quality.AUTO_FIELD_SYNONYMS)
DEFAULT_AUTO_MAPPING: Dict[str, str] = dict(AUTO_FIELD_SYNONYMS)


def _resolve_canonical_with_provenance(
    df: pd.DataFrame,
    dataset_id: str,
    filename: str = "",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Normaliza colunas para nomes canônicos preservando proveniência, unidades, ambiguidades e papel da tabela."""
    persisted_mapping = database.get_dataset_mapping(dataset_id) if dataset_id else {}
    raw_cols = [str(c).strip() for c in df.columns]
    resolution = resolve_dataset_columns(raw_cols, persisted_mapping)
    role_info = classify_dataset_role(
        raw_cols,
        df=df,
        filename=filename,
        resolution=resolution,
    )

    source_to_canonical = resolution["source_to_canonical"]
    rename_dict: Dict[str, str] = {}
    for col in df.columns:
        col_str = str(col).strip()
        if col_str in source_to_canonical:
            rename_dict[col] = source_to_canonical[col_str]

    canonical_df = df.rename(columns=rename_dict).copy()
    # Garante acesso único caso colunas não mapeadas colidam por espaços
    if canonical_df.columns.duplicated().any():
        canonical_df = canonical_df.loc[:, ~canonical_df.columns.duplicated()].copy()

    provenance = {
        "resolution": resolution,
        "canonical_to_source": resolution["canonical_to_source"],
        "source_to_canonical": source_to_canonical,
        "detected_units": resolution["detected_units"],
        "ambiguities": resolution["ambiguities"],
        "table_role": role_info,
    }
    return canonical_df, provenance


def _resolve_canonical_dataframe(df: pd.DataFrame, dataset_id: str) -> pd.DataFrame:
    """Normaliza o DataFrame para conter os nomes canônicos do EcoBI."""
    canonical_df, _ = _resolve_canonical_with_provenance(df, dataset_id)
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


def _select_compatible_factor(
    db_factors: List[Dict[str, Any]],
    category: str,
    expected_unit: str,
    preferred_source: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Seleciona fator de emissão compatível com categoria e unidade sem cruzar unidades incompatíveis."""
    norm_unit = expected_unit.strip().lower()
    candidates = [
        f
        for f in db_factors
        if str(f.get("category", "")).strip() == category
        and str(f.get("unit", "")).strip().lower() == norm_unit
    ]
    if not candidates:
        return None
    if preferred_source:
        pref_lower = preferred_source.strip().lower()
        for cand in candidates:
            if pref_lower in str(cand.get("source", "")).lower():
                return cand
    return candidates[0]


def _compute_variation_metrics(series: pd.Series) -> Tuple[Optional[float], Optional[float]]:
    """Calcula variação total primeiro->último período (%) e variação mensal mais recente (%)."""
    valid = series.dropna()
    if len(valid) < 2:
        return None, None
    first_val = float(valid.iloc[0])
    last_val = float(valid.iloc[-1])
    prev_val = float(valid.iloc[-2])

    period_var: Optional[float] = None
    if first_val != 0.0:
        period_var = round(((last_val - first_val) / abs(first_val)) * 100.0, 2)

    mom_var: Optional[float] = None
    if prev_val != 0.0:
        mom_var = round(((last_val - prev_val) / abs(prev_val)) * 100.0, 2)

    return period_var, mom_var


def _make_indicator(
    *,
    indicator_id: str,
    name: str,
    domain: str,
    status: str,
    value: Optional[float],
    unit: str,
    formula: str,
    required_fields: List[str],
    optional_fields: Optional[List[str]] = None,
    source_columns: Optional[List[str]] = None,
    canonical_fields: Optional[List[str]] = None,
    origin: str = "calculated",
    aggregation: str = "sum",
    period: Optional[Dict[str, Any]] = None,
    records_used: int = 0,
    missing_columns: Optional[List[str]] = None,
    reason: Optional[str] = None,
    limitations: Optional[List[str]] = None,
    warnings: Optional[List[str]] = None,
    factor_source: Optional[str] = None,
    reconciliation: Optional[Dict[str, Any]] = None,
    period_variation_pct: Optional[float] = None,
    latest_mom_variation_pct: Optional[float] = None,
) -> Dict[str, Any]:
    return {
        "id": indicator_id,
        "name": name,
        "domain": domain,
        "status": status,
        "value": value,
        "unit": unit,
        "formula": formula,
        "required_fields": required_fields,
        "optional_fields": optional_fields or [],
        "source_columns": source_columns or [],
        "canonical_fields": canonical_fields or [],
        "origin": origin,
        "aggregation": aggregation,
        "period": period or {},
        "records_used": records_used,
        "missing_columns": missing_columns or [],
        "reason": reason,
        "limitations": limitations or [],
        "warnings": warnings or [],
        "factor_source": factor_source,
        "reconciliation": reconciliation,
        "period_variation_pct": period_variation_pct,
        "latest_mom_variation_pct": latest_mom_variation_pct,
    }


def run_financial_esg_analysis(
    project_id: str,
    dataset_id: str,
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
    actor: str = "system",
    emissions_mode: str = "auto",
    emission_factor_source: Optional[str] = None,
) -> Dict[str, Any]:
    """Executa a consolidação analítica e cálculo determinístico dos KPIs Financeiros e ESG."""
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    if record["project_id"] != project_id:
        raise ValueError(f"O dataset '{dataset_id}' não pertence ao projeto '{project_id}'.")

    filename = str(record.get("filename") or "")
    raw_df = load_dataset_dataframe(record)
    df, provenance = _resolve_canonical_with_provenance(raw_df, dataset_id, filename=filename)
    canon_to_source: Dict[str, str] = provenance["canonical_to_source"]
    ambiguities: List[Dict[str, Any]] = provenance["ambiguities"]
    table_role: Dict[str, Any] = provenance["table_role"]

    # Bloqueio semântico para tabelas que não são fatos operacionais
    role_code = table_role.get("role", "unclassified")
    if role_code in ("calendar_dimension", "forecast_fact", "simulation_fact", "validation_dimension"):
        role_messages = {
            "calendar_dimension": (
                f"O dataset '{filename}' foi identificado como dimensão temporal (Calendário). "
                "Ele serve para complementar análises por período (Periodo), e não para executar isoladamente uma análise Financeira & ESG. "
                "Selecione uma tabela de fatos operacionais (ex.: FactOperacoesMensais.csv)."
            ),
            "forecast_fact": (
                f"O dataset '{filename}' foi identificado como tabela de previsões estatísticas (Forecast). "
                "Valores previstos não devem ser misturados ao histórico financeiro/operacional realizado. "
                "Selecione uma tabela de fatos operacionais (ex.: FactOperacoesMensais.csv)."
            ),
            "simulation_fact": (
                f"O dataset '{filename}' foi identificado como tabela de cenários simulados (What-If). "
                "Projeções de simulação não devem ser tratadas como resultados realizados. "
                "Selecione uma tabela de fatos operacionais (ex.: FactOperacoesMensais.csv)."
            ),
            "validation_dimension": (
                f"O dataset '{filename}' foi identificado como tabela dimensional de validação e governança. "
                "Ela registra status de regras e ressalvas, não dados financeiros ou ambientais de origem. "
                "Selecione uma tabela de fatos operacionais (ex.: FactOperacoesMensais.csv)."
            ),
        }
        raise ValueError(role_messages[role_code])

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

    # Helper de inspeção de coluna numérica preservando distinção entre ausente, inválida, incompleta e zero real
    def _inspect_numeric(col_name: str) -> Dict[str, Any]:
        in_df = col_name in df.columns
        if not in_df:
            return {
                "in_schema": False,
                "has_valid": False,
                "invalid_only": False,
                "all_null": True,
                "non_null_count": 0,
                "valid_count": 0,
                "all_zero": False,
                "series": pd.Series(np.nan, index=df.index, dtype=float),
                "orig_col": canon_to_source.get(col_name),
            }
        raw_s = df[col_name]
        non_null_mask = raw_s.notna() & (raw_s.astype(str).str.strip() != "")
        non_null_count = int(non_null_mask.sum())
        parsed = _to_float_series(raw_s)
        valid_count = int(parsed.notna().sum())
        has_valid = valid_count > 0
        invalid_only = (non_null_count > 0) and (valid_count == 0)
        all_zero = bool(has_valid and (parsed.dropna() == 0.0).all())
        return {
            "in_schema": True,
            "has_valid": has_valid,
            "invalid_only": invalid_only,
            "all_null": non_null_count == 0,
            "non_null_count": non_null_count,
            "valid_count": valid_count,
            "all_zero": all_zero,
            "series": parsed,
            "orig_col": canon_to_source.get(col_name, col_name),
        }

    cols_info = {
        c: _inspect_numeric(c)
        for c in (
            "receita_bruta",
            "impostos_devolucoes",
            "receita_liquida",
            "custo_fixo",
            "custo_variavel",
            "custo_total",
            "lucro_operacional",
            "despesas_operacionais",
            "unidades_vendidas",
            "quantidade_produzida",
            "energia_kwh",
            "consumo_agua_m3",
            "combustivel_litros",
            "transporte_tkm",
            "materia_prima_kg",
            "residuos_gerados_kg",
            "residuos_reciclados_kg",
            "residuos_aterro_kg",
            "devolucoes_logistica_reversa_un",
            "volume_total_entregas_un",
            "scope1_co2e_tons",
            "scope2_co2e_tons",
            "scope3_co2e_tons",
            "total_gross_emissions_co2e_tons",
            "creditos_carbono_tco2e",
        )
    }

    def _origs(*canon_names: str) -> List[str]:
        out: List[str] = []
        for cn in canon_names:
            info = cols_info.get(cn)
            if info and info["in_schema"] and info.get("orig_col"):
                out.append(str(info["orig_col"]))
        return out

    # Verifica se ao menos UMA variável de negócio calculável existe
    any_calculable_metric = any(
        cols_info[k]["has_valid"]
        for k in (
            "receita_bruta",
            "receita_liquida",
            "impostos_devolucoes",
            "custo_fixo",
            "custo_variavel",
            "custo_total",
            "lucro_operacional",
            "despesas_operacionais",
            "unidades_vendidas",
            "quantidade_produzida",
            "energia_kwh",
            "consumo_agua_m3",
            "combustivel_litros",
            "transporte_tkm",
            "materia_prima_kg",
            "residuos_gerados_kg",
            "residuos_reciclados_kg",
            "residuos_aterro_kg",
            "devolucoes_logistica_reversa_un",
            "volume_total_entregas_un",
            "scope1_co2e_tons",
            "scope2_co2e_tons",
            "scope3_co2e_tons",
            "total_gross_emissions_co2e_tons",
            "creditos_carbono_tco2e",
        )
    )

    if not any_calculable_metric:
        cats = ", ".join(table_role.get("detected_categories") or ["nenhuma categoria de negócio"])
        ambig_hint = ""
        if ambiguities:
            ambig_cols = "; ".join(f"{a['canonical_field']}: {a['candidate_columns']}" for a in ambiguities)
            ambig_hint = f" Ambiguidades pendentes de confirmação: {ambig_cols}."
        raise ValueError(
            f"Dataset '{filename}' incompatível com os motores Financeiro/ESG: nenhuma coluna de negócio válida "
            f"(receita, custos, lucro, energia, combustível, água, resíduos, entregas ou emissões GEE) foi identificada. "
            f"Categorias detectadas: [{cats}].{ambig_hint} "
            "Selecione uma tabela de fatos operacionais ou revise o mapeamento canônico na tela Qualidade & Schema."
        )

    period_labels_raw = (
        [str(v) for v in df["periodo"].tolist() if pd.notna(v) and str(v).strip() != ""]
        if "periodo" in df.columns
        else [f"M{idx + 1:02d}" for idx in range(len(df))]
    )
    period_analyzed = {
        "start": period_labels_raw[0] if period_labels_raw else period_start,
        "end": period_labels_raw[-1] if period_labels_raw else period_end,
        "periods_count": len(df),
    }

    # Carregamento de fatores de emissão cadastrados no banco (compatíveis por categoria e unidade)
    db_factors = database.list_emission_factors()
    factor_diesel = _select_compatible_factor(db_factors, "Combustíveis Fósseis", "tCO2e/L", emission_factor_source)
    factor_elec = _select_compatible_factor(db_factors, "Energia Elétrica", "tCO2e/kWh", emission_factor_source)
    factor_transp = _select_compatible_factor(db_factors, "Transporte Rodoviário Carga", "tCO2e/t.km", emission_factor_source)

    anomalies: List[Dict[str, Any]] = []
    unavailable_indicators: List[Dict[str, Any]] = []
    limitations: List[str] = []
    warnings: List[str] = []
    indicators: Dict[str, Dict[str, Any]] = {}

    if ambiguities:
        for amb in ambiguities:
            warnings.append(amb["reason"])

    # Anomalias linha a linha sem descarte silencioso
    for idx, row in df.iterrows():
        per = str(row.get("periodo", f"linha_{idx}"))
        if cols_info["receita_bruta"]["has_valid"]:
            rb_v = cols_info["receita_bruta"]["series"].iloc[idx]
            if pd.notnull(rb_v) and rb_v < 0:
                anomalies.append({"periodo": per, "type": "RECEITA_NEGATIVA", "value": float(rb_v)})
        if cols_info["energia_kwh"]["has_valid"]:
            eng_v = cols_info["energia_kwh"]["series"].iloc[idx]
            if pd.notnull(eng_v) and eng_v < 0:
                anomalies.append({"periodo": per, "type": "ENERGIA_NEGATIVA", "value": float(eng_v)})
        if cols_info["combustivel_litros"]["has_valid"]:
            comb_v = cols_info["combustivel_litros"]["series"].iloc[idx]
            if pd.notnull(comb_v) and comb_v < 0:
                anomalies.append({"periodo": per, "type": "COMBUSTIVEL_NEGATIVO", "value": float(comb_v)})
        if cols_info["residuos_gerados_kg"]["has_valid"] and cols_info["residuos_reciclados_kg"]["has_valid"]:
            rg_v = cols_info["residuos_gerados_kg"]["series"].iloc[idx]
            rr_v = cols_info["residuos_reciclados_kg"]["series"].iloc[idx]
            if pd.notnull(rg_v) and pd.notnull(rr_v) and rr_v > (rg_v + 1e-4):
                anomalies.append({
                    "periodo": per,
                    "type": "RECICLADO_MAIOR_QUE_GERADO",
                    "gerado": float(rg_v),
                    "reciclado": float(rr_v),
                })

    def _status_for_single(col_key: str) -> str:
        info = cols_info[col_key]
        if info["has_valid"]:
            if info["valid_count"] < len(df):
                return "calculated"  # Há dados válidos suficientes; nulos preservados com nota
            return "calculated"
        if info["invalid_only"]:
            return "invalid"
        if info["in_schema"] and info["all_null"]:
            return "incomplete"
        return "unavailable"

    def _record_unavailable(
        *,
        ind_id: str,
        name: str,
        domain: str,
        unit: str,
        formula: str,
        required_fields: List[str],
        optional_fields: Optional[List[str]] = None,
        missing_columns: List[str],
        reason: str,
        status: str = "unavailable",
        source_columns: Optional[List[str]] = None,
    ) -> None:
        indicators[ind_id] = _make_indicator(
            indicator_id=ind_id,
            name=name,
            domain=domain,
            status=status,
            value=None,
            unit=unit,
            formula=formula,
            required_fields=required_fields,
            optional_fields=optional_fields,
            source_columns=source_columns or [],
            canonical_fields=[f for f in required_fields if f not in missing_columns],
            origin="unavailable",
            aggregation="none",
            period=period_analyzed,
            records_used=0,
            missing_columns=missing_columns,
            reason=reason,
            limitations=[reason],
        )
        unavailable_indicators.append({
            "indicator": ind_id,
            "name": name,
            "domain": domain,
            "status": status,
            "missing_columns": missing_columns,
            "reason": reason,
        })

    # ========================================================================
    # 1. KPIs Financeiros Consolidados (independentes + conferência matemática)
    # ========================================================================
    i_rb = cols_info["receita_bruta"]
    i_imp = cols_info["impostos_devolucoes"]
    i_rl = cols_info["receita_liquida"]
    i_cf = cols_info["custo_fixo"]
    i_cv = cols_info["custo_variavel"]
    i_ct = cols_info["custo_total"]
    i_desp = cols_info["despesas_operacionais"]
    i_lucro = cols_info["lucro_operacional"]

    # Receita Bruta
    receita_bruta_total: Optional[float] = (
        round(float(i_rb["series"].sum(skipna=True)), 2) if i_rb["has_valid"] else None
    )
    if i_rb["has_valid"]:
        p_var, m_var = _compute_variation_metrics(i_rb["series"])
        ind_warns = (
            [f"Existem {len(df) - i_rb['valid_count']} registro(s) com Receita Bruta ausente/nula (preservados sem conversão para zero)."]
            if i_rb["valid_count"] < len(df)
            else []
        )
        indicators["gross_revenue"] = _make_indicator(
            indicator_id="gross_revenue",
            name="Receita Bruta",
            domain="financial",
            status="calculated",
            value=receita_bruta_total,
            unit="BRL",
            formula="SUM(receita_bruta)",
            required_fields=["receita_bruta"],
            source_columns=_origs("receita_bruta"),
            canonical_fields=["receita_bruta"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_rb["valid_count"],
            warnings=ind_warns,
            period_variation_pct=p_var,
            latest_mom_variation_pct=m_var,
        )
        warnings.extend(ind_warns)
    else:
        _record_unavailable(
            ind_id="gross_revenue",
            name="Receita Bruta",
            domain="financial",
            unit="BRL",
            formula="SUM(receita_bruta)",
            required_fields=["receita_bruta"],
            missing_columns=["receita_bruta"],
            status=_status_for_single("receita_bruta"),
            reason="Coluna 'receita_bruta' ausente ou sem valores numéricos válidos.",
            source_columns=_origs("receita_bruta"),
        )

    # Impostos e Devoluções
    impostos_devolucoes_total: Optional[float] = (
        round(float(i_imp["series"].sum(skipna=True)), 2) if i_imp["has_valid"] else None
    )
    if i_imp["has_valid"]:
        p_var, m_var = _compute_variation_metrics(i_imp["series"])
        indicators["taxes_returns"] = _make_indicator(
            indicator_id="taxes_returns",
            name="Impostos e Devoluções",
            domain="financial",
            status="calculated",
            value=impostos_devolucoes_total,
            unit="BRL",
            formula="SUM(impostos_devolucoes)",
            required_fields=["impostos_devolucoes"],
            source_columns=_origs("impostos_devolucoes"),
            canonical_fields=["impostos_devolucoes"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_imp["valid_count"],
            period_variation_pct=p_var,
            latest_mom_variation_pct=m_var,
        )
    else:
        _record_unavailable(
            ind_id="taxes_returns",
            name="Impostos e Devoluções",
            domain="financial",
            unit="BRL",
            formula="SUM(impostos_devolucoes)",
            required_fields=["impostos_devolucoes"],
            missing_columns=["impostos_devolucoes"],
            status=_status_for_single("impostos_devolucoes"),
            reason="Coluna de impostos/devoluções ausente no dataset.",
            source_columns=_origs("impostos_devolucoes"),
        )

    # Receita Líquida (direta com conferência, ou calculada via ReceitaBruta - ImpostosDevolucoes)
    receita_liquida_total: Optional[float] = None
    net_rev_series = pd.Series(np.nan, index=df.index, dtype=float)
    if i_rl["has_valid"]:
        receita_liquida_total = round(float(i_rl["series"].sum(skipna=True)), 2)
        net_rev_series = i_rl["series"]
        rl_warnings: List[str] = []
        rl_recon: Optional[Dict[str, Any]] = None
        if i_rb["has_valid"] and i_imp["has_valid"]:
            expected_rl = round(float(receita_bruta_total - impostos_devolucoes_total), 2)
            diff_rl = round(abs(receita_liquida_total - expected_rl), 2)
            consistent_rl = diff_rl <= 0.10
            rl_recon = {
                "reported": receita_liquida_total,
                "formula_check": expected_rl,
                "diff": diff_rl,
                "consistent": consistent_rl,
            }
            if not consistent_rl:
                msg = (
                    f"Divergência contábil na Receita Líquida: valor informado ({receita_liquida_total:,.2f}) "
                    f"difere de ReceitaBruta - ImpostosDevolucoes ({expected_rl:,.2f}, diff={diff_rl:,.2f}). "
                    "Valor original preservado."
                )
                rl_warnings.append(msg)
                warnings.append(msg)
        p_var, m_var = _compute_variation_metrics(net_rev_series)
        indicators["net_revenue"] = _make_indicator(
            indicator_id="net_revenue",
            name="Receita Líquida",
            domain="financial",
            status="calculated",
            value=receita_liquida_total,
            unit="BRL",
            formula="receita_liquida (conferência: receita_bruta - impostos_devolucoes)",
            required_fields=["receita_liquida"],
            optional_fields=["receita_bruta", "impostos_devolucoes"],
            source_columns=_origs("receita_liquida", "receita_bruta", "impostos_devolucoes"),
            canonical_fields=["receita_liquida"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_rl["valid_count"],
            warnings=rl_warnings,
            reconciliation=rl_recon,
            period_variation_pct=p_var,
            latest_mom_variation_pct=m_var,
        )
    elif i_rb["has_valid"]:
        imp_ded = float(impostos_devolucoes_total or 0.0)
        receita_liquida_total = round(float(receita_bruta_total - imp_ded), 2)
        net_rev_series = i_rb["series"] - (i_imp["series"].fillna(0.0) if i_imp["has_valid"] else 0.0)
        rl_lims: List[str] = []
        if not i_imp["has_valid"]:
            lim_msg = "Deduções/impostos não informados na base; receita líquida igualada à receita bruta."
            rl_lims.append(lim_msg)
            limitations.append(lim_msg)
        p_var, m_var = _compute_variation_metrics(net_rev_series)
        indicators["net_revenue"] = _make_indicator(
            indicator_id="net_revenue",
            name="Receita Líquida",
            domain="financial",
            status="calculated",
            value=receita_liquida_total,
            unit="BRL",
            formula="receita_bruta - impostos_devolucoes",
            required_fields=["receita_bruta"],
            optional_fields=["impostos_devolucoes"],
            source_columns=_origs("receita_bruta", "impostos_devolucoes"),
            canonical_fields=["receita_bruta"] + (["impostos_devolucoes"] if i_imp["has_valid"] else []),
            origin="derived_formula",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_rb["valid_count"],
            limitations=rl_lims,
            period_variation_pct=p_var,
            latest_mom_variation_pct=m_var,
        )
    else:
        _record_unavailable(
            ind_id="net_revenue",
            name="Receita Líquida",
            domain="financial",
            unit="BRL",
            formula="receita_liquida | receita_bruta - impostos_devolucoes",
            required_fields=["receita_liquida", "receita_bruta"],
            missing_columns=["receita_liquida", "receita_bruta"],
            reason="Colunas 'receita_liquida' e 'receita_bruta' ausentes no dataset.",
        )

    # Custos Fixos, Variáveis, Despesas e Custo Total
    custo_fixo_total: Optional[float] = round(float(i_cf["series"].sum(skipna=True)), 2) if i_cf["has_valid"] else None
    custo_variavel_total: Optional[float] = round(float(i_cv["series"].sum(skipna=True)), 2) if i_cv["has_valid"] else None
    despesas_operacionais_total: Optional[float] = round(float(i_desp["series"].sum(skipna=True)), 2) if i_desp["has_valid"] else None

    for cid, cname, key in (
        ("fixed_cost", "Custos Fixos", "custo_fixo"),
        ("variable_cost", "Custos Variáveis", "custo_variavel"),
    ):
        info = cols_info[key]
        if info["has_valid"]:
            pv, mv = _compute_variation_metrics(info["series"])
            indicators[cid] = _make_indicator(
                indicator_id=cid,
                name=cname,
                domain="financial",
                status="calculated",
                value=round(float(info["series"].sum(skipna=True)), 2),
                unit="BRL",
                formula=f"SUM({key})",
                required_fields=[key],
                source_columns=_origs(key),
                canonical_fields=[key],
                origin="dataset_direct",
                aggregation="sum",
                period=period_analyzed,
                records_used=info["valid_count"],
                period_variation_pct=pv,
                latest_mom_variation_pct=mv,
            )
        else:
            _record_unavailable(
                ind_id=cid,
                name=cname,
                domain="financial",
                unit="BRL",
                formula=f"SUM({key})",
                required_fields=[key],
                missing_columns=[key],
                status=_status_for_single(key),
                reason=f"Coluna '{key}' ausente ou sem valores válidos no dataset.",
                source_columns=_origs(key),
            )

    has_cost_components = i_cf["has_valid"] or i_cv["has_valid"] or i_desp["has_valid"]
    has_any_cost = i_ct["has_valid"] or has_cost_components
    cost_series = pd.Series(np.nan, index=df.index, dtype=float)

    if i_ct["has_valid"]:
        custo_total: Optional[float] = round(float(i_ct["series"].sum(skipna=True)), 2)
        cost_series = i_ct["series"]
        ct_warnings: List[str] = []
        ct_recon: Optional[Dict[str, Any]] = None
        if i_cf["has_valid"] and i_cv["has_valid"]:
            expected_ct = round(
                float(custo_fixo_total or 0.0)
                + float(custo_variavel_total or 0.0)
                + float(despesas_operacionais_total or 0.0),
                2,
            )
            diff_ct = round(abs(custo_total - expected_ct), 2)
            consistent_ct = diff_ct <= 0.10
            ct_recon = {
                "reported": custo_total,
                "formula_check": expected_ct,
                "diff": diff_ct,
                "consistent": consistent_ct,
            }
            if not consistent_ct:
                msg = (
                    f"Divergência contábil no Custo Total: informado ({custo_total:,.2f}) "
                    f"difere de CustoFixo + CustoVariavel ({expected_ct:,.2f}, diff={diff_ct:,.2f}). "
                    "Valor original preservado."
                )
                ct_warnings.append(msg)
                warnings.append(msg)
        pv, mv = _compute_variation_metrics(cost_series)
        indicators["total_cost"] = _make_indicator(
            indicator_id="total_cost",
            name="Custos Totais",
            domain="financial",
            status="calculated",
            value=custo_total,
            unit="BRL",
            formula="custo_total (conferência: custo_fixo + custo_variavel)",
            required_fields=["custo_total"],
            optional_fields=["custo_fixo", "custo_variavel", "despesas_operacionais"],
            source_columns=_origs("custo_total", "custo_fixo", "custo_variavel", "despesas_operacionais"),
            canonical_fields=["custo_total"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_ct["valid_count"],
            warnings=ct_warnings,
            reconciliation=ct_recon,
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    elif has_cost_components:
        custo_total = round(
            float(custo_fixo_total or 0.0)
            + float(custo_variavel_total or 0.0)
            + float(despesas_operacionais_total or 0.0),
            2,
        )
        # Calcula série linha a linha preservando NaN quando todos os componentes da linha forem nulos
        comp_frames = [
            cols_info[k]["series"]
            for k in ("custo_fixo", "custo_variavel", "despesas_operacionais")
            if cols_info[k]["has_valid"]
        ]
        cost_df = pd.concat(comp_frames, axis=1)
        cost_series = cost_df.sum(axis=1, min_count=1)
        pv, mv = _compute_variation_metrics(cost_series)
        used_cost_canons = [k for k in ("custo_fixo", "custo_variavel", "despesas_operacionais") if cols_info[k]["has_valid"]]
        indicators["total_cost"] = _make_indicator(
            indicator_id="total_cost",
            name="Custos Totais",
            domain="financial",
            status="calculated",
            value=custo_total,
            unit="BRL",
            formula=" + ".join(used_cost_canons),
            required_fields=used_cost_canons,
            source_columns=_origs(*used_cost_canons),
            canonical_fields=used_cost_canons,
            origin="derived_formula",
            aggregation="sum",
            period=period_analyzed,
            records_used=int(cost_series.notna().sum()),
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        custo_total = None
        _record_unavailable(
            ind_id="total_cost",
            name="Custos Totais",
            domain="financial",
            unit="BRL",
            formula="custo_total | custo_fixo + custo_variavel + despesas_operacionais",
            required_fields=["custo_fixo", "custo_variavel", "custo_total"],
            missing_columns=["custo_fixo", "custo_variavel", "custo_total", "despesas_operacionais"],
            reason="Nenhuma coluna de custos ou despesas mapeada.",
        )

    # Lucro Operacional
    profit_series = pd.Series(np.nan, index=df.index, dtype=float)
    if i_lucro["has_valid"]:
        lucro_operacional_total: Optional[float] = round(float(i_lucro["series"].sum(skipna=True)), 2)
        profit_series = i_lucro["series"]
        lp_warnings: List[str] = []
        lp_recon: Optional[Dict[str, Any]] = None
        if receita_liquida_total is not None and custo_total is not None:
            expected_lp = round(float(receita_liquida_total - custo_total), 2)
            diff_lp = round(abs(lucro_operacional_total - expected_lp), 2)
            consistent_lp = diff_lp <= 0.10
            lp_recon = {
                "reported": lucro_operacional_total,
                "formula_check": expected_lp,
                "diff": diff_lp,
                "consistent": consistent_lp,
            }
            if not consistent_lp:
                msg = (
                    f"Divergência contábil no Lucro Operacional: informado ({lucro_operacional_total:,.2f}) "
                    f"difere de ReceitaLiquida - CustoTotal ({expected_lp:,.2f}, diff={diff_lp:,.2f}). "
                    "Valor original preservado."
                )
                lp_warnings.append(msg)
                warnings.append(msg)
        pv, mv = _compute_variation_metrics(profit_series)
        indicators["operating_profit"] = _make_indicator(
            indicator_id="operating_profit",
            name="Lucro Operacional",
            domain="financial",
            status="calculated",
            value=lucro_operacional_total,
            unit="BRL",
            formula="lucro_operacional (conferência: receita_liquida - custo_total)",
            required_fields=["lucro_operacional"],
            optional_fields=["receita_liquida", "custo_total"],
            source_columns=_origs("lucro_operacional", "receita_liquida", "custo_total"),
            canonical_fields=["lucro_operacional"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_lucro["valid_count"],
            warnings=lp_warnings,
            reconciliation=lp_recon,
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    elif receita_liquida_total is not None and custo_total is not None:
        lucro_operacional_total = round(float(receita_liquida_total - custo_total), 2)
        profit_series = net_rev_series - cost_series
        pv, mv = _compute_variation_metrics(profit_series)
        indicators["operating_profit"] = _make_indicator(
            indicator_id="operating_profit",
            name="Lucro Operacional",
            domain="financial",
            status="calculated",
            value=lucro_operacional_total,
            unit="BRL",
            formula="receita_liquida - custo_total",
            required_fields=["receita_liquida", "custo_total"],
            source_columns=_origs("receita_liquida", "receita_bruta", "impostos_devolucoes", "custo_total", "custo_fixo", "custo_variavel"),
            canonical_fields=["receita_liquida", "custo_total"],
            origin="derived_formula",
            aggregation="sum",
            period=period_analyzed,
            records_used=int(profit_series.notna().sum()),
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        lucro_operacional_total = None
        missing_lp = []
        if receita_liquida_total is None:
            missing_lp.append("receita_liquida")
        if custo_total is None:
            missing_lp.append("custo_total")
        _record_unavailable(
            ind_id="operating_profit",
            name="Lucro Operacional",
            domain="financial",
            unit="BRL",
            formula="lucro_operacional | receita_liquida - custo_total",
            required_fields=["receita_liquida", "custo_total"],
            missing_columns=missing_lp,
            reason="Requer receita líquida/bruta e custos válidos para apuração do resultado operacional.",
        )

    # Margens e ROI calculados sobre somas brutas não arredondadas para evitar deriva intermediária
    raw_net_rev: Optional[float] = (
        float(net_rev_series.sum(skipna=True))
        if (i_rl["has_valid"] or i_rb["has_valid"])
        else None
    )
    if i_rl["has_valid"]:
        raw_net_rev = float(i_rl["series"].sum(skipna=True))
    elif i_rb["has_valid"]:
        raw_rb_val = float(i_rb["series"].sum(skipna=True))
        raw_imp_val = float(i_imp["series"].sum(skipna=True)) if i_imp["has_valid"] else 0.0
        raw_net_rev = raw_rb_val - raw_imp_val

    raw_total_cost: Optional[float] = None
    if i_ct["has_valid"]:
        raw_total_cost = float(i_ct["series"].sum(skipna=True))
    elif has_cost_components:
        raw_total_cost = (
            (float(i_cf["series"].sum(skipna=True)) if i_cf["has_valid"] else 0.0)
            + (float(i_cv["series"].sum(skipna=True)) if i_cv["has_valid"] else 0.0)
            + (float(i_desp["series"].sum(skipna=True)) if i_desp["has_valid"] else 0.0)
        )

    raw_custo_var: Optional[float] = float(i_cv["series"].sum(skipna=True)) if i_cv["has_valid"] else None
    raw_profit: Optional[float] = None
    if i_lucro["has_valid"]:
        raw_profit = float(i_lucro["series"].sum(skipna=True))
    elif raw_net_rev is not None and raw_total_cost is not None:
        raw_profit = raw_net_rev - raw_total_cost

    margem_bruta_pct: Optional[float] = (
        round(((raw_net_rev - raw_custo_var) / raw_net_rev) * 100.0, 2)
        if (raw_net_rev is not None and raw_net_rev > 0 and raw_custo_var is not None)
        else None
    )
    margem_liquida_pct: Optional[float] = (
        round((raw_profit / raw_net_rev) * 100.0, 2)
        if (raw_profit is not None and raw_net_rev is not None and raw_net_rev > 0)
        else None
    )
    margem_operacional_pct = margem_liquida_pct
    roi_operacional_pct: Optional[float] = (
        round((raw_profit / raw_total_cost) * 100.0, 2)
        if (raw_profit is not None and raw_total_cost is not None and raw_total_cost > 0)
        else None
    )

    if margem_operacional_pct is not None:
        margin_series = pd.Series(
            [
                round((float(lp) / float(rl)) * 100.0, 2)
                if (pd.notnull(lp) and pd.notnull(rl) and float(rl) > 0)
                else np.nan
                for lp, rl in zip(profit_series, net_rev_series)
            ],
            index=df.index,
            dtype=float,
        )
        pv, mv = _compute_variation_metrics(margin_series)
        indicators["operating_margin_pct"] = _make_indicator(
            indicator_id="operating_margin_pct",
            name="Margem Operacional",
            domain="financial",
            status="calculated",
            value=margem_operacional_pct,
            unit="%",
            formula="(lucro_operacional / receita_liquida) * 100",
            required_fields=["lucro_operacional", "receita_liquida"],
            source_columns=_origs("lucro_operacional", "receita_liquida", "receita_bruta", "custo_total", "custo_fixo", "custo_variavel"),
            canonical_fields=["lucro_operacional", "receita_liquida"],
            origin="derived_formula",
            aggregation="ratio",
            period=period_analyzed,
            records_used=int(margin_series.notna().sum()),
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="operating_margin_pct",
            name="Margem Operacional",
            domain="financial",
            unit="%",
            formula="(lucro_operacional / receita_liquida) * 100",
            required_fields=["lucro_operacional", "receita_liquida"],
            missing_columns=[c for c in ("lucro_operacional", "receita_liquida") if (lucro_operacional_total is None and c == "lucro_operacional") or (receita_liquida_total is None and c == "receita_liquida")],
            reason="Requer lucro operacional e receita líquida positiva para cálculo de margem.",
        )

    expense_composition: Optional[Dict[str, Any]] = None
    if has_any_cost and custo_total and custo_total > 0:
        expense_composition = {
            "custo_fixo_pct": round(((custo_fixo_total or 0.0) / custo_total) * 100.0, 2) if i_cf["has_valid"] else None,
            "custo_variavel_pct": round(((custo_variavel_total or 0.0) / custo_total) * 100.0, 2) if i_cv["has_valid"] else None,
            "despesas_operacionais_pct": round(((despesas_operacionais_total or 0.0) / custo_total) * 100.0, 2) if i_desp["has_valid"] else None,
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
        "margem_operacional_pct": margem_operacional_pct,
        "roi_operacional_pct": roi_operacional_pct,
        "expense_composition": expense_composition,
    }

    # ========================================================================
    # 2. KPIs Operacionais Consolidados (preservando zeros reais vs ausência)
    # ========================================================================
    i_unid = cols_info["unidades_vendidas"]
    i_prod = cols_info["quantidade_produzida"]
    i_log_rev = cols_info["devolucoes_logistica_reversa_un"]
    i_entregas = cols_info["volume_total_entregas_un"]

    unidades_vendidas_total: Optional[float] = round(float(i_unid["series"].sum(skipna=True)), 2) if i_unid["has_valid"] else None
    quantidade_produzida_total: Optional[float] = round(float(i_prod["series"].sum(skipna=True)), 2) if i_prod["has_valid"] else None

    if i_prod["has_valid"]:
        pv, mv = _compute_variation_metrics(i_prod["series"])
        indicators["production_quantity"] = _make_indicator(
            indicator_id="production_quantity",
            name="Quantidade Produzida",
            domain="operational",
            status="calculated",
            value=quantidade_produzida_total,
            unit="un",
            formula="SUM(quantidade_produzida)",
            required_fields=["quantidade_produzida"],
            source_columns=_origs("quantidade_produzida"),
            canonical_fields=["quantidade_produzida"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_prod["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="production_quantity",
            name="Quantidade Produzida",
            domain="operational",
            unit="un",
            formula="SUM(quantidade_produzida)",
            required_fields=["quantidade_produzida"],
            missing_columns=["quantidade_produzida"],
            status=_status_for_single("quantidade_produzida"),
            reason="Coluna de quantidade total produzida ('quantidade_produzida') não encontrada no dataset.",
            source_columns=_origs("quantidade_produzida"),
        )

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

    devolucoes_logistica_reversa_total: Optional[float] = (
        round(float(i_log_rev["series"].sum(skipna=True)), 2) if i_log_rev["has_valid"] else None
    )
    volume_total_entregas_total: Optional[float] = (
        round(float(i_entregas["series"].sum(skipna=True)), 2) if i_entregas["has_valid"] else None
    )

    if i_log_rev["has_valid"]:
        lr_warns: List[str] = []
        if i_log_rev["all_zero"]:
            z_msg = (
                f"Coluna '{i_log_rev['orig_col']}' registrada com valor zero (0.0) em todos os "
                f"{i_log_rev['valid_count']} períodos. Confira se representa a realidade operacional."
            )
            lr_warns.append(z_msg)
            warnings.append(z_msg)
        pv, mv = _compute_variation_metrics(i_log_rev["series"])
        indicators["reverse_logistics_returns"] = _make_indicator(
            indicator_id="reverse_logistics_returns",
            name="Devoluções de Logística Reversa",
            domain="operational",
            status="calculated",
            value=devolucoes_logistica_reversa_total,
            unit="un",
            formula="SUM(devolucoes_logistica_reversa_un)",
            required_fields=["devolucoes_logistica_reversa_un"],
            source_columns=_origs("devolucoes_logistica_reversa_un"),
            canonical_fields=["devolucoes_logistica_reversa_un"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_log_rev["valid_count"],
            warnings=lr_warns,
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="reverse_logistics_returns",
            name="Devoluções de Logística Reversa",
            domain="operational",
            unit="un",
            formula="SUM(devolucoes_logistica_reversa_un)",
            required_fields=["devolucoes_logistica_reversa_un"],
            missing_columns=["devolucoes_logistica_reversa_un"],
            status=_status_for_single("devolucoes_logistica_reversa_un"),
            reason="Coluna de devoluções de logística reversa ausente.",
            source_columns=_origs("devolucoes_logistica_reversa_un"),
        )

    if i_entregas["has_valid"]:
        ent_warns: List[str] = []
        if i_entregas["all_zero"]:
            z_msg = (
                f"Coluna '{i_entregas['orig_col']}' registrada com valor zero (0.0) em todos os "
                f"{i_entregas['valid_count']} períodos. Confira se representa a realidade operacional; "
                "indicadores de taxa/intensidade logística não serão calculados com denominador zero."
            )
            ent_warns.append(z_msg)
            warnings.append(z_msg)
        pv, mv = _compute_variation_metrics(i_entregas["series"])
        indicators["delivered_volume"] = _make_indicator(
            indicator_id="delivered_volume",
            name="Volume Total de Entregas",
            domain="operational",
            status="calculated",
            value=volume_total_entregas_total,
            unit="un",
            formula="SUM(volume_total_entregas_un)",
            required_fields=["volume_total_entregas_un"],
            source_columns=_origs("volume_total_entregas_un"),
            canonical_fields=["volume_total_entregas_un"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_entregas["valid_count"],
            warnings=ent_warns,
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="delivered_volume",
            name="Volume Total de Entregas",
            domain="operational",
            unit="un",
            formula="SUM(volume_total_entregas_un)",
            required_fields=["volume_total_entregas_un"],
            missing_columns=["volume_total_entregas_un"],
            status=_status_for_single("volume_total_entregas_un"),
            reason="Coluna de volume total de entregas ausente.",
            source_columns=_origs("volume_total_entregas_un"),
        )

    taxa_logistica_reversa_pct: Optional[float] = (
        round((devolucoes_logistica_reversa_total / volume_total_entregas_total) * 100.0, 2)
        if (devolucoes_logistica_reversa_total is not None and volume_total_entregas_total is not None and volume_total_entregas_total > 0)
        else None
    )
    if taxa_logistica_reversa_pct is not None:
        indicators["reverse_logistics_rate_pct"] = _make_indicator(
            indicator_id="reverse_logistics_rate_pct",
            name="Taxa de Logística Reversa",
            domain="operational",
            status="calculated",
            value=taxa_logistica_reversa_pct,
            unit="%",
            formula="(devolucoes_logistica_reversa_un / volume_total_entregas_un) * 100",
            required_fields=["devolucoes_logistica_reversa_un", "volume_total_entregas_un"],
            source_columns=_origs("devolucoes_logistica_reversa_un", "volume_total_entregas_un"),
            canonical_fields=["devolucoes_logistica_reversa_un", "volume_total_entregas_un"],
            origin="derived_formula",
            aggregation="ratio",
            period=period_analyzed,
            records_used=min(i_log_rev["valid_count"], i_entregas["valid_count"]),
        )
    else:
        reason_rlr = (
            "Volume total de entregas igual a zero; divisão por zero evitada para taxa de logística reversa."
            if (i_entregas["has_valid"] and (volume_total_entregas_total or 0.0) <= 0.0)
            else "Colunas de entregas/devoluções ausentes para cálculo da taxa de logística reversa."
        )
        _record_unavailable(
            ind_id="reverse_logistics_rate_pct",
            name="Taxa de Logística Reversa",
            domain="operational",
            unit="%",
            formula="(devolucoes_logistica_reversa_un / volume_total_entregas_un) * 100",
            required_fields=["devolucoes_logistica_reversa_un", "volume_total_entregas_un"],
            missing_columns=[c for c in ("devolucoes_logistica_reversa_un", "volume_total_entregas_un") if not cols_info[c]["has_valid"]],
            reason=reason_rlr,
            source_columns=_origs("devolucoes_logistica_reversa_un", "volume_total_entregas_un"),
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
    # 3. KPIs Ambientais (Energia, Combustível, Água, Resíduos)
    # ========================================================================
    i_eng = cols_info["energia_kwh"]
    i_agua = cols_info["consumo_agua_m3"]
    i_comb = cols_info["combustivel_litros"]
    i_mat = cols_info["materia_prima_kg"]
    i_rg = cols_info["residuos_gerados_kg"]
    i_rr = cols_info["residuos_reciclados_kg"]
    i_ra = cols_info["residuos_aterro_kg"]
    i_tkm = cols_info["transporte_tkm"]

    energia_total_kwh: Optional[float] = round(float(i_eng["series"].sum(skipna=True)), 2) if i_eng["has_valid"] else None
    agua_total_m3: Optional[float] = round(float(i_agua["series"].sum(skipna=True)), 2) if i_agua["has_valid"] else None
    combustivel_total_litros: Optional[float] = round(float(i_comb["series"].sum(skipna=True)), 2) if i_comb["has_valid"] else None
    materia_prima_total_kg: Optional[float] = round(float(i_mat["series"].sum(skipna=True)), 2) if i_mat["has_valid"] else None
    residuos_gerados_kg: Optional[float] = round(float(i_rg["series"].sum(skipna=True)), 2) if i_rg["has_valid"] else None
    residuos_reciclados_kg: Optional[float] = round(float(i_rr["series"].sum(skipna=True)), 2) if i_rr["has_valid"] else None

    # Energia
    if i_eng["has_valid"]:
        pv, mv = _compute_variation_metrics(i_eng["series"])
        indicators["energy_consumption"] = _make_indicator(
            indicator_id="energy_consumption",
            name="Consumo de Energia Elétrica",
            domain="esg",
            status="calculated",
            value=energia_total_kwh,
            unit="kWh",
            formula="SUM(energia_kwh)",
            required_fields=["energia_kwh"],
            source_columns=_origs("energia_kwh"),
            canonical_fields=["energia_kwh"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_eng["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="energy_consumption",
            name="Consumo de Energia Elétrica",
            domain="esg",
            unit="kWh",
            formula="SUM(energia_kwh)",
            required_fields=["energia_kwh"],
            missing_columns=["energia_kwh"],
            status=_status_for_single("energia_kwh"),
            reason="Coluna de consumo de energia elétrica ('energia_kwh') ausente.",
            source_columns=_origs("energia_kwh"),
        )

    # Combustível
    if i_comb["has_valid"]:
        pv, mv = _compute_variation_metrics(i_comb["series"])
        indicators["fuel_consumption"] = _make_indicator(
            indicator_id="fuel_consumption",
            name="Consumo de Combustível",
            domain="esg",
            status="calculated",
            value=combustivel_total_litros,
            unit="L",
            formula="SUM(combustivel_litros)",
            required_fields=["combustivel_litros"],
            source_columns=_origs("combustivel_litros"),
            canonical_fields=["combustivel_litros"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_comb["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="fuel_consumption",
            name="Consumo de Combustível",
            domain="esg",
            unit="L",
            formula="SUM(combustivel_litros)",
            required_fields=["combustivel_litros"],
            missing_columns=["combustivel_litros"],
            status=_status_for_single("combustivel_litros"),
            reason="Coluna de consumo de combustível ('combustivel_litros') ausente.",
            source_columns=_origs("combustivel_litros"),
        )

    # Água (NUNCA inventada quando ausente)
    if i_agua["has_valid"]:
        pv, mv = _compute_variation_metrics(i_agua["series"])
        indicators["water_consumption"] = _make_indicator(
            indicator_id="water_consumption",
            name="Consumo de Água",
            domain="esg",
            status="calculated",
            value=agua_total_m3,
            unit="m³",
            formula="SUM(consumo_agua_m3)",
            required_fields=["consumo_agua_m3"],
            source_columns=_origs("consumo_agua_m3"),
            canonical_fields=["consumo_agua_m3"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_agua["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="water_consumption",
            name="Consumo de Água",
            domain="esg",
            unit="m³",
            formula="SUM(consumo_agua_m3)",
            required_fields=["consumo_agua_m3"],
            missing_columns=["consumo_agua_m3"],
            status=_status_for_single("consumo_agua_m3"),
            reason="Coluna de consumo de água ('consumo_agua_m3') não encontrada no dataset.",
            source_columns=_origs("consumo_agua_m3"),
        )

    # Resíduos: gerados, reciclados, aterro, taxa de reciclagem e participação em aterro
    if i_rg["has_valid"]:
        pv, mv = _compute_variation_metrics(i_rg["series"])
        indicators["waste_generated"] = _make_indicator(
            indicator_id="waste_generated",
            name="Resíduos Gerados",
            domain="esg",
            status="calculated",
            value=residuos_gerados_kg,
            unit="kg",
            formula="SUM(residuos_gerados_kg)",
            required_fields=["residuos_gerados_kg"],
            source_columns=_origs("residuos_gerados_kg"),
            canonical_fields=["residuos_gerados_kg"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_rg["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="waste_generated",
            name="Resíduos Gerados",
            domain="esg",
            unit="kg",
            formula="SUM(residuos_gerados_kg)",
            required_fields=["residuos_gerados_kg"],
            missing_columns=["residuos_gerados_kg"],
            status=_status_for_single("residuos_gerados_kg"),
            reason="Coluna de resíduos gerados ('residuos_gerados_kg') ausente.",
        )

    if i_rr["has_valid"]:
        pv, mv = _compute_variation_metrics(i_rr["series"])
        indicators["waste_recycled"] = _make_indicator(
            indicator_id="waste_recycled",
            name="Resíduos Reciclados",
            domain="esg",
            status="calculated",
            value=residuos_reciclados_kg,
            unit="kg",
            formula="SUM(residuos_reciclados_kg)",
            required_fields=["residuos_reciclados_kg"],
            source_columns=_origs("residuos_reciclados_kg"),
            canonical_fields=["residuos_reciclados_kg"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_rr["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="waste_recycled",
            name="Resíduos Reciclados",
            domain="esg",
            unit="kg",
            formula="SUM(residuos_reciclados_kg)",
            required_fields=["residuos_reciclados_kg"],
            missing_columns=["residuos_reciclados_kg"],
            status=_status_for_single("residuos_reciclados_kg"),
            reason="Coluna de resíduos reciclados ('residuos_reciclados_kg') ausente.",
        )

    # Resíduos destinados a aterro (direto ou por diferença, com validação de consistência)
    residuos_aterro_kg: Optional[float] = None
    waste_landfill_series = pd.Series(np.nan, index=df.index, dtype=float)
    if i_ra["has_valid"]:
        residuos_aterro_kg = round(float(i_ra["series"].sum(skipna=True)), 2)
        waste_landfill_series = i_ra["series"]
        wl_warns: List[str] = []
        wl_recon: Optional[Dict[str, Any]] = None
        if residuos_gerados_kg is not None and residuos_reciclados_kg is not None:
            expected_total_w = round(residuos_reciclados_kg + residuos_aterro_kg, 2)
            diff_w = round(abs(residuos_gerados_kg - expected_total_w), 2)
            consistent_w = diff_w <= 0.10
            wl_recon = {
                "gerados": residuos_gerados_kg,
                "reciclados_mais_aterro": expected_total_w,
                "diff": diff_w,
                "consistent": consistent_w,
            }
            if not consistent_w:
                w_msg = (
                    f"Divergência no balanço de resíduos: reciclados + aterro ({expected_total_w:,.2f} kg) "
                    f"difere de gerados ({residuos_gerados_kg:,.2f} kg). Valores originais preservados."
                )
                wl_warns.append(w_msg)
                warnings.append(w_msg)
        pv, mv = _compute_variation_metrics(waste_landfill_series)
        indicators["waste_landfilled"] = _make_indicator(
            indicator_id="waste_landfilled",
            name="Resíduos Destinados a Aterro",
            domain="esg",
            status="calculated",
            value=residuos_aterro_kg,
            unit="kg",
            formula="residuos_aterro_kg (conferência: residuos_gerados_kg - residuos_reciclados_kg)",
            required_fields=["residuos_aterro_kg"],
            optional_fields=["residuos_gerados_kg", "residuos_reciclados_kg"],
            source_columns=_origs("residuos_aterro_kg", "residuos_gerados_kg", "residuos_reciclados_kg"),
            canonical_fields=["residuos_aterro_kg"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_ra["valid_count"],
            warnings=wl_warns,
            reconciliation=wl_recon,
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    elif residuos_gerados_kg is not None and residuos_reciclados_kg is not None:
        residuos_aterro_kg = round(max(0.0, residuos_gerados_kg - residuos_reciclados_kg), 2)
        waste_landfill_series = (i_rg["series"] - i_rr["series"]).clip(lower=0.0)
        pv, mv = _compute_variation_metrics(waste_landfill_series)
        indicators["waste_landfilled"] = _make_indicator(
            indicator_id="waste_landfilled",
            name="Resíduos Destinados a Aterro",
            domain="esg",
            status="calculated",
            value=residuos_aterro_kg,
            unit="kg",
            formula="MAX(0, residuos_gerados_kg - residuos_reciclados_kg)",
            required_fields=["residuos_gerados_kg", "residuos_reciclados_kg"],
            source_columns=_origs("residuos_gerados_kg", "residuos_reciclados_kg"),
            canonical_fields=["residuos_gerados_kg", "residuos_reciclados_kg"],
            origin="derived_formula",
            aggregation="sum",
            period=period_analyzed,
            records_used=min(i_rg["valid_count"], i_rr["valid_count"]),
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="waste_landfilled",
            name="Resíduos Destinados a Aterro",
            domain="esg",
            unit="kg",
            formula="residuos_aterro_kg | residuos_gerados_kg - residuos_reciclados_kg",
            required_fields=["residuos_aterro_kg"],
            missing_columns=["residuos_aterro_kg", "residuos_gerados_kg", "residuos_reciclados_kg"],
            reason="Colunas de resíduos em aterro ou gerados/reciclados ausentes.",
        )

    raw_res_ger: Optional[float] = float(i_rg["series"].sum(skipna=True)) if i_rg["has_valid"] else None
    raw_res_rec: Optional[float] = float(i_rr["series"].sum(skipna=True)) if i_rr["has_valid"] else None
    raw_res_aterro: Optional[float] = (
        float(i_ra["series"].sum(skipna=True))
        if i_ra["has_valid"]
        else (max(0.0, raw_res_ger - raw_res_rec) if (raw_res_ger is not None and raw_res_rec is not None) else None)
    )
    raw_energia: Optional[float] = float(i_eng["series"].sum(skipna=True)) if i_eng["has_valid"] else None

    taxa_reciclagem_pct: Optional[float] = (
        round((raw_res_rec / raw_res_ger) * 100.0, 2)
        if (raw_res_ger is not None and raw_res_rec is not None and raw_res_ger > 0)
        else None
    )
    if taxa_reciclagem_pct is not None:
        indicators["recycling_rate_pct"] = _make_indicator(
            indicator_id="recycling_rate_pct",
            name="Taxa de Reciclagem",
            domain="esg",
            status="calculated",
            value=taxa_reciclagem_pct,
            unit="%",
            formula="(residuos_reciclados_kg / residuos_gerados_kg) * 100",
            required_fields=["residuos_reciclados_kg", "residuos_gerados_kg"],
            source_columns=_origs("residuos_reciclados_kg", "residuos_gerados_kg"),
            canonical_fields=["residuos_reciclados_kg", "residuos_gerados_kg"],
            origin="derived_formula",
            aggregation="ratio",
            period=period_analyzed,
            records_used=min(i_rr["valid_count"], i_rg["valid_count"]),
        )
    else:
        _record_unavailable(
            ind_id="recycling_rate_pct",
            name="Taxa de Reciclagem",
            domain="esg",
            unit="%",
            formula="(residuos_reciclados_kg / residuos_gerados_kg) * 100",
            required_fields=["residuos_reciclados_kg", "residuos_gerados_kg"],
            missing_columns=[c for c in ("residuos_reciclados_kg", "residuos_gerados_kg") if not cols_info[c]["has_valid"]],
            reason="Requer resíduos gerados (> 0) e resíduos reciclados para calcular taxa de reciclagem.",
        )

    participacao_aterro_pct: Optional[float] = (
        round((raw_res_aterro / raw_res_ger) * 100.0, 2)
        if (raw_res_ger is not None and raw_res_aterro is not None and raw_res_ger > 0)
        else None
    )
    if participacao_aterro_pct is not None:
        indicators["landfill_share_pct"] = _make_indicator(
            indicator_id="landfill_share_pct",
            name="Participação em Aterro",
            domain="esg",
            status="calculated",
            value=participacao_aterro_pct,
            unit="%",
            formula="(residuos_aterro_kg / residuos_gerados_kg) * 100",
            required_fields=["residuos_aterro_kg", "residuos_gerados_kg"],
            source_columns=_origs("residuos_aterro_kg", "residuos_gerados_kg", "residuos_reciclados_kg"),
            canonical_fields=["residuos_aterro_kg", "residuos_gerados_kg"],
            origin="derived_formula",
            aggregation="ratio",
            period=period_analyzed,
            records_used=i_rg["valid_count"],
        )
    else:
        _record_unavailable(
            ind_id="landfill_share_pct",
            name="Participação em Aterro",
            domain="esg",
            unit="%",
            formula="(residuos_aterro_kg / residuos_gerados_kg) * 100",
            required_fields=["residuos_aterro_kg", "residuos_gerados_kg"],
            missing_columns=[c for c in ("residuos_aterro_kg", "residuos_gerados_kg") if not cols_info[c]["has_valid"]],
            reason="Requer resíduos gerados (> 0) e resíduos em aterro.",
        )

    # Intensidade energética por receita (calculada sobre somas brutas antes de arredondar)
    intensidade_energetica_kwh_por_mil_brl: Optional[float] = (
        round(raw_energia / (raw_net_rev / 1000.0), 3)
        if (raw_energia is not None and raw_net_rev is not None and raw_net_rev > 0)
        else None
    )

    # ========================================================================
    # 4. GHG Protocol — Modo 1 (Informadas) vs Modo 2 (Recálculo por Atividade)
    # ========================================================================
    i_rep_s1 = cols_info["scope1_co2e_tons"]
    i_rep_s2 = cols_info["scope2_co2e_tons"]
    i_rep_s3 = cols_info["scope3_co2e_tons"]
    i_rep_gross = cols_info["total_gross_emissions_co2e_tons"]
    i_cred = cols_info["creditos_carbono_tco2e"]

    has_reported_ghg = any(x["has_valid"] for x in (i_rep_s1, i_rep_s2, i_rep_s3, i_rep_gross))
    has_activity_ghg = i_comb["has_valid"] or i_eng["has_valid"] or i_tkm["has_valid"] or i_entregas["has_valid"]

    requested_mode = (emissions_mode or "auto").strip().lower()
    if requested_mode not in ("auto", "reported", "activity_based"):
        requested_mode = "auto"
    if requested_mode == "reported":
        ghg_mode = "reported"
    elif requested_mode == "activity_based":
        ghg_mode = "activity_based"
    else:
        ghg_mode = "reported" if has_reported_ghg else "activity_based"

    emission_factors_used: List[Dict[str, Any]] = []
    ghg_inventory: List[Dict[str, Any]] = []

    factor_diesel_val = float(factor_diesel["factor_value"]) if factor_diesel is not None else None
    factor_transp_val = float(factor_transp["factor_value"]) if factor_transp is not None else None

    # Resolução temporal do Escopo 2 (SIN/MCTI por mês YYYY-MM, com alternativa anual do próprio ano YYYY)
    act_s2_series = pd.Series(np.nan, index=df.index, dtype=float)
    resolved_elec_records: List[Dict[str, Any]] = []
    missing_elec_periods: List[str] = []
    annual_fallback_periods: List[str] = []
    if i_eng["has_valid"]:
        for idx in df.index:
            eng_row = i_eng["series"].iloc[idx]
            if pd.isna(eng_row):
                continue
            per_val = df["periodo"].iloc[idx] if "periodo" in df.columns else period_start
            f_row = resolve_sin_factor_for_period(
                per_val,
                db_factors,
                allow_annual_fallback=True,
                preferred_source=emission_factor_source,
            )
            if f_row is None:
                missing_elec_periods.append(str(per_val))
            else:
                act_s2_series.iloc[idx] = (float(eng_row) / 1000.0) * float(f_row["factor_tco2_mwh"])
                resolved_elec_records.append(f_row)
                if f_row.get("used_annual_fallback"):
                    annual_fallback_periods.append(str(per_val))

    act_s2_complete = bool(i_eng["has_valid"] and len(missing_elec_periods) == 0 and len(resolved_elec_records) > 0)
    act_s2_raw = float(act_s2_series.sum(skipna=True)) if act_s2_complete else None
    act_s2 = round(act_s2_raw, 4) if act_s2_raw is not None else None

    factor_elec_consolidated: Optional[Dict[str, Any]] = None
    factor_elec_val: Optional[float] = None
    if act_s2_complete and resolved_elec_records:
        total_mwh = float(raw_energia or 0.0) / 1000.0
        eff_mwh = round(act_s2_raw / total_mwh, 6) if (total_mwh > 0 and act_s2_raw is not None) else float(resolved_elec_records[0]["factor_tco2_mwh"])
        eff_kwh = round(eff_mwh / 1000.0, 9)
        uses_annual = len(annual_fallback_periods) > 0
        uses_monthly = any(not r.get("used_annual_fallback") for r in resolved_elec_records)
        granularity = "mixed" if (uses_annual and uses_monthly) else ("annual_fallback" if uses_annual else "monthly")
        uniq_versions = list(dict.fromkeys(str(r.get("version", "")) for r in resolved_elec_records if r.get("version")))
        uniq_sources = list(dict.fromkeys(str(r.get("source", "")) for r in resolved_elec_records if r.get("source")))
        uniq_applied: Dict[str, Dict[str, Any]] = {}
        for r in resolved_elec_records:
            rp = str(r.get("reference_period", ""))
            if rp and rp not in uniq_applied:
                uniq_applied[rp] = {
                    "reference_period": rp,
                    "factor_tco2_mwh": float(r["factor_tco2_mwh"]),
                    "normalized_factor_tco2_kwh": float(r["factor_tco2_kwh"]),
                    "original_unit": r.get("original_unit") or "tCO2/MWh",
                    "normalized_unit": r.get("normalized_unit") or "tCO2/kWh",
                    "source": r.get("source"),
                    "obtained_at": r.get("obtained_at"),
                    "version": r.get("version"),
                    "methodology": r.get("methodology"),
                    "granularity": r.get("granularity"),
                    "used_annual_fallback": bool(r.get("used_annual_fallback")),
                }
        ref0 = resolved_elec_records[0]
        factor_elec_consolidated = {
            "id": "ef_sin_period_resolved" if len(uniq_applied) > 1 else ref0.get("id", "ef_sin_period_resolved"),
            "scope": "Escopo 2",
            "category": "Energia Elétrica",
            "source": " | ".join(uniq_sources) if uniq_sources else ref0.get("source", "MCTI / SIRENE"),
            "version": " + ".join(uniq_versions) if uniq_versions else ref0.get("version", "MCTI-SIN"),
            "unit": "tCO2/MWh",
            "original_unit": "tCO2/MWh",
            "normalized_unit": "tCO2/kWh",
            "factor_value": eff_mwh,
            "normalized_factor_value": eff_kwh,
            "valid_period": f"{period_analyzed['start']}..{period_analyzed['end']}" if len(uniq_applied) > 1 else ref0.get("valid_period", period_analyzed["start"]),
            "obtained_at": ref0.get("obtained_at", ""),
            "methodology": (
                "Alternativa metodológica com fator médio anual do SIN (MCTI) aplicado por ausência parcial/total dos fatores mensais."
                if uses_annual
                else "Fatores médios mensais publicados pelo MCTI / SIRENE (tCO2/MWh) aplicados mês a mês sobre (EnergiaKwh / 1000)."
            ),
            "granularity": granularity,
            "used_annual_fallback": uses_annual,
            "annual_fallback_periods": list(dict.fromkeys(annual_fallback_periods)),
            "monthly_factors_applied": list(uniq_applied.values()),
        }
        factor_elec = factor_elec_consolidated
        factor_elec_val = eff_kwh
    elif factor_elec is not None and not i_eng["has_valid"]:
        factor_elec_val = float(factor_elec["factor_value"]) / 1000.0 if "mwh" in str(factor_elec.get("unit", "")).lower() else float(factor_elec["factor_value"])
    else:
        factor_elec = None
        factor_elec_val = None

    # Cálculo paralelo opcional para comparação/reconciliação (NUNCA somado ao modo principal)
    act_s1 = round(float(combustivel_total_litros) * factor_diesel_val, 4) if (i_comb["has_valid"] and factor_diesel_val is not None) else None
    act_s3: Optional[float] = None
    act_s3_uses_proxy = False
    if factor_transp_val is not None:
        if i_tkm["has_valid"]:
            act_s3 = round(float(i_tkm["series"].sum(skipna=True)) * factor_transp_val, 4)
        elif i_entregas["has_valid"]:
            act_s3 = round(float(volume_total_entregas_total or 0.0) * 0.1 * factor_transp_val, 4)
            act_s3_uses_proxy = True

    rep_s1_raw = float(i_rep_s1["series"].sum(skipna=True)) if i_rep_s1["has_valid"] else None
    rep_s2_raw = float(i_rep_s2["series"].sum(skipna=True)) if i_rep_s2["has_valid"] else None
    rep_s3_raw = float(i_rep_s3["series"].sum(skipna=True)) if i_rep_s3["has_valid"] else None
    rep_gross_raw = float(i_rep_gross["series"].sum(skipna=True)) if i_rep_gross["has_valid"] else None

    rep_s1 = round(rep_s1_raw, 4) if rep_s1_raw is not None else None
    rep_s2 = round(rep_s2_raw, 4) if rep_s2_raw is not None else None
    rep_s3 = round(rep_s3_raw, 4) if rep_s3_raw is not None else None
    rep_gross = round(rep_gross_raw, 4) if rep_gross_raw is not None else None

    act_s1_raw = (float(i_comb["series"].sum(skipna=True)) * factor_diesel_val) if (i_comb["has_valid"] and factor_diesel_val is not None) else None

    s1_unit_scale_anomaly_1000x = False
    s2_unit_scale_anomaly_1000x = False
    scope1_unit_normalized = False
    scope2_unit_normalized = False
    scope2_normalized_by: Optional[str] = None
    eff_rep_s1_series = i_rep_s1["series"]
    eff_rep_s2_series = i_rep_s2["series"]
    eff_rep_s3_series = i_rep_s3["series"]

    if (
        rep_s1_raw is not None
        and act_s1_raw is not None
        and act_s1_raw > 0
        and 900.0 <= (rep_s1_raw / act_s1_raw) <= 1100.0
    ):
        s1_unit_scale_anomaly_1000x = True
        if requested_mode == "auto":
            eff_rep_s1_series = i_rep_s1["series"] / 1000.0
            scope1_unit_normalized = True

    rep_s2_implied_per_kwh = (rep_s2_raw / float(raw_energia)) if (rep_s2_raw is not None and raw_energia and raw_energia > 0) else None
    if rep_s2_raw is not None and (
        (act_s2_raw is not None and act_s2_raw > 0 and (rep_s2_raw / act_s2_raw) >= 100.0)
        or (rep_s2_implied_per_kwh is not None and rep_s2_implied_per_kwh >= 0.01)
    ):
        s2_unit_scale_anomaly_1000x = True
        if requested_mode == "auto":
            if act_s2_complete and factor_elec_consolidated is not None:
                eff_rep_s2_series = act_s2_series
                scope2_normalized_by = "mcti_sin_period_factor"
            else:
                eff_rep_s2_series = i_rep_s2["series"] / 1000.0
                scope2_normalized_by = "scale_div_1000_fallback"
            scope2_unit_normalized = True

    scope1_co2e_tons: Optional[float] = None
    scope2_co2e_tons: Optional[float] = None
    scope3_co2e_tons: Optional[float] = None
    total_gross_emissions_co2e_tons: Optional[float] = None
    raw_gross_eff: Optional[float] = None
    ghg_reconciliation: Optional[Dict[str, Any]] = None

    has_positive_s3_activity = (
        (i_tkm["has_valid"] and float(i_tkm["series"].sum(skipna=True)) > 0)
        or (i_entregas["has_valid"] and (volume_total_entregas_total or 0.0) > 0)
    )

    if ghg_mode == "reported":
        # MODO 1: Emissões já informadas no dataset (sem dupla contagem!)
        if rep_s1 is not None:
            s1_raw_eff = float(eff_rep_s1_series.sum(skipna=True))
            scope1_co2e_tons = round(s1_raw_eff, 4)
            s1_warnings: List[str] = []
            s1_origin = "dataset_direct_unit_normalized" if scope1_unit_normalized else "dataset_direct"
            if s1_unit_scale_anomaly_1000x:
                if scope1_unit_normalized:
                    s1_msg = (
                        f"Escopo 1 normalizado por fator 1/1.000 (de {rep_s1:,.4f} kgCO2e para {scope1_co2e_tons:,.4f} tCO2e) "
                        f"para reconciliação com Combustível * fator ({act_s1:,.4f} tCO2e)."
                    )
                else:
                    s1_msg = (
                        f"Inconsistência crítica de escala (1.000x) no Escopo 1 informado ({rep_s1:,.4f}) vs recálculo "
                        f"por combustível * fator ({act_s1:,.4f} tCO2e). Valor bruto mantido por seleção explícita."
                    )
                s1_warnings.append(s1_msg)
                warnings.append(s1_msg)
            ghg_inventory.append({
                "scope": "Escopo 1",
                "activity": "Emissões diretas informadas (importadas do dataset)",
                "quantity": combustivel_total_litros,
                "original_unit": "tCO2e (normalizado 1/1000)" if scope1_unit_normalized else "tCO2e",
                "original_reported_value": rep_s1,
                "normalized_from_1000x": scope1_unit_normalized,
                "emissions_tco2e": scope1_co2e_tons,
                "origin": s1_origin,
                "status": "calculated_with_caveat" if s1_warnings else "calculated",
            })
            pv, mv = _compute_variation_metrics(eff_rep_s1_series)
            indicators["scope1_emissions"] = _make_indicator(
                indicator_id="scope1_emissions",
                name="Emissões Escopo 1 (Informadas)",
                domain="ghg",
                status="calculated",
                value=scope1_co2e_tons,
                unit="tCO2e",
                formula="SUM(scope1_co2e_tons) / 1000 (normalizado para tCO2e)" if scope1_unit_normalized else "SUM(scope1_co2e_tons)",
                required_fields=["scope1_co2e_tons"],
                source_columns=_origs("scope1_co2e_tons"),
                canonical_fields=["scope1_co2e_tons"],
                origin=s1_origin,
                aggregation="sum",
                period=period_analyzed,
                records_used=i_rep_s1["valid_count"],
                warnings=s1_warnings,
                period_variation_pct=pv,
                latest_mom_variation_pct=mv,
            )
        else:
            _record_unavailable(
                ind_id="scope1_emissions",
                name="Emissões Escopo 1",
                domain="ghg",
                unit="tCO2e",
                formula="SUM(scope1_co2e_tons)",
                required_fields=["scope1_co2e_tons"],
                missing_columns=["scope1_co2e_tons"],
                reason="Coluna de emissões Escopo 1 ausente para o modo de emissões informadas.",
            )

        if rep_s2 is not None:
            s2_raw_eff = float(eff_rep_s2_series.sum(skipna=True))
            scope2_co2e_tons = round(s2_raw_eff, 4)
            s2_warnings: List[str] = []
            s2_limitations: List[str] = []
            s2_origin = (
                "dataset_recalculated_mcti_sin_period"
                if scope2_normalized_by == "mcti_sin_period_factor"
                else ("dataset_direct_unit_normalized" if scope2_unit_normalized else "dataset_direct")
            )
            if s2_unit_scale_anomaly_1000x:
                implied_s2_factor_kwh = (rep_s2_raw / float(i_eng["series"].sum(skipna=True))) if float(i_eng["series"].sum(skipna=True)) > 0 else 0.0
                if scope2_unit_normalized and scope2_normalized_by == "mcti_sin_period_factor" and factor_elec_consolidated is not None:
                    emission_factors_used.append(factor_elec_consolidated)
                    eff_mwh_disp = factor_elec_consolidated["factor_value"]
                    s2_msg = (
                        f"Inconsistência de unidade/fator corrigida no Escopo 2: coluna original somava {rep_s2:,.4f} "
                        f"(fator implícito {implied_s2_factor_kwh:.6f}/kWh incompatível com o SIN MCTI). "
                        f"Recalculado período a período por (EnergiaKwh / 1.000) * fator SIN do mês "
                        f"(média ponderada {eff_mwh_disp:.4f} tCO2/MWh) para {scope2_co2e_tons:,.4f} tCO2e."
                    )
                elif scope2_unit_normalized:
                    s2_msg = (
                        f"Inconsistência de unidade (1.000x) corrigida no Escopo 2: coluna original somava {rep_s2:,.4f} "
                        f"(fator implícito {implied_s2_factor_kwh:.6f}/kWh, equivalente a kgCO2e ou tCO2/MWh). "
                        f"Normalizado para {scope2_co2e_tons:,.4f} tCO2e."
                    )
                else:
                    s2_msg = (
                        f"Inconsistência crítica de unidade/escala no Escopo 2 informado ({rep_s2:,.4f}) vs recálculo SIN por período "
                        f"({f'{act_s2:,.4f} tCO2e' if act_s2 is not None else 'fator SIN indisponível'}; fator implícito {implied_s2_factor_kwh:.6f}/kWh). "
                        f"Valor bruto preservado por seleção explícita de modo 'reported'."
                    )
                s2_warnings.append(s2_msg)
                warnings.append(s2_msg)
            if scope2_normalized_by == "mcti_sin_period_factor" and annual_fallback_periods:
                fb_msg = (
                    f"Escopo 2 em alternativa metodológica anual para {len(annual_fallback_periods)} período(s) "
                    f"({', '.join(annual_fallback_periods[:6])}{'...' if len(annual_fallback_periods) > 6 else ''}): "
                    "fatores médios mensais do SIN indisponíveis no catálogo; utilizado fator médio anual oficial do ano correspondente."
                )
                s2_warnings.append(fb_msg)
                s2_limitations.append(fb_msg)
                warnings.append(fb_msg)
                limitations.append(fb_msg)

            ghg_inventory.append({
                "scope": "Escopo 2",
                "activity": "Emissões indiretas de energia elétrica (SIN MCTI)",
                "quantity": energia_total_kwh,
                "original_unit": "tCO2e (recalculado por período SIN MCTI)"
                if scope2_normalized_by == "mcti_sin_period_factor"
                else ("tCO2e (normalizado 1/1000 de kgCO2e/MWh)" if scope2_unit_normalized else "tCO2e"),
                "original_reported_value": rep_s2,
                "normalized_from_1000x": scope2_unit_normalized,
                "normalized_by": scope2_normalized_by,
                "factor_value": factor_elec["factor_value"] if factor_elec is not None else None,
                "factor_unit": factor_elec["unit"] if factor_elec is not None else None,
                "factor_source": factor_elec["source"] if factor_elec is not None else None,
                "factor_version": factor_elec["version"] if factor_elec is not None else None,
                "valid_period": factor_elec["valid_period"] if factor_elec is not None else None,
                "granularity": factor_elec.get("granularity") if factor_elec is not None else None,
                "emissions_tco2e": scope2_co2e_tons,
                "origin": s2_origin,
                "status": "calculated_with_caveat" if s2_warnings else "calculated",
            })
            pv, mv = _compute_variation_metrics(eff_rep_s2_series)
            indicators["scope2_emissions"] = _make_indicator(
                indicator_id="scope2_emissions",
                name=(
                    "Emissões Escopo 2 (SIN MCTI por Período)"
                    if scope2_normalized_by == "mcti_sin_period_factor"
                    else ("Emissões Escopo 2 (Normalizadas para tCO2e)" if scope2_unit_normalized else "Emissões Escopo 2 (Informadas)")
                ),
                domain="ghg",
                status="calculated",
                value=scope2_co2e_tons,
                unit="tCO2e",
                formula=(
                    "SUM((energia_kwh / 1000) * fator_sin_tco2_mwh[periodo])"
                    if scope2_normalized_by == "mcti_sin_period_factor"
                    else (
                        "SUM(scope2_co2e_tons) / 1000"
                        if scope2_unit_normalized
                        else "SUM(scope2_co2e_tons)"
                    )
                ),
                required_fields=["scope2_co2e_tons"],
                source_columns=_origs("scope2_co2e_tons", "energia_kwh") if scope2_normalized_by == "mcti_sin_period_factor" else _origs("scope2_co2e_tons"),
                canonical_fields=["scope2_co2e_tons"],
                origin=s2_origin,
                aggregation="sum",
                period=period_analyzed,
                records_used=i_rep_s2["valid_count"],
                factor_source=f"{factor_elec['source']} ({factor_elec['version']}, {factor_elec['unit']})" if factor_elec is not None else None,
                limitations=s2_limitations,
                warnings=s2_warnings,
                reconciliation={
                    "reported_raw": rep_s2,
                    "reported_div_1000": round(rep_s2_raw / 1000.0, 4) if rep_s2_raw is not None else None,
                    "activity_expected_tco2e": act_s2,
                    "normalized_to_tco2e": scope2_unit_normalized,
                    "normalized_by": scope2_normalized_by,
                    "unit_scale_anomaly_1000x": s2_unit_scale_anomaly_1000x,
                } if s2_unit_scale_anomaly_1000x else None,
                period_variation_pct=pv,
                latest_mom_variation_pct=mv,
            )
        else:
            _record_unavailable(
                ind_id="scope2_emissions",
                name="Emissões Escopo 2",
                domain="ghg",
                unit="tCO2e",
                formula="SUM(scope2_co2e_tons)",
                required_fields=["scope2_co2e_tons"],
                missing_columns=["scope2_co2e_tons"],
                reason="Coluna de emissões Escopo 2 ausente para o modo de emissões informadas.",
            )

        if rep_s3 is not None:
            scope3_co2e_tons = rep_s3
            s3_warnings: List[str] = []
            if scope3_co2e_tons > 0 and not has_positive_s3_activity:
                s3_caveat = (
                    f"Escopo 3 informado diretamente no dataset ({scope3_co2e_tons:,.4f} tCO2e), "
                    "porém sem atividade positiva de transporte/entregas (VolumeTotalEntregasUn = 0 e transporte_tkm ausente). "
                    "Proveniência preservada com ressalva metodológica."
                )
                s3_warnings.append(s3_caveat)
                warnings.append(s3_caveat)
                limitations.append(s3_caveat)
            ghg_inventory.append({
                "scope": "Escopo 3",
                "activity": "Emissões cadeia de valor informadas (importadas do dataset)",
                "original_unit": "tCO2e",
                "emissions_tco2e": scope3_co2e_tons,
                "origin": "dataset_direct",
                "status": "calculated_with_caveat" if s3_warnings else "calculated",
                "methodological_caveat": s3_warnings[0] if s3_warnings else None,
            })
            pv, mv = _compute_variation_metrics(eff_rep_s3_series)
            indicators["scope3_emissions"] = _make_indicator(
                indicator_id="scope3_emissions",
                name="Emissões Escopo 3 (Informadas)",
                domain="ghg",
                status="calculated",
                value=scope3_co2e_tons,
                unit="tCO2e",
                formula="SUM(scope3_co2e_tons)",
                required_fields=["scope3_co2e_tons"],
                source_columns=_origs("scope3_co2e_tons"),
                canonical_fields=["scope3_co2e_tons"],
                origin="dataset_direct",
                aggregation="sum",
                period=period_analyzed,
                records_used=i_rep_s3["valid_count"],
                warnings=s3_warnings,
                period_variation_pct=pv,
                latest_mom_variation_pct=mv,
            )
        else:
            _record_unavailable(
                ind_id="scope3_emissions",
                name="Emissões Escopo 3",
                domain="ghg",
                unit="tCO2e",
                formula="SUM(scope3_co2e_tons)",
                required_fields=["scope3_co2e_tons"],
                missing_columns=["scope3_co2e_tons"],
                reason="Coluna de emissões Escopo 3 ausente para o modo de emissões informadas.",
            )

        raw_eff_scope_parts = [
            float(s.sum(skipna=True))
            for ok, s in (
                (rep_s1 is not None, eff_rep_s1_series),
                (rep_s2 is not None, eff_rep_s2_series),
                (rep_s3 is not None, eff_rep_s3_series),
            )
            if ok
        ]
        raw_sum_scopes = sum(raw_eff_scope_parts) if raw_eff_scope_parts else None
        sum_rep_scopes = round(raw_sum_scopes, 4) if raw_sum_scopes is not None else None
        gross_warnings: List[str] = []
        gross_recon: Optional[Dict[str, Any]] = None
        any_scope_normalized = scope1_unit_normalized or scope2_unit_normalized

        if any_scope_normalized and sum_rep_scopes is not None:
            raw_gross_eff = raw_sum_scopes
            total_gross_emissions_co2e_tons = sum_rep_scopes
            diff_g = round(abs((rep_gross or 0.0) - sum_rep_scopes), 4) if rep_gross is not None else None
            gross_recon = {
                "reported_total": rep_gross,
                "sum_of_scopes": sum_rep_scopes,
                "diff": diff_g,
                "consistent": True,
                "unit_scale_normalized": True,
            }
            if rep_gross is not None and diff_g and diff_g > 0.05:
                g_msg = (
                    f"Emissões brutas recalculadas após correção de escala do Escopo 2/1: "
                    f"soma normalizada ({sum_rep_scopes:,.4f} tCO2e) substitui total bruto bruto sem escala ({rep_gross:,.4f})."
                )
                gross_warnings.append(g_msg)
                warnings.append(g_msg)
        elif rep_gross is not None:
            raw_gross_eff = rep_gross_raw
            total_gross_emissions_co2e_tons = rep_gross
            if sum_rep_scopes is not None:
                diff_g = round(abs(rep_gross - sum_rep_scopes), 4)
                consistent_g = diff_g <= 0.05
                gross_recon = {
                    "reported_total": rep_gross,
                    "sum_of_scopes": sum_rep_scopes,
                    "diff": diff_g,
                    "consistent": consistent_g,
                    "unit_scale_normalized": False,
                }
                if not consistent_g:
                    g_msg = (
                        f"Divergência nas emissões brutas: Total informado ({rep_gross:,.4f} tCO2e) "
                        f"difere da soma dos Escopos 1+2+3 ({sum_rep_scopes:,.4f} tCO2e). Valor original preservado."
                    )
                    gross_warnings.append(g_msg)
                    warnings.append(g_msg)
        else:
            raw_gross_eff = raw_sum_scopes
            total_gross_emissions_co2e_tons = sum_rep_scopes

        if total_gross_emissions_co2e_tons is not None:
            if i_rep_gross["has_valid"] and not any_scope_normalized:
                gross_series_ref = i_rep_gross["series"]
            else:
                gross_series_ref = pd.concat(
                    [
                        s
                        for k, s in (
                            ("scope1_co2e_tons", eff_rep_s1_series),
                            ("scope2_co2e_tons", eff_rep_s2_series),
                            ("scope3_co2e_tons", eff_rep_s3_series),
                        )
                        if cols_info[k]["has_valid"]
                    ],
                    axis=1,
                ).sum(axis=1, min_count=1)
            pv, mv = _compute_variation_metrics(gross_series_ref)
            indicators["total_gross_emissions"] = _make_indicator(
                indicator_id="total_gross_emissions",
                name="Total de Emissões Brutas (GEE)",
                domain="ghg",
                status="calculated",
                value=total_gross_emissions_co2e_tons,
                unit="tCO2e",
                formula="scope1 + scope2 (normalizado para tCO2e) + scope3 (sem abatimento de créditos)"
                if any_scope_normalized
                else "total_gross_emissions_co2e_tons (sem abatimento de créditos)",
                required_fields=["total_gross_emissions_co2e_tons"],
                optional_fields=["scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons"],
                source_columns=_origs("total_gross_emissions_co2e_tons", "scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons"),
                canonical_fields=["total_gross_emissions_co2e_tons"],
                origin="dataset_direct_unit_normalized" if any_scope_normalized else "dataset_direct",
                aggregation="sum",
                period=period_analyzed,
                records_used=len(df) if any_scope_normalized else (i_rep_gross["valid_count"] if i_rep_gross["has_valid"] else len(df)),
                warnings=gross_warnings,
                reconciliation=gross_recon,
                period_variation_pct=pv,
                latest_mom_variation_pct=mv,
            )
        else:
            _record_unavailable(
                ind_id="total_gross_emissions",
                name="Total de Emissões Brutas (GEE)",
                domain="ghg",
                unit="tCO2e",
                formula="scope1 + scope2 + scope3",
                required_fields=["total_gross_emissions_co2e_tons"],
                missing_columns=["total_gross_emissions_co2e_tons"],
                reason="Nenhuma coluna de emissão GEE válida foi identificada.",
            )

    else:
        # MODO 2: Recálculo determinístico por atividades e fatores cadastrados
        if i_comb["has_valid"]:
            if factor_diesel is not None:
                scope1_co2e_tons = act_s1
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
                    "origin": "activity_based",
                    "status": "calculated",
                })
                pv, mv = _compute_variation_metrics(i_comb["series"] * factor_diesel_val)
                indicators["scope1_emissions"] = _make_indicator(
                    indicator_id="scope1_emissions",
                    name="Emissões Escopo 1 (Por Atividade)",
                    domain="ghg",
                    status="calculated",
                    value=scope1_co2e_tons,
                    unit="tCO2e",
                    formula="combustivel_litros * factor_diesel",
                    required_fields=["combustivel_litros"],
                    source_columns=_origs("combustivel_litros"),
                    canonical_fields=["combustivel_litros"],
                    origin="activity_based",
                    aggregation="sum",
                    period=period_analyzed,
                    records_used=i_comb["valid_count"],
                    factor_source=f"{factor_diesel['source']} ({factor_diesel['version']}, {factor_diesel['unit']})",
                    period_variation_pct=pv,
                    latest_mom_variation_pct=mv,
                )
            else:
                reason_f1 = "Fator de emissão compatível para 'Combustíveis Fósseis' (tCO2e/L) ausente no cadastro."
                ghg_inventory.append({
                    "scope": "Escopo 1",
                    "activity": "Combustão de combustíveis fósseis",
                    "quantity": combustivel_total_litros,
                    "original_unit": "L",
                    "status": "pending_factor",
                    "emissions_tco2e": None,
                    "reason": reason_f1,
                })
                limitations.append(f"Escopo 1 incompleto: {reason_f1}")
                _record_unavailable(
                    ind_id="scope1_emissions",
                    name="Emissões Escopo 1",
                    domain="ghg",
                    unit="tCO2e",
                    formula="combustivel_litros * factor_diesel",
                    required_fields=["combustivel_litros"],
                    missing_columns=["emission_factor:Combustíveis Fósseis (tCO2e/L)"],
                    status="incomplete",
                    reason=reason_f1,
                    source_columns=_origs("combustivel_litros"),
                )
        else:
            _record_unavailable(
                ind_id="scope1_emissions",
                name="Emissões Escopo 1",
                domain="ghg",
                unit="tCO2e",
                formula="combustivel_litros * factor_diesel",
                required_fields=["combustivel_litros"],
                missing_columns=["combustivel_litros"],
                reason="Coluna de consumo de combustível ausente no dataset.",
            )

        if i_eng["has_valid"]:
            if act_s2_complete and factor_elec_consolidated is not None:
                scope2_co2e_tons = act_s2
                emission_factors_used.append(factor_elec_consolidated)
                s2_act_warnings: List[str] = []
                s2_act_limitations: List[str] = []
                if annual_fallback_periods:
                    fb_msg = (
                        f"Escopo 2 calculado via alternativa metodológica anual do SIN (MCTI) em "
                        f"{len(annual_fallback_periods)} período(s) ({', '.join(annual_fallback_periods[:6])}"
                        f"{'...' if len(annual_fallback_periods) > 6 else ''}) por ausência de fator mensal específico."
                    )
                    s2_act_warnings.append(fb_msg)
                    s2_act_limitations.append(fb_msg)
                    warnings.append(fb_msg)
                    limitations.append(fb_msg)
                ghg_inventory.append({
                    "scope": "Escopo 2",
                    "activity": "Energia elétrica adquirida (SIN MCTI)",
                    "quantity": energia_total_kwh,
                    "original_unit": "kWh",
                    "converted_quantity": round(float(energia_total_kwh or 0.0) / 1000.0, 4),
                    "converted_unit": "MWh",
                    "factor_value": factor_elec_consolidated["factor_value"],
                    "factor_unit": factor_elec_consolidated["unit"],
                    "factor_source": factor_elec_consolidated["source"],
                    "factor_version": factor_elec_consolidated["version"],
                    "valid_period": factor_elec_consolidated["valid_period"],
                    "granularity": factor_elec_consolidated["granularity"],
                    "emissions_tco2e": scope2_co2e_tons,
                    "origin": "activity_based",
                    "status": "calculated_with_caveat" if s2_act_warnings else "calculated",
                })
                pv, mv = _compute_variation_metrics(act_s2_series)
                indicators["scope2_emissions"] = _make_indicator(
                    indicator_id="scope2_emissions",
                    name="Emissões Escopo 2 (Por Atividade)",
                    domain="ghg",
                    status="calculated",
                    value=scope2_co2e_tons,
                    unit="tCO2e",
                    formula="SUM((energia_kwh / 1000) * fator_sin_tco2_mwh[periodo])",
                    required_fields=["energia_kwh"],
                    source_columns=_origs("energia_kwh"),
                    canonical_fields=["energia_kwh"],
                    origin="activity_based",
                    aggregation="sum",
                    period=period_analyzed,
                    records_used=i_eng["valid_count"],
                    factor_source=f"{factor_elec_consolidated['source']} ({factor_elec_consolidated['version']}, {factor_elec_consolidated['unit']})",
                    limitations=s2_act_limitations,
                    warnings=s2_act_warnings,
                    period_variation_pct=pv,
                    latest_mom_variation_pct=mv,
                )
            else:
                missing_lbl = ", ".join(list(dict.fromkeys(missing_elec_periods))[:6])
                reason_f2 = (
                    f"Fator oficial do SIN (MCTI) ausente para o(s) período(s): {missing_lbl}. "
                    "O sistema não aplica fator de ano anterior (ex.: 2023) como padrão."
                    if missing_elec_periods
                    else "Fator de emissão compatível para 'Energia Elétrica' (tCO2/MWh ou tCO2/kWh) ausente para o período do dataset."
                )
                ghg_inventory.append({
                    "scope": "Escopo 2",
                    "activity": "Energia elétrica adquirida (SIN)",
                    "quantity": energia_total_kwh,
                    "original_unit": "kWh",
                    "status": "pending_factor",
                    "emissions_tco2e": None,
                    "reason": reason_f2,
                })
                limitations.append(f"Escopo 2 incompleto: {reason_f2}")
                _record_unavailable(
                    ind_id="scope2_emissions",
                    name="Emissões Escopo 2",
                    domain="ghg",
                    unit="tCO2e",
                    formula="(energia_kwh / 1000) * fator_sin_tco2_mwh[periodo]",
                    required_fields=["energia_kwh"],
                    missing_columns=["emission_factor:Energia Elétrica (SIN MCTI)"],
                    status="incomplete",
                    reason=reason_f2,
                    source_columns=_origs("energia_kwh"),
                )
        else:
            _record_unavailable(
                ind_id="scope2_emissions",
                name="Emissões Escopo 2",
                domain="ghg",
                unit="tCO2e",
                formula="energia_kwh * factor_eletricidade",
                required_fields=["energia_kwh"],
                missing_columns=["energia_kwh"],
                reason="Coluna de consumo de energia elétrica ausente no dataset.",
            )

        if i_tkm["has_valid"] or i_entregas["has_valid"]:
            if factor_transp is not None:
                if i_tkm["has_valid"]:
                    tkm_total = float(i_tkm["series"].sum(skipna=True))
                    orig_qty = round(tkm_total, 2)
                    orig_unit = "t.km"
                    s3_series = i_tkm["series"] * factor_transp_val
                    s3_cols = _origs("transporte_tkm")
                    s3_canons = ["transporte_tkm"]
                else:
                    tkm_total = float(volume_total_entregas_total or 0.0) * 0.1
                    orig_qty = volume_total_entregas_total
                    orig_unit = "entregas (proxy 0.1 t.km/entrega)"
                    s3_series = i_entregas["series"] * 0.1 * factor_transp_val
                    s3_cols = _origs("volume_total_entregas_un")
                    s3_canons = ["volume_total_entregas_un"]
                    limitations.append(
                        "Escopo 3 calculado com fator de conversão estimado de 0,1 t.km por entrega "
                        "na ausência de coluna direta 'transporte_tkm'."
                    )
                scope3_co2e_tons = act_s3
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
                    "proxy_used": act_s3_uses_proxy,
                    "emissions_tco2e": scope3_co2e_tons,
                    "origin": "activity_based",
                    "status": "calculated",
                })
                pv, mv = _compute_variation_metrics(s3_series)
                indicators["scope3_emissions"] = _make_indicator(
                    indicator_id="scope3_emissions",
                    name="Emissões Escopo 3 (Por Atividade)",
                    domain="ghg",
                    status="calculated",
                    value=scope3_co2e_tons,
                    unit="tCO2e",
                    formula="(transporte_tkm | entregas * 0.1) * factor_transporte",
                    required_fields=s3_canons,
                    source_columns=s3_cols,
                    canonical_fields=s3_canons,
                    origin="activity_based",
                    aggregation="sum",
                    period=period_analyzed,
                    records_used=int(s3_series.notna().sum()),
                    factor_source=f"{factor_transp['source']} ({factor_transp['version']}, {factor_transp['unit']})",
                    period_variation_pct=pv,
                    latest_mom_variation_pct=mv,
                )
            else:
                reason_f3 = "Fator de emissão compatível para 'Transporte Rodoviário Carga' (tCO2e/t.km) ausente no cadastro."
                ghg_inventory.append({
                    "scope": "Escopo 3",
                    "activity": "Transporte rodoviário de carga",
                    "status": "pending_factor",
                    "emissions_tco2e": None,
                    "reason": reason_f3,
                })
                limitations.append(f"Escopo 3 incompleto: {reason_f3}")
                _record_unavailable(
                    ind_id="scope3_emissions",
                    name="Emissões Escopo 3",
                    domain="ghg",
                    unit="tCO2e",
                    formula="(transporte_tkm | entregas * 0.1) * factor_transporte",
                    required_fields=["transporte_tkm", "volume_total_entregas_un"],
                    missing_columns=["emission_factor:Transporte Rodoviário Carga (tCO2e/t.km)"],
                    status="incomplete",
                    reason=reason_f3,
                    source_columns=_origs("transporte_tkm", "volume_total_entregas_un"),
                )
        else:
            _record_unavailable(
                ind_id="scope3_emissions",
                name="Emissões Escopo 3",
                domain="ghg",
                unit="tCO2e",
                formula="(transporte_tkm | entregas * 0.1) * factor_transporte",
                required_fields=["transporte_tkm", "volume_total_entregas_un"],
                missing_columns=["transporte_tkm", "volume_total_entregas_un"],
                reason="Nenhuma coluna de transporte ou entregas logísticas mapeada.",
            )

        available_scopes = [val for val in (scope1_co2e_tons, scope2_co2e_tons, scope3_co2e_tons) if val is not None]
        raw_gross_eff = sum(available_scopes) if available_scopes else None
        total_gross_emissions_co2e_tons = round(raw_gross_eff, 4) if raw_gross_eff is not None else None
        if total_gross_emissions_co2e_tons is not None:
            indicators["total_gross_emissions"] = _make_indicator(
                indicator_id="total_gross_emissions",
                name="Total de Emissões Brutas (GEE)",
                domain="ghg",
                status="calculated",
                value=total_gross_emissions_co2e_tons,
                unit="tCO2e",
                formula="scope1 + scope2 + scope3 (sem abatimento de créditos)",
                required_fields=["scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons"],
                source_columns=_origs("combustivel_litros", "energia_kwh", "transporte_tkm", "volume_total_entregas_un"),
                canonical_fields=[c for c in ("combustivel_litros", "energia_kwh", "transporte_tkm", "volume_total_entregas_un") if cols_info[c]["has_valid"]],
                origin="activity_based",
                aggregation="sum",
                period=period_analyzed,
                records_used=len(df),
            )
        else:
            _record_unavailable(
                ind_id="total_gross_emissions",
                name="Total de Emissões Brutas (GEE)",
                domain="ghg",
                unit="tCO2e",
                formula="scope1 + scope2 + scope3",
                required_fields=["combustivel_litros", "energia_kwh", "transporte_tkm"],
                missing_columns=["combustivel_litros", "energia_kwh", "transporte_tkm"],
                status="incomplete" if has_activity_ghg else "unavailable",
                reason="Emissões brutas não puderam ser calculadas por ausência de atividades ou fatores de emissão.",
            )

    # Reconciliação entre Modo 1 (Informadas) e Modo 2 (Recalculadas) quando ambos estão disponíveis
    if has_reported_ghg and has_activity_ghg:
        act_vals = [v for v in (act_s1, act_s2, act_s3) if v is not None]
        act_gross = round(sum(act_vals), 4) if act_vals else None
        rep_gross_eff = rep_gross if rep_gross is not None else (
            round(sum(v for v in (rep_s1, rep_s2, rep_s3) if v is not None), 4)
            if any(v is not None for v in (rep_s1, rep_s2, rep_s3))
            else None
        )
        ghg_reconciliation = {
            "active_mode": ghg_mode,
            "requested_mode": requested_mode,
            "unit_scale_anomaly_1000x": bool(s1_unit_scale_anomaly_1000x or s2_unit_scale_anomaly_1000x),
            "scope1_unit_scale_anomaly_1000x": s1_unit_scale_anomaly_1000x,
            "scope2_unit_scale_anomaly_1000x": s2_unit_scale_anomaly_1000x,
            "scope1_unit_normalized": scope1_unit_normalized,
            "scope2_unit_normalized": scope2_unit_normalized,
            "scope2_normalized_by": scope2_normalized_by,
            "reported": {
                "scope1_co2e_tons": rep_s1,
                "scope2_co2e_tons": rep_s2,
                "scope2_div_1000": round(rep_s2_raw / 1000.0, 4) if rep_s2_raw is not None else None,
                "scope3_co2e_tons": rep_s3,
                "total_gross_emissions_co2e_tons": rep_gross_eff,
            },
            "normalized": {
                "scope1_co2e_tons": scope1_co2e_tons,
                "scope2_co2e_tons": scope2_co2e_tons,
                "scope3_co2e_tons": scope3_co2e_tons,
                "total_gross_emissions_co2e_tons": total_gross_emissions_co2e_tons,
            },
            "activity_based": {
                "scope1_co2e_tons": act_s1,
                "scope2_co2e_tons": act_s2,
                "scope3_co2e_tons": act_s3,
                "total_gross_emissions_co2e_tons": act_gross,
            },
            "differences": {
                "scope1_diff": round(abs(rep_s1 - act_s1), 4) if (rep_s1 is not None and act_s1 is not None) else None,
                "scope2_diff": round(abs(rep_s2 - act_s2), 4) if (rep_s2 is not None and act_s2 is not None) else None,
                "normalized_scope2_diff": round(abs(scope2_co2e_tons - act_s2), 4) if (scope2_co2e_tons is not None and act_s2 is not None) else None,
                "scope3_diff": round(abs(rep_s3 - act_s3), 4) if (rep_s3 is not None and act_s3 is not None) else None,
                "total_diff": round(abs(rep_gross_eff - act_gross), 4) if (rep_gross_eff is not None and act_gross is not None) else None,
            },
        }
        if rep_s2 is not None and act_s2 is not None and abs(rep_s2 - act_s2) > 1.0 and not scope2_unit_normalized:
            warnings.append(
                f"Reconciliação GEE Escopo 2: informado no dataset ({rep_s2:,.4f} tCO2e) difere do recálculo "
                f"por (EnergiaKwh / 1.000) * fator tCO2/MWh do período ({act_s2:,.4f} tCO2e). Os dois modos permanecem separados sem soma duplicada."
            )

    # Créditos de carbono adquiridos / aposentados (mantidos estritamente SEPARADOS)
    raw_credits = float(i_cred["series"].sum(skipna=True)) if i_cred["has_valid"] else None
    carbon_credits_acquired_tco2e: Optional[float] = (
        round(raw_credits, 4) if raw_credits is not None else None
    )
    if i_cred["has_valid"]:
        pv, mv = _compute_variation_metrics(i_cred["series"])
        indicators["carbon_credits"] = _make_indicator(
            indicator_id="carbon_credits",
            name="Créditos de Carbono (Conta Separada)",
            domain="ghg",
            status="calculated",
            value=carbon_credits_acquired_tco2e,
            unit="tCO2e",
            formula="SUM(creditos_carbono_tco2e) [NÃO abatido das emissões brutas]",
            required_fields=["creditos_carbono_tco2e"],
            source_columns=_origs("creditos_carbono_tco2e"),
            canonical_fields=["creditos_carbono_tco2e"],
            origin="dataset_direct",
            aggregation="sum",
            period=period_analyzed,
            records_used=i_cred["valid_count"],
            period_variation_pct=pv,
            latest_mom_variation_pct=mv,
        )
    else:
        _record_unavailable(
            ind_id="carbon_credits",
            name="Créditos de Carbono",
            domain="ghg",
            unit="tCO2e",
            formula="SUM(creditos_carbono_tco2e)",
            required_fields=["creditos_carbono_tco2e"],
            missing_columns=["creditos_carbono_tco2e"],
            status=_status_for_single("creditos_carbono_tco2e"),
            reason="Coluna de créditos de carbono ausente no dataset.",
        )

    credits_to_gross_emissions_ratio_pct: Optional[float] = (
        round((raw_credits / raw_gross_eff) * 100.0, 2)
        if (raw_credits is not None and raw_gross_eff is not None and raw_gross_eff > 0)
        else None
    )
    if credits_to_gross_emissions_ratio_pct is not None:
        indicators["credits_to_gross_ratio_pct"] = _make_indicator(
            indicator_id="credits_to_gross_ratio_pct",
            name="Proporção Créditos / Emissões Brutas (Informativo)",
            domain="ghg",
            status="calculated",
            value=credits_to_gross_emissions_ratio_pct,
            unit="%",
            formula="(creditos_carbono_tco2e / total_gross_emissions_co2e_tons) * 100 [indicador informativo; não representa neutralização]",
            required_fields=["creditos_carbono_tco2e", "total_gross_emissions_co2e_tons"],
            source_columns=_origs("creditos_carbono_tco2e", "total_gross_emissions_co2e_tons", "scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons"),
            canonical_fields=["creditos_carbono_tco2e", "total_gross_emissions_co2e_tons"],
            origin="derived_formula",
            aggregation="ratio",
            period=period_analyzed,
            records_used=i_cred["valid_count"],
        )
    else:
        _record_unavailable(
            ind_id="credits_to_gross_ratio_pct",
            name="Proporção Créditos / Emissões Brutas (Informativo)",
            domain="ghg",
            unit="%",
            formula="(creditos_carbono_tco2e / total_gross_emissions_co2e_tons) * 100",
            required_fields=["creditos_carbono_tco2e", "total_gross_emissions_co2e_tons"],
            missing_columns=[
                c
                for c, ok in (
                    ("creditos_carbono_tco2e", raw_credits is not None),
                    ("total_gross_emissions_co2e_tons", raw_gross_eff is not None and raw_gross_eff > 0),
                )
                if not ok
            ],
            reason="Requer créditos de carbono e emissões brutas (> 0).",
        )

    net_reference_after_credits_tco2e: Optional[float] = (
        round(raw_gross_eff - raw_credits, 4)
        if (raw_gross_eff is not None and raw_credits is not None)
        else None
    )

    carbon_intensity_kg_per_brl_revenue: Optional[float] = (
        round((raw_gross_eff * 1000.0) / raw_net_rev, 4)
        if (raw_gross_eff is not None and raw_net_rev is not None and raw_net_rev > 0)
        else None
    )

    # Indicadores de intensidade por unidade produzida (estritamente dependentes de 'quantidade_produzida')
    has_valid_production = quantidade_produzida_total is not None and quantidade_produzida_total > 0
    agua_por_unidade_m3: Optional[float] = (
        round(agua_total_m3 / quantidade_produzida_total, 4)
        if (agua_total_m3 is not None and has_valid_production)
        else None
    )
    eficiencia_energetica_kwh_por_un: Optional[float] = (
        round(energia_total_kwh / quantidade_produzida_total, 4)
        if (energia_total_kwh is not None and has_valid_production)
        else None
    )
    emissoes_por_unidade_produzida_tco2e: Optional[float] = (
        round(total_gross_emissions_co2e_tons / quantidade_produzida_total, 6)
        if (total_gross_emissions_co2e_tons is not None and has_valid_production)
        else None
    )
    rejeitos_por_unidade_kg: Optional[float] = (
        round(residuos_aterro_kg / quantidade_produzida_total, 4)
        if (residuos_aterro_kg is not None and has_valid_production)
        else None
    )

    for ind_id, ind_name, ind_unit, ind_val, ind_formula, req_fields in (
        (
            "water_per_unit_produced",
            "Água por Unidade Produzida",
            "m³/un",
            agua_por_unidade_m3,
            "consumo_agua_m3 / quantidade_produzida",
            ["consumo_agua_m3", "quantidade_produzida"],
        ),
        (
            "energy_per_unit_produced",
            "Energia por Unidade Produzida",
            "kWh/un",
            eficiencia_energetica_kwh_por_un,
            "energia_kwh / quantidade_produzida",
            ["energia_kwh", "quantidade_produzida"],
        ),
        (
            "emissions_per_unit_produced",
            "Emissões por Unidade Produzida",
            "tCO2e/un",
            emissoes_por_unidade_produzida_tco2e,
            "total_gross_emissions_co2e_tons / quantidade_produzida",
            ["total_gross_emissions_co2e_tons", "quantidade_produzida"],
        ),
    ):
        if ind_val is not None:
            indicators[ind_id] = _make_indicator(
                indicator_id=ind_id,
                name=ind_name,
                domain="esg",
                status="calculated",
                value=ind_val,
                unit=ind_unit,
                formula=ind_formula,
                required_fields=req_fields,
                source_columns=_origs(*req_fields),
                canonical_fields=req_fields,
                origin="derived_formula",
                aggregation="ratio",
                period=period_analyzed,
                records_used=i_prod["valid_count"],
            )
        else:
            missing_list = [
                f
                for f in req_fields
                if (f == "quantidade_produzida" and not has_valid_production)
                or (f == "consumo_agua_m3" and agua_total_m3 is None)
                or (f == "energia_kwh" and energia_total_kwh is None)
                or (f == "total_gross_emissions_co2e_tons" and total_gross_emissions_co2e_tons is None)
            ]
            _record_unavailable(
                ind_id=ind_id,
                name=ind_name,
                domain="esg",
                unit=ind_unit,
                formula=ind_formula,
                required_fields=req_fields,
                missing_columns=missing_list,
                reason=f"Indisponível — adicione as colunas ausentes: {', '.join(missing_list)}.",
                source_columns=_origs(*req_fields),
            )

    esg_kpis = {
        "energia_total_kwh": energia_total_kwh,
        "intensidade_energetica_kwh_por_mil_brl": intensidade_energetica_kwh_por_mil_brl,
        "eficiencia_energetica_kwh_por_un": eficiencia_energetica_kwh_por_un,
        "energia_por_unidade_produzida_kwh": eficiencia_energetica_kwh_por_un,
        "agua_total_m3": agua_total_m3,
        "agua_por_unidade_m3": agua_por_unidade_m3,
        "agua_por_unidade_produzida_m3": agua_por_unidade_m3,
        "combustivel_total_litros": combustivel_total_litros,
        "materia_prima_total_kg": materia_prima_total_kg,
        "residuos_gerados_kg": residuos_gerados_kg,
        "residuos_reciclados_kg": residuos_reciclados_kg,
        "residuos_aterro_kg": residuos_aterro_kg,
        "participacao_aterro_pct": participacao_aterro_pct,
        "rejeitos_por_unidade_kg": rejeitos_por_unidade_kg,
        "taxa_reciclagem_pct": taxa_reciclagem_pct,
        "scope1_co2e_tons": scope1_co2e_tons,
        "scope2_co2e_tons": scope2_co2e_tons,
        "scope3_co2e_tons": scope3_co2e_tons,
        "total_gross_emissions_co2e_tons": total_gross_emissions_co2e_tons,
        "emissoes_por_unidade_produzida_tco2e": emissoes_por_unidade_produzida_tco2e,
        "carbon_credits_acquired_tco2e": carbon_credits_acquired_tco2e,
        "credits_to_gross_emissions_ratio_pct": credits_to_gross_emissions_ratio_pct,
        "net_reference_after_credits_tco2e": net_reference_after_credits_tco2e,
        "carbon_intensity_kg_per_brl_revenue": carbon_intensity_kg_per_brl_revenue,
        "ghg_calculation_mode": ghg_mode,
        "scope2_unit_normalized": scope2_unit_normalized,
        "esg_governance_rule": (
            "REGRA INVIOLÁVEL GHG PROTOCOL: 'carbon_credits_acquired_tco2e' mantido "
            "estritamente separado de 'total_gross_emissions_co2e_tons'."
        ),
    }

    # ========================================================================
    # 5. Série Mensal Cronológica (PRESERVAÇÃO ESTRITA: None != 0.0)
    # ========================================================================
    def _cell_or_none(info: Dict[str, Any], idx: int) -> Optional[float]:
        if not info["has_valid"]:
            return None
        val = info["series"].iloc[idx]
        if pd.isna(val):
            return None
        return float(val)

    def _series_cell_or_none(has_valid: bool, ser: pd.Series, idx: int) -> Optional[float]:
        if not has_valid:
            return None
        val = ser.iloc[idx]
        if pd.isna(val):
            return None
        return float(val)

    monthly_series: List[Dict[str, Any]] = []
    annual_buckets: Dict[str, Dict[str, Any]] = {}
    _annual_sum_keys = (
        "receita_bruta",
        "impostos_devolucoes",
        "receita_liquida",
        "custo_fixo",
        "custo_variavel",
        "custo_total",
        "lucro_operacional",
        "energia_kwh",
        "combustivel_litros",
        "residuos_gerados_kg",
        "residuos_reciclados_kg",
        "residuos_aterro_kg",
        "scope1_co2e_tons",
        "scope2_co2e_tons",
        "scope3_co2e_tons",
        "total_gross_emissions_co2e_tons",
        "creditos_carbono_tco2e",
    )

    for idx, row in df.iterrows():
        per = str(row.get("periodo", f"M{idx+1:02d}"))
        rb = _cell_or_none(i_rb, idx)
        imp = _cell_or_none(i_imp, idx)
        if i_rl["has_valid"]:
            rl = _cell_or_none(i_rl, idx)
        elif rb is not None:
            rl = float(rb - (imp if imp is not None else 0.0))
        else:
            rl = None

        cf = _cell_or_none(i_cf, idx)
        cv = _cell_or_none(i_cv, idx)
        desp = _cell_or_none(i_desp, idx)
        if i_ct["has_valid"]:
            ct = _cell_or_none(i_ct, idx)
        elif any(x is not None for x in (cf, cv, desp)):
            ct = float((cf or 0.0) + (cv or 0.0) + (desp or 0.0))
        else:
            ct = None

        if i_lucro["has_valid"]:
            lucro = _cell_or_none(i_lucro, idx)
        elif rl is not None and ct is not None:
            lucro = float(rl - ct)
        else:
            lucro = None

        m_liq = round((lucro / rl * 100.0), 2) if (lucro is not None and rl is not None and rl > 0) else None

        eng = _cell_or_none(i_eng, idx)
        comb = _cell_or_none(i_comb, idx)
        rg = _cell_or_none(i_rg, idx)
        rr = _cell_or_none(i_rr, idx)
        if i_ra["has_valid"]:
            ra = _cell_or_none(i_ra, idx)
        elif rg is not None and rr is not None:
            ra = max(0.0, float(rg - rr))
        else:
            ra = None
        t_rec = round((rr / rg * 100.0), 2) if (rg is not None and rr is not None and rg > 0) else None

        rev_log_m = _cell_or_none(i_log_rev, idx)
        entregas_m = _cell_or_none(i_entregas, idx)

        if ghg_mode == "reported":
            m_sc1 = _series_cell_or_none(i_rep_s1["has_valid"], eff_rep_s1_series, idx)
            m_sc2 = _series_cell_or_none(i_rep_s2["has_valid"], eff_rep_s2_series, idx)
            m_sc3 = _series_cell_or_none(i_rep_s3["has_valid"], eff_rep_s3_series, idx)
            if i_rep_gross["has_valid"] and not (scope1_unit_normalized or scope2_unit_normalized):
                m_gross = _cell_or_none(i_rep_gross, idx)
            else:
                row_scopes = [x for x in (m_sc1, m_sc2, m_sc3) if x is not None]
                m_gross = round(sum(row_scopes), 6) if row_scopes else None
        else:
            m_sc1 = round(comb * factor_diesel_val, 6) if (comb is not None and factor_diesel_val is not None) else None
            m_sc2_raw = _series_cell_or_none(act_s2_complete, act_s2_series, idx)
            m_sc2 = round(m_sc2_raw, 6) if m_sc2_raw is not None else None
            if i_tkm["has_valid"] and factor_transp_val is not None:
                tkm_m = _cell_or_none(i_tkm, idx)
                m_sc3 = round(tkm_m * factor_transp_val, 6) if tkm_m is not None else None
            elif i_entregas["has_valid"] and factor_transp_val is not None:
                m_sc3 = round(entregas_m * 0.1 * factor_transp_val, 6) if entregas_m is not None else None
            else:
                m_sc3 = None
            row_scopes = [x for x in (m_sc1, m_sc2, m_sc3) if x is not None]
            m_gross = round(sum(row_scopes), 6) if row_scopes else None

        m_cred_raw = _cell_or_none(i_cred, idx)
        m_cred = round(m_cred_raw, 4) if m_cred_raw is not None else None

        ym_match = re.match(r"^(\d{4})", per.strip())
        if ym_match:
            yr_key = ym_match.group(1)
            if yr_key not in annual_buckets:
                annual_buckets[yr_key] = {"ano": yr_key, "periods_count": 0, "sums": {k: 0.0 for k in _annual_sum_keys}, "counts": {k: 0 for k in _annual_sum_keys}}
            b = annual_buckets[yr_key]
            b["periods_count"] += 1
            for k, raw_val in (
                ("receita_bruta", rb),
                ("impostos_devolucoes", imp),
                ("receita_liquida", rl),
                ("custo_fixo", cf),
                ("custo_variavel", cv),
                ("custo_total", ct),
                ("lucro_operacional", lucro),
                ("energia_kwh", eng),
                ("combustivel_litros", comb),
                ("residuos_gerados_kg", rg),
                ("residuos_reciclados_kg", rr),
                ("residuos_aterro_kg", ra),
                ("scope1_co2e_tons", m_sc1),
                ("scope2_co2e_tons", m_sc2),
                ("scope3_co2e_tons", m_sc3),
                ("total_gross_emissions_co2e_tons", m_gross),
                ("creditos_carbono_tco2e", m_cred_raw),
            ):
                if raw_val is not None:
                    b["sums"][k] += raw_val
                    b["counts"][k] += 1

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
            "margem_operacional_pct": m_liq,
            "margem_liquida_pct": m_liq,
            "energia_kwh": round(eng, 2) if eng is not None else None,
            "combustivel_litros": round(comb, 2) if comb is not None else None,
            "residuos_gerados_kg": round(rg, 2) if rg is not None else None,
            "residuos_reciclados_kg": round(rr, 2) if rr is not None else None,
            "residuos_aterro_kg": round(ra, 2) if ra is not None else None,
            "residuos_taxa_reciclagem_pct": t_rec,
            "devolucoes_logistica_reversa_un": round(rev_log_m, 2) if rev_log_m is not None else None,
            "volume_total_entregas_un": round(entregas_m, 2) if entregas_m is not None else None,
            "scope1_co2e_tons": round(m_sc1, 6) if m_sc1 is not None else None,
            "scope2_co2e_tons": round(m_sc2, 6) if m_sc2 is not None else None,
            "scope3_co2e_tons": round(m_sc3, 6) if m_sc3 is not None else None,
            "total_gross_emissions_co2e_tons": round(m_gross, 6) if m_gross is not None else None,
            "creditos_carbono_tco2e": m_cred,
        })

    # Consolidação Anual Determinística (agregação sobre somas brutas do ano, nunca média simples de margens)
    annual_summary: List[Dict[str, Any]] = []
    _ghg_annual_keys = {
        "scope1_co2e_tons",
        "scope2_co2e_tons",
        "scope3_co2e_tons",
        "total_gross_emissions_co2e_tons",
        "creditos_carbono_tco2e",
    }
    for yr_key in sorted(annual_buckets.keys()):
        b = annual_buckets[yr_key]
        sums = b["sums"]
        counts = b["counts"]
        yr_entry: Dict[str, Any] = {
            "ano": yr_key,
            "periods_count": b["periods_count"],
        }
        for k in _annual_sum_keys:
            if counts[k] > 0:
                decimals = 4 if k in _ghg_annual_keys else 2
                yr_entry[k] = round(sums[k], decimals)
            else:
                yr_entry[k] = None
        yr_rl = sums["receita_liquida"] if counts["receita_liquida"] > 0 else None
        yr_lucro = sums["lucro_operacional"] if counts["lucro_operacional"] > 0 else None
        yr_op_margin = (
            round((yr_lucro / yr_rl) * 100.0, 2)
            if (yr_rl is not None and yr_lucro is not None and yr_rl > 0)
            else None
        )
        yr_entry["margem_operacional_pct"] = yr_op_margin
        yr_entry["margem_liquida_pct"] = yr_op_margin
        yr_rg = sums["residuos_gerados_kg"] if counts["residuos_gerados_kg"] > 0 else None
        yr_rr = sums["residuos_reciclados_kg"] if counts["residuos_reciclados_kg"] > 0 else None
        yr_entry["taxa_reciclagem_pct"] = (
            round((yr_rr / yr_rg) * 100.0, 2)
            if (yr_rg is not None and yr_rr is not None and yr_rg > 0)
            else None
        )
        annual_summary.append(yr_entry)

    # Desempenho por unidade operacional quando coluna existir
    unit_breakdown: List[Dict[str, Any]] = []
    if "unidade_operacional" in df.columns:
        df_units = df.copy()
        df_units["_unit_name"] = df_units["unidade_operacional"].fillna("Não informada").astype(str)
        df_units["_rb"] = i_rb["series"] if i_rb["has_valid"] else np.nan
        df_units["_eng"] = i_eng["series"] if i_eng["has_valid"] else np.nan
        for unit_name, grp in df_units.groupby("_unit_name"):
            unit_breakdown.append({
                "unidade_operacional": unit_name,
                "records_count": int(len(grp)),
                "receita_bruta_total": round(float(grp["_rb"].sum(skipna=True)), 2) if i_rb["has_valid"] else None,
                "energia_total_kwh": round(float(grp["_eng"].sum(skipna=True)), 2) if i_eng["has_valid"] else None,
            })

    calculated_at = database.utc_now_iso()
    period_labels = [str(m["periodo"]) for m in monthly_series if m.get("periodo")]
    period_analyzed = {
        "start": period_labels[0] if period_labels else period_start,
        "end": period_labels[-1] if period_labels else period_end,
        "periods_count": len(monthly_series),
    }

    calculated_count = sum(1 for v in indicators.values() if v.get("status") == "calculated")
    unavailable_count = sum(1 for v in indicators.values() if v.get("status") == "unavailable")
    incomplete_count = sum(1 for v in indicators.values() if v.get("status") == "incomplete")
    invalid_count = sum(1 for v in indicators.values() if v.get("status") == "invalid")
    warnings_count = sum(1 for v in indicators.values() if v.get("warnings"))

    analysis_status = "complete" if (unavailable_count == 0 and incomplete_count == 0 and invalid_count == 0) else "partial"
    if analysis_status == "partial":
        limitations.insert(
            0,
            f"Análise parcial concluída ({calculated_count} indicador(es) calculado(s), "
            f"{unavailable_count + incomplete_count} indisponível(is)/incompleto(s) por ausência de dados ou fatores específicos).",
        )

    # Deduplica limitations e warnings preservando ordem
    limitations = list(dict.fromkeys(limitations))
    warnings = list(dict.fromkeys(warnings))

    summary_counts = {
        "total_indicators": len(indicators),
        "calculated": calculated_count,
        "unavailable": unavailable_count,
        "incomplete": incomplete_count,
        "invalid": invalid_count,
        "with_warnings": warnings_count,
    }

    indicator_metadata = {
        ind_id: {
            "name": meta["name"],
            "formula": meta["formula"],
            "unit": meta["unit"],
            "source_columns": meta["source_columns"],
            "canonical_fields": meta["canonical_fields"],
            "origin": meta["origin"],
            "aggregation": meta["aggregation"],
            "status": meta["status"],
            "records_used": meta["records_used"],
            "factor_source": meta["factor_source"],
        }
        for ind_id, meta in indicators.items()
    }

    traceability = {
        "project_id": project_id,
        "dataset_id": dataset_id,
        "dataset_filename": filename,
        "dataset_sha256": record.get("file_hash"),
        "table_role": role_code,
        "period_analyzed": period_analyzed,
        "records_used": len(df),
        "ghg_calculation_mode": ghg_mode,
        "column_provenance": canon_to_source,
        "calculated_at": calculated_at,
        "engine_version": ENGINE_VERSION,
    }

    # ========================================================================
    # 6. Persistência em Analyses e Logs de Auditoria
    # ========================================================================
    result_payload = {
        "analysis_status": analysis_status,
        "source_dataset": filename,
        "table_role": table_role,
        "period": period_analyzed,
        "records_used": len(df),
        "indicators": indicators,
        "summary_counts": summary_counts,
        "warnings": warnings,
        "ambiguities": ambiguities,
        "ghg_calculation_mode": ghg_mode,
        "ghg_reconciliation": ghg_reconciliation,
        "financial_kpis": financial_kpis,
        "operational_kpis": operational_kpis,
        "esg_kpis": esg_kpis,
        "ghg_inventory": ghg_inventory,
        "emission_factors_used": emission_factors_used,
        "unit_breakdown": unit_breakdown,
        "annual_summary": annual_summary,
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
            "emissions_mode": emissions_mode,
            "emission_factor_source": emission_factor_source,
            "dataset_rows": len(df),
            "engine_version": ENGINE_VERSION,
        },
        result=result_payload,
        explanation=(
            f"Análise ({analysis_status}) sobre {len(df)} registros de '{filename}'. "
            f"Calculados: {calculated_count}; Indisponíveis: {unavailable_count}. "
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
            "analysis_status": analysis_status,
            "ghg_calculation_mode": ghg_mode,
            "receita_liquida": receita_liquida_total,
            "lucro_operacional": lucro_operacional_total,
            "emissoes_brutas_tco2e": total_gross_emissions_co2e_tons,
            "anomalias_detectadas": len(anomalies),
            "indicadores_calculados": calculated_count,
            "indicadores_indisponiveis": unavailable_count,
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
        "analysis_status": analysis_status,
        "source_dataset": filename,
        "table_role": table_role,
        "period": period_analyzed,
        "records_used": len(df),
        "indicators": indicators,
        "summary_counts": summary_counts,
        "warnings": warnings,
        "ambiguities": ambiguities,
        "ghg_calculation_mode": ghg_mode,
        "ghg_reconciliation": ghg_reconciliation,
        "financial_kpis": financial_kpis,
        "operational_kpis": operational_kpis,
        "esg_kpis": esg_kpis,
        "ghg_inventory": ghg_inventory,
        "unit_breakdown": unit_breakdown,
        "annual_summary": annual_summary,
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
