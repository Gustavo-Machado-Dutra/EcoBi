"""EcoBI Intelligence - Seed Idempotente de Dados Fictícios de Demonstração.

Popula o banco SQLite ativo (`data/runtime/ecobi.db`) usando exclusivamente os serviços
reais do backend (`database`, `data_quality`, `analytics`, `predictive`, `simulation`,
`validation_engine`, `powerbi_generator`, `drift_monitor`, `recalibration`, `connectors`,
`scheduler`) para preencher todos os 12 módulos da plataforma com dados fictícios
coerentes, determinísticos e em conformidade com a LGPD.

Uso:
    python scripts/seed_demo_data.py           # Popula de forma idempotente
    python scripts/seed_demo_data.py --reset   # Remove apenas os dados demo e recria
"""

from __future__ import annotations

import argparse
import asyncio
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import config, database  # noqa: E402
from backend.services import (  # noqa: E402
    analytics,
    connectors,
    data_quality,
    drift_monitor,
    powerbi_generator,
    predictive,
    recalibration,
    scheduler,
    simulation,
    validation_engine,
)
from samples.generate_samples import (  # noqa: E402
    generate_dados_adversos,
    generate_varejo_piloto,
    write_csv,
)

ACTOR_SEED = "seed_demo"

PROJECT_LOGISTICA_NAME = "TransVerde Logística Inteligente"
PROJECT_INDUSTRIA_NAME = "Indústria EcoMetal Sul"
PROJECT_VAREJO_NAME = "Rede Verde Varejo Sustentável"

DEMO_PROJECT_NAMES = [
    PROJECT_LOGISTICA_NAME,
    PROJECT_INDUSTRIA_NAME,
    PROJECT_VAREJO_NAME,
]

JOB_QUALITY_NAME = "Auditoria de Qualidade — Rede Verde Varejo"
JOB_CONNECTOR_NAME = "Sincronização Conector — TransVerde Logística"
JOB_BACKUP_NAME = "Backup Automático SQLite EcoBI"

DEMO_JOB_NAMES = [
    JOB_QUALITY_NAME,
    JOB_CONNECTOR_NAME,
    JOB_BACKUP_NAME,
]

APPROVED_VALIDATION_STATUSES = {"APROVADO", "APROVADO_COM_RESSALVAS"}


def _generate_periods_24m() -> List[str]:
    """Retorna os 24 períodos mensais de 2024-01 a 2025-12."""
    periods: List[str] = []
    for year in (2024, 2025):
        for month in range(1, 13):
            periods.append(f"{year}-{month:02d}")
    return periods


