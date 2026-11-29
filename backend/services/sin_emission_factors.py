"""Catálogo oficial de fatores médios de emissão de CO2 do Sistema Interligado Nacional (SIN).

Fonte oficial: Ministério da Ciência, Tecnologia e Inovação (MCTI) / Plataforma SIRENE.
Unidade oficial de publicação: tCO2/MWh (equivalência normalizada: 1 tCO2/MWh = 0,001 tCO2/kWh).
Nota metodológica: o fator médio do SIN considera exclusivamente CO2 da geração elétrica
(GWP = 1; sem CH4/N2O). No inventário GEE consolidado, a parcela de CO2 é somada em tCO2e.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple


SIN_SOURCE_LABEL = "MCTI / SIRENE — Fator Médio SIN Brasil"
SIN_OBTAINED_AT = "2026-11-29"

# Fatores mensais oficiais MCTI (tCO2/MWh)
MCTI_SIN_MONTHLY_FACTORS_2024: Dict[str, float] = {
    "2024-01": 0.0421,
    "2024-02": 0.0376,
    "2024-03": 0.0278,
    "2024-04": 0.0195,
    "2024-05": 0.0283,
    "2024-06": 0.0365,
    "2024-07": 0.0571,
    "2024-08": 0.0739,
    "2024-09": 0.0917,
    "2024-10": 0.1127,
    "2024-11": 0.0701,
    "2024-12": 0.0564,
}

MCTI_SIN_MONTHLY_FACTORS_2025: Dict[str, float] = {
    "2025-01": 0.0237,
    "2025-02": 0.0248,
    "2025-03": 0.0215,
    "2025-04": 0.0289,
    "2025-05": 0.0309,
    "2025-06": 0.0455,
    "2025-07": 0.0603,
    "2025-08": 0.0667,
    "2025-09": 0.0563,
    "2025-10": 0.0680,
    "2025-11": 0.0778,
    "2025-12": 0.0486,
}

# Série parcial oficial 2026 publicada em Inventario_2026_janout.xlsx (somente jan–out/2026;
# 2026-11, 2026-12 e média anual 2026 não publicados e mantidos como incompletos).
MCTI_SIN_MONTHLY_FACTORS_2026: Dict[str, float] = {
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

MCTI_SIN_ANNUAL_FACTORS: Dict[str, Tuple[float, str, str]] = {
    "2023": (
        0.0385,
        "MCTI-SIN-2023-anual",
        "Fator médio anual SIN 2023 em tCO2/MWh (CO2 da geração elétrica; uso restrito exclusivamente ao ano-base 2023).",
    ),
    "2024": (
        0.0545,
        "MCTI-SIN-2024-anual",
        "Fator médio anual SIN 2024 em tCO2/MWh (CO2 da geração elétrica; alternativa metodológica quando série mensal indisponível).",
    ),
    "2025": (
        0.0461,
        "MCTI-SIN-2025-anual-ONS-aprimorado",
        "Fator médio anual SIN 2025 em tCO2/MWh (CO2 da geração elétrica com base aprimorada ONS; alternativa anual).",
    ),
}


def build_official_sin_emission_factors() -> List[Dict[str, Any]]:
    """Retorna registros estruturados dos fatores médios mensais e anuais do SIN (MCTI)."""
    records: List[Dict[str, Any]] = []

    for period, val in sorted(MCTI_SIN_MONTHLY_FACTORS_2024.items()):
        ym_tag = period.replace("-", "_")
        records.append({
            "id": f"ef_sin_mwh_{ym_tag}",
            "scope": "Escopo 2",
            "category": "Energia Elétrica",
            "source": SIN_SOURCE_LABEL,
            "version": "MCTI-SIN-2024-mensal",
            "unit": "tCO2/MWh",
            "original_unit": "tCO2/MWh",
            "normalized_unit": "tCO2/kWh",
            "factor_value": float(val),
            "normalized_factor_value": round(float(val) / 1000.0, 8),
            "valid_period": period,
            "obtained_at": SIN_OBTAINED_AT,
            "methodology": "Abordagem baseada na localização (MCTI SIRENE — média mensal do SIN em tCO2/MWh; considera exclusivamente CO2 da geração elétrica).",
            "granularity": "monthly",
        })

    for period, val in sorted(MCTI_SIN_MONTHLY_FACTORS_2025.items()):
        ym_tag = period.replace("-", "_")
        records.append({
            "id": f"ef_sin_mwh_{ym_tag}",
            "scope": "Escopo 2",
            "category": "Energia Elétrica",
            "source": SIN_SOURCE_LABEL,
            "version": "MCTI-SIN-2025-mensal-ONS-aprimorado",
            "unit": "tCO2/MWh",
            "original_unit": "tCO2/MWh",
            "normalized_unit": "tCO2/kWh",
            "factor_value": float(val),
            "normalized_factor_value": round(float(val) / 1000.0, 8),
            "valid_period": period,
            "obtained_at": SIN_OBTAINED_AT,
            "methodology": (
                "Abordagem baseada na localização (MCTI SIRENE — média mensal do SIN 2025 "
                "com incorporação aprimorada ONS de renováveis em tCO2/MWh; considera exclusivamente CO2 da geração elétrica)."
            ),
            "granularity": "monthly",
        })

    for period, val in sorted(MCTI_SIN_MONTHLY_FACTORS_2026.items()):
        ym_tag = period.replace("-", "_")
        records.append({
            "id": f"ef_sin_mwh_{ym_tag}",
            "scope": "Escopo 2",
            "category": "Energia Elétrica",
            "source": SIN_SOURCE_LABEL,
            "version": "MCTI-SIN-2026-mensal-jan-out",
            "unit": "tCO2/MWh",
            "original_unit": "tCO2/MWh",
            "normalized_unit": "tCO2/kWh",
            "factor_value": float(val),
            "normalized_factor_value": round(float(val) / 1000.0, 8),
            "valid_period": period,
            "obtained_at": SIN_OBTAINED_AT,
            "methodology": (
                "Abordagem baseada na localização (MCTI SIRENE — média mensal parcial SIN 2026 jan–out "
                "em tCO2/MWh; considera exclusivamente CO2 da geração elétrica)."
            ),
            "granularity": "monthly",
        })

    for year_str, (val, version, methodology) in sorted(MCTI_SIN_ANNUAL_FACTORS.items()):
        records.append({
            "id": f"ef_sin_mwh_{year_str}_anual",
            "scope": "Escopo 2",
            "category": "Energia Elétrica",
            "source": SIN_SOURCE_LABEL,
            "version": version,
            "unit": "tCO2/MWh",
            "original_unit": "tCO2/MWh",
            "normalized_unit": "tCO2/kWh",
            "factor_value": float(val),
            "normalized_factor_value": round(float(val) / 1000.0, 8),
            "valid_period": year_str,
            "obtained_at": SIN_OBTAINED_AT,
            "methodology": methodology,
            "granularity": "annual",
        })

    return records


def extract_year_and_month(period_val: Any) -> Tuple[Optional[str], Optional[str]]:
    """Extrai (YYYY, YYYY-MM) de representações temporais comuns (YYYY-MM, YYYY-MM-DD, DD/MM/YYYY, MM/YYYY)."""
    if period_val is None:
        return None, None
    s = str(period_val).strip()
    if not s:
        return None, None
    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?", s)
    if m_iso:
        year = m_iso.group(1)
        month = int(m_iso.group(2))
        if 1 <= month <= 12:
            return year, f"{year}-{month:02d}"
        return year, None
    m_dmy = re.match(r"^\d{1,2}[/-](\d{1,2})[/-](\d{4})$", s)
    if m_dmy:
        month = int(m_dmy.group(1))
        year = m_dmy.group(2)
        if 1 <= month <= 12:
            return year, f"{year}-{month:02d}"
        return year, None
    m_my = re.match(r"^(\d{1,2})[/-](\d{4})$", s)
    if m_my:
        month = int(m_my.group(1))
        year = m_my.group(2)
        if 1 <= month <= 12:
            return year, f"{year}-{month:02d}"
        return year, None
    m_yr = re.match(r"^(\d{4})$", s)
    if m_yr:
        return m_yr.group(1), None
    return None, None


def _factor_values_mwh_kwh(record: Dict[str, Any]) -> Optional[Tuple[float, float]]:
    """Converte unidade do registro ('tCO2/MWh' ou 'tCO2/kWh') para (fator_tco2_mwh, fator_tco2_kwh)."""
    unit_raw = str(record.get("unit") or "").strip().lower()
    try:
        val = float(record.get("factor_value"))
    except (TypeError, ValueError):
        return None
    if val < 0:
        return None
    if unit_raw in ("tco2/mwh", "tco2e/mwh"):
        return val, val / 1000.0
    if unit_raw in ("tco2/kwh", "tco2e/kwh"):
        return val * 1000.0, val
    return None


def _pick_preferred(candidates: List[Dict[str, Any]], preferred_source: Optional[str]) -> Optional[Dict[str, Any]]:
    if not candidates:
        return None
    if preferred_source:
        pref = preferred_source.strip().lower()
        for item in candidates:
            if (
                pref in str(item.get("source", "")).lower()
                or pref in str(item.get("id", "")).lower()
                or pref in str(item.get("version", "")).lower()
            ):
                return item
    # Preferência por fatores MCTI / SIRENE em tCO2/MWh sobre registros legados genéricos
    for item in candidates:
        if "tco2/mwh" in str(item.get("unit", "")).lower():
            return item
    return candidates[0]


def resolve_sin_factor_for_period(
    period_str: Any,
    db_factors: Iterable[Dict[str, Any]],
    *,
    allow_annual_fallback: bool = True,
    preferred_source: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve o fator do SIN compatível com o período do registro.

    Regras:
    1. Prioridade máxima: fator mensal exato ``YYYY-MM`` na categoria ``Energia Elétrica``.
    2. Alternativa explícita (quando ``allow_annual_fallback=True``): fator anual exato ``YYYY``.
    3. Jamais aplica fator de 2023 (ou outro ano divergente) para anos posteriores.
    """
    year, year_month = extract_year_and_month(period_str)
    if not year:
        return None

    elec_factors: List[Dict[str, Any]] = []
    for f in db_factors:
        if str(f.get("category", "")).strip().lower() != "energia elétrica":
            continue
        if _factor_values_mwh_kwh(f) is None:
            continue
        elec_factors.append(f)

    if not elec_factors:
        return None

    # 1. Tentativa mensal exata YYYY-MM
    if year_month:
        monthly_matches = [
            f for f in elec_factors if str(f.get("valid_period", "")).strip() == year_month
        ]
        if monthly_matches:
            chosen = _pick_preferred(monthly_matches, preferred_source)
            if chosen is not None:
                mwh_val, kwh_val = _factor_values_mwh_kwh(chosen)  # type: ignore[misc]
                return {
                    **chosen,
                    "reference_period": year_month,
                    "factor_tco2_mwh": mwh_val,
                    "factor_tco2_kwh": kwh_val,
                    "original_unit": chosen.get("original_unit") or chosen.get("unit") or "tCO2/MWh",
                    "normalized_unit": chosen.get("normalized_unit") or "tCO2/kWh",
                    "normalized_factor_value": chosen.get("normalized_factor_value") or round(kwh_val, 8),
                    "obtained_at": chosen.get("obtained_at") or SIN_OBTAINED_AT,
                    "methodology": chosen.get("methodology") or "MCTI / SIRENE — Fator Médio Mensal SIN",
                    "granularity": chosen.get("granularity") or "monthly",
                    "used_annual_fallback": False,
                }

    # 2. Alternativa anual estritamente do mesmo ano YYYY (nunca reusa ano anterior!)
    if allow_annual_fallback:
        annual_matches = [
            f
            for f in elec_factors
            if str(f.get("valid_period", "")).strip() == year
            or re.match(rf"^{re.escape(year)}(?:\s*[-/].*|\s*\(.*)?$", str(f.get("valid_period", "")).strip())
            and not re.match(rf"^{re.escape(year)}[-/]\d{{2}}$", str(f.get("valid_period", "")).strip())
        ]
        # Evita selecionar outro mês do mesmo ano caso haja somente outros meses cadastrados
        annual_exact = [
            f for f in annual_matches if not re.match(r"^\d{4}[-/]\d{1,2}$", str(f.get("valid_period", "")).strip())
        ]
        if annual_exact:
            chosen = _pick_preferred(annual_exact, preferred_source)
            if chosen is not None:
                mwh_val, kwh_val = _factor_values_mwh_kwh(chosen)  # type: ignore[misc]
                return {
                    **chosen,
                    "reference_period": year,
                    "factor_tco2_mwh": mwh_val,
                    "factor_tco2_kwh": kwh_val,
                    "original_unit": chosen.get("original_unit") or chosen.get("unit") or "tCO2/MWh",
                    "normalized_unit": chosen.get("normalized_unit") or "tCO2/kWh",
                    "normalized_factor_value": chosen.get("normalized_factor_value") or round(kwh_val, 8),
                    "obtained_at": chosen.get("obtained_at") or SIN_OBTAINED_AT,
                    "methodology": (
                        chosen.get("methodology")
                        or f"Alternativa metodológica: fator médio anual SIN {year} por indisponibilidade do fator mensal."
                    ),
                    "granularity": "annual_fallback",
                    "used_annual_fallback": True,
                }

    return None
