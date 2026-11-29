"""EcoBI Intelligence - Serviço de Ingestão e Qualidade de Dados (Data Quality Profiling).

Implementa:
- Ingestão segura de arquivos CSV e Excel (.xlsx/.xls) com chunking em memória (<= 8 GB).
- Cálculo determinístico de hash SHA-256 e auditoria de linhagem de dados.
- Detecção e registro de PII e Prompt Injections sem descarte silencioso de registros.
- Profiling de qualidade: completude, duplicidades, inconsistências físicas (conservação de resíduos,
  grandezas negativas), lacunas temporais e detecção de outliers via IQR robusto.
- Mapeamento canônico de colunas persistido em SQLite.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import re
import shutil
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from uuid import uuid4
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd

from backend import config
from backend import database
from backend import memory_guard
from backend import security

logger = logging.getLogger("ecobi.data_quality")


class FileValidationError(ValueError):
    """Erro de validação estrutural, formato ou segurança em arquivo enviado."""

    def __init__(self, message: str, *, error_code: str = "INVALID_FILE", guidance: str = "") -> None:
        super().__init__(message)
        self.error_code = error_code
        self.guidance = guidance


class FileTooLargeError(ValueError):
    """Erro quando o arquivo excede o limite de tamanho configurado."""

    def __init__(
        self,
        message: str,
        *,
        size_bytes: int,
        max_bytes: int,
        guidance: str = "",
    ) -> None:
        super().__init__(message)
        self.size_bytes = size_bytes
        self.max_bytes = max_bytes
        self.guidance = guidance


class DuplicateDatasetError(ValueError):
    """Erro quando o conteúdo (SHA-256) já está registrado no projeto."""

    def __init__(
        self,
        message: str,
        *,
        existing_dataset: Dict[str, Any],
        file_hash: str,
        guidance: str = "",
    ) -> None:
        super().__init__(message)
        self.existing_dataset = existing_dataset
        self.file_hash = file_hash
        self.guidance = guidance


_BINARY_MAGIC_PREFIXES: Tuple[bytes, ...] = (
    b"MZ",          # PE / EXE / DLL
    b"\x7fELF",    # ELF binary
    b"PK\x03\x04", # ZIP / OOXML
    b"PK\x05\x06", # Empty ZIP
    b"%PDF-",      # PDF
    b"\xd0\xcf\x11\xe0",  # OLE2 legacy binary (.xls / .doc)
    b"\x89PNG",
    b"\xff\xd8\xff",
    b"GIF87a",
    b"GIF89a",
)


def sanitize_upload_filename(raw_filename: Optional[str]) -> str:
    """Sanitiza e valida o nome de arquivo enviado para evitar path traversal e caracteres de controle."""
    if not raw_filename or not isinstance(raw_filename, str):
        raise FileValidationError(
            "Nome de arquivo inválido ou ausente.",
            error_code="INVALID_FILENAME",
            guidance="Renomeie o arquivo usando caracteres válidos e extensão .csv ou .xlsx.",
        )
    if "\x00" in raw_filename:
        raise FileValidationError(
            "Nome de arquivo inválido (null byte).",
            error_code="INVALID_FILENAME",
            guidance="Remova caracteres especiais inválidos do nome do arquivo.",
        )

    parts = [p for p in re.split(r"[/\\]", raw_filename) if p]
    base = parts[-1] if parts else ""
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    if not base or base in (".", ".."):
        raise FileValidationError(
            "Nome de arquivo inválido para importação.",
            error_code="INVALID_FILENAME",
            guidance="Informe um nome de arquivo válido com extensão .csv ou .xlsx.",
        )

    if len(base) > 180:
        p = Path(base)
        suffix = p.suffix[:16]
        stem = p.stem[: max(1, 180 - len(suffix))]
        base = f"{stem}{suffix}"

    return base


def _validate_xlsx_zip_structure(file_path: Path, filename: str) -> None:
    """Valida a estrutura ZIP/OOXML do .xlsx contra arquivos corrompidos, Zip Slip, Zip Bomb, macros e XXE."""
    with open(file_path, "rb") as f:
        header = f.read(8)

    if header.startswith(b"\xd0\xcf\x11\xe0"):
        raise FileValidationError(
            f"Planilha Excel corrompida ou ilegível ('{filename}'): formato binário OLE2/.xls ou planilha protegida por senha não suportado.",
            error_code="UNSUPPORTED_EXCEL_BINARY",
            guidance="Salve a planilha como .xlsx sem senha ou exporte como .csv.",
        )

    if not header.startswith(b"PK\x03\x04") or not zipfile.is_zipfile(file_path):
        raise FileValidationError(
            f"Planilha Excel corrompida ou ilegível ('{filename}'): assinatura ZIP/OOXML inválida.",
            error_code="CORRUPTED_XLSX",
            guidance="Verifique se o arquivo é uma planilha .xlsx íntegra e tente novamente.",
        )

    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > config.MAX_XLSX_ZIP_ENTRIES:
                raise FileValidationError(
                    f"Planilha Excel corrompida ou excessivamente complexa ('{filename}'): muitas entradas internas ({len(infos)}).",
                    error_code="XLSX_TOO_COMPLEX",
                    guidance="Simplifique a planilha ou exporte os dados tabulares para .csv.",
                )

            total_uncompressed = 0
            total_compressed = 0
            entry_names: List[str] = []

            for info in infos:
                norm_name = info.filename.replace("\\", "/")
                posix_parts = PurePosixPath(norm_name).parts
                if info.filename.startswith(("/", "\\")) or ".." in posix_parts:
                    raise FileValidationError(
                        f"Planilha Excel rejeitada por segurança ('{filename}'): entrada interna com path traversal.",
                        error_code="XLSX_ZIP_SLIP",
                        guidance="Exporte os dados novamente para um arquivo .xlsx limpo ou .csv.",
                    )
                lower_name = norm_name.lower()
                if lower_name.endswith("vbaproject.bin"):
                    raise FileValidationError(
                        f"Planilha Excel rejeitada ('{filename}'): macros VBA embutidas não são permitidas.",
                        error_code="XLSX_MACRO_BLOCKED",
                        guidance="Salve a planilha sem macros (.xlsx) ou exporte como .csv.",
                    )
                total_uncompressed += max(0, int(info.file_size))
                total_compressed += max(0, int(info.compress_size))
                entry_names.append(norm_name)

            if total_uncompressed > config.MAX_XLSX_UNCOMPRESSED_BYTES:
                raise FileValidationError(
                    f"Planilha Excel excede o limite seguro de descompressão ('{filename}').",
                    error_code="XLSX_BOMB_LIMIT",
                    guidance="Reduza o volume de dados ou divida a planilha em arquivos menores.",
                )

            if total_uncompressed > 10 * 1024 * 1024 and total_compressed > 0:
                ratio = total_uncompressed / float(total_compressed)
                if ratio > config.MAX_XLSX_COMPRESSION_RATIO:
                    raise FileValidationError(
                        f"Planilha Excel suspeita de compressão anômala ('{filename}').",
                        error_code="XLSX_ANOMALOUS_RATIO",
                        guidance="Reexporte os dados para um novo arquivo .xlsx ou .csv.",
                    )

            if "[Content_Types].xml" not in entry_names or not any(name.startswith("xl/") for name in entry_names):
                raise FileValidationError(
                    f"Planilha Excel corrompida ou ilegível ('{filename}'): estrutura OOXML incompleta.",
                    error_code="CORRUPTED_XLSX",
                    guidance="Verifique se o arquivo é uma planilha .xlsx válida.",
                )

            xml_targets = [
                name
                for name in entry_names
                if name == "[Content_Types].xml"
                or name == "xl/workbook.xml"
                or (name.startswith("xl/worksheets/") and name.endswith(".xml"))
            ][:20]
            for target in xml_targets:
                with zf.open(target, "r") as xml_file:
                    head = xml_file.read(65536).lower()
                if b"<!doctype" in head or b"<!entity" in head:
                    raise FileValidationError(
                        f"Planilha Excel rejeitada por segurança ('{filename}'): declaração XML DTD/XXE não permitida.",
                        error_code="XLSX_XXE_BLOCKED",
                        guidance="Exporte os dados para um novo arquivo .xlsx padrão ou .csv.",
                    )
    except FileValidationError:
        raise
    except zipfile.BadZipFile as exc:
        raise FileValidationError(
            f"Planilha Excel corrompida ou ilegível ('{filename}'): {exc}",
            error_code="CORRUPTED_XLSX",
            guidance="Verifique se o arquivo .xlsx não está corrompido.",
        ) from exc
    except Exception as exc:
        raise FileValidationError(
            f"Planilha Excel corrompida ou ilegível ('{filename}'): {exc}",
            error_code="CORRUPTED_XLSX",
            guidance="Verifique se o arquivo .xlsx é válido ou converta para .csv.",
        ) from exc


def validate_uploaded_file_integrity(file_path: Path, filename: str) -> str:
    """Valida extensão, tamanho, assinatura binária e integridade estrutural de arquivo antes da ingestão."""
    if not file_path.exists():
        raise FileValidationError(
            f"Arquivo de origem não encontrado: '{file_path}'.",
            error_code="FILE_NOT_FOUND",
            guidance="Selecione o arquivo novamente e tente enviar.",
        )

    file_size_bytes = file_path.stat().st_size
    if file_size_bytes == 0:
        raise FileValidationError(
            f"O arquivo '{filename}' está vazio (0 bytes). Ingestão cancelada.",
            error_code="EMPTY_FILE",
            guidance="Verifique se o arquivo possui cabeçalho e ao menos uma linha de dados.",
        )

    max_bytes = config.get_max_upload_file_bytes()
    if file_size_bytes > max_bytes:
        size_mb = file_size_bytes / (1024.0 * 1024.0)
        raise FileTooLargeError(
            f"O arquivo '{filename}' ({size_mb:.2f} MB) excede o limite máximo permitido de {config.MAX_UPLOAD_FILE_SIZE_MB} MB.",
            size_bytes=file_size_bytes,
            max_bytes=max_bytes,
            guidance=f"Divida o arquivo em partes menores de até {config.MAX_UPLOAD_FILE_SIZE_MB} MB.",
        )

    ext = Path(filename).suffix.lower()
    if ext == ".xls":
        raise FileValidationError(
            f"Formato de arquivo não suportado: '{ext}'. Extensões aceitas: .csv, .xlsx. Planilhas .xls legadas não são suportadas.",
            error_code="UNSUPPORTED_FORMAT",
            guidance="Converta a planilha .xls para .xlsx ou exporte como .csv antes de importar.",
        )
    if ext not in config.ALLOWED_DATASET_EXTENSIONS:
        raise FileValidationError(
            f"Formato de arquivo não suportado: '{ext}'. Extensões aceitas: .csv, .xlsx.",
            error_code="UNSUPPORTED_FORMAT",
            guidance="Envie apenas arquivos tabulares nos formatos .csv ou .xlsx.",
        )

    if ext == ".csv":
        with open(file_path, "rb") as f:
            head = f.read(8192)
        if b"\x00" in head or any(head.startswith(prefix) for prefix in _BINARY_MAGIC_PREFIXES):
            raise FileValidationError(
                f"Arquivo '{filename}' rejeitado: conteúdo binário incompatível com CSV textual.",
                error_code="MALFORMED_CSV",
                guidance="Certifique-se de enviar um arquivo .csv textual válido (UTF-8 ou Latin-1).",
            )
    elif ext == ".xlsx":
        _validate_xlsx_zip_structure(file_path, filename)

    return ext

# Colunas canônicas reconhecidas pelo ecossistema EcoBI
CANONICAL_COLUMNS_SPEC = {
    "periodo": "Identificador temporal da observação (formato YYYY-MM ou YYYY-MM-DD)",
    "receita_bruta": "Faturamento bruto total em moeda local (BRL)",
    "impostos_devolucoes": "Deduções de impostos e devoluções operacionais em BRL",
    "receita_liquida": "Receita líquida após deduções de impostos e devoluções (BRL)",
    "custo_fixo": "Custos fixos operacionais e estruturais em BRL",
    "custo_variavel": "Custos variáveis operacionais e produtivos em BRL",
    "custo_total": "Custo total operacional consolidado (BRL)",
    "lucro_operacional": "Lucro operacional apurado no período (BRL)",
    "despesas_operacionais": "Despesas operacionais administrativas/comerciais em BRL",
    "unidades_vendidas": "Total de unidades de produtos comercializados",
    "quantidade_produzida": "Volume ou quantidade total produzida no período (un/t)",
    "preco_unitario": "Preço médio unitário praticado em BRL",
    "centro_custo": "Centro de custo contábil ou gerencial",
    "unidade_operacional": "Unidade operacional, filial ou planta industrial",
    "energia_kwh": "Consumo de energia elétrica adquirida em kWh (Escopo 2)",
    "consumo_agua_m3": "Consumo total de água em metros cúbicos (m³)",
    "combustivel_litros": "Consumo de combustíveis fósseis diretos em Litros (Escopo 1)",
    "transporte_tkm": "Transporte rodoviário de carga realizado em tonelada-quilômetro (t.km - Escopo 3)",
    "materia_prima_kg": "Consumo de matéria-prima em quilogramas (kg)",
    "residuos_gerados_kg": "Massa total de resíduos sólidos gerados em kg",
    "residuos_reciclados_kg": "Massa de resíduos destinados à reciclagem em kg",
    "residuos_aterro_kg": "Massa de resíduos sólidos destinados a aterro sanitário em kg",
    "devolucoes_logistica_reversa_un": "Unidades recolhidas via logística reversa",
    "volume_total_entregas_un": "Volume total de entregas logísticas realizadas",
    "scope1_co2e_tons": "Emissões diretas de Escopo 1 informadas em tCO2e",
    "scope2_co2e_tons": "Emissões indiretas de energia Escopo 2 informadas em tCO2e",
    "scope3_co2e_tons": "Emissões indiretas de cadeia de valor Escopo 3 informadas em tCO2e",
    "total_gross_emissions_co2e_tons": "Total de emissões brutas de GEE informadas em tCO2e",
    "creditos_carbono_tco2e": "Créditos de carbono adquiridos/aposentados em tCO2e",
    "observacoes": "Notas operacionais textuais complementares",
}

CANONICAL_DATA_DICTIONARY: List[Dict[str, Any]] = [
    {"field": "periodo", "canonical_alias_en": "period", "label": "Período de Referência", "domain": "Temporal", "expected_type": "date/string", "unit": "YYYY-MM / Data", "required_for": ["financial", "esg", "ghg_protocol", "predictive"], "description": CANONICAL_COLUMNS_SPEC["periodo"]},
    {"field": "receita_bruta", "canonical_alias_en": "gross_revenue", "label": "Receita Bruta", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": ["financial"], "description": CANONICAL_COLUMNS_SPEC["receita_bruta"]},
    {"field": "impostos_devolucoes", "canonical_alias_en": "taxes_returns", "label": "Impostos e Devoluções", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["impostos_devolucoes"]},
    {"field": "receita_liquida", "canonical_alias_en": "net_revenue", "label": "Receita Líquida", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["receita_liquida"]},
    {"field": "custo_fixo", "canonical_alias_en": "fixed_cost", "label": "Custos Fixos", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["custo_fixo"]},
    {"field": "custo_variavel", "canonical_alias_en": "variable_cost", "label": "Custos Variáveis", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["custo_variavel"]},
    {"field": "custo_total", "canonical_alias_en": "total_cost", "label": "Custo Total", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["custo_total"]},
    {"field": "lucro_operacional", "canonical_alias_en": "operating_profit", "label": "Lucro Operacional", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["lucro_operacional"]},
    {"field": "despesas_operacionais", "canonical_alias_en": "operating_expenses", "label": "Despesas Operacionais", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["despesas_operacionais"]},
    {"field": "unidades_vendidas", "canonical_alias_en": "units_sold", "label": "Unidades Vendidas", "domain": "Operacional", "expected_type": "numeric", "unit": "un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["unidades_vendidas"]},
    {"field": "quantidade_produzida", "canonical_alias_en": "production_quantity", "label": "Quantidade Produzida", "domain": "Operacional", "expected_type": "numeric", "unit": "un/t", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["quantidade_produzida"]},
    {"field": "preco_unitario", "canonical_alias_en": "unit_price", "label": "Preço Unitário", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL/un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["preco_unitario"]},
    {"field": "centro_custo", "canonical_alias_en": "cost_center", "label": "Centro de Custo", "domain": "Organizacional", "expected_type": "string", "unit": "código/texto", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["centro_custo"]},
    {"field": "unidade_operacional", "canonical_alias_en": "operational_unit", "label": "Unidade Operacional", "domain": "Organizacional", "expected_type": "string", "unit": "texto", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["unidade_operacional"]},
    {"field": "energia_kwh", "canonical_alias_en": "energy_kwh", "label": "Energia Elétrica (Escopo 2)", "domain": "Ambiental", "expected_type": "numeric", "unit": "kWh", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["energia_kwh"]},
    {"field": "consumo_agua_m3", "canonical_alias_en": "water_consumption_m3", "label": "Consumo de Água", "domain": "Ambiental", "expected_type": "numeric", "unit": "m³", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["consumo_agua_m3"]},
    {"field": "combustivel_litros", "canonical_alias_en": "fuel_liters", "label": "Combustível Fóssil (Escopo 1)", "domain": "Ambiental", "expected_type": "numeric", "unit": "L", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["combustivel_litros"]},
    {"field": "transporte_tkm", "canonical_alias_en": "transport_tkm", "label": "Transporte Rodoviário (Escopo 3)", "domain": "Ambiental", "expected_type": "numeric", "unit": "t.km", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["transporte_tkm"]},
    {"field": "materia_prima_kg", "canonical_alias_en": "raw_material_kg", "label": "Matéria-Prima", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["materia_prima_kg"]},
    {"field": "residuos_gerados_kg", "canonical_alias_en": "waste_generated_kg", "label": "Resíduos Gerados", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["residuos_gerados_kg"]},
    {"field": "residuos_reciclados_kg", "canonical_alias_en": "waste_recycled_kg", "label": "Resíduos Reciclados", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["residuos_reciclados_kg"]},
    {"field": "residuos_aterro_kg", "canonical_alias_en": "waste_landfilled_kg", "label": "Resíduos Destinados a Aterro", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["residuos_aterro_kg"]},
    {"field": "devolucoes_logistica_reversa_un", "canonical_alias_en": "reverse_logistics_returns_units", "label": "Devoluções Logística Reversa", "domain": "Operacional", "expected_type": "numeric", "unit": "un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["devolucoes_logistica_reversa_un"]},
    {"field": "volume_total_entregas_un", "canonical_alias_en": "delivered_volume_units", "label": "Volume Total de Entregas", "domain": "Operacional", "expected_type": "numeric", "unit": "un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["volume_total_entregas_un"]},
    {"field": "scope1_co2e_tons", "canonical_alias_en": "scope1_emissions_tco2e", "label": "Emissões Escopo 1 (Informadas)", "domain": "GHG", "expected_type": "numeric", "unit": "tCO2e", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["scope1_co2e_tons"]},
    {"field": "scope2_co2e_tons", "canonical_alias_en": "scope2_emissions_tco2e", "label": "Emissões Escopo 2 (Informadas)", "domain": "GHG", "expected_type": "numeric", "unit": "tCO2e", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["scope2_co2e_tons"]},
    {"field": "scope3_co2e_tons", "canonical_alias_en": "scope3_emissions_tco2e", "label": "Emissões Escopo 3 (Informadas)", "domain": "GHG", "expected_type": "numeric", "unit": "tCO2e", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["scope3_co2e_tons"]},
    {"field": "total_gross_emissions_co2e_tons", "canonical_alias_en": "gross_emissions_tco2e", "label": "Emissões Brutas Totais (Informadas)", "domain": "GHG", "expected_type": "numeric", "unit": "tCO2e", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["total_gross_emissions_co2e_tons"]},
    {"field": "creditos_carbono_tco2e", "canonical_alias_en": "carbon_credits_tco2e", "label": "Créditos de Carbono (Separados)", "domain": "GHG", "expected_type": "numeric", "unit": "tCO2e", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["creditos_carbono_tco2e"]},
    {"field": "observacoes", "canonical_alias_en": "notes", "label": "Observações", "domain": "Texto", "expected_type": "string", "unit": "texto", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["observacoes"]},
]

CANONICAL_ALIAS_EN_TO_FIELD: Dict[str, str] = {
    str(item["canonical_alias_en"]): str(item["field"])
    for item in CANONICAL_DATA_DICTIONARY
    if item.get("canonical_alias_en")
}

LOW_PRIORITY_TEMPORAL_SYNONYMS: Dict[str, int] = {
    "ano_mes": 1,
    "year_month": 1,
    "competencia": 2,
    "data_referencia": 2,
    "reference_period": 2,
    "mes": 3,
    "month": 3,
}

AUTO_FIELD_SYNONYMS: Dict[str, str] = {
    # Temporal
    "periodo": "periodo",
    "period": "periodo",
    "data": "periodo",
    "date": "periodo",
    "competencia": "periodo",
    "ano_mes": "periodo",
    "year_month": "periodo",
    "mes": "periodo",
    "month": "periodo",
    # Receita Bruta
    "receita_bruta": "receita_bruta",
    "receita_bruta_brl": "receita_bruta",
    "gross_revenue": "receita_bruta",
    "gross_revenue_brl": "receita_bruta",
    "faturamento_bruto": "receita_bruta",
    "faturamento": "receita_bruta",
    "receita": "receita_bruta",
    "revenue": "receita_bruta",
    # Impostos e Devoluções
    "impostos_devolucoes": "impostos_devolucoes",
    "impostos_e_devolucoes": "impostos_devolucoes",
    "impostos_devolucoes_brl": "impostos_devolucoes",
    "taxes_returns": "impostos_devolucoes",
    "taxes_and_returns": "impostos_devolucoes",
    "impostos": "impostos_devolucoes",
    "deducoes": "impostos_devolucoes",
    "taxes": "impostos_devolucoes",
    # Receita Líquida
    "receita_liquida": "receita_liquida",
    "receita_liquida_brl": "receita_liquida",
    "net_revenue": "receita_liquida",
    "net_revenue_brl": "receita_liquida",
    "faturamento_liquido": "receita_liquida",
    # Custos Fixos
    "custo_fixo": "custo_fixo",
    "custo_fixo_brl": "custo_fixo",
    "custos_fixos": "custo_fixo",
    "fixed_cost": "custo_fixo",
    "fixed_costs": "custo_fixo",
    # Custos Variáveis
    "custo_variavel": "custo_variavel",
    "custo_variavel_brl": "custo_variavel",
    "custos_variaveis": "custo_variavel",
    "variable_cost": "custo_variavel",
    "variable_costs": "custo_variavel",
    # Custo Total
    "custo_total": "custo_total",
    "custo_total_brl": "custo_total",
    "custos_totais": "custo_total",
    "total_cost": "custo_total",
    "total_costs": "custo_total",
    # Lucro Operacional
    "lucro_operacional": "lucro_operacional",
    "lucro_operacional_brl": "lucro_operacional",
    "operating_profit": "lucro_operacional",
    "resultado_operacional": "lucro_operacional",
    "ebit": "lucro_operacional",
    # Despesas Operacionais
    "despesas_operacionais": "despesas_operacionais",
    "despesas_operacionais_brl": "despesas_operacionais",
    "operating_expenses": "despesas_operacionais",
    "despesas": "despesas_operacionais",
    # Unidades / Produção / Preço / Org
    "unidades_vendidas": "unidades_vendidas",
    "quantidade_vendida": "unidades_vendidas",
    "units_sold": "unidades_vendidas",
    "quantidade_produzida": "quantidade_produzida",
    "producao_total": "quantidade_produzida",
    "volume_produzido": "quantidade_produzida",
    "producao": "quantidade_produzida",
    "production_quantity": "quantidade_produzida",
    "total_production": "quantidade_produzida",
    "produced_quantity": "quantidade_produzida",
    "preco_unitario": "preco_unitario",
    "preco": "preco_unitario",
    "unit_price": "preco_unitario",
    "centro_custo": "centro_custo",
    "cost_center": "centro_custo",
    "unidade_operacional": "unidade_operacional",
    "operational_unit": "unidade_operacional",
    "unidade": "unidade_operacional",
    "filial": "unidade_operacional",
    # Energia
    "energia_kwh": "energia_kwh",
    "consumo_energia_kwh": "energia_kwh",
    "consumo_de_energia_kwh": "energia_kwh",
    "energia_eletrica_kwh": "energia_kwh",
    "eletricidade_kwh": "energia_kwh",
    "energy_kwh": "energia_kwh",
    "electricity_kwh": "energia_kwh",
    "energy_consumption_kwh": "energia_kwh",
    "kwh": "energia_kwh",
    # Água
    "consumo_agua_m3": "consumo_agua_m3",
    "agua_m3": "consumo_agua_m3",
    "consumo_agua": "consumo_agua_m3",
    "consumo_de_agua_m3": "consumo_agua_m3",
    "consumo_de_agua": "consumo_agua_m3",
    "water_consumption_m3": "consumo_agua_m3",
    "water_consumption": "consumo_agua_m3",
    "water_m3": "consumo_agua_m3",
    # Combustível
    "combustivel_litros": "combustivel_litros",
    "combustivel_l": "combustivel_litros",
    "consumo_combustivel_litros": "combustivel_litros",
    "consumo_de_combustivel_litros": "combustivel_litros",
    "diesel_litros": "combustivel_litros",
    "fuel_liters": "combustivel_litros",
    "fuel_litres": "combustivel_litros",
    "fuel_consumption_liters": "combustivel_litros",
    # Transporte & Matéria-Prima
    "transporte_tkm": "transporte_tkm",
    "transport_tkm": "transporte_tkm",
    "tkm": "transporte_tkm",
    "materia_prima_kg": "materia_prima_kg",
    "materia_prima": "materia_prima_kg",
    "raw_material_kg": "materia_prima_kg",
    # Resíduos
    "residuos_gerados_kg": "residuos_gerados_kg",
    "residuos_kg": "residuos_gerados_kg",
    "waste_generated_kg": "residuos_gerados_kg",
    "generated_waste_kg": "residuos_gerados_kg",
    "residuos_reciclados_kg": "residuos_reciclados_kg",
    "reciclagem_kg": "residuos_reciclados_kg",
    "waste_recycled_kg": "residuos_reciclados_kg",
    "recycled_waste_kg": "residuos_reciclados_kg",
    "residuos_aterro_kg": "residuos_aterro_kg",
    "residuos_destinados_aterro_kg": "residuos_aterro_kg",
    "waste_landfilled_kg": "residuos_aterro_kg",
    "landfilled_waste_kg": "residuos_aterro_kg",
    # Logística Reversa e Entregas
    "devolucoes_logistica_reversa_un": "devolucoes_logistica_reversa_un",
    "logistica_reversa_un": "devolucoes_logistica_reversa_un",
    "reverse_logistics_returns_units": "devolucoes_logistica_reversa_un",
    "reverse_logistics_returns_un": "devolucoes_logistica_reversa_un",
    "volume_total_entregas_un": "volume_total_entregas_un",
    "entregas_un": "volume_total_entregas_un",
    "delivered_volume_units": "volume_total_entregas_un",
    "total_deliveries_un": "volume_total_entregas_un",
    # Emissões GEE e Créditos de Carbono
    "scope1_co2e_tons": "scope1_co2e_tons",
    "scope_1_co2e_tons": "scope1_co2e_tons",
    "scope1_emissions_tco2e": "scope1_co2e_tons",
    "scope_1_emissions_tco2e": "scope1_co2e_tons",
    "scope1_tco2e": "scope1_co2e_tons",
    "escopo1_tco2e": "scope1_co2e_tons",
    "escopo_1_tco2e": "scope1_co2e_tons",
    "escopo_1_co2e_tons": "scope1_co2e_tons",
    "scope2_co2e_tons": "scope2_co2e_tons",
    "scope_2_co2e_tons": "scope2_co2e_tons",
    "scope2_emissions_tco2e": "scope2_co2e_tons",
    "scope_2_emissions_tco2e": "scope2_co2e_tons",
    "scope2_tco2e": "scope2_co2e_tons",
    "escopo2_tco2e": "scope2_co2e_tons",
    "escopo_2_tco2e": "scope2_co2e_tons",
    "escopo_2_co2e_tons": "scope2_co2e_tons",
    "scope3_co2e_tons": "scope3_co2e_tons",
    "scope_3_co2e_tons": "scope3_co2e_tons",
    "scope3_emissions_tco2e": "scope3_co2e_tons",
    "scope_3_emissions_tco2e": "scope3_co2e_tons",
    "scope3_tco2e": "scope3_co2e_tons",
    "escopo3_tco2e": "scope3_co2e_tons",
    "escopo_3_tco2e": "scope3_co2e_tons",
    "escopo_3_co2e_tons": "scope3_co2e_tons",
    "total_gross_emissions_co2e_tons": "total_gross_emissions_co2e_tons",
    "gross_emissions_tco2e": "total_gross_emissions_co2e_tons",
    "total_gross_emissions_tco2e": "total_gross_emissions_co2e_tons",
    "emissoes_brutas_totais_tco2e": "total_gross_emissions_co2e_tons",
    "emissoes_brutas_tco2e": "total_gross_emissions_co2e_tons",
    "creditos_carbono_tco2e": "creditos_carbono_tco2e",
    "creditos_de_carbono_tco2e": "creditos_carbono_tco2e",
    "creditos_carbono": "creditos_carbono_tco2e",
    "carbon_credits_tco2e": "creditos_carbono_tco2e",
    "carbon_credits": "creditos_carbono_tco2e",
    # Observações
    "observacoes": "observacoes",
    "notes": "observacoes",
}


_UNIT_EXTRACTION_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?:^|[_\s(/\-])(t\s*co2\s*e|tco2e|co2e\s*tons?)(?:$|[_\s)/\-])", re.IGNORECASE), "tCO2e"),
    (re.compile(r"(?:^|[_\s(/\-])(kwh)(?:$|[_\s)/\-])", re.IGNORECASE), "kWh"),
    (re.compile(r"(?:^|[_\s(/\-])(mwh)(?:$|[_\s)/\-])", re.IGNORECASE), "MWh"),
    (re.compile(r"(?:^|[_\s(/\-])(t\.?\s*km|tkm)(?:$|[_\s)/\-])", re.IGNORECASE), "t.km"),
    (re.compile(r"(?:^|[_\s(/\-])(m3|m³)(?:$|[_\s)/\-])", re.IGNORECASE), "m³"),
    (re.compile(r"(?:^|[_\s(/\-])(litros?|litres?|l)(?:$|[_\s)/\-])", re.IGNORECASE), "L"),
    (re.compile(r"(?:^|[_\s(/\-])(kg)(?:$|[_\s)/\-])", re.IGNORECASE), "kg"),
    (re.compile(r"(?:^|[_\s(/\-])(brl|r\$)(?:$|[_\s)/\-])", re.IGNORECASE), "BRL"),
    (re.compile(r"(?:^|[_\s(/\-])(un|units?|unidades?)(?:$|[_\s)/\-])", re.IGNORECASE), "un"),
    (re.compile(r"(?:%|pct|percent)", re.IGNORECASE), "%"),
)


def extract_header_unit(raw_header: str) -> Optional[str]:
    """Identifica unidade explícita incorporada ao cabeçalho (kWh, L, m³, kg, tCO2e, BRL, un)."""
    if not raw_header:
        return None
    cleaned = str(raw_header).replace("\ufeff", "").strip()
    cleaned = cleaned.replace("³", "3").replace("²", "2").replace("₂", "2")
    # Normaliza PascalCase antes da inspeção de sufixos de unidade
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", cleaned)
    spaced = re.sub(r"(?i)t\s*co2\s*e", " tco2e ", spaced)
    spaced = re.sub(r"(?i)co2\s*e", " co2e ", spaced)
    spaced = re.sub(r"(?i)kwh", " kwh ", spaced)
    spaced = re.sub(r"(?i)mwh", " mwh ", spaced)
    for pattern, unit_label in _UNIT_EXTRACTION_PATTERNS:
        if pattern.search(spaced):
            return unit_label
    return None


def normalize_header_name(raw_header: str) -> str:
    """Normaliza cabeçalhos (PascalCase, camelCase, snake_case, acentos, espaços e unidades)."""
    if raw_header is None:
        return ""
    text = str(raw_header).replace("\ufeff", "").strip()
    if not text:
        return ""

    # Substitui sub/sobrescritos comuns de unidades antes da remoção de acentos
    text = text.replace("³", "3").replace("²", "2").replace("₂", "2").replace("₃", "3")
    # Remove marcas diacríticas mantendo caracteres base ASCII
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in nfkd if not unicodedata.combining(ch))

    # Protege tokens químicos e de unidade antes da separação PascalCase/camelCase
    ascii_text = re.sub(r"(?i)t\s*co2\s*e", " tco2e ", ascii_text)
    ascii_text = re.sub(r"(?i)(?<!t)co2\s*e", " co2e ", ascii_text)
    ascii_text = re.sub(r"(?i)co2(?!e)", " co2 ", ascii_text)
    ascii_text = re.sub(r"(?i)kwh", " kwh ", ascii_text)
    ascii_text = re.sub(r"(?i)mwh", " mwh ", ascii_text)
    ascii_text = re.sub(r"(?i)t\.?\s*km", " tkm ", ascii_text)
    ascii_text = re.sub(r"(?i)r\$", " brl ", ascii_text)

    # Identifica transições PascalCase e camelCase (ex.: ReceitaBruta -> Receita_Bruta)
    ascii_text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", ascii_text)
    ascii_text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", ascii_text)

    # Normaliza separadores e espaços para snake_case
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_text).strip("_").lower()
    normalized = re.sub(r"_+", "_", normalized)
    return normalized


def resolve_dataset_columns(
    columns: List[str],
    persisted_mapping: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Resolve mapeamento de colunas com prioridades claras e detecção de ambiguidades.

    Prioridades:
    1. Mapeamento explícito salvo pelo usuário (`persisted_mapping`).
    2. Correspondência canônica exata (nome canônico PT ou alias canônico EN).
    3. Sinônimo semântico cadastrado em `AUTO_FIELD_SYNONYMS`.
    4. Fallback temporal de baixa prioridade (ex.: `ano_mes`, `mes`) apenas se `periodo`
       não foi resolvido pelas prioridades anteriores.
    """
    persisted = persisted_mapping or {}
    persisted_norm = {normalize_header_name(k): v for k, v in persisted.items() if k and v}

    canonical_keys = set(CANONICAL_COLUMNS_SPEC.keys())
    source_to_canonical: Dict[str, str] = {}
    canonical_to_source: Dict[str, str] = {}
    normalized_headers: Dict[str, str] = {}
    detected_units: Dict[str, Optional[str]] = {}
    resolution_source: Dict[str, str] = {}

    # Candidatos não persistidos por campo canônico: List[(col_orig, priority, via)]
    auto_candidates_by_canon: Dict[str, List[Tuple[str, int, str]]] = {}
    low_temporal_candidates: List[Tuple[str, int]] = []

    for raw_col in columns:
        col_str = str(raw_col).strip()
        col_lower = col_str.lower()
        col_norm = normalize_header_name(col_str)
        normalized_headers[col_str] = col_norm
        detected_units[col_str] = extract_header_unit(col_str)

        # Prioridade 1: Mapeamento explícito salvo pelo usuário
        explicit_target: Optional[str] = None
        if col_str in persisted:
            explicit_target = persisted[col_str]
        elif col_lower in persisted:
            explicit_target = persisted[col_lower]
        elif col_norm and col_norm in persisted_norm:
            explicit_target = persisted_norm[col_norm]

        if explicit_target and explicit_target in canonical_keys:
            source_to_canonical[col_str] = explicit_target
            if explicit_target not in canonical_to_source:
                canonical_to_source[explicit_target] = col_str
            resolution_source[col_str] = "user_mapping"
            continue

        # Prioridade 2: Correspondência canônica exata (PT ou EN)
        if col_norm in canonical_keys:
            auto_candidates_by_canon.setdefault(col_norm, []).append((col_str, 2, "exact_canonical"))
            continue
        if col_norm in CANONICAL_ALIAS_EN_TO_FIELD:
            target = CANONICAL_ALIAS_EN_TO_FIELD[col_norm]
            auto_candidates_by_canon.setdefault(target, []).append((col_str, 2, "exact_canonical_en"))
            continue

        # Prioridade 4 (reserva): Sinônimos temporais secundários (para não colidir com 'Periodo' em DimCalendario)
        if col_norm in LOW_PRIORITY_TEMPORAL_SYNONYMS:
            low_temporal_candidates.append((col_str, LOW_PRIORITY_TEMPORAL_SYNONYMS[col_norm]))
            continue

        # Prioridade 3: Sinônimos semânticos registrados
        if col_norm in AUTO_FIELD_SYNONYMS:
            target = AUTO_FIELD_SYNONYMS[col_norm]
            auto_candidates_by_canon.setdefault(target, []).append((col_str, 3, "synonym"))

    ambiguities: List[Dict[str, Any]] = []

    for canon_field, candidates in auto_candidates_by_canon.items():
        # Se o usuário já definiu explicitamente esse campo canônico, não sobrescreve nem acusa ambiguidade
        if canon_field in canonical_to_source:
            continue

        if len(candidates) == 1:
            col_str, _prio, via = candidates[0]
            source_to_canonical[col_str] = canon_field
            canonical_to_source[canon_field] = col_str
            resolution_source[col_str] = via
        else:
            # Para 'periodo', prioriza correspondência canônica exata caso haja múltiplas colunas temporais
            exact_only = [c for c in candidates if c[1] == 2]
            if canon_field == "periodo" and len(exact_only) == 1:
                col_str, _prio, via = exact_only[0]
                source_to_canonical[col_str] = canon_field
                canonical_to_source[canon_field] = col_str
                resolution_source[col_str] = via
            else:
                candidate_names = [c[0] for c in candidates]
                ambiguities.append({
                    "canonical_field": canon_field,
                    "label": next(
                        (d["label"] for d in CANONICAL_DATA_DICTIONARY if d["field"] == canon_field),
                        canon_field,
                    ),
                    "candidate_columns": candidate_names,
                    "reason": (
                        f"Múltiplas colunas ({', '.join(candidate_names)}) correspondem ao campo canônico "
                        f"'{canon_field}'. Confirme manualmente qual coluna deve ser utilizada."
                    ),
                    "requires_confirmation": True,
                })

    # Fallback temporal apenas se 'periodo' não foi resolvido nem marcado como ambíguo
    periodo_ambiguous = any(a["canonical_field"] == "periodo" for a in ambiguities)
    if "periodo" not in canonical_to_source and not periodo_ambiguous and low_temporal_candidates:
        low_temporal_candidates.sort(key=lambda item: item[1])
        best_rank = low_temporal_candidates[0][1]
        best_cols = [c for c, rank in low_temporal_candidates if rank == best_rank]
        if len(best_cols) == 1:
            col_str = best_cols[0]
            source_to_canonical[col_str] = "periodo"
            canonical_to_source["periodo"] = col_str
            resolution_source[col_str] = "temporal_fallback"
        else:
            ambiguities.append({
                "canonical_field": "periodo",
                "label": "Período de Referência",
                "candidate_columns": best_cols,
                "reason": (
                    f"Múltiplas colunas temporais ({', '.join(best_cols)}) encontradas. "
                    "Confirme qual coluna representa o período de referência."
                ),
                "requires_confirmation": True,
            })

    return {
        "source_to_canonical": source_to_canonical,
        "canonical_to_source": canonical_to_source,
        "normalized_headers": normalized_headers,
        "detected_units": detected_units,
        "resolution_source": resolution_source,
        "ambiguities": ambiguities,
    }


