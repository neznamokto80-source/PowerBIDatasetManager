#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Дизайн-система приложения (по образцу CMDB).

Пакет даёт токены (палитры, отступы, радиусы, шрифты), генератор QSS
из одного шаблона и менеджер темы. Модули ui.themes и ui.theme_colors
остаются обёртками совместимости.
"""

from __future__ import annotations

from . import qss, theme, tokens

__all__ = ["qss", "theme", "tokens"]
