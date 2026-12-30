#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FSD-документ по отчёту Power BI в формате проекта PowerBI DocGen.

Источник — только .pbit. Файл .pbix сначала конвертируется в .pbit
(бинарная модель читается через pbixray), затем строится HTML.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from datetime import datetime
from typing import Any, Dict, List, Optional

from .parser import PbitParseError
from .pbi_core.analyzer import AnalysisError, analyze
from .pbi_core.export_html import build_html
from .pbi_core.pbit_reader import PbitReadError
from .pbi_core.pbix_reader import PbixReadError


def _safe_name(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]+', ' ', str(name or 'report')).strip(' .')
    clean = ' '.join(clean.split())
    return clean or 'report'


def _prepare_pbit(pbit_path: str) -> "tuple[str, Optional[str]]":
    """Вернуть путь к .pbit и временную папку (удаляется в finally)."""
    ext = str(pbit_path).lower().rsplit('.', 1)[-1] if '.' in str(pbit_path) else ''
    if ext != 'pbix':
        return pbit_path, None
    try:
        from src.utils.pbix_to_pbit import convert_pbix_to_pbit, PbixToPbitError
    except ImportError as error:
        raise PbitParseError(
            f"Не удалось загрузить конвертер PBIX в PBIT: {error}"
        ) from error
    temp_dir = tempfile.mkdtemp(prefix='pbix_to_pbit_')
    pbit_tmp = os.path.join(temp_dir, 'source.pbit')
    try:
        convert_pbix_to_pbit(str(pbit_path), pbit_tmp)
    except PbixToPbitError as error:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise PbitParseError(str(error)) from error
    except Exception as error:  # noqa: BLE001
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise PbitParseError(
            f"Не удалось конвертировать PBIX в PBIT: {error}"
        ) from error
    return pbit_tmp, temp_dir


def generate_fsd(pbit_path: str,
                 output_dir: Optional[str] = None,
                 basename: Optional[str] = None,
                 title: str = '',
                 focus: str = '',
                 mockup: str = 'both') -> Dict[str, Any]:
    """Создаёт FSD_<отчёт>_<дата>.html из .pbit (или .pbix через .pbit)."""
    if not pbit_path or not os.path.isfile(str(pbit_path)):
        raise PbitParseError(f"Файл не найден: {pbit_path}")
    original_path = str(pbit_path)
    temp_dir: Optional[str] = None
    try:
        pbit_tmp, temp_dir = _prepare_pbit(original_path)
        try:
            result = analyze(pbit_tmp)
        except (AnalysisError, PbitReadError, PbixReadError) as error:
            raise PbitParseError(str(error)) from error
        # Имя отчёта и шапка — по исходному файлу.
        result.source_path = original_path
        if basename:
            stem = _safe_name(basename)
        else:
            stem = _safe_name(os.path.splitext(os.path.basename(original_path))[0])
        if output_dir is None or not str(output_dir).strip():
            output_dir = os.path.dirname(os.path.abspath(original_path))
        os.makedirs(output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        html_path = os.path.join(output_dir, f"FSD_{stem}_{stamp}.html")
        content = build_html(result, title=title or result.title,
                             focus=focus, mockup=mockup)
        with open(html_path, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(content)
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)

    counters = result.counters()
    summary = (
        f"FSD: {stem}. Таблицы: {counters.get('tables', 0)}, "
        f"столбцы: {counters.get('columns', 0)}, меры: {counters.get('measures', 0)}, "
        f"связи: {counters.get('relationships', 0)}, листы: {counters.get('pages', 0)}, "
        f"визуалы: {counters.get('visuals', 0)}."
    )
    files: List[str] = [html_path]
    return {
        'ok': True,
        'files': files,
        'html_path': html_path,
        'markdown_path': '',
        'document': result,
        'warnings': list(result.warnings),
        'summary': summary,
        'output_dir': output_dir,
    }


__all__ = ["generate_fsd"]