def classify_dataset_role(
    columns: List[str],
    df: Optional[pd.DataFrame] = None,
    filename: str = "",
    resolution: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Classifica o papel analítico da tabela (fatos operacionais, dimensão, previsão, simulação ou validação)."""
    norm_cols = [normalize_header_name(str(c)) for c in columns if str(c).strip()]
    norm_set = set(norm_cols)
    res = resolution or resolve_dataset_columns(columns)
    mapped_canon = set(res.get("canonical_to_source", {}).keys())

    has_ops_metric = bool(
        mapped_canon
        & {
            "receita_bruta",
            "receita_liquida",
            "impostos_devolucoes",
            "custo_fixo",
            "custo_variavel",
            "custo_total",
            "lucro_operacional",
            "despesas_operacionais",
            "energia_kwh",
            "combustivel_litros",
            "consumo_agua_m3",
            "residuos_gerados_kg",
            "residuos_reciclados_kg",
            "residuos_aterro_kg",
            "transporte_tkm",
            "volume_total_entregas_un",
            "devolucoes_logistica_reversa_un",
            "scope1_co2e_tons",
            "scope2_co2e_tons",
            "scope3_co2e_tons",
            "total_gross_emissions_co2e_tons",
        }
    )

    detected_categories: List[str] = []
    if mapped_canon & {"periodo"} or norm_set & {"periodo", "ano", "mes", "ano_mes", "nome_mes"}:
        detected_categories.append("temporal")
    if mapped_canon & {"receita_bruta", "receita_liquida", "impostos_devolucoes", "custo_fixo", "custo_variavel", "custo_total", "lucro_operacional", "despesas_operacionais"}:
        detected_categories.append("financeiro")
    if mapped_canon & {"energia_kwh", "combustivel_litros", "consumo_agua_m3", "residuos_gerados_kg", "residuos_reciclados_kg", "residuos_aterro_kg"}:
        detected_categories.append("ambiental")
    if mapped_canon & {"scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons", "total_gross_emissions_co2e_tons", "creditos_carbono_tco2e"}:
        detected_categories.append("emissoes_gee")
    if mapped_canon & {"devolucoes_logistica_reversa_un", "volume_total_entregas_un", "unidades_vendidas", "quantidade_produzida"}:
        detected_categories.append("operacional")

    # 1. Tabela de previsões (FactPrevisoes)
    if ({"target", "valor_previsto"} <= norm_set) or (
        {"valor_previsto", "limite_inferior_90", "limite_superior_90"} & norm_set
        and {"wape_modelo", "wape_baseline"} & norm_set
    ):
        granularity_notes: List[str] = []
        forecast_audit: Dict[str, Any] = {
            "total_rows": int(len(df)) if df is not None else 0,
            "exact_duplicates_count": 0,
            "repeated_period_target_count": 0,
            "distinct_model_signatures": 0,
            "model_signatures": [],
            "bounds_ordered": None,
            "all_beat_baseline": None,
            "has_scenario_identifier": bool({"modelo", "cenario", "versao", "id_analise", "model_name"} & norm_set),
            "ambiguity_detected": False,
        }
        if df is not None and len(df) > 0:
            p_col = next((c for c in df.columns if normalize_header_name(str(c)) == "periodo"), None)
            t_col = next((c for c in df.columns if normalize_header_name(str(c)) == "target"), None)
            w_col = next((c for c in df.columns if normalize_header_name(str(c)) == "wape_modelo"), None)
            wb_col = next((c for c in df.columns if normalize_header_name(str(c)) == "wape_baseline"), None)
            vp_col = next((c for c in df.columns if normalize_header_name(str(c)) == "valor_previsto"), None)
            li_col = next((c for c in df.columns if normalize_header_name(str(c)) in ("limite_inferior90", "limite_inferior_90")), None)
            ls_col = next((c for c in df.columns if normalize_header_name(str(c)) in ("limite_superior90", "limite_superior_90")), None)

            exact_dups = int(df.duplicated().sum())
            forecast_audit["exact_duplicates_count"] = exact_dups
            if exact_dups > 0:
                granularity_notes.append(
                    f"Existem {exact_dups} registros integralmente idênticos (mesmos valores de previsão, limites e WAPE); "
                    "preservados com alerta de duplicidade sem consolidação silenciosa."
                )

            if p_col and t_col:
                dup_pairs = int(df.duplicated(subset=[p_col, t_col]).sum())
                forecast_audit["repeated_period_target_count"] = dup_pairs
                if dup_pairs > 0:
                    extra_wape = f" em {df[w_col].nunique(dropna=True)} rodada(s)/WAPE_Modelo distinta(s)" if w_col else ""
                    granularity_notes.append(
                        f"Existem {dup_pairs} combinações repetidas de (Periodo, Target){extra_wape}; "
                        "série de previsões preservada sem descarte ou soma ao histórico realizado."
                    )

            if w_col:
                if wb_col:
                    grouped_sigs = df.groupby([w_col, wb_col], dropna=False).size().reset_index(name="rows")
                    sig_list = [
                        {
                            "wape_modelo": round(float(r[w_col]), 6) if pd.notna(r[w_col]) else None,
                            "wape_baseline": round(float(r[wb_col]), 6) if pd.notna(r[wb_col]) else None,
                            "rows": int(r["rows"]),
                        }
                        for _, r in grouped_sigs.iterrows()
                    ]
                    forecast_audit["all_beat_baseline"] = bool(
                        (pd.to_numeric(df[w_col], errors="coerce") < pd.to_numeric(df[wb_col], errors="coerce")).all()
                    )
                else:
                    grouped_sigs = df.groupby([w_col], dropna=False).size().reset_index(name="rows")
                    sig_list = [
                        {
                            "wape_modelo": round(float(r[w_col]), 6) if pd.notna(r[w_col]) else None,
                            "rows": int(r["rows"]),
                        }
                        for _, r in grouped_sigs.iterrows()
                    ]
                forecast_audit["distinct_model_signatures"] = len(sig_list)
                forecast_audit["model_signatures"] = sig_list

            if vp_col and li_col and ls_col:
                s_li = pd.to_numeric(df[li_col], errors="coerce")
                s_vp = pd.to_numeric(df[vp_col], errors="coerce")
                s_ls = pd.to_numeric(df[ls_col], errors="coerce")
                valid_bounds = s_li.notna() & s_vp.notna() & s_ls.notna()
                if valid_bounds.any():
                    forecast_audit["bounds_ordered"] = bool(((s_li[valid_bounds] <= s_vp[valid_bounds]) & (s_vp[valid_bounds] <= s_ls[valid_bounds])).all())

            forecast_audit["ambiguity_detected"] = bool(
                (exact_dups > 0 or forecast_audit["repeated_period_target_count"] > 0)
                and not forecast_audit["has_scenario_identifier"]
            )
            if forecast_audit["ambiguity_detected"]:
                granularity_notes.append(
                    "Ambiguidade de origem detectada: ausência de coluna explícita de Modelo/Cenário/Versão para diferenciar execuções repetidas."
                )

        return {
            "role": "forecast_fact",
            "label": "Tabela de Previsões (Forecast)",
            "suitable_for_financial_esg": False,
            "detected_categories": sorted(set(detected_categories + ["previsoes"])),
            "description": (
                "Tabela de previsões estatísticas (ValorPrevisto / intervalos / WAPE). "
                "Não representa operações efetivamente realizadas e não deve ser somada à receita histórica."
            ),
            "recommended_action": "Selecione a tabela de fatos operacionais (ex.: FactOperacoesMensais.csv) para análises Financeiras & ESG.",
            "granularity_notes": granularity_notes,
            "forecast_audit": forecast_audit,
        }

    # 2. Tabela de simulações (FactSimulacoes)
    if {"id_simulacao", "cenario_nome"} <= norm_set or (
        {"economia_projetada_brl", "emissoes_evitadas_tco2e", "nova_emissao_total_tco2e"} & norm_set
        and not has_ops_metric
    ):
        return {
            "role": "simulation_fact",
            "label": "Tabela de Simulações (Cenários What-If)",
            "suitable_for_financial_esg": False,
            "detected_categories": sorted(set(detected_categories + ["simulacoes"])),
            "description": (
                "Tabela de cenários hipotéticos simulados. "
                "Suas projeções não devem ser incorporadas ao histórico operacional realizado."
            ),
            "recommended_action": "Selecione a tabela de fatos operacionais (ex.: FactOperacoesMensais.csv) para análises Financeiras & ESG.",
            "granularity_notes": [],
        }

    # 3. Tabela dimensional de validação/governança (DimValidacao)
    if ({"id_analise", "status_validacao"} <= norm_set) or (
        {"status_validacao", "total_regras", "regras_aprovadas"} <= norm_set
    ):
        return {
            "role": "validation_dimension",
            "label": "Dimensão de Validação & Governança",
            "suitable_for_financial_esg": False,
            "detected_categories": sorted(set(detected_categories + ["validacao_governanca"])),
            "description": (
                "Tabela de auditoria e governança (status de regras e ressalvas). "
                "Serve para rastreabilidade das análises, não como fonte financeira ou ambiental."
            ),
            "recommended_action": "Selecione a tabela de fatos operacionais (ex.: FactOperacoesMensais.csv) para análises Financeiras & ESG.",
            "granularity_notes": [],
        }

    # 4. Dimensão temporal pura (DimCalendario)
    calendar_tokens = {"periodo", "ano", "mes", "nome_mes", "ano_mes", "trimestre", "semestre", "dia"}
    if not has_ops_metric and (norm_set & {"ano", "nome_mes", "ano_mes"}) and norm_set.issubset(calendar_tokens):
        return {
            "role": "calendar_dimension",
            "label": "Dimensão Temporal (Calendário)",
            "suitable_for_financial_esg": False,
            "detected_categories": sorted(set(detected_categories + ["calendario"])),
            "description": (
                "Dimensão temporal de calendário destinada a enriquecer análises por período (Periodo). "
                "Não contém métricas financeiras ou ambientais para cálculo isolado."
            ),
            "recommended_action": "Relacione com uma tabela de fatos operacionais via Periodo ou selecione FactOperacoesMensais.csv.",
            "granularity_notes": [],
        }

    # 5. Tabela de fatos operacionais
    if has_ops_metric:
        return {
            "role": "operational_fact",
            "label": "Tabela de Fatos Operacionais (Financeiro & ESG)",
            "suitable_for_financial_esg": True,
            "detected_categories": detected_categories or ["operacional"],
            "description": "Tabela principal de operações realizadas elegível para os motores Financeiro, ESG e GHG Protocol.",
            "recommended_action": "Pronta para análise parcial ou completa conforme colunas mapeadas.",
            "granularity_notes": [],
        }

    return {
        "role": "unclassified",
        "label": "Tabela Sem Métricas de Negócio Mapeadas",
        "suitable_for_financial_esg": False,
        "detected_categories": detected_categories,
        "description": "Nenhuma coluna financeira, ambiental ou de emissões reconhecida foi identificada.",
        "recommended_action": "Revise o mapeamento canônico na tela Qualidade & Schema ou selecione uma tabela de fatos.",
        "granularity_notes": [],
    }


def validate_dataset_relationship(
    left_df: pd.DataFrame,
    right_df: pd.DataFrame,
    left_role: str,
    right_role: str,
    left_key: str = "Periodo",
    right_key: str = "Periodo",
) -> Dict[str, Any]:
    """Valida semanticamente e estruturalmente uma relação entre dois datasets antes de qualquer join."""
    l_col = next((c for c in left_df.columns if normalize_header_name(str(c)) == normalize_header_name(left_key)), None)
    r_col = next((c for c in right_df.columns if normalize_header_name(str(c)) == normalize_header_name(right_key)), None)

    if not l_col or not r_col:
        return {
            "valid": False,
            "join_allowed": False,
            "reason": f"Chave de relacionamento ausente ({left_key} -> {right_key}).",
            "cardinality": "invalid",
            "match_rate_pct": 0.0,
        }

    # Regra semântica: nunca misturar previsões, simulações ou validações ao histórico operacional
    allowed_pairs = {
        ("operational_fact", "calendar_dimension"),
        ("calendar_dimension", "operational_fact"),
        ("simulation_fact", "validation_dimension"),
        ("validation_dimension", "simulation_fact"),
    }
    if (left_role, right_role) not in allowed_pairs:
        return {
            "valid": False,
            "join_allowed": False,
            "reason": (
                f"Relacionamento bloqueado por governança semântica: '{left_role}' não deve ser "
                f"unido diretamente com '{right_role}' para evitar mistura de previsões/simulações/validações com histórico realizado."
            ),
            "cardinality": "blocked",
            "match_rate_pct": 0.0,
        }

    l_vals = left_df[l_col].dropna().astype(str).str.strip()
    r_vals = right_df[r_col].dropna().astype(str).str.strip()
    l_unique = bool(l_vals.is_unique)
    r_unique = bool(r_vals.is_unique)

    if l_unique and r_unique:
        cardinality = "1:1"
    elif (not l_unique) and r_unique:
        cardinality = "N:1"
    elif l_unique and (not r_unique):
        cardinality = "1:N"
    else:
        cardinality = "N:M"

    # Join de enriquecimento só é seguro quando o lado direito possui chave única (evita multiplicação de linhas)
    right_is_lookup = r_unique
    matched = int(l_vals.isin(set(r_vals)).sum()) if len(l_vals) > 0 else 0
    match_rate_pct = round((matched / len(l_vals)) * 100.0, 2) if len(l_vals) > 0 else 0.0
    integrity_ok = bool(len(l_vals) > 0 and matched > 0 and right_is_lookup)

    return {
        "valid": integrity_ok,
        "join_allowed": integrity_ok and (left_role == "operational_fact" and right_role == "calendar_dimension"),
        "left_key": l_col,
        "right_key": r_col,
        "cardinality": cardinality,
        "left_unique": l_unique,
        "right_unique": r_unique,
        "left_nulls": int(left_df[l_col].isna().sum()),
        "right_nulls": int(right_df[r_col].isna().sum()),
        "matched_rows": matched,
        "total_left_rows": int(len(l_vals)),
        "match_rate_pct": match_rate_pct,
        "reason": (
            f"Relacionamento íntegro ({cardinality}, {match_rate_pct:.1f}% de cobertura, sem multiplicação de registros)."
            if integrity_ok
            else "Chave direita não é única ou sem interseção de registros; join bloqueado para evitar duplicação."
        ),
    }


def analyze_project_dataset_relationships(project_id: str) -> Dict[str, Any]:
    """Classifica todos os datasets do projeto e valida relacionamentos seguros entre eles."""
    datasets = database.list_datasets(project_id)
    classified: List[Dict[str, Any]] = []
    frames_by_id: Dict[str, pd.DataFrame] = {}

    for ds in datasets:
        ds_id = str(ds["id"])
        cols_raw = ds.get("columns_json") or "[]"
        cols = json.loads(cols_raw) if isinstance(cols_raw, str) else list(cols_raw)
        persisted = database.get_dataset_mapping(ds_id)
        resolution = resolve_dataset_columns(cols, persisted)
        try:
            df = load_dataset_dataframe(ds)
            frames_by_id[ds_id] = df
        except Exception:
            df = None
        role_info = classify_dataset_role(cols, df=df, filename=str(ds.get("filename", "")), resolution=resolution)
        classified.append({
            "dataset_id": ds_id,
            "filename": ds.get("filename"),
            "row_count": ds.get("row_count", 0),
            "role": role_info["role"],
            "label": role_info["label"],
            "suitable_for_financial_esg": role_info["suitable_for_financial_esg"],
            "detected_categories": role_info["detected_categories"],
            "granularity_notes": role_info.get("granularity_notes", []),
            "ambiguities": resolution.get("ambiguities", []),
        })

    relationships: List[Dict[str, Any]] = []
    ops_tables = [c for c in classified if c["role"] == "operational_fact"]
    cal_tables = [c for c in classified if c["role"] == "calendar_dimension"]
    sim_tables = [c for c in classified if c["role"] == "simulation_fact"]
    val_tables = [c for c in classified if c["role"] == "validation_dimension"]

    for op in ops_tables:
        op_df = frames_by_id.get(op["dataset_id"])
        if op_df is None:
            continue
        for cal in cal_tables:
            cal_df = frames_by_id.get(cal["dataset_id"])
            if cal_df is None:
                continue
            rel = validate_dataset_relationship(
                op_df, cal_df, "operational_fact", "calendar_dimension", "Periodo", "Periodo"
            )
            relationships.append({
                "left_dataset_id": op["dataset_id"],
                "left_filename": op["filename"],
                "right_dataset_id": cal["dataset_id"],
                "right_filename": cal["filename"],
                "relationship_type": "FACT_TO_CALENDAR",
                **rel,
            })

    for sim in sim_tables:
        sim_df = frames_by_id.get(sim["dataset_id"])
        if sim_df is None:
            continue
        for val in val_tables:
            val_df = frames_by_id.get(val["dataset_id"])
            if val_df is None:
                continue
            rel = validate_dataset_relationship(
                sim_df, val_df, "simulation_fact", "validation_dimension", "IdSimulacao", "IdAnalise"
            )
            relationships.append({
                "left_dataset_id": sim["dataset_id"],
                "left_filename": sim["filename"],
                "right_dataset_id": val["dataset_id"],
                "right_filename": val["filename"],
                "relationship_type": "SIMULATION_TO_VALIDATION",
                **rel,
            })

    recommended_primary = ops_tables[0] if ops_tables else None
    return {
        "project_id": project_id,
        "datasets": classified,
        "relationships": relationships,
        "recommended_financial_esg_dataset_id": recommended_primary["dataset_id"] if recommended_primary else None,
        "recommended_financial_esg_filename": recommended_primary["filename"] if recommended_primary else None,
    }


# ============================================================================
# Utilitários de Hash, Codificação e Detecção de Delimitador
# ============================================================================

def _estimate_dataset_headroom_mb(file_size_bytes: int, default_mb: float) -> float:
    """Dimensiona a margem mínima de RAM proporcional ao arquivo preservando o teto de 8 GB."""
    file_mb = max(0.0, file_size_bytes / (1024.0 * 1024.0))
    if file_mb <= 1.0:
        return min(default_mb, max(32.0, round(file_mb * 8.0 + 32.0, 2)))
    if file_mb <= 5.0:
        return min(default_mb, max(64.0, round(file_mb * 16.0 + 48.0, 2)))
    return default_mb


def _compute_sha256(file_path: Path) -> str:
    """Calcula hash SHA-256 de arquivo em blocos de 64 KB."""
    sha = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            sha.update(chunk)
    return sha.hexdigest()


def _detect_csv_dialect_and_encoding(file_path: Path) -> Tuple[str, str]:
    """Detecta encoding e delimitador de CSV de forma resiliente."""
    encodings_to_try = ["utf-8", "latin1", "cp1252", "iso-8859-1"]
    sample_bytes = b""
    detected_encoding = "utf-8"

    with open(file_path, "rb") as f:
        sample_bytes = f.read(32768)

    for enc in encodings_to_try:
        try:
            sample_bytes.decode(enc)
            detected_encoding = enc
            break
        except UnicodeDecodeError:
            continue

    text_sample = sample_bytes.decode(detected_encoding, errors="ignore")

    # Identificação do delimitador via Sniffer ou contagem de frequência
    delimiter = ","
    try:
        sniffer = csv.Sniffer()
        dialect = sniffer.sniff(text_sample, delimiters=[",", ";", "\t", "|"])
        delimiter = dialect.delimiter
    except Exception:
        # Fallback determinístico por contagem
        counts = {
            ";": text_sample.count(";"),
            ",": text_sample.count(","),
            "\t": text_sample.count("\t"),
            "|": text_sample.count("|"),
        }
        best = max(counts, key=counts.get)  # type: ignore
        if counts[best] > 0:
            delimiter = best

    return detected_encoding, delimiter


# ============================================================================
# Ingestão e Carga Segura de Datasets
# ============================================================================

def ingest_dataset_file(
    project_id: str,
    file_path: Union[str, Path],
    filename: str,
    actor: str = "system",
    *,
    allow_duplicate: bool = False,
    batch_id: Optional[str] = None,
    import_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Realiza a ingestão controlada de arquivos CSV ou Excel (.xlsx) no projeto.

    Verificações realizadas:
    - Sanitização do nome, validação de extensão (.csv, .xlsx), assinatura e integridade estrutural.
    - Verificação de teto de memória (<= 8 GB) via memory_guard.
    - Detecção de duplicidade por hash SHA-256 dentro do projeto (evitando sobrescrita silenciosa).
    - Leitura em chunks (chunksize=10000) caso > 5MB para assegurar teto <= 8 GB de RAM.
    - Varredura de PII (mascarando na visualização e registrando em pii_detected_json).
    - Detecção de tentativas de Prompt Injection em observações/textos.
    - Armazenamento local seguro sob `DATA_DIR / project_id / filename`.
    - Registro atômico em datasets, data_transformations e audit_logs.
    - NUNCA descarta silenciosamente registros com anomalias.
    """
    src_path = Path(file_path).resolve()
    if not src_path.exists():
        raise FileValidationError(
            f"Arquivo de origem não encontrado: '{file_path}'.",
            error_code="FILE_NOT_FOUND",
            guidance="Selecione o arquivo novamente e tente enviar.",
        )

    clean_filename = sanitize_upload_filename(filename)
    ext = validate_uploaded_file_integrity(src_path, clean_filename)
    file_size_bytes = src_path.stat().st_size

    memory_guard.assert_memory_headroom(
        required_mb=_estimate_dataset_headroom_mb(file_size_bytes, 128.0)
    )

    file_hash = _compute_sha256(src_path)
    resolved_import_id = import_id or f"imp_{uuid4().hex[:12]}"

    existing_before = database.find_dataset_by_hash(project_id, file_hash)
    if not allow_duplicate and existing_before is not None:
        database.log_audit(
            actor=actor,
            action="DATASET_DUPLICATE_BLOCKED",
            resource_type="dataset",
            resource_id=existing_before["id"],
            project_id=project_id,
            details={
                "filename": clean_filename,
                "sha256": file_hash,
                "existing_dataset_id": existing_before["id"],
                "existing_filename": existing_before["filename"],
                "batch_id": batch_id,
                "import_id": resolved_import_id,
            },
        )
        raise DuplicateDatasetError(
            f"O arquivo '{clean_filename}' possui conteúdo idêntico (SHA-256) ao dataset '{existing_before['filename']}' já registrado neste projeto.",
            existing_dataset={
                "id": existing_before["id"],
                "filename": existing_before["filename"],
                "file_hash": existing_before["file_hash"],
                "row_count": existing_before.get("row_count", 0),
                "column_count": existing_before.get("column_count", 0),
                "created_at": existing_before.get("created_at", ""),
            },
            file_hash=file_hash,
            guidance="Use o dataset existente ou confirme explicitamente a reimportação caso queira manter uma cópia separada.",
        )

    # Alocação do diretório de destino sob DATA_DIR / project_id
    project_dir = config.DATA_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    original_path = Path(clean_filename)
    storage_name = clean_filename
    while True:
        dest_path = security.safe_resolve_path(project_dir, storage_name)
        try:
            with dest_path.open("xb"):
                pass
            break
        except FileExistsError:
            storage_name = f"{original_path.stem}_{uuid4().hex}{original_path.suffix}"

    try:
        if src_path != dest_path:
            shutil.copy2(src_path, dest_path)
    except OSError:
        dest_path.unlink(missing_ok=True)
        raise

    # Leitura e validação da estrutura de dados
    columns: List[str] = []
    row_count: int = 0
    pii_findings: List[Dict[str, Any]] = []
    injection_findings: List[str] = []

    try:
        if ext == ".csv":
            encoding, delimiter = _detect_csv_dialect_and_encoding(dest_path)
            # Para arquivos > 5MB, utiliza leitura em chunks
            if file_size_bytes > 5 * 1024 * 1024:
                chunks = pd.read_csv(
                    dest_path,
                    sep=delimiter,
                    encoding=encoding,
                    chunksize=config.CSV_CHUNK_SIZE,
                    dtype=str,
                )
                for chunk in chunks:
                    if not columns:
                        columns = [str(c).strip() for c in chunk.columns]
                    row_count += len(chunk)
                    # Amostra de inspeção de segurança para cada chunk
                    for col in chunk.columns:
                        sample_vals = chunk[col].dropna().head(20).astype(str).tolist()
                        for val in sample_vals:
                            pii_res = security.detect_pii(val)
                            if pii_res:
                                pii_findings.extend(pii_res)
                            inj_res = security.detect_prompt_injection(val)
                            if inj_res:
                                injection_findings.extend(inj_res)
            else:
                df = pd.read_csv(dest_path, sep=delimiter, encoding=encoding, dtype=str)
                columns = [str(c).strip() for c in df.columns]
                row_count = len(df)
                # Inspeção de texto para PII e Injeções
                for col in df.columns:
                    sample_vals = df[col].dropna().astype(str).tolist()
                    for val in sample_vals:
                        pii_res = security.detect_pii(val)
                        if pii_res:
                            pii_findings.extend(pii_res)
                        inj_res = security.detect_prompt_injection(val)
                        if inj_res:
                            injection_findings.extend(inj_res)
        else:
            # Planilhas Excel (.xlsx)
            try:
                df = pd.read_excel(dest_path, engine="openpyxl", dtype=str)
            except Exception as e:
                raise FileValidationError(
                    f"Planilha Excel corrompida ou ilegível: {e}",
                    error_code="CORRUPTED_XLSX",
                    guidance="Verifique se a planilha .xlsx não está danificada ou protegida por senha.",
                ) from e

            columns = [str(c).strip() for c in df.columns]
            row_count = len(df)
            for col in df.columns:
                sample_vals = df[col].dropna().astype(str).tolist()
                for val in sample_vals:
                    pii_res = security.detect_pii(val)
                    if pii_res:
                        pii_findings.extend(pii_res)
                    inj_res = security.detect_prompt_injection(val)
                    if inj_res:
                        injection_findings.extend(inj_res)

        if len(columns) == 0 or row_count == 0:
            if dest_path.exists():
                try:
                    dest_path.unlink()
                except Exception:
                    pass
            raise FileValidationError(
                f"O arquivo '{clean_filename}' não contém linhas de dados válidas.",
                error_code="NO_DATA_ROWS",
                guidance="Adicione ao menos uma linha de dados após o cabeçalho e tente novamente.",
            )

    except Exception as e:
        # Se ocorreu erro de parsing ou validação, descarta arquivo e propaga exceção limpa
        if dest_path.exists():
            try:
                dest_path.unlink()
            except Exception:
                pass
        if isinstance(e, (ValueError, MemoryError)):
            raise
        raise FileValidationError(
            f"Falha na leitura do arquivo '{clean_filename}': {e}",
            error_code="PARSE_ERROR",
            guidance="Confira o encoding, delimitador e integridade das colunas do arquivo.",
        ) from e

    # Deduplicação de PII encontrada para registro conciso
    unique_pii: List[Dict[str, Any]] = []
    seen_pii = set()
    for item in pii_findings:
        key = (item["type"], item["value"])
        if key not in seen_pii:
            seen_pii.add(key)
            unique_pii.append({
                "type": item["type"],
                "masked_value": security.mask_pii_text(item["value"]),
            })

    unique_injections = list(set(injection_findings))

    lineage = {
        "import_id": resolved_import_id,
        "batch_id": batch_id,
        "duplicate_override": bool(allow_duplicate and existing_before is not None),
        "original_filename": filename,
        "size_bytes": file_size_bytes,
        "extension": ext,
        "ingested_by": actor,
        "prompt_injections_detected": unique_injections,
        "prompt_injection_flag": len(unique_injections) > 0,
    }

    # Persistência no SQLite (com checagem atômica anti-duplicidade quando allow_duplicate=False)
    try:
        dataset_record = database.create_dataset(
            project_id=project_id,
            filename=clean_filename,
            file_hash=file_hash,
            row_count=row_count,
            column_count=len(columns),
            columns=columns,
            storage_path=str(dest_path),
            pii_detected=unique_pii,
            lineage=lineage,
            reject_duplicate_hash=(not allow_duplicate),
        )
    except FileExistsError as exc:
        dest_path.unlink(missing_ok=True)
        existing_race = getattr(exc, "existing_dataset", None) or database.find_dataset_by_hash(project_id, file_hash) or {}
        database.log_audit(
            actor=actor,
            action="DATASET_DUPLICATE_BLOCKED",
            resource_type="dataset",
            resource_id=existing_race.get("id"),
            project_id=project_id,
            details={
                "filename": clean_filename,
                "sha256": file_hash,
                "existing_dataset_id": existing_race.get("id"),
                "existing_filename": existing_race.get("filename"),
                "batch_id": batch_id,
                "import_id": resolved_import_id,
            },
        )
        raise DuplicateDatasetError(
            f"O arquivo '{clean_filename}' possui conteúdo idêntico (SHA-256) ao dataset '{existing_race.get('filename', clean_filename)}' já registrado neste projeto.",
            existing_dataset={
                "id": existing_race.get("id"),
                "filename": existing_race.get("filename"),
                "file_hash": existing_race.get("file_hash", file_hash),
                "row_count": existing_race.get("row_count", 0),
                "column_count": existing_race.get("column_count", 0),
                "created_at": existing_race.get("created_at", ""),
            },
            file_hash=file_hash,
            guidance="Use o dataset existente ou confirme explicitamente a reimportação caso queira manter uma cópia separada.",
        ) from exc

    database.log_transformation(
        project_id=project_id,
        dataset_id=dataset_record["id"],
        step_name="INGESTION",
        description=f"Ingestão do dataset '{clean_filename}' com {row_count} linhas e {len(columns)} colunas.",
        affected_rows=row_count,
        metadata={
            "file_hash": file_hash,
            "import_id": resolved_import_id,
            "batch_id": batch_id,
            "pii_count": len(unique_pii),
            "injection_count": len(unique_injections),
        },
    )

    database.log_audit(
        actor=actor,
        action="DATASET_INGESTION_COMPLETED",
        resource_type="dataset",
        resource_id=dataset_record["id"],
        project_id=project_id,
        details={
            "filename": clean_filename,
            "rows": row_count,
            "columns": len(columns),
            "sha256": file_hash,
            "import_id": resolved_import_id,
            "batch_id": batch_id,
            "duplicate_override": lineage["duplicate_override"],
            "pii_detected": len(unique_pii) > 0,
        },
    )

    return dataset_record


def load_dataset_dataframe(dataset_record: Union[Dict[str, Any], str]) -> pd.DataFrame:
    """Carrega o DataFrame completo do dataset a partir do banco de dados ou registro dict.

    Implementa leitura em chunks com concatenação de memória eficiente para arquivos grandes.
    """
    if isinstance(dataset_record, str):
        record = database.get_dataset(dataset_record)
        if not record:
            raise ValueError(f"Dataset com ID '{dataset_record}' não encontrado no sistema.")
    else:
        record = dataset_record

    storage_path = Path(record["storage_path"]).resolve()
    if not storage_path.exists():
        raise FileNotFoundError(f"Arquivo do dataset não localizado no disco: '{storage_path}'.")

    ext = storage_path.suffix.lower()
    file_size = storage_path.stat().st_size
    memory_guard.assert_memory_headroom(
        required_mb=_estimate_dataset_headroom_mb(file_size, 256.0)
    )

    if ext == ".csv":
        encoding, delimiter = _detect_csv_dialect_and_encoding(storage_path)
        if file_size > 10 * 1024 * 1024:
            chunks = []
            for ch in pd.read_csv(storage_path, sep=delimiter, encoding=encoding, chunksize=config.CSV_CHUNK_SIZE):
                chunks.append(ch)
            df = pd.concat(chunks, ignore_index=True)
        else:
            df = pd.read_csv(storage_path, sep=delimiter, encoding=encoding)
    elif ext == ".xlsx":
        df = pd.read_excel(storage_path, engine="openpyxl")
    else:
        raise ValueError(f"Formato não suportado para carga: '{ext}'.")

    return df


def get_dataset_sample(
    dataset_id: str,
    limit: int = 50,
    mask_pii: bool = True,
) -> Dict[str, Any]:
    """Retorna amostra inicial das linhas do dataset, com mascaramento LGPD de PII opcional."""
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    df = load_dataset_dataframe(record)
    sample_df = df.head(limit).copy()

    if mask_pii and config.MASK_PII:
        sample_df = security.mask_pii_dataframe(sample_df)

    # Substituição de NaN e tipos especiais para serialização JSON confiável
    sample_df = sample_df.replace({np.nan: None})
    records = sample_df.to_dict(orient="records")

    return {
        "dataset_id": dataset_id,
        "filename": record["filename"],
        "total_rows": record["row_count"],
        "sample_limit": limit,
        "columns": [str(c) for c in df.columns],
        "rows": records,
        "pii_masked": mask_pii and config.MASK_PII,
    }


# ============================================================================
# Perfilamento e Auditoria de Qualidade de Dados (Data Quality Profiling)
# ============================================================================

def _parse_single_float(val: Any) -> float:
    """Converte valor individual para float respeitando formatos US/ISO e BR sem corromper decimais."""
    if val is None:
        return np.nan
    try:
        if pd.isna(val):
            return np.nan
    except Exception:
        pass
    if isinstance(val, bool):
        return np.nan
    if isinstance(val, (int, float, np.integer, np.floating)):
        fval = float(val)
        return fval if np.isfinite(fval) else np.nan

    text = str(val).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "n/a", "-"}:
        return np.nan
    text = text.replace(" ", "").replace("R$", "")
    if not text:
        return np.nan

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if text.count(",") == 1:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")

    try:
        fval = float(text)
        return fval if np.isfinite(fval) else np.nan
    except ValueError:
        return np.nan


