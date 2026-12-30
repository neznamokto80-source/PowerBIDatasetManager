#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Прямой разбор PBIX без конвертации в .pbit (вариант 1, чистый Python).

Читает ZIP-архив PBIX и извлекает:
- Layout.json (макет отчёта) — всегда доступен как JSON
- DataModelSchema.json (если присутствует в PBIX как JSON) — для модельных данных

Без XPress9/A: не читает бинарный DataModel (требует pbi-tools).

Модуль самостоятельный: только стандартная библиотека Python.
"""

from __future__ import annotations

import codecs
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.docgen.parser import (
    PbitParseError,
    PbitDocument,
    _decode_json_bytes,
    _read_member_json,
    _member_names,
    _parse_layout,
    _parse_model,
    _build_lineage,
)


@dataclass
class PbixDocument(PbitDocument):
    """Результат разбора .pbix. Расширяет PbitDocument."""
    
    file_kind: str = "pbix"
    binary_data_model: bool = False  # Есть ли бинарный DataModel (не читаем)


def _read_pbix_content(content: bytes) -> PbixDocument:
    """Читает PBIX из байтов и возвращает PbixDocument.
    
    Args:
        content: байты файла .pbix
        
    Returns:
        PbixDocument с распарсенным Layout и, если есть, DataModelSchema
        
    Raises:
        PbitParseError: если файл не валидный PBIX
    """
    doc = PbixDocument(
        source_path="<in-memory>",
        generated_at=datetime.now().strftime('%d.%m.%Y %H:%M:%S')
    )
    
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc
    
    with zf:
        members = _member_names(zf)
        
        # Проверяем наличие бинарного DataModel
        doc.binary_data_model = 'datamodel' in members
        
        # Читаем DataModelSchema.json если есть (не бинарный)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None and 'datamodel' not in members:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
        
        # Читаем Layout.json
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("В отчёте не найден Layout (макет отчёта)")
        
        # Парсим модель если есть
        if model_data is not None:
            _parse_model(model_data, doc)
        
        # Парсим Layout если есть
        if layout_data is not None:
            _parse_layout(layout_data, doc)
        
        # Строим lineage
        _build_lineage(doc)
    
    # Статистика
    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
        'binary_data_model': 1 if doc.binary_data_model else 0,
    }
    
    return doc


def parse_pbix(content: bytes) -> PbixDocument:
    """Разбирает PBIX из байтов.
    
    Args:
        content: байты файла .pbix
        
    Returns:
        PbixDocument с распарсенным содержимым
    """
    return _read_pbix_content(content)


def parse_pbix_file(path: str) -> PbixDocument:
    """Разбирает PBIX из файла.
    
    Args:
        path: путь к файлу .pbix
        
    Returns:
        PbixDocument с распарсенным содержимым
    """
    with open(path, 'rb') as f:
        content = f.read()
    return parse_pbix(content)


def read_pbix_layout_only(content: bytes) -> Dict[str, Any]:
    """Читает только Layout из PBIX (без модельных данных).
    
    Используется когда нужна только структура отчёта.
    
    Args:
        content: байты файла .pbix
        
    Returns:
        Словарь с Layout JSON
        
    Raises:
        PbitParseError: если Layout не найден
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc
    
    with zf:
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            raise PbitParseError("В отчёте не найден Layout (макет отчёта)")
    
    return layout_data


def read_pbix_model_only(content: bytes) -> Optional[Dict[str, Any]]:
    """Читает только DataModelSchema из PBIX (если есть как JSON).
    
    Args:
        content: байты файла .pbix
        
    Returns:
        Словарь с DataModelSchema JSON или None если нет/бинарный
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc
    
    with zf:
        members = _member_names(zf)
        
        if 'datamodel' in members:
            # Бинарный DataModel — не читаем
            return None
        
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        return model_data


__all__ = [
    'PbixDocument',
    'parse_pbix',
    'parse_pbix_file',
    'read_pbix_layout_only',
    'read_pbix_model_only',
]
