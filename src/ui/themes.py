#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Темы оформления для GUI Power BI Dataset Monitor & Manager.

Обёртка совместимости над дизайн-системой (ui.design, по образцу CMDB):
QSS генерируется из токенов палитры, здесь остаются привычные имена
THEMES / THEME_NAMES / DARK_THEME / LIGHT_THEME / get_log_colors.
"""

from __future__ import annotations

from .design import qss, tokens

# ======================================================================
#  QSS ТЕМ (генерируется из шаблона и палитр)
# ======================================================================

DARK_THEME = qss.render_qss("dark")
LIGHT_THEME = qss.render_qss("light")

# ======================================================================
#  СЛОВАРИ ТЕМ
# ======================================================================

THEMES = {
    tokens.THEME_NAMES["dark"]: DARK_THEME,
    tokens.THEME_NAMES["light"]: LIGHT_THEME,
}

THEME_NAMES = list(THEMES.keys())
DEFAULT_THEME_NAME = tokens.DEFAULT_THEME

# ======================================================================
#  ЦВЕТА ЛОГА ДЛЯ РАЗНЫХ ТЕМ
# ======================================================================

LOG_COLORS = {
    "dark": {
        "ok": tokens.palette("dark").success,
        "error": tokens.palette("dark").danger,
        "warning": tokens.palette("dark").warning,
        "info": tokens.palette("dark").text,
    },
    "light": {
        "ok": tokens.palette("light").success,
        "error": tokens.palette("light").danger,
        "warning": tokens.palette("light").warning,
        "info": tokens.palette("light").text,
    },
}


def get_log_colors(theme_name: str = DEFAULT_THEME_NAME):
    """Возвращает словарь цветов логов для заданной темы."""
    theme_id = tokens.normalize_theme_id(theme_name)
    return dict(LOG_COLORS[theme_id])
