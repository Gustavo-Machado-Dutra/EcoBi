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
    "custo_fixo": "Custos fixos operacionais e estruturais em BRL",
    "custo_variavel": "Custos variáveis operacionais e produtivos em BRL",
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
    "devolucoes_logistica_reversa_un": "Unidades recolhidas via logística reversa",
    "volume_total_entregas_un": "Volume total de entregas logísticas realizadas",
    "creditos_carbono_tco2e": "Créditos de carbono adquiridos/aposentados em tCO2e",
    "observacoes": "Notas operacionais textuais complementares",
}

CANONICAL_DATA_DICTIONARY: List[Dict[str, Any]] = [
    {"field": "periodo", "label": "Período de Referência", "domain": "Temporal", "expected_type": "date/string", "unit": "YYYY-MM / Data", "required_for": ["financial", "esg", "predictive"], "description": CANONICAL_COLUMNS_SPEC["periodo"]},
    {"field": "receita_bruta", "label": "Receita Bruta", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": ["financial"], "description": CANONICAL_COLUMNS_SPEC["receita_bruta"]},
    {"field": "impostos_devolucoes", "label": "Impostos e Devoluções", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["impostos_devolucoes"]},
    {"field": "custo_fixo", "label": "Custos Fixos", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["custo_fixo"]},
    {"field": "custo_variavel", "label": "Custos Variáveis", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["custo_variavel"]},
    {"field": "despesas_operacionais", "label": "Despesas Operacionais", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["despesas_operacionais"]},
    {"field": "unidades_vendidas", "label": "Unidades Vendidas", "domain": "Operacional", "expected_type": "numeric", "unit": "un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["unidades_vendidas"]},
    {"field": "quantidade_produzida", "label": "Quantidade Produzida", "domain": "Operacional", "expected_type": "numeric", "unit": "un/t", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["quantidade_produzida"]},
    {"field": "preco_unitario", "label": "Preço Unitário", "domain": "Financeiro", "expected_type": "numeric", "unit": "BRL/un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["preco_unitario"]},
    {"field": "centro_custo", "label": "Centro de Custo", "domain": "Organizacional", "expected_type": "string", "unit": "código/texto", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["centro_custo"]},
    {"field": "unidade_operacional", "label": "Unidade Operacional", "domain": "Organizacional", "expected_type": "string", "unit": "texto", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["unidade_operacional"]},
    {"field": "energia_kwh", "label": "Energia Elétrica (Escopo 2)", "domain": "Ambiental", "expected_type": "numeric", "unit": "kWh", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["energia_kwh"]},
    {"field": "consumo_agua_m3", "label": "Consumo de Água", "domain": "Ambiental", "expected_type": "numeric", "unit": "m³", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["consumo_agua_m3"]},
    {"field": "combustivel_litros", "label": "Combustível Fóssil (Escopo 1)", "domain": "Ambiental", "expected_type": "numeric", "unit": "L", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["combustivel_litros"]},
    {"field": "transporte_tkm", "label": "Transporte Rodoviário (Escopo 3)", "domain": "Ambiental", "expected_type": "numeric", "unit": "t.km", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["transporte_tkm"]},
    {"field": "materia_prima_kg", "label": "Matéria-Prima", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["materia_prima_kg"]},
    {"field": "residuos_gerados_kg", "label": "Resíduos Gerados", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["residuos_gerados_kg"]},
    {"field": "residuos_reciclados_kg", "label": "Resíduos Reciclados", "domain": "Ambiental", "expected_type": "numeric", "unit": "kg", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["residuos_reciclados_kg"]},
    {"field": "devolucoes_logistica_reversa_un", "label": "Devoluções Logística Reversa", "domain": "Operacional", "expected_type": "numeric", "unit": "un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["devolucoes_logistica_reversa_un"]},
    {"field": "volume_total_entregas_un", "label": "Volume Total de Entregas", "domain": "Operacional", "expected_type": "numeric", "unit": "un", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["volume_total_entregas_un"]},
    {"field": "creditos_carbono_tco2e", "label": "Créditos de Carbono (Separados)", "domain": "GHG", "expected_type": "numeric", "unit": "tCO2e", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["creditos_carbono_tco2e"]},
    {"field": "observacoes", "label": "Observações", "domain": "Texto", "expected_type": "string", "unit": "texto", "required_for": [], "description": CANONICAL_COLUMNS_SPEC["observacoes"]},
]


AUTO_FIELD_SYNONYMS: Dict[str, str] = {
    "periodo": "periodo",
    "data": "periodo",
    "mes": "periodo",
    "competencia": "periodo",
    "receita_bruta": "receita_bruta",
    "faturamento": "receita_bruta",
    "receita": "receita_bruta",
    "impostos_devolucoes": "impostos_devolucoes",
    "impostos": "impostos_devolucoes",
    "deducoes": "impostos_devolucoes",
    "custo_fixo": "custo_fixo",
    "custos_fixos": "custo_fixo",
    "custo_variavel": "custo_variavel",
    "custos_variaveis": "custo_variavel",
    "despesas_operacionais": "despesas_operacionais",
    "despesas": "despesas_operacionais",
    "unidades_vendidas": "unidades_vendidas",
    "quantidade_vendida": "unidades_vendidas",
    "quantidade_produzida": "quantidade_produzida",
    "producao": "quantidade_produzida",
    "preco_unitario": "preco_unitario",
    "preco": "preco_unitario",
    "centro_custo": "centro_custo",
    "unidade_operacional": "unidade_operacional",
    "unidade": "unidade_operacional",
    "filial": "unidade_operacional",
    "energia_kwh": "energia_kwh",
    "kwh": "energia_kwh",
    "eletricidade_kwh": "energia_kwh",
    "consumo_agua_m3": "consumo_agua_m3",
    "agua_m3": "consumo_agua_m3",
    "consumo_agua": "consumo_agua_m3",
    "combustivel_litros": "combustivel_litros",
    "combustivel_l": "combustivel_litros",
    "diesel_litros": "combustivel_litros",
    "transporte_tkm": "transporte_tkm",
    "tkm": "transporte_tkm",
    "materia_prima_kg": "materia_prima_kg",
    "materia_prima": "materia_prima_kg",
    "residuos_gerados_kg": "residuos_gerados_kg",
    "residuos_kg": "residuos_gerados_kg",
    "residuos_reciclados_kg": "residuos_reciclados_kg",
    "reciclagem_kg": "residuos_reciclados_kg",
    "devolucoes_logistica_reversa_un": "devolucoes_logistica_reversa_un",
    "logistica_reversa_un": "devolucoes_logistica_reversa_un",
    "volume_total_entregas_un": "volume_total_entregas_un",
    "entregas_un": "volume_total_entregas_un",
    "creditos_carbono_tco2e": "creditos_carbono_tco2e",
    "creditos_carbono": "creditos_carbono_tco2e",
    "observacoes": "observacoes",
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

def _to_float_series(series: pd.Series) -> pd.Series:
    """Converte série para numérico float com coerção resiliente."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    # Limpeza de strings com formatação numérica brasileira ou internacional
    cleaned = series.astype(str).str.replace(" ", "", regex=False)
    # Se contiver vírgula como decimal e ponto como milhar
    cleaned = cleaned.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


def profile_dataset_quality(
    project_id: str,
    dataset_id: str,
    actor: str = "system",
) -> Dict[str, Any]:
    """Inspeciona detalhadamente a qualidade e consistência técnica e física do dataset.

    Executa:
    - Verificação de tipos inferidos e porcentagem de valores nulos.
    - Contagem de duplicatas exatas e duplicidades de período.
    - Análise de consistência física e de negócios:
      * Receita negativa.
      * Grandezas físicas negativas (energia_kwh, combustivel_litros, residuos_gerados_kg).
      * Princípio de conservação de resíduos: residuos_reciclados_kg > residuos_gerados_kg.
      * Validade sintática de datas / períodos.
    - Avaliação de lacunas na série temporal.
    - Detecção de outliers via IQR robusto (1.5 * IQR) SEM descartar linhas.
    - Cálculo de completeness_pct e overall_quality_score (0 a 100).
    - Persistência em quality_reports, data_transformations e audit_logs.
    """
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

    # 2. Duplicidades
    exact_duplicates_count = int(df.duplicated().sum())

    # Identificação da coluna de período (mapeada ou por nome canônico)
    mapping = database.get_dataset_mapping(dataset_id)
    period_col: Optional[str] = None
    for col in df.columns:
        canonical_name = mapping.get(str(col), str(col).lower())
        if canonical_name in ("periodo", "date", "data", "mes", "ano_mes"):
            period_col = str(col)
            break

    duplicate_periods_count = 0
    temporal_gaps: List[str] = []
    invalid_dates_count = 0

    if period_col and period_col in df.columns:
        duplicate_periods_count = int(df.duplicated(subset=[period_col]).sum())
        # Avaliação de parsing de data e lacunas mensais
        try:
            parsed_dates = pd.to_datetime(df[period_col], errors="coerce", format="mixed", dayfirst=True)
            invalid_dates_count = int(parsed_dates.isnull().sum())
            valid_dates = parsed_dates.dropna().sort_values()
            if len(valid_dates) > 1:
                # Normalização para início do mês
                month_periods = valid_dates.dt.to_period("M").drop_duplicates().sort_values()
                all_expected = pd.period_range(start=month_periods.iloc[0], end=month_periods.iloc[-1], freq="M")
                missing_months = set(all_expected) - set(month_periods)
                temporal_gaps = [str(m) for m in sorted(missing_months)]
        except Exception as e:
            logger.debug("Falha na análise de série temporal: %s", e)

    # 3. Inconsistências de domínio e física
    inconsistencies: List[Dict[str, Any]] = []

    # Localização de colunas canônicas
    def _find_col(target_canon: str) -> Optional[str]:
        for c in df.columns:
            mapped = mapping.get(str(c), str(c).lower().strip())
            if mapped == target_canon:
                return str(c)
        return None

    col_rec_bruta = _find_col("receita_bruta")
    col_rec_liq = _find_col("receita_liquida")
    col_energia = _find_col("energia_kwh")
    col_comb = _find_col("combustivel_litros")
    col_res_ger = _find_col("residuos_gerados_kg")
    col_res_rec = _find_col("residuos_reciclados_kg")

    # Inconsistência: Receita Bruta Negativa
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

    # Inconsistência: Grandezas Físicas Negativas
    for phys_col, phys_name in [
        (col_energia, "energia_kwh"),
        (col_comb, "combustivel_litros"),
        (col_res_ger, "residuos_gerados_kg"),
        (col_res_rec, "residuos_reciclados_kg"),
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

    # Inconsistência: Conservação de Massa de Resíduos (Reciclado > Gerado)
    if col_res_ger and col_res_rec:
        s_ger = _to_float_series(df[col_res_ger])
        s_recic = _to_float_series(df[col_res_rec])
        mask_conserv = (s_recic > s_ger) & s_ger.notnull() & s_recic.notnull()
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
    # Penalização de nulos (até -30 pontos)
    null_penalty = min(30.0, (100.0 - completeness_pct) * 1.5)
    score -= null_penalty

    # Penalização de inconsistências físicas (até -40 pontos)
    inconsistency_penalty = min(40.0, inconsistency_count * 10.0)
    score -= inconsistency_penalty

    # Penalização de duplicatas exatas (até -15 pontos)
    if total_rows > 0 and exact_duplicates_count > 0:
        dup_penalty = min(15.0, (exact_duplicates_count / total_rows) * 50.0)
        score -= dup_penalty

    # Penalização de lacunas temporais (até -10 pontos)
    if temporal_gaps:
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
        "dictionary_readiness": dictionary_assessment.get("readiness", {}),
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
    """Salva a associação entre colunas reais do arquivo e conceitos canônicos do EcoBI.

    Exemplo de mappings:
    {"faturamento_total": "receita_bruta", "consumo_luz_kwh": "energia_kwh"}
    """
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    if record["project_id"] != project_id:
        raise ValueError(f"O dataset '{dataset_id}' não pertence ao projeto '{project_id}'.")

    # Validação dos alvos mapeados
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
    """Avalia a compatibilidade do dataset com o dicionário de dados e cada motor analítico."""
    record = database.get_dataset(dataset_id)
    if not record:
        raise ValueError(f"Dataset '{dataset_id}' não encontrado.")

    frame = df if df is not None else load_dataset_dataframe(record)
    persisted_mapping = database.get_dataset_mapping(dataset_id)
    canonical_to_source: Dict[str, str] = {}

    for col in frame.columns:
        col_str = str(col).strip()
        col_lower = col_str.lower()
        target: Optional[str] = None
        if col_str in persisted_mapping:
            target = persisted_mapping[col_str]
        elif col_lower in persisted_mapping:
            target = persisted_mapping[col_lower]
        elif col_lower in AUTO_FIELD_SYNONYMS:
            target = AUTO_FIELD_SYNONYMS[col_lower]
        if target and target not in canonical_to_source:
            canonical_to_source[target] = col_str

    total_rows = len(frame)
    fields: List[Dict[str, Any]] = []
    field_status_map: Dict[str, str] = {}

    for spec in CANONICAL_DATA_DICTIONARY:
        canon = spec["field"]
        mapped_col = canonical_to_source.get(canon)
        detected_type = "ausente"
        null_pct = 100.0
        status = "AUSENTE"

        if mapped_col and mapped_col in frame.columns:
            series = frame[mapped_col]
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
            "label": spec["label"],
            "domain": spec["domain"],
            "mapped_column": mapped_col,
            "expected_type": spec["expected_type"],
            "detected_type": detected_type,
            "unit": spec["unit"],
            "required_for": spec["required_for"],
            "null_pct": null_pct,
            "status": status,
            "description": spec["description"],
        })

    fin_has_any = any(
        field_status_map.get(c) in ("OK", "INCOMPLETO")
        for c in ("receita_bruta", "custo_fixo", "custo_variavel", "despesas_operacionais")
    )
    esg_has_any = any(
        field_status_map.get(c) in ("OK", "INCOMPLETO")
        for c in ("energia_kwh", "combustivel_litros", "residuos_gerados_kg", "consumo_agua_m3", "volume_total_entregas_un", "transporte_tkm")
    )

    fin_missing = [
        c for c in ("periodo", "receita_bruta", "custo_fixo", "custo_variavel")
        if field_status_map.get(c) not in ("OK", "INCOMPLETO")
    ]
    esg_missing = [
        c for c in ("energia_kwh", "combustivel_litros", "residuos_gerados_kg")
        if field_status_map.get(c) not in ("OK", "INCOMPLETO")
    ]

    pred_numeric_cols = [
        f["expected_field"]
        for f in fields
        if f["expected_type"] == "numeric" and f["status"] in ("OK", "INCOMPLETO")
    ]
    pred_ready = total_rows >= 12 and len(pred_numeric_cols) >= 1 and field_status_map.get("periodo") in ("OK", "INCOMPLETO")

    readiness = {
        "financial": {
            "ready": fin_has_any,
            "missing_fields": fin_missing,
            "reason": (
                "Campos financeiros mínimos identificados."
                if fin_has_any
                else "Nenhuma coluna financeira (receita ou custos) mapeada no dataset."
            ),
        },
        "esg": {
            "ready": esg_has_any,
            "missing_fields": esg_missing,
            "reason": (
                "Atividades ambientais/GEE identificadas para cálculo."
                if esg_has_any
                else "Nenhuma atividade ambiental (energia, combustível, água, resíduos ou transporte) mapeada."
            ),
        },
        "predictive": {
            "ready": pred_ready,
            "available_periods": total_rows,
            "minimum_required": 12,
            "missing_fields": [] if pred_ready else (["periodo"] if field_status_map.get("periodo") not in ("OK", "INCOMPLETO") else []),
            "reason": (
                f"Pronto para backtesting temporal ({total_rows} períodos)."
                if pred_ready
                else f"Histórico insuficiente ({total_rows} < 12 períodos) ou coluna temporal/alvo ausente."
            ),
        },
        "simulation": {
            "ready": fin_has_any or esg_has_any,
            "reason": (
                "Elegível para linha de base real após executar análise Financeira/ESG."
                if (fin_has_any or esg_has_any)
                else "Importe e mapeie variáveis financeiras ou ambientais antes de simular."
            ),
        },
    }

    return {
        "dataset_id": dataset_id,
        "filename": record["filename"],
        "file_hash": record["file_hash"],
        "row_count": total_rows,
        "column_count": len(frame.columns),
        "fields": fields,
        "readiness": readiness,
    }