def _to_float_series(series: pd.Series) -> pd.Series:
    """Converte série para numérico float com coerção resiliente preservando nulos e zeros reais."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce").astype(float)
    return series.map(_parse_single_float).astype(float)


def profile_dataset_quality(
    project_id: str,
    dataset_id: str,
    actor: str = "system",
) -> Dict[str, Any]:
    """Inspeciona detalhadamente a qualidade e consistência técnica e física do dataset."""
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    df = load_dataset_dataframe(record)
    total_rows = len(df)
    total_cols = len(df.columns)
    total_cells = total_rows * total_cols

    # 1. Estrutura de colunas e completude
    column_profiles: Dict[str, Any] = {}
    total_nulls = 0

    for col in df.columns:
        series = df[col]
        null_count = int(series.isnull().sum())
        total_nulls += null_count
        null_pct = round((null_count / total_rows * 100.0) if total_rows > 0 else 0.0, 2)
        unique_count = int(series.nunique(dropna=True))
        dtype_str = str(series.dtype)

        column_profiles[str(col)] = {
            "dtype": dtype_str,
            "null_count": null_count,
            "null_pct": null_pct,
            "unique_count": unique_count,
        }

    completeness_pct = round(
        (100.0 * (1.0 - (total_nulls / total_cells))) if total_cells > 0 else 100.0,
        2,
    )

    # 2. Duplicidades e resolução canônica inteligente
    exact_duplicates_count = int(df.duplicated().sum())

    mapping = database.get_dataset_mapping(dataset_id)
    col_names = [str(c).strip() for c in df.columns]
    col_resolution = resolve_dataset_columns(col_names, mapping)
    canon_to_src = col_resolution["canonical_to_source"]
    role_info = classify_dataset_role(
        col_names,
        df=df,
        filename=str(record.get("filename", "")),
        resolution=col_resolution,
    )

    period_col: Optional[str] = canon_to_src.get("periodo")
    if not period_col:
        for col in df.columns:
            canonical_name = mapping.get(str(col), normalize_header_name(str(col)))
            if canonical_name in ("periodo", "date", "data", "mes", "ano_mes"):
                period_col = str(col)
                break

    duplicate_periods_count = 0
    temporal_gaps: List[str] = []
    invalid_dates_count = 0

    if period_col and period_col in df.columns:
        duplicate_periods_count = int(df.duplicated(subset=[period_col]).sum())
        try:
            parsed_dates = pd.to_datetime(df[period_col], errors="coerce", format="mixed", dayfirst=True)
            invalid_dates_count = int(parsed_dates.isnull().sum())
            valid_dates = parsed_dates.dropna().sort_values()
            if len(valid_dates) > 1:
                month_periods = valid_dates.dt.to_period("M").drop_duplicates().sort_values()
                all_expected = pd.period_range(start=month_periods.iloc[0], end=month_periods.iloc[-1], freq="M")
                missing_months = set(all_expected) - set(month_periods)
                temporal_gaps = [str(m) for m in sorted(missing_months)]
        except Exception as e:
            logger.debug("Falha na análise de série temporal: %s", e)

    # 3. Inconsistências de domínio e física
    inconsistencies: List[Dict[str, Any]] = []

    def _find_col(target_canon: str) -> Optional[str]:
        mapped = canon_to_src.get(target_canon)
        if mapped and mapped in df.columns:
            return mapped
        for c in df.columns:
            if str(c).strip() == mapped:
                return str(c)
        return None

    col_rec_bruta = _find_col("receita_bruta")
    col_rec_liq = _find_col("receita_liquida")
    col_energia = _find_col("energia_kwh")
    col_comb = _find_col("combustivel_litros")
    col_res_ger = _find_col("residuos_gerados_kg")
    col_res_rec = _find_col("residuos_reciclados_kg")
    col_res_aterro = _find_col("residuos_aterro_kg")

    if col_rec_bruta:
        s_rec = _to_float_series(df[col_rec_bruta])
        neg_rec = df[s_rec < 0]
        if len(neg_rec) > 0:
            inconsistencies.append({
                "type": "RECEITA_NEGATIVA",
                "column": col_rec_bruta,
                "count": len(neg_rec),
                "description": f"{len(neg_rec)} linha(s) possuem receita bruta negativa.",
                "affected_indices": neg_rec.index.tolist()[:10],
            })
    elif col_rec_liq:
        s_rec_l = _to_float_series(df[col_rec_liq])
        neg_rec_l = df[s_rec_l < 0]
        if len(neg_rec_l) > 0:
            inconsistencies.append({
                "type": "RECEITA_NEGATIVA",
                "column": col_rec_liq,
                "count": len(neg_rec_l),
                "description": f"{len(neg_rec_l)} linha(s) possuem receita líquida negativa.",
                "affected_indices": neg_rec_l.index.tolist()[:10],
            })

    for phys_col, phys_name in [
        (col_energia, "energia_kwh"),
        (col_comb, "combustivel_litros"),
        (col_res_ger, "residuos_gerados_kg"),
        (col_res_rec, "residuos_reciclados_kg"),
        (col_res_aterro, "residuos_aterro_kg"),
    ]:
        if phys_col:
            s_phys = _to_float_series(df[phys_col])
            neg_phys = df[s_phys < 0]
            if len(neg_phys) > 0:
                inconsistencies.append({
                    "type": "GRANDEZA_FISICA_NEGATIVA",
                    "column": phys_col,
                    "count": len(neg_phys),
                    "description": f"{len(neg_phys)} linha(s) com valor negativo em grandeza física '{phys_name}'.",
                    "affected_indices": neg_phys.index.tolist()[:10],
                })

    if col_res_ger and col_res_rec:
        s_ger = _to_float_series(df[col_res_ger])
        s_recic = _to_float_series(df[col_res_rec])
        mask_conserv = (s_recic > (s_ger + 1e-4)) & s_ger.notnull() & s_recic.notnull()
        violating = df[mask_conserv]
        if len(violating) > 0:
            inconsistencies.append({
                "type": "VIOLACAO_CONSERVACAO_RESIDUOS",
                "column": f"{col_res_rec} > {col_res_ger}",
                "count": len(violating),
                "description": (
                    f"{len(violating)} linha(s) violam conservação física de massa "
                    "(resíduos reciclados excedem resíduos gerados)."
                ),
                "affected_indices": violating.index.tolist()[:10],
            })

    if col_res_ger and col_res_rec and col_res_aterro:
        s_ger = _to_float_series(df[col_res_ger])
        s_recic = _to_float_series(df[col_res_rec])
        s_aterro = _to_float_series(df[col_res_aterro])
        mask_sum = (
            s_ger.notnull()
            & s_recic.notnull()
            & s_aterro.notnull()
            & ((s_recic + s_aterro - s_ger).abs() > 0.05)
        )
        viol_sum = df[mask_sum]
        if len(viol_sum) > 0:
            inconsistencies.append({
                "type": "DIVERGENCIA_BALANCO_RESIDUOS",
                "column": f"{col_res_rec} + {col_res_aterro} != {col_res_ger}",
                "count": len(viol_sum),
                "description": (
                    f"{len(viol_sum)} linha(s) apresentam soma (reciclados + aterro) diferente de resíduos gerados."
                ),
                "affected_indices": viol_sum.index.tolist()[:10],
            })

    inconsistency_count = sum(item["count"] for item in inconsistencies) + invalid_dates_count

    # 4. Detecção de Outliers (IQR Robusto: 1.5 * IQR)
    outliers_by_col: Dict[str, int] = {}
    total_suspect_cells = 0

    for col in df.columns:
        s_num = _to_float_series(df[col]).dropna()
        if len(s_num) >= 8:
            q1 = s_num.quantile(0.25)
            q3 = s_num.quantile(0.75)
            iqr = q3 - q1
            if iqr > 0:
                lower_bound = q1 - 1.5 * iqr
                upper_bound = q3 + 1.5 * iqr
                outliers = s_num[(s_num < lower_bound) | (s_num > upper_bound)]
                c_out = len(outliers)
                if c_out > 0:
                    outliers_by_col[str(col)] = c_out
                    total_suspect_cells += c_out

    # 5. Cálculo do Score Geral de Qualidade (0 a 100)
    score = 100.0
    null_penalty = min(30.0, (100.0 - completeness_pct) * 1.5)
    score -= null_penalty
    inconsistency_penalty = min(40.0, inconsistency_count * 10.0)
    score -= inconsistency_penalty
    if total_rows > 0 and exact_duplicates_count > 0:
        dup_penalty = min(15.0, (exact_duplicates_count / total_rows) * 50.0)
        score -= dup_penalty
    if temporal_gaps and role_info["role"] == "operational_fact":
        score -= min(10.0, len(temporal_gaps) * 2.0)

    overall_quality_score = max(0.0, min(100.0, round(score, 1)))

    dictionary_assessment = build_dataset_dictionary_assessment(dataset_id, df=df)

    summary = {
        "overall_quality_score": overall_quality_score,
        "completeness_pct": completeness_pct,
        "total_rows": total_rows,
        "total_columns": total_cols,
        "exact_duplicates_count": exact_duplicates_count,
        "duplicate_periods_count": duplicate_periods_count,
        "temporal_gaps_months": temporal_gaps,
        "invalid_dates_count": invalid_dates_count,
        "inconsistencies": inconsistencies,
        "outliers_by_column": outliers_by_col,
        "column_profiles": column_profiles,
        "auto_detected_mappings": col_resolution["source_to_canonical"],
        "ambiguities": col_resolution["ambiguities"],
        "table_role": role_info,
        "dictionary_readiness": dictionary_assessment.get("readiness", {}),
        "indicator_readiness": dictionary_assessment.get("indicator_readiness", []),
        "rules_evaluated": [
            "REG-QUAL-01: Completude Mínima (>= 80% APROVADO, >= 90% PLENO)",
            "REG-QUAL-02: Duplicidade Crítica (<= 5% tolerável)",
            "REG-FIN-01: Receita Bruta Não Negativa",
            "REG-FIN-02: Grandezas Físicas Positivas",
            "REG-ESG-01: Conservação Física de Massa de Resíduos",
        ],
    }

    # Persistência do relatório de qualidade
    saved_report = database.save_quality_report(
        project_id=project_id,
        dataset_id=dataset_id,
        completeness_pct=completeness_pct,
        duplicate_count=exact_duplicates_count,
        inconsistency_count=inconsistency_count,
        suspect_count=total_suspect_cells,
        summary=summary,
    )

    database.log_transformation(
        project_id=project_id,
        dataset_id=dataset_id,
        step_name="QUALITY_PROFILING",
        description=f"Perfilamento de qualidade concluído com score {overall_quality_score}/100.",
        affected_rows=total_rows,
        metadata={
            "report_id": saved_report["id"],
            "score": overall_quality_score,
            "completeness_pct": completeness_pct,
            "inconsistency_count": inconsistency_count,
            "table_role": role_info["role"],
        },
    )

    database.log_audit(
        actor=actor,
        action="QUALITY_PROFILING_COMPLETED",
        resource_type="quality_report",
        resource_id=saved_report["id"],
        project_id=project_id,
        details={
            "score": overall_quality_score,
            "completeness_pct": completeness_pct,
            "inconsistencies": len(inconsistencies),
            "duplicates": exact_duplicates_count,
            "table_role": role_info["role"],
        },
    )

    return saved_report


# ============================================================================
# Mapeamento Canônico de Colunas
# ============================================================================

def save_column_mapping(
    project_id: str,
    dataset_id: str,
    mappings: Dict[str, str],
    actor: str = "system",
) -> Dict[str, Any]:
    """Salva a associação entre colunas reais do arquivo e conceitos canônicos do EcoBI."""
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    if record["project_id"] != project_id:
        raise ValueError(f"O dataset '{dataset_id}' não pertence ao projeto '{project_id}'.")

    valid_canonicals = set(CANONICAL_COLUMNS_SPEC.keys())
    for col_orig, target_canon in mappings.items():
        if target_canon not in valid_canonicals:
            raise ValueError(
                f"Conceito canônico inválido: '{target_canon}'. Válidos: {sorted(valid_canonicals)}"
            )

    saved = database.save_dataset_mapping(
        dataset_id=dataset_id,
        project_id=project_id,
        mapping=mappings,
    )

    database.log_transformation(
        project_id=project_id,
        dataset_id=dataset_id,
        step_name="COLUMN_MAPPING_SAVED",
        description=f"Mapeamento de {len(mappings)} coluna(s) para o schema canônico salvo com sucesso.",
        affected_rows=record["row_count"],
        metadata={"mappings": mappings},
    )

    database.log_audit(
        actor=actor,
        action="COLUMN_MAPPING_SAVED",
        resource_type="dataset_mapping",
        resource_id=dataset_id,
        project_id=project_id,
        details={"mappings": mappings},
    )

    return saved


def build_dataset_dictionary_assessment(
    dataset_id: str,
    df: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """Avalia a compatibilidade do dataset com o dicionário canônico, indicadores e 6 módulos."""
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    frame = df if df is not None else load_dataset_dataframe(record)
    persisted_mapping = database.get_dataset_mapping(dataset_id)
    raw_cols = [str(c).strip() for c in frame.columns]
    col_resolution = resolve_dataset_columns(raw_cols, persisted_mapping)
    canonical_to_source = col_resolution["canonical_to_source"]
    detected_units = col_resolution["detected_units"]
    resolution_source = col_resolution["resolution_source"]
    ambiguities = col_resolution["ambiguities"]

    role_info = classify_dataset_role(
        raw_cols,
        df=frame,
        filename=str(record.get("filename", "")),
        resolution=col_resolution,
    )

    # Mapeamento auxiliar case/strip para acesso seguro às colunas do DataFrame
    frame_col_lookup = {str(c).strip(): c for c in frame.columns}

    total_rows = len(frame)
    fields: List[Dict[str, Any]] = []
    field_status_map: Dict[str, str] = {}

    for spec in CANONICAL_DATA_DICTIONARY:
        canon = spec["field"]
        mapped_col = canonical_to_source.get(canon)
        detected_type = "ausente"
        null_pct = 100.0
        status = "AUSENTE"

        actual_col_key = frame_col_lookup.get(mapped_col) if mapped_col else None
        if actual_col_key is not None and actual_col_key in frame.columns:
            series = frame[actual_col_key]
            null_count = int(series.isna().sum())
            null_pct = round((null_count / total_rows) * 100.0, 2) if total_rows > 0 else 100.0

            if spec["expected_type"] == "numeric":
                num_vals = _to_float_series(series)
                valid_num = int(num_vals.notna().sum())
                non_null = max(1, total_rows - null_count)
                if valid_num == 0 and (total_rows - null_count) > 0:
                    detected_type = "string"
                    status = "TIPO_INCOMPATIVEL"
                elif valid_num < non_null * 0.8:
                    detected_type = "numeric_parcial"
                    status = "INCOMPLETO"
                else:
                    detected_type = "numeric"
                    status = "INCOMPLETO" if null_pct > 20.0 else "OK"
            elif spec["expected_type"] == "date/string":
                detected_type = "date/string"
                status = "INCOMPLETO" if null_pct > 20.0 else "OK"
            else:
                detected_type = "string"
                status = "INCOMPLETO" if null_pct > 50.0 else "OK"

        field_status_map[canon] = status
        fields.append({
            "expected_field": canon,
            "canonical_alias_en": spec.get("canonical_alias_en", canon),
            "label": spec["label"],
            "domain": spec["domain"],
            "mapped_column": mapped_col,
            "detected_unit": detected_units.get(mapped_col) if mapped_col else None,
            "resolution_source": resolution_source.get(mapped_col) if mapped_col else None,
            "expected_type": spec["expected_type"],
            "detected_type": detected_type,
            "unit": spec["unit"],
            "required_for": spec["required_for"],
            "null_pct": null_pct,
            "status": status,
            "description": spec["description"],
        })

    def _is_present(canon_name: str) -> bool:
        return field_status_map.get(canon_name) in ("OK", "INCOMPLETO")

    is_operational = role_info["role"] == "operational_fact"

    has_gross_rev = _is_present("receita_bruta")
    has_net_rev = _is_present("receita_liquida") or has_gross_rev
    has_costs = any(_is_present(c) for c in ("custo_fixo", "custo_variavel", "custo_total", "despesas_operacionais"))
    has_profit = _is_present("lucro_operacional") or (has_net_rev and has_costs)

    fin_has_any = is_operational and (has_gross_rev or _is_present("receita_liquida") or has_costs or _is_present("lucro_operacional"))

    has_energy = _is_present("energia_kwh")
    has_fuel = _is_present("combustivel_litros")
    has_water = _is_present("consumo_agua_m3")
    has_waste = any(_is_present(c) for c in ("residuos_gerados_kg", "residuos_reciclados_kg", "residuos_aterro_kg"))
    has_logistics = _is_present("devolucoes_logistica_reversa_un") or _is_present("volume_total_entregas_un")
    has_production = _is_present("quantidade_produzida")

    has_reported_ghg = any(
        _is_present(c)
        for c in ("scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons", "total_gross_emissions_co2e_tons")
    )
    has_activity_ghg = has_fuel or has_energy or _is_present("transporte_tkm") or _is_present("volume_total_entregas_un")
    has_any_ghg = is_operational and (has_reported_ghg or has_activity_ghg)

    esg_has_any = is_operational and (
        has_energy or has_fuel or has_water or has_waste or has_logistics or _is_present("transporte_tkm") or has_reported_ghg
    )

    # Prontidão granular por indicador
    if has_reported_ghg:
        ghg_sit = "Pronto, sujeito à validação"
        ghg_code = "ready_with_validation"
        ghg_detail = "Emissões informadas no dataset; sujeitas à conferência de soma de escopos e fatores."
    elif has_activity_ghg:
        ghg_sit = "Pronto"
        ghg_code = "ready"
        ghg_detail = "Calculável por atividades e fatores de emissão cadastrados."
    else:
        ghg_sit = "Indisponível"
        ghg_code = "unavailable"
        ghg_detail = "Nenhuma coluna de emissões ou atividade GEE identificada."

    indicator_readiness = [
        {"indicator": "Receita bruta", "status": "Pronto" if has_gross_rev else "Indisponível", "status_code": "ready" if has_gross_rev else "unavailable", "source_columns": [canonical_to_source["receita_bruta"]] if has_gross_rev else []},
        {"indicator": "Receita líquida", "status": "Pronto" if has_net_rev else "Indisponível", "status_code": "ready" if has_net_rev else "unavailable", "source_columns": [c for c in (canonical_to_source.get("receita_liquida"), canonical_to_source.get("receita_bruta"), canonical_to_source.get("impostos_devolucoes")) if c]},
        {"indicator": "Custos", "status": "Pronto" if has_costs else "Indisponível", "status_code": "ready" if has_costs else "unavailable", "source_columns": [canonical_to_source[c] for c in ("custo_fixo", "custo_variavel", "custo_total", "despesas_operacionais") if _is_present(c)]},
        {"indicator": "Lucro operacional", "status": "Pronto" if has_profit else "Indisponível", "status_code": "ready" if has_profit else "unavailable", "source_columns": [c for c in (canonical_to_source.get("lucro_operacional"), canonical_to_source.get("receita_liquida"), canonical_to_source.get("custo_total")) if c] if has_profit else []},
        {"indicator": "Energia", "status": "Pronto" if has_energy else "Indisponível", "status_code": "ready" if has_energy else "unavailable", "source_columns": [canonical_to_source["energia_kwh"]] if has_energy else []},
        {"indicator": "Combustível", "status": "Pronto" if has_fuel else "Indisponível", "status_code": "ready" if has_fuel else "unavailable", "source_columns": [canonical_to_source["combustivel_litros"]] if has_fuel else []},
        {"indicator": "Resíduos", "status": "Pronto" if has_waste else "Indisponível", "status_code": "ready" if has_waste else "unavailable", "source_columns": [canonical_to_source[c] for c in ("residuos_gerados_kg", "residuos_reciclados_kg", "residuos_aterro_kg") if _is_present(c)]},
        {"indicator": "Emissões GEE", "status": ghg_sit, "status_code": ghg_code, "detail": ghg_detail, "source_columns": [canonical_to_source[c] for c in ("scope1_co2e_tons", "scope2_co2e_tons", "scope3_co2e_tons", "total_gross_emissions_co2e_tons", "combustivel_litros", "energia_kwh") if _is_present(c)]},
        {"indicator": "Consumo de água", "status": "Pronto" if has_water else "Indisponível", "status_code": "ready" if has_water else "unavailable", "source_columns": [canonical_to_source["consumo_agua_m3"]] if has_water else [], "missing_columns": [] if has_water else ["consumo_agua_m3"]},
        {"indicator": "Produção total", "status": "Pronto" if has_production else "Indisponível", "status_code": "ready" if has_production else "unavailable", "source_columns": [canonical_to_source["quantidade_produzida"]] if has_production else [], "missing_columns": [] if has_production else ["quantidade_produzida"]},
    ]

    fin_missing = [
        c for c in ("periodo", "receita_bruta", "custo_fixo", "custo_variavel")
        if field_status_map.get(c) not in ("OK", "INCOMPLETO")
    ]
    esg_missing = [
        c for c in ("energia_kwh", "combustivel_litros", "residuos_gerados_kg", "consumo_agua_m3")
        if field_status_map.get(c) not in ("OK", "INCOMPLETO")
    ]

    pred_numeric_cols = [
        f["expected_field"]
        for f in fields
        if f["expected_type"] == "numeric" and f["status"] in ("OK", "INCOMPLETO")
    ]
    pred_ready = is_operational and total_rows >= 12 and len(pred_numeric_cols) >= 1 and _is_present("periodo")

    readiness = {
        "financial": {
            "ready": fin_has_any,
            "partial": bool(fin_has_any and fin_missing),
            "missing_fields": fin_missing,
            "reason": (
                "Campos financeiros mínimos identificados."
                if fin_has_any
                else role_info["description"]
            ),
        },
        "esg": {
            "ready": esg_has_any,
            "partial": bool(esg_has_any and esg_missing),
            "missing_fields": esg_missing,
            "reason": (
                "Atividades ambientais/GEE identificadas para cálculo parcial ou completo."
                if esg_has_any
                else role_info["description"]
            ),
        },
        "ghg_protocol": {
            "ready": has_any_ghg,
            "mode": "reported" if has_reported_ghg else ("activity_based" if has_activity_ghg else "unavailable"),
            "needs_validation": has_reported_ghg,
            "reason": ghg_detail if is_operational else role_info["description"],
        },
        "predictive": {
            "ready": pred_ready,
            "available_periods": total_rows,
            "minimum_required": 12,
            "missing_fields": [] if pred_ready else (["periodo"] if not _is_present("periodo") else []),
            "reason": (
                f"Pronto para backtesting temporal ({total_rows} períodos)."
                if pred_ready
                else (
                    role_info["description"]
                    if not is_operational
                    else f"Histórico insuficiente ({total_rows} < 12 períodos) ou coluna temporal/alvo ausente."
                )
            ),
        },
        "simulation": {
            "ready": fin_has_any or esg_has_any,
            "reason": (
                "Elegível para linha de base real após executar análise Financeira/ESG."
                if (fin_has_any or esg_has_any)
                else role_info["description"]
            ),
        },
        "powerbi": {
            "ready": fin_has_any or esg_has_any,
            "reason": (
                "Elegível para geração PBIP/PBIR após validação determinística sem rejeições."
                if (fin_has_any or esg_has_any)
                else role_info["description"]
            ),
        },
    }

    return {
        "dataset_id": dataset_id,
        "filename": record["filename"],
        "file_hash": record["file_hash"],
        "row_count": total_rows,
        "column_count": len(frame.columns),
        "table_role": role_info,
        "ambiguities": ambiguities,
        "numeric_candidates": pred_numeric_cols,
        "fields": fields,
        "indicator_readiness": indicator_readiness,
        "readiness": readiness,
    }
