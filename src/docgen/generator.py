#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор документации из .pbit: разбор, Markdown и HTML.

Пример:
    from src.docgen import generate_documentation
    result = generate_documentation("report.pbit", "docs/generated")
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Optional

from .parser import PbitDocument, PbitParseError, parse_pbit, parse_pbix
from .renderer import render_html, render_markdown


def _safe_name(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]+', '_', str(name or 'report')).strip(' .')
    return clean or 'report'


def generate_documentation(pbit_path: str,
                           output_dir: Optional[str] = None,
                           basename: Optional[str] = None,
                           formats: Iterable[str] = ("md", "html"),
                           focus: str = "") -> Dict[str, Any]:
    """
    Создаёт документацию из шаблона .pbit или отчёта .pbix (вариант 1, чистый Python).

    Для .pbit: читает DataModelSchema и Layout.
    Для .pbix: читает Layout (всегда) и DataModelSchema если есть как JSON;
               бинарный DataModel не читается.

    Возвращает словарь:
      ok, files (список путей), markdown_path, html_path, document, warnings,
      summary (короткий текст для лога).
    Исключение PbitParseError — если файл не .pbit/.pbix или повреждён.
    """
    ext = str(pbit_path).lower().rsplit('.', 1)[-1] if '.' in str(pbit_path) else ''
    if ext == 'pbix':
        doc = parse_pbix(pbit_path)
    else:
        doc = parse_pbit(pbit_path)
    if output_dir is None or not str(output_dir).strip():
        output_dir = os.path.dirname(os.path.abspath(pbit_path))
    os.makedirs(output_dir, exist_ok=True)
    formats = [str(f).lower().lstrip('.') for f in formats if str(f).strip()]
    if not formats:
        formats = ['md', 'html']
    stem = _safe_name(basename if basename else doc.name)
    files: List[str] = []
    markdown_path = ''
    html_path = ''
    if 'md' in formats or 'markdown' in formats:
        markdown_path = os.path.join(output_dir, f"{stem}_documentation.md")
        with open(markdown_path, 'w', encoding='utf-8') as handle:
            handle.write(render_markdown(doc, focus=focus))
        files.append(markdown_path)
    if 'html' in formats or 'htm' in formats:
        html_path = os.path.join(output_dir, f"{stem}_documentation.html")
        with open(html_path, 'w', encoding='utf-8') as handle:
            handle.write(render_html(doc, focus=focus))
        files.append(html_path)

    stats = doc.stats or {}
    summary = (
        f"Документация: {doc.name}. Таблицы: {stats.get('tables', 0)}, "
        f"столбцы: {stats.get('columns', 0)}, меры: {stats.get('measures', 0)}, "
        f"связи: {stats.get('relationships', 0)}, страницы: {stats.get('pages', 0)}, "
        f"визуалы: {stats.get('visuals', 0)}."
    )
    return {
        'ok': True,
        'files': files,
        'markdown_path': markdown_path,
        'html_path': html_path,
        'document': doc,
        'warnings': list(doc.warnings),
        'summary': summary,
        'output_dir': output_dir,
    }


__all__ = ["generate_documentation"]