def generate_industria_ecometal() -> List[Dict[str, Any]]:
    """Gera 24 meses determinísticos de operação industrial metalúrgica de baixo carbono."""
    periods = _generate_periods_24m()
    seasonal_factors = [
        0.93, 0.91, 0.98, 1.00, 1.03, 1.01,
        1.02, 1.05, 1.04, 1.07, 1.11, 1.06,
    ]
    observations = [
        "Operação de fornos a arco elétrico com sucata ferrosa certificada.",
        "Manutenção preditiva em compressores industriais e controle de perdas.",
        "Ampliação de recuperação térmica no laminador principal.",
        "Substituição de lubrificantes convencionais por fluidos biodegradáveis.",
        "Pico de entregas para montadoras com otimização de carga em paletes.",
        "Balanço semestral de eficiência energética e reaproveitamento de cavacos.",
        "Entrada em operação de usina solar fotovoltaica na planta industrial.",
        "Aumento de produtividade com redução de refugos na linha de corte.",
        "Auditoria interna ISO 14001 sem não conformidades ambientais.",
        "Contrato de compra de energia incentivada (I-REC) renovado.",
        "Alta demanda sazonal atendida com logística consolidada de cargas.",
        "Fechamento anual com superação da meta de reciclagem de resíduos metálicos.",
    ]

    rows: List[Dict[str, Any]] = []
    for idx, period in enumerate(periods):
        year_idx = idx // 12
        month_idx = idx % 12
        season = seasonal_factors[month_idx]
        growth = 1.0 + (0.012 * idx)

        receita_bruta = round(1880000.0 * growth * season, 2)
        impostos = round(receita_bruta * 0.15, 2)
        custo_fixo = round(422000.0 + (18000.0 * year_idx) + (month_idx // 3) * 3500.0, 2)
        custo_variavel = round(receita_bruta * (0.465 - 0.01 * year_idx), 2)
        unidades = int(round(receita_bruta / 138.0))

        solar_reduction = 0.90 if idx >= 18 else (0.95 if year_idx == 1 else 1.0)
        energia_kwh = round((152000.0 + 18000.0 * season) * solar_reduction, -2)
        combustivel_litros = round((9200.0 + 1300.0 * season) * (0.94 if year_idx == 1 else 1.0), -1)

        residuos_gerados = round(12800.0 + 1900.0 * season, 2)
        recycle_ratio = min(0.85, 0.78 + (0.0028 * idx))
        residuos_reciclados = round(residuos_gerados * recycle_ratio, 2)

        entregas = int(round((9400 * growth * season) / 500.0) * 500)
        devolucoes = int(round(entregas * (0.052 - 0.004 * year_idx)))
        creditos = round(46.0 + (0.85 * idx) + 3.0 * math.sin(month_idx), 2)

        obs_prefix = "Ciclo 2024: " if year_idx == 0 else "Ciclo 2025: "
        rows.append(
            {
                "periodo": period,
                "receita_bruta": f"{receita_bruta:.2f}",
                "impostos_devolucoes": f"{impostos:.2f}",
                "custo_fixo": f"{custo_fixo:.2f}",
                "custo_variavel": f"{custo_variavel:.2f}",
                "unidades_vendidas": str(unidades),
                "energia_kwh": f"{energia_kwh:.2f}",
                "combustivel_litros": f"{combustivel_litros:.2f}",
                "residuos_gerados_kg": f"{residuos_gerados:.2f}",
                "residuos_reciclados_kg": f"{residuos_reciclados:.2f}",
                "devolucoes_logistica_reversa_un": str(devolucoes),
                "volume_total_entregas_un": str(entregas),
                "creditos_carbono_tco2e": f"{creditos:.2f}",
                "observacoes": obs_prefix + observations[month_idx],
            }
        )
    return rows


def generate_logistica_transverde() -> List[Dict[str, Any]]:
    """Gera 24 meses determinísticos de operadora logística com eletrificação da frota."""
    periods = _generate_periods_24m()
    seasonal_factors = [
        0.92, 0.89, 0.97, 0.96, 1.04, 1.00,
        1.01, 1.04, 1.03, 1.08, 1.19, 1.24,
    ]
    observations = [
        "Roteirização dinâmica aplicada às rotas intermunicipais do Sudeste.",
        "Treinamento de condução econômica para redução de consumo de diesel.",
        "Consolidação de cargas fracionadas elevando taxa de ocupação dos baús.",
        "Substituição de embalagens stretch por cintas reutilizáveis em docas.",
        "Operação de pico com monitoramento telemétrico de velocidade e marcha lenta.",
        "Revisão semestral de emissões de Escopo 1 e calibração de frota.",
        "Entrada de 12 utilitários elétricos para entregas urbanas last-mile.",
        "Expansão de hubs de cross-docking com iluminação LED automatizada.",
        "Auditoria de logística reversa em parceria com redes varejistas regionais.",
        "Preparação de malha dedicada para alto volume sazonal de fim de ano.",
        "Black Friday logística com compensação auditada de emissões rodoviárias.",
        "Encerramento anual com redução expressiva de diesel por entrega realizada.",
    ]

    rows: List[Dict[str, Any]] = []
    for idx, period in enumerate(periods):
        year_idx = idx // 12
        month_idx = idx % 12
        season = seasonal_factors[month_idx]
        growth = 1.0 + (0.011 * idx)

        receita_bruta = round(1180000.0 * growth * season, 2)
        impostos = round(receita_bruta * 0.13, 2)
        custo_fixo = round(282000.0 + (11000.0 * year_idx) + (month_idx // 4) * 2500.0, 2)
        custo_variavel = round(receita_bruta * (0.485 - 0.012 * year_idx), 2)
        unidades = int(round(receita_bruta / 29.5))

        # Mais eletricidade em 2025 devido à frota elétrica, mas forte queda no combustível fóssil
        energia_kwh = round((33500.0 + 4800.0 * season) * (1.14 if year_idx == 1 else 1.0), -2)
        fuel_efficiency = 0.84 if idx >= 18 else (0.91 if year_idx == 1 else 1.0)
        combustivel_litros = round((15800.0 + 2300.0 * season) * fuel_efficiency, -1)

        residuos_gerados = round(4350.0 + 950.0 * season, 2)
        recycle_ratio = min(0.76, 0.65 + (0.0045 * idx))
        residuos_reciclados = round(residuos_gerados * recycle_ratio, 2)

        entregas = int(round((45500 * growth * season) / 500.0) * 500)
        devolucoes = int(round(entregas * (0.088 + 0.015 * (1 if month_idx in (10, 11) else 0))))
        creditos = round(31.0 + (0.65 * idx) + 2.0 * math.cos(month_idx), 2)

        obs_prefix = "Malha 2024: " if year_idx == 0 else "Malha 2025: "
        rows.append(
            {
                "periodo": period,
                "receita_bruta": f"{receita_bruta:.2f}",
                "impostos_devolucoes": f"{impostos:.2f}",
                "custo_fixo": f"{custo_fixo:.2f}",
                "custo_variavel": f"{custo_variavel:.2f}",
                "unidades_vendidas": str(unidades),
                "energia_kwh": f"{energia_kwh:.2f}",
                "combustivel_litros": f"{combustivel_litros:.2f}",
                "residuos_gerados_kg": f"{residuos_gerados:.2f}",
                "residuos_reciclados_kg": f"{residuos_reciclados:.2f}",
                "devolucoes_logistica_reversa_un": str(devolucoes),
                "volume_total_entregas_un": str(entregas),
                "creditos_carbono_tco2e": f"{creditos:.2f}",
                "observacoes": obs_prefix + observations[month_idx],
            }
        )
    return rows


def _ingest_rows_via_temp_csv(
    project_id: str,
    filename: str,
    rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Materializa um CSV temporário, executa ingestão oficial e perfilamento de qualidade."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="ecobi_seed_"))
    try:
        csv_path = tmp_dir / filename
        write_csv(csv_path, rows)
        dataset = data_quality.ingest_dataset_file(
            project_id=project_id,
            file_path=csv_path,
            filename=filename,
            actor=ACTOR_SEED,
        )
        quality = data_quality.profile_dataset_quality(
            project_id=project_id,
            dataset_id=dataset["id"],
            actor=ACTOR_SEED,
        )
        return {"dataset": dataset, "quality": quality}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _filter_publishable_analysis_ids(project_id: str, candidate_ids: List[Optional[str]]) -> List[str]:
    """Retorna apenas IDs de análises cuja validação não foi REJEITADA."""
    publishable: List[str] = []
    for aid in candidate_ids:
        if not aid:
            continue
        val = database.get_validation_by_analysis(aid)
        if not val:
            val = validation_engine.validate_analysis(
                project_id=project_id,
                analysis_id=aid,
                actor=ACTOR_SEED,
            )
        if val.get("status") in APPROVED_VALIDATION_STATUSES:
            publishable.append(aid)
    return publishable


def _reset_demo_data() -> Dict[str, int]:
    """Remove apenas os projetos, pastas e jobs de demonstração antes de repopular."""
    removed_projects = 0
    for proj in database.list_projects(include_deleted=False):
        if proj.get("name") in DEMO_PROJECT_NAMES:
            pid = str(proj["id"])
            if database.delete_project_cascade(pid):
                removed_projects += 1
            for root_dir in (config.DATA_DIR, config.EXPORTS_DIR):
                proj_dir = root_dir / pid
                if proj_dir.exists():
                    shutil.rmtree(proj_dir, ignore_errors=True)

    watched_demo_dir = config.DATA_DIR / "watched" / "transverde_demo"
    if watched_demo_dir.exists():
        shutil.rmtree(watched_demo_dir, ignore_errors=True)

    removed_jobs = 0
    for job in database.list_scheduled_jobs():
        if job.get("name") in DEMO_JOB_NAMES:
            if database.delete_scheduled_job(str(job["id"]), actor=ACTOR_SEED):
                removed_jobs += 1

    return {"removed_projects": removed_projects, "removed_jobs": removed_jobs}


def _seed_project_logistica() -> Dict[str, Any]:
    """Cria Projeto 3 (TransVerde Logística Inteligente) via conector watched_directory."""
    existing = {p["name"]: p for p in database.list_projects(include_deleted=False)}
    if PROJECT_LOGISTICA_NAME in existing:
        proj = existing[PROJECT_LOGISTICA_NAME]
        conns = database.list_data_connectors(proj["id"])
        conn_id = conns[0]["id"] if conns else None
        return {"project": proj, "connector_id": conn_id, "skipped": True}

    proj = database.create_project(
        name=PROJECT_LOGISTICA_NAME,
        sector="Logística",
        currency="BRL",
        retention_days=180,
        owner_id=None,
        description="Operadora logística rodoviária com eletrificação gradual da frota e rastreamento de entregas.",
    )
    pid = str(proj["id"])

    watched_dir = config.DATA_DIR / "watched" / "transverde_demo"
    watched_dir.mkdir(parents=True, exist_ok=True)
    csv_path = watched_dir / "logistica_transverde_2024_2025.csv"
    write_csv(csv_path, generate_logistica_transverde())

    conn = connectors.register_connector(
        project_id=pid,
        name="Pasta Monitorada ERP TransVerde",
        connector_type="watched_directory",
        config_dict={"directory_path": str(watched_dir)},
        query_or_table="",
        watermark_column="periodo",
        actor=ACTOR_SEED,
    )
    conn_id = str(conn["id"])

    sync_res = connectors.sync_connector(
        project_id=pid,
        connector_id=conn_id,
        actor=ACTOR_SEED,
    )
    ds_id = str(sync_res["dataset_id"])

    fin_res = analytics.run_financial_esg_analysis(
        project_id=pid,
        dataset_id=ds_id,
        actor=ACTOR_SEED,
    )
    validation_engine.validate_analysis(
        project_id=pid,
        analysis_id=fin_res["analysis_id"],
        actor=ACTOR_SEED,
    )

    pred_res = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_id,
        target_column="receita_bruta",
        time_column="periodo",
        forecast_horizon=6,
        actor=ACTOR_SEED,
    )
    if pred_res.get("analysis_id"):
        validation_engine.validate_analysis(
            project_id=pid,
            analysis_id=pred_res["analysis_id"],
            actor=ACTOR_SEED,
        )

    drift_monitor.run_drift_analysis(
        project_id=pid,
        baseline_dataset_id=ds_id,
        analysis_id=pred_res.get("analysis_id"),
        actor=ACTOR_SEED,
    )

    return {
        "project": proj,
        "dataset_id": ds_id,
        "connector_id": conn_id,
        "skipped": False,
    }


def _seed_project_industria() -> Dict[str, Any]:
    """Cria Projeto 2 (Indústria EcoMetal Sul) com análises, simulação e PBIP."""
    existing = {p["name"]: p for p in database.list_projects(include_deleted=False)}
    if PROJECT_INDUSTRIA_NAME in existing:
        return {"project": existing[PROJECT_INDUSTRIA_NAME], "skipped": True}

    proj = database.create_project(
        name=PROJECT_INDUSTRIA_NAME,
        sector="Indústria",
        currency="BRL",
        retention_days=365,
        owner_id=None,
        description="Unidade industrial metalúrgica de baixo carbono com geração solar e reciclagem de sucata.",
    )
    pid = str(proj["id"])

    ingested = _ingest_rows_via_temp_csv(
        project_id=pid,
        filename="industria_ecometal_2024_2025.csv",
        rows=generate_industria_ecometal(),
    )
    ds_id = str(ingested["dataset"]["id"])

    fin_res = analytics.run_financial_esg_analysis(
        project_id=pid,
        dataset_id=ds_id,
        actor=ACTOR_SEED,
    )
    validation_engine.validate_analysis(
        project_id=pid,
        analysis_id=fin_res["analysis_id"],
        actor=ACTOR_SEED,
    )

    pred_res = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_id,
        target_column="receita_bruta",
        time_column="periodo",
        forecast_horizon=6,
        actor=ACTOR_SEED,
    )
    if pred_res.get("analysis_id"):
        validation_engine.validate_analysis(
            project_id=pid,
            analysis_id=pred_res["analysis_id"],
            actor=ACTOR_SEED,
        )

    sim_res = simulation.run_impact_simulation(
        project_id=pid,
        base_analysis_id=fin_res["analysis_id"],
        variations={
            "cost_reduction_pct": 6.0,
            "electricity_reduction_pct": 25.0,
            "fuel_reduction_pct": 15.0,
            "demand_change_pct": 8.0,
            "logistics_optimization_pct": 10.0,
            "reverse_logistics_adoption_pct": 12.0,
            "environmental_investment_brl": 320000.0,
        },
        actor=ACTOR_SEED,
    )
    validation_engine.validate_analysis(
        project_id=pid,
        analysis_id=sim_res["analysis_id"],
        actor=ACTOR_SEED,
    )

    publishable_ids = _filter_publishable_analysis_ids(
        pid,
        [fin_res.get("analysis_id"), pred_res.get("analysis_id"), sim_res.get("analysis_id")],
    )
    pbip_res = None
    if publishable_ids:
        pbip_res = powerbi_generator.generate_pbip_project(
            project_id=pid,
            analysis_ids=publishable_ids,
            report_title="EcoBI_EcoMetal_2025",
            actor=ACTOR_SEED,
        )

    return {
        "project": proj,
        "dataset_id": ds_id,
        "powerbi_report_id": pbip_res.get("report_id") if pbip_res else None,
        "skipped": False,
    }


def _seed_project_varejo() -> Dict[str, Any]:
    """Cria Projeto 1 (Rede Verde Varejo Sustentável) por último para ser o ativo padrão na UI."""
    existing = {p["name"]: p for p in database.list_projects(include_deleted=False)}
    if PROJECT_VAREJO_NAME in existing:
        return {"project": existing[PROJECT_VAREJO_NAME], "skipped": True}

    proj = database.create_project(
        name=PROJECT_VAREJO_NAME,
        sector="Varejo",
        currency="BRL",
        retention_days=365,
        owner_id=None,
        description="Operação omnichannel de varejo sustentável com rastreabilidade ESG, drift e PBIP.",
    )
    pid = str(proj["id"])

    # Primeiro ingere o dataset adverso para demonstrar alertas de qualidade e mascaramento de PII
    _ingest_rows_via_temp_csv(
        project_id=pid,
        filename="varejo_auditoria_adversa_demo.csv",
        rows=generate_dados_adversos(),
    )
    time.sleep(0.05)

    # Depois ingere o dataset limpo de 24 meses para ficar como datasets[0] (ativo padrão)
    clean_ingested = _ingest_rows_via_temp_csv(
        project_id=pid,
        filename="varejo_verde_2024_2025.csv",
        rows=generate_varejo_piloto(),
    )
    ds_id = str(clean_ingested["dataset"]["id"])

    fin_res = analytics.run_financial_esg_analysis(
        project_id=pid,
        dataset_id=ds_id,
        actor=ACTOR_SEED,
    )
    validation_engine.validate_analysis(
        project_id=pid,
        analysis_id=fin_res["analysis_id"],
        actor=ACTOR_SEED,
    )

    pred_res = predictive.run_predictive_analysis(
        project_id=pid,
        dataset_id=ds_id,
        target_column="receita_bruta",
        time_column="periodo",
        forecast_horizon=6,
        actor=ACTOR_SEED,
    )
    pred_id = pred_res.get("analysis_id")
    if pred_id:
        validation_engine.validate_analysis(
            project_id=pid,
            analysis_id=pred_id,
            actor=ACTOR_SEED,
        )

    sim_res = simulation.run_impact_simulation(
        project_id=pid,
        base_analysis_id=fin_res["analysis_id"],
        variations={
            "cost_reduction_pct": 8.0,
            "electricity_reduction_pct": 22.0,
            "fuel_reduction_pct": 18.0,
            "demand_change_pct": 10.0,
            "logistics_optimization_pct": 15.0,
            "reverse_logistics_adoption_pct": 25.0,
            "environmental_investment_brl": 185000.0,
        },
        actor=ACTOR_SEED,
    )
    validation_engine.validate_analysis(
        project_id=pid,
        analysis_id=sim_res["analysis_id"],
        actor=ACTOR_SEED,
    )

    publishable_ids = _filter_publishable_analysis_ids(
        pid,
        [fin_res.get("analysis_id"), pred_id, sim_res.get("analysis_id")],
    )
    pbip_res = None
    if publishable_ids:
        pbip_res = powerbi_generator.generate_pbip_project(
            project_id=pid,
            analysis_ids=publishable_ids,
            report_title="EcoBI_Varejo_2025",
            actor=ACTOR_SEED,
        )

    # Relatório de drift estável
    drift_monitor.run_drift_analysis(
        project_id=pid,
        baseline_dataset_id=ds_id,
        analysis_id=pred_id,
        actor=ACTOR_SEED,
    )

    # Relatório de drift crítico demonstrativo + proposta de recalibração pendente
    critical_drift = drift_monitor.run_drift_analysis(
        project_id=pid,
        baseline_dataset_id=ds_id,
        analysis_id=pred_id,
        synthetic_shift_factor=1.35,
        actor=ACTOR_SEED,
    )
    recal_res = recalibration.propose_predictive_recalibration(
        project_id=pid,
        drift_report_id=str(critical_drift["id"]),
        dataset_id=ds_id,
        target_column="receita_bruta",
        candidate_model_type="ridge",
        forecast_horizon=6,
        actor=ACTOR_SEED,
    )

    return {
        "project": proj,
        "dataset_id": ds_id,
        "powerbi_report_id": pbip_res.get("report_id") if pbip_res else None,
        "recalibration_proposal_id": recal_res.get("id"),
        "skipped": False,
    }


def _seed_scheduler_and_backups(
    varejo_project_id: str,
    logistica_project_id: str,
    logistica_connector_id: Optional[str],
) -> Dict[str, Any]:
    """Cria os 3 jobs agendados de demonstração (se ausentes) e executa 1x quando sem logs."""
    existing_jobs = {j["name"]: j for j in database.list_scheduled_jobs()}
    specs: List[Dict[str, Any]] = [
        {
            "name": JOB_QUALITY_NAME,
            "job_type": "data_quality_audit",
            "project_id": varejo_project_id,
            "connector_id": None,
            "interval_minutes": 1440,
            "retention_days": 30,
            "max_backups": 10,
        },
        {
            "name": JOB_CONNECTOR_NAME,
            "job_type": "connector_sync",
            "project_id": logistica_project_id,
            "connector_id": logistica_connector_id,
            "interval_minutes": 360,
            "retention_days": 30,
            "max_backups": 10,
        },
        {
            "name": JOB_BACKUP_NAME,
            "job_type": "sqlite_backup",
            "project_id": None,
            "connector_id": None,
            "interval_minutes": 1440,
            "retention_days": 30,
            "max_backups": 10,
        },
    ]

    created_count = 0
    executed_count = 0
    job_ids: List[str] = []

    for spec in specs:
        job = existing_jobs.get(spec["name"])
        if not job:
            if spec["job_type"] == "connector_sync" and not spec["connector_id"]:
                continue
            job = database.create_scheduled_job(
                name=spec["name"],
                job_type=spec["job_type"],
                project_id=spec["project_id"],
                connector_id=spec["connector_id"],
                interval_minutes=spec["interval_minutes"],
                is_active=True,
                max_retries=3,
                retention_days=spec["retention_days"],
                max_backups=spec["max_backups"],
                created_by=ACTOR_SEED,
            )
            created_count += 1

        jid = str(job["id"])
        job_ids.append(jid)
        existing_runs = database.list_job_execution_logs(job_id=jid, limit=1)
        if not existing_runs:
            asyncio.run(scheduler.execute_scheduled_job(jid, triggered_by=ACTOR_SEED))
            executed_count += 1

    return {
        "job_ids": job_ids,
        "created_jobs": created_count,
        "executed_jobs": executed_count,
    }


def seed_all(reset: bool = False) -> Dict[str, Any]:
    """Inicializa o SQLite e popula todos os módulos do EcoBI de forma idempotente."""
    database.init_db()

    reset_info: Dict[str, int] = {"removed_projects": 0, "removed_jobs": 0}
    if reset:
        reset_info = _reset_demo_data()

    # Ordem intencional para created_at DESC colocar Rede Verde Varejo Sustentável no topo
    logistica_info = _seed_project_logistica()
    time.sleep(0.05)

    industria_info = _seed_project_industria()
    time.sleep(0.05)

    varejo_info = _seed_project_varejo()

    scheduler_info = _seed_scheduler_and_backups(
        varejo_project_id=str(varejo_info["project"]["id"]),
        logistica_project_id=str(logistica_info["project"]["id"]),
        logistica_connector_id=logistica_info.get("connector_id"),
    )

    return {
        "db_path": str(config.DB_PATH),
        "reset": reset_info,
        "projects": {
            "logistica": {
                "id": logistica_info["project"]["id"],
                "skipped": logistica_info["skipped"],
            },
            "industria": {
                "id": industria_info["project"]["id"],
                "skipped": industria_info["skipped"],
            },
            "varejo": {
                "id": varejo_info["project"]["id"],
                "skipped": varejo_info["skipped"],
            },
        },
        "scheduler": scheduler_info,
    }


def main() -> None:
    """Ponto de entrada CLI do script de seed de demonstração."""
    parser = argparse.ArgumentParser(
        description="Popula o EcoBI Intelligence com dados fictícios de demonstração."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Remove os projetos e jobs de demonstração antes de recriá-los.",
    )
    args = parser.parse_args()

    summary = seed_all(reset=args.reset)
    print("Seed EcoBI concluído com sucesso:")
    print(f"  DB: {summary['db_path']}")
    if args.reset:
        print(
            f"  Reset: {summary['reset']['removed_projects']} projeto(s) e "
            f"{summary['reset']['removed_jobs']} job(s) removidos"
        )
    for key, info in summary["projects"].items():
        status_lbl = "mantido (já existia)" if info["skipped"] else "criado e populado"
        print(f"  Projeto [{key}]: {info['id']} ({status_lbl})")
    print(
        f"  Scheduler: {summary['scheduler']['created_jobs']} job(s) criado(s), "
        f"{summary['scheduler']['executed_jobs']} execução(ões) inicial(is)"
    )


if __name__ == "__main__":
    main()
