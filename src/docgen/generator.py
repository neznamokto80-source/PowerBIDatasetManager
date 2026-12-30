#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор документации из .pbit/.pbix: FSD-документ в HTML.

Пример:
    from src.docgen import generate_documentation
    result = generate_documentation("report.pbit", "docs/generated")
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from .parser import PbitParseError, parse_pbit, parse_pbix
from .renderer import render_html, render_markdown
from .fsd import generate_fsd


def generate_documentation(pbit_path: str,
                           output_dir: Optional[str] = None,
                           basename: Optional[str] = None,
                           formats: Iterable[str] = ("html",),
                           focus: str = "") -> Dict[str, Any]:
    """
    Создаёт FSD-документ по шаблону .pbit или отчёту .pbix.

    Для .pbit: читает DataModelSchema и Layout.
    Для .pbix: сначала конвертирует PBIX в .pbit (модель + Layout), затем
               разбирает полученный .pbit. Бинарная модель читается через pbixray.

    Документация создаётся только в HTML: файл FSD_<отчёт>_<дата>.html.
    Параметр formats оставлен для совместимости и не меняет результат.

    Возвращает словарь:
      ok, files (список путей), html_path, markdown_path, document, warnings,
      summary (короткий текст для лога).
    Исключение PbitParseError — если файл не .pbit/.pbix или повреждён.
    """
    return generate_fsd(pbit_path, output_dir=output_dir,
                        basename=basename, focus=focus)


__all__ = ["generate_documentation"]
