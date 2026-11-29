"""EcoBI Intelligence - Simulador de Cenários de Impacto What-If.

Modela sensibilidade paramétrica linear sobre variáveis operacionais, custos e emissões:
- Variações: redução de custos, eletricidade, combustível, demanda, logística reversa e investimento.
- Validação estrita de limites físicos (bloqueia reduções > 100% ou investimentos negativos).
- Seções obrigatórias segregadas:
  * historical_values (dados históricos auditados)
  * forecast_values (linha de base prospectiva)
  * simulated_scenario (resultados modelados)
  * observed_impacts (status 'not_observed_yet' com rastreabilidade)
  * assumptions (premissas condicionais explícitas)
  * causal_disclaimer (diferenciação rigorosa entre correlação e causalidade)
- Persistência em analyses (analysis_type='scenario') e audit_logs.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from backend import database

logger = logging.getLogger("ecobi.simulation")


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


def run_impact_simulation(
    project_id: str,
    base_analysis_id: str,
    variations: Dict[str, float],
    actor: str = "system",
) -> Dict[str, Any]:
    """Executa simulação de sensibilidade de cenário What-If baseada em análise existente.

    Valida limites físicos e retorna seções segregadas:
    historical_values, forecast_values, simulated_scenario, observed_impacts, assumptions e causal_disclaimer.
    """
    # 1. Validação de Limites Físicos e Matemáticos
    cost_red = float(variations.get("cost_reduction_pct", 0.0))
    elec_red = float(variations.get("electricity_reduction_pct", 0.0))
    fuel_red = float(variations.get("fuel_reduction_pct", 0.0))
    demand_chg = float(variations.get("demand_change_pct", 0.0))
    log_opt = float(variations.get("logistics_optimization_pct", 0.0))
    rev_log = float(variations.get("reverse_logistics_adoption_pct", 0.0))
    water_red = float(variations.get("water_reduction_pct", 0.0))
    waste_red = float(variations.get("waste_reduction_pct", 0.0))
    env_inv = float(variations.get("environmental_investment_brl", 0.0))

    # Reduções relativas não podem exceder 100% nem ser inferiores a -100%
    for name, val in [
        ("cost_reduction_pct", cost_red),
        ("electricity_reduction_pct", elec_red),
        ("fuel_reduction_pct", fuel_red),
        ("logistics_optimization_pct", log_opt),
        ("reverse_logistics_adoption_pct", rev_log),
        ("water_reduction_pct", water_red),
        ("waste_reduction_pct", waste_red),
    ]:
        if abs(val) > 100.0:
            raise ValueError(
                f"Limite físico violado: variação '{name}' ({val}%) não pode exceder 100%."
            )

    if demand_chg < -100.0:
        raise ValueError(
            f"Limite físico violado: variação de demanda ({demand_chg}%) não pode ser inferior a -100%."
        )

    if env_inv < 0:
        raise ValueError(
            f"Limite físico violado: investimento ambiental ({env_inv} BRL) não pode ser negativo."
        )

    # 2. Recuperação da Análise Base
    base_analysis = database.get_analysis(base_analysis_id)
    if not base_analysis:
        raise ValueError(f"Análise base com ID '{base_analysis_id}' não encontrada.")

    if base_analysis["project_id"] != project_id:
        raise ValueError(
            f"A análise base '{base_analysis_id}' pertence a outro projeto (esperado: '{project_id}')."
        )

    if base_analysis.get("analysis_type") != "financial_esg":
        raise ValueError(
            f"A análise base '{base_analysis_id}' deve ser do tipo 'financial_esg' para construir linha de base real."
        )

    result_raw = base_analysis.get("result_json", {})
    if isinstance(result_raw, str):
        try:
            base_data = json.loads(result_raw)
        except Exception:
            base_data = {}
    else:
        base_data = result_raw or {}

    fin = base_data.get("financial_kpis", {})
    esg = base_data.get("esg_kpis", {})
    trace = base_data.get("traceability", {})
    base_dataset_id = base_analysis.get("dataset_id") or trace.get("dataset_id")
    ds_meta = database.get_dataset(base_dataset_id) if base_dataset_id else None
    quality_rep = database.get_latest_quality_report(base_dataset_id) if base_dataset_id else None

    def _opt_float(val: Any) -> Optional[float]:
        if val is None:
            return None
        try:
            fval = float(val)
            return None if np.isnan(fval) else fval
        except (TypeError, ValueError):
            return None

    import numpy as np

    hist_rec_liq = _opt_float(fin.get("receita_liquida_total"))
    hist_custo_total = _opt_float(fin.get("custo_total"))
    hist_custo_fixo = _opt_float(fin.get("custo_fixo_total"))
    hist_custo_var = _opt_float(fin.get("custo_variavel_total"))
    hist_lucro = _opt_float(fin.get("lucro_operacional_total"))

    hist_energia = _opt_float(esg.get("energia_total_kwh"))
    hist_agua = _opt_float(esg.get("agua_total_m3"))
    hist_comb = _opt_float(esg.get("combustivel_total_litros"))
    hist_sc1 = _opt_float(esg.get("scope1_co2e_tons"))
    hist_sc2 = _opt_float(esg.get("scope2_co2e_tons"))
    hist_sc3 = _opt_float(esg.get("scope3_co2e_tons"))
    hist_emiss_bruta = _opt_float(esg.get("total_gross_emissions_co2e_tons"))
    hist_res_ger = _opt_float(esg.get("residuos_gerados_kg"))
    hist_res_rec = _opt_float(esg.get("residuos_reciclados_kg"))
    hist_rec_pct = _opt_float(esg.get("taxa_reciclagem_pct"))

    available_parameters = {
        "cost_reduction_pct": hist_custo_total is not None,
        "electricity_reduction_pct": hist_energia is not None or hist_sc2 is not None,
        "fuel_reduction_pct": hist_comb is not None or hist_sc1 is not None,
        "demand_change_pct": hist_rec_liq is not None,
        "logistics_optimization_pct": hist_sc3 is not None,
        "reverse_logistics_adoption_pct": hist_res_ger is not None and hist_res_rec is not None,
        "water_reduction_pct": hist_agua is not None,
        "waste_reduction_pct": hist_res_ger is not None,
        "environmental_investment_brl": hist_rec_liq is not None or hist_custo_total is not None,
    }

    baseline_snapshot = {
        "base_analysis_id": base_analysis_id,
        "dataset_id": base_dataset_id,
        "dataset_filename": (ds_meta or {}).get("filename") or trace.get("dataset_filename"),
        "dataset_sha256": (ds_meta or {}).get("file_hash") or trace.get("dataset_sha256"),
        "period_range": trace.get("period_analyzed"),
        "quality_completeness_pct": (quality_rep or {}).get("completeness_pct"),
        "calculated_at": base_analysis.get("created_at"),
        "available_parameters": available_parameters,
    }

    historical_values = {
        "receita_liquida_total": hist_rec_liq,
        "custo_total": hist_custo_total,
        "custo_fixo_total": hist_custo_fixo,
        "custo_variavel_total": hist_custo_var,
        "lucro_operacional_total": hist_lucro,
        "energia_total_kwh": hist_energia,
        "agua_total_m3": hist_agua,
        "combustivel_total_litros": hist_comb,
        "residuos_gerados_kg": hist_res_ger,
        "residuos_reciclados_kg": hist_res_rec,
        "taxa_reciclagem_pct": hist_rec_pct,
        "scope1_co2e_tons": hist_sc1,
        "scope2_co2e_tons": hist_sc2,
        "scope3_co2e_tons": hist_sc3,
        "total_gross_emissions_co2e_tons": hist_emiss_bruta,
    }

    # Valores de Forecast / Baseline (projeção inercial sem intervenções)
    forecast_values = {
        "baseline_revenue_brl": hist_rec_liq,
        "baseline_cost_brl": hist_custo_total,
        "baseline_profit_brl": hist_lucro,
        "baseline_emissions_co2e_tons": hist_emiss_bruta,
        "baseline_water_m3": hist_agua,
        "baseline_waste_kg": hist_res_ger,
        "baseline_description": "Projeção inercial baseada na fotografia imutável da análise real selecionada.",
    }

    # 3. Modelagem do Cenário Simulado (Sensibilidade Paramétrica sem valores inventados)
    limitations: List[str] = []
    demand_multiplier = 1.0 + (demand_chg / 100.0)

    sim_revenue: Optional[float] = round(hist_rec_liq * demand_multiplier, 2) if hist_rec_liq is not None else None
    if hist_rec_liq is None and demand_chg != 0.0:
        limitations.append("Receita ausente na linha de base; variação de demanda não calculada.")

    cost_red_factor = abs(cost_red) / 100.0 if cost_red > 0 else (cost_red / 100.0)
    if hist_custo_total is not None:
        base_fixo = hist_custo_fixo if hist_custo_fixo is not None else 0.0
        base_var = hist_custo_var if hist_custo_var is not None else max(0.0, hist_custo_total - base_fixo)
        sim_custo_total: Optional[float] = round((base_fixo + base_var * demand_multiplier) * (1.0 - cost_red_factor), 2)
        projected_cost_savings: Optional[float] = round(hist_custo_total - sim_custo_total, 2)
    else:
        sim_custo_total = None
        projected_cost_savings = None
        if cost_red != 0.0:
            limitations.append("Custos ausentes na linha de base; economia de custos não calculada.")

    sim_profit: Optional[float] = (
        round(sim_revenue - sim_custo_total - env_inv, 2)
        if (sim_revenue is not None and sim_custo_total is not None)
        else None
    )

    elec_red_factor = abs(elec_red) / 100.0 if elec_red > 0 else (elec_red / 100.0)
    sim_energia: Optional[float] = round(max(0.0, hist_energia * (1.0 - elec_red_factor)), 2) if hist_energia is not None else None
    sim_sc2: Optional[float] = round(max(0.0, hist_sc2 * (1.0 - elec_red_factor)), 4) if hist_sc2 is not None else None

    fuel_red_factor = abs(fuel_red) / 100.0 if fuel_red > 0 else (fuel_red / 100.0)
    sim_comb: Optional[float] = round(max(0.0, hist_comb * (1.0 - fuel_red_factor)), 2) if hist_comb is not None else None
    sim_sc1: Optional[float] = round(max(0.0, hist_sc1 * (1.0 - fuel_red_factor)), 4) if hist_sc1 is not None else None

    log_opt_factor = abs(log_opt) / 100.0 if log_opt > 0 else (log_opt / 100.0)
    sim_sc3: Optional[float] = round(max(0.0, hist_sc3 * (1.0 - log_opt_factor)), 4) if hist_sc3 is not None else None

    water_red_factor = abs(water_red) / 100.0 if water_red > 0 else (water_red / 100.0)
    sim_agua: Optional[float] = round(max(0.0, hist_agua * (1.0 - water_red_factor)), 2) if hist_agua is not None else None

    waste_red_factor = abs(waste_red) / 100.0 if waste_red > 0 else (waste_red / 100.0)
    sim_res_ger: Optional[float] = round(max(0.0, hist_res_ger * (1.0 - waste_red_factor)), 2) if hist_res_ger is not None else None

    rev_log_factor = abs(rev_log) / 100.0 if rev_log > 0 else (rev_log / 100.0)
    if sim_res_ger is not None and hist_res_rec is not None:
        sim_res_rec = min(sim_res_ger, hist_res_rec * (1.0 + rev_log_factor))
        sim_taxa_reciclagem: Optional[float] = round((sim_res_rec / sim_res_ger * 100.0), 2) if sim_res_ger > 0 else 0.0
    else:
        sim_taxa_reciclagem = None

    sim_scopes = [x for x in (sim_sc1, sim_sc2, sim_sc3) if x is not None]
    sim_total_emiss: Optional[float] = round(sum(sim_scopes), 4) if sim_scopes else None
    projected_emissions_avoided: Optional[float] = (
        round(max(0.0, hist_emiss_bruta - sim_total_emiss), 4)
        if (hist_emiss_bruta is not None and sim_total_emiss is not None)
        else None
    )

    def _delta(base_v: Optional[float], sim_v: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
        if base_v is None or sim_v is None:
            return None, None
        abs_d = round(sim_v - base_v, 4)
        pct_d = round(((sim_v - base_v) / abs(base_v)) * 100.0, 2) if abs(base_v) > 1e-9 else None
        return abs_d, pct_d

    rev_d, rev_d_pct = _delta(hist_rec_liq, sim_revenue)
    cost_d, cost_d_pct = _delta(hist_custo_total, sim_custo_total)
    prof_d, prof_d_pct = _delta(hist_lucro, sim_profit)
    em_d, em_d_pct = _delta(hist_emiss_bruta, sim_total_emiss)

    deltas = {
        "revenue_delta_brl": round(rev_d, 2) if rev_d is not None else None,
        "revenue_delta_pct": rev_d_pct,
        "cost_delta_brl": round(cost_d, 2) if cost_d is not None else None,
        "cost_delta_pct": cost_d_pct,
        "profit_delta_brl": round(prof_d, 2) if prof_d is not None else None,
        "profit_delta_pct": prof_d_pct,
        "emissions_delta_tco2e": round(em_d, 4) if em_d is not None else None,
        "emissions_delta_pct": em_d_pct,
    }

    simulated_scenario = {
        "projected_revenue_brl": sim_revenue,
        "projected_cost_brl": sim_custo_total,
        "projected_cost_savings_brl": projected_cost_savings,
        "environmental_investment_brl": round(env_inv, 2),
        "projected_profit_brl": sim_profit,
        "projected_energy_kwh": sim_energia,
        "projected_water_m3": sim_agua,
        "projected_fuel_liters": sim_comb,
        "projected_waste_generated_kg": sim_res_ger,
        "projected_recycling_rate_pct": sim_taxa_reciclagem,
        "projected_scope1_co2e_tons": sim_sc1,
        "projected_scope2_co2e_tons": sim_sc2,
        "projected_scope3_co2e_tons": sim_sc3,
        "projected_total_gross_emissions_co2e_tons": sim_total_emiss,
        "projected_emissions_avoided_co2e_tons": projected_emissions_avoided,
        "applied_variations": {
            "cost_reduction_pct": cost_red,
            "electricity_reduction_pct": elec_red,
            "fuel_reduction_pct": fuel_red,
            "demand_change_pct": demand_chg,
            "logistics_optimization_pct": log_opt,
            "reverse_logistics_adoption_pct": rev_log,
            "water_reduction_pct": water_red,
            "waste_reduction_pct": waste_red,
            "environmental_investment_brl": env_inv,
        },
    }

    # 4. Seção Obrigatória de Impactos Observados
    observed_impacts = {
        "status": "not_observed_yet",
        "observed_metrics": None,
        "measurement_start_date": None,
        "realized_variance_pct": None,
        "description": (
            "Cenário hipotético prospectivo condicional. Os impactos observados só podem ser preenchidos "
            "após a implementação operacional das medidas e importação de novos períodos reais."
        ),
    }

    # 5. Premissas Explícitas
    assumptions: List[str] = [
        f"Linha de base construída sobre análise real '{base_analysis_id}' (dataset '{baseline_snapshot['dataset_filename'] or 'N/D'}').",
        f"Elasticidade unitária assumida entre redução de consumo de combustíveis ({fuel_red}%) e emissões de Escopo 1.",
        f"Redução linear proporcional de {elec_red}% no consumo de eletricidade e emissões de Escopo 2.",
        f"Ganhos operacionais logísticos de {log_opt}% impactam a pegada de transporte (Escopo 3).",
        f"Investimento ambiental de R$ {env_inv:,.2f} deduzido do resultado operacional simulado.",
        "Custos fixos estruturais mantidos constantes perante variações de curto prazo na demanda.",
    ]

    # 6. Aviso Metodológico Causal Obrigatório
    causal_disclaimer = (
        "ATENÇÃO METODOLÓGICA E DE GOVERNANÇA: Este cenário é uma simulação hipotética condicional "
        "às premissas informadas pelo analista, calculada sobre a linha de base real sem alterar o "
        "dataset original. Correlações paramétricas não constituem prova causal direta."
    )

    traceability = {
        "project_id": project_id,
        "base_analysis_id": base_analysis_id,
        "dataset_id": base_dataset_id,
        "dataset_sha256": baseline_snapshot["dataset_sha256"],
        "actor": actor,
        "engine_version": "2.0.0",
    }

    # 7. Persistência em Analyses e Logs de Auditoria
    payload = {
        "base_analysis_id": base_analysis_id,
        "is_hypothetical": True,
        "baseline_snapshot": baseline_snapshot,
        "historical_values": historical_values,
        "forecast_values": forecast_values,
        "simulated_scenario": simulated_scenario,
        "deltas": deltas,
        "observed_impacts": observed_impacts,
        "assumptions": assumptions,
        "limitations": limitations,
        "causal_disclaimer": causal_disclaimer,
        "traceability": traceability,
    }

    savings_txt = f"R$ {projected_cost_savings:,.2f}" if projected_cost_savings is not None else "Indisponível"
    avoided_txt = f"{projected_emissions_avoided:,.2f} tCO2e" if projected_emissions_avoided is not None else "Indisponível"

    scenario_analysis = database.create_analysis(
        project_id=project_id,
        analysis_type="scenario",
        prompt_text=f"Simulação What-If sobre análise real {base_analysis_id}",
        model_name="deterministic_scenario_simulator",
        dataset_id=base_dataset_id,
        parameters=variations,
        result=payload,
        explanation=(
            f"Cenário hipotético simulado: Economia projetada de {savings_txt}; "
            f"Emissões evitadas: {avoided_txt}."
        ),
        status="COMPLETED",
        created_by=_resolve_user_id(actor),
    )

    database.log_audit(
        actor=actor,
        action="SCENARIO_SIMULATION_COMPLETED",
        resource_type="analysis",
        resource_id=scenario_analysis["id"],
        project_id=project_id,
        details={
            "base_analysis_id": base_analysis_id,
            "dataset_id": base_dataset_id,
            "projected_savings_brl": projected_cost_savings,
            "emissions_avoided_tco2e": projected_emissions_avoided,
        },
    )

    return {
        "analysis_id": scenario_analysis["id"],
        "id": scenario_analysis["id"],
        "simulation_id": scenario_analysis["id"],
        "project_id": project_id,
        "base_analysis_id": base_analysis_id,
        "is_hypothetical": True,
        "status": "COMPLETED",
        "baseline_snapshot": baseline_snapshot,
        "historical_values": historical_values,
        "forecast_values": forecast_values,
        "simulated_scenario": simulated_scenario,
        "deltas": deltas,
        "observed_impacts": observed_impacts,
        "assumptions": assumptions,
        "limitations": limitations,
        "causal_disclaimer": causal_disclaimer,
        "traceability": traceability,
        "created_at": scenario_analysis["created_at"],
    }
