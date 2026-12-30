#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Самостоятельный модуль документации из файлов Power BI (.pbit и .pbix).

Вариант 1 (чистый Python, без pbi-tools и сторонних pip-пакетов):
- Для .pbit: читает DataModelSchema и Layout, строит lineage.
- Для .pbix: читает Layout (всегда), DataModelSchema если есть как JSON
  и бинарный DataModel через pbixray (необязательный пакет).

Не зависит от внешнего проекта PBIT-Analyzer и PyQt: только стандартная
библиотека Python.
"""

from __future__ import annotations

from .generator import generate_documentation
from .parser import PbitDocument, PbitParseError, parse_pbit, parse_pbix
from .renderer import render_html, render_markdown

__all__ = [
    "PbitDocument",
    "PbitParseError",
    "generate_documentation",
    "parse_pbit",
    "parse_pbix",
    "render_html",
    "render_markdown",
]
