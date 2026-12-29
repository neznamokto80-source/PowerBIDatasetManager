#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Модуль цветового оформления приложения Power BI Monitor.

Цвета берутся из дизайн-системы (ui.design.tokens, по образцу CMDB):
тёмная и светлая палитры, вычисленные роли статусов, «пилюль» и ссылок.
Применение темы — через ui.design.theme.apply_theme.
"""

from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QColor

from .design import theme as design_theme
from .design import tokens
from .themes import (
    THEMES,
    THEME_NAMES,
    DEFAULT_THEME_NAME,
    get_log_colors,
)

# Виды статусов -> роли палитры для «пилюль» и полосы статуса.
_PILL_ROLES = {
    "ok": ("badge_success_bg", "badge_success_text"),
    "error": ("badge_danger_bg", "badge_danger_text"),
    "warning": ("badge_warning_bg", "badge_warning_text"),
    "disabled": ("badge_muted_bg", "badge_muted_text"),
    "neutral": ("badge_muted_bg", "badge_muted_text"),
    "no_schedule": ("badge_warning_bg", "badge_warning_text"),
}


def _palette(theme) -> tokens.Palette:
    return tokens.get_palette(tokens.normalize_theme_id(theme, "light"))


class ThemeColors:
    """
    Класс, содержащий цветовые константы для тем приложения.

    Отвечает за подсветку строк таблиц (ошибки, выключенное автообновление,
    отсутствие расписания), «пилюли» статусов, ссылки и иконки.
    """

    # ===== Цвета для тёмной темы =====
    DARK_ERROR = tokens.palette("dark").danger
    DARK_DISABLED = tokens.palette("dark").disabled_bg
    DARK_NOT_SCHEDULED = tokens.palette("dark").warning

    # ===== Цвета для светлой темы =====
    LIGHT_ERROR = tokens.palette("light").danger
    LIGHT_DISABLED = tokens.palette("light").disabled_bg
    LIGHT_NOT_SCHEDULED = tokens.palette("light").warning

    # ===== Утилитарные методы =====

    @staticmethod
    def get_error_color(theme="Светлая"):
        """Возвращает QColor для выделения ошибок."""
        return QColor(_palette(theme).danger)

    @staticmethod
    def get_disabled_color(theme="Светлая"):
        """Возвращает QColor для выключенного автообновления."""
        return QColor(_palette(theme).disabled_bg)

    @staticmethod
    def get_disabled_color_alt(theme="Светлая"):
        """Возвращает альтернативный цвет для выключенного автообновления."""
        return ThemeColors.get_disabled_color(theme)

    @staticmethod
    def get_not_scheduled_color(theme="Светлая"):
        """Возвращает QColor для строк, где следующее обновление не запланировано."""
        return QColor(_palette(theme).warning)

    @staticmethod
    def get_link_color(theme="Светлая"):
        """Возвращает QColor для текста-ссылки."""
        return QColor(_palette(theme).link)

    @staticmethod
    def get_icon_color(theme="Светлая"):
        """Возвращает hex-цвет иконок для темы."""
        return _palette(theme).text_muted

    # ===== Статусы: цвет и «пилюли» =====

    #: Виды статусов -> роли палитры.
    _STATUS_PALETTE = {
        "Тёмная": {
            "ok": tokens.palette("dark").success,
            "error": tokens.palette("dark").danger,
            "warning": tokens.palette("dark").warning,
            "disabled": tokens.palette("dark").text_muted,
            "neutral": tokens.palette("dark").text_muted,
            "no_schedule": tokens.palette("dark").warning,
        },
        "Светлая": {
            "ok": tokens.palette("light").success,
            "error": tokens.palette("light").danger,
            "warning": tokens.palette("light").warning,
            "disabled": tokens.palette("light").text_muted,
            "neutral": tokens.palette("light").text_muted,
            "no_schedule": tokens.palette("light").warning,
        },
    }

    @staticmethod
    def _palette(theme):
        return _palette(theme)

    @staticmethod
    def get_status_color(kind, theme="Светлая"):
        """Возвращает hex-цвет для типа статуса."""
        pal = _palette(theme)
        roles = {
            "ok": "success",
            "error": "danger",
            "warning": "warning",
            "disabled": "text_muted",
            "neutral": "text_muted",
            "no_schedule": "warning",
        }
        return pal.get(roles.get(kind, "text_muted"))

    @staticmethod
    def get_pill_colors(kind, theme="Светлая"):
        """Возвращает (фон, текст) QColor для «пилюли» статуса."""
        pal = _palette(theme)
        bg_role, fg_role = _PILL_ROLES.get(kind, _PILL_ROLES["neutral"])
        return QColor(pal.get(bg_role)), QColor(pal.get(fg_role))

    @staticmethod
    def dataset_row_kind(dataset):
        """Тип статуса строки датасета: ok/error/disabled/no_schedule/neutral."""
        if not isinstance(dataset, dict):
            return "neutral"
        status = str(dataset.get('status', 'unknown')).lower()
        if status in ('failed', 'error'):
            return "error"
        refresh_schedule = dataset.get('refresh_schedule', {})
        enabled = refresh_schedule.get('enabled') if isinstance(refresh_schedule, dict) else None
        if enabled is False:
            return "disabled"
        if enabled is True:
            next_refresh = dataset.get('nextRefreshTime', '')
            if isinstance(next_refresh, str) and next_refresh.strip().lower() == 'не запланировано':
                return "no_schedule"
        return "ok"

    @staticmethod
    def dataset_status_kind(dataset):
        """Тип «пилюли» для ячейки Status датасета."""
        status = str(dataset.get('status', 'unknown')).lower()
        if status in ('failed', 'error'):
            return "error"
        refresh_schedule = dataset.get('refresh_schedule', {})
        enabled = refresh_schedule.get('enabled') if isinstance(refresh_schedule, dict) else None
        if enabled is False:
            return "disabled"
        if status == 'completed' or enabled is True:
            return "ok"
        return "neutral"

    @staticmethod
    def pbirs_row_kind(report):
        """Тип статуса строки отчёта PBIRS: ok/error/no_schedule/neutral."""
        if not isinstance(report, dict):
            return "neutral"
        last_status = str(report.get('LastStatus', '') or '').lower()
        if ('error' in last_status or 'failed' in last_status
                or 'ошибк' in last_status or 'неудач' in last_status):
            return "error"
        refresh_plans = report.get('RefreshPlansList')
        if isinstance(refresh_plans, str):
            import json
            try:
                refresh_plans = json.loads(refresh_plans)
            except Exception:
                refresh_plans = []
        has_schedule = bool(refresh_plans) if isinstance(refresh_plans, list) else False
        next_run = str(report.get('NextRunDisplay', '') or '').strip().lower()
        if not has_schedule and (not next_run or next_run == 'не запланировано'):
            return "no_schedule"
        return "ok"

    @staticmethod
    def pbirs_status_kind(report):
        """Тип «пилюли» для ячейки LastStatus отчёта PBIRS."""
        last_status = str(report.get('LastStatus', '') or '').lower()
        if ('error' in last_status or 'failed' in last_status
                or 'ошибк' in last_status or 'неудач' in last_status):
            return "error"
        if ('success' in last_status or 'completed' in last_status
                or 'успеш' in last_status or 'завершен' in last_status):
            return "ok"
        if 'не запускался' in last_status or not last_status:
            return "neutral"
        refresh_plans = report.get('RefreshPlansList') or []
        if isinstance(refresh_plans, list) and not refresh_plans:
            return "warning"
        return "neutral"

    @staticmethod
    def get_dataset_background_color(dataset, theme="Светлая"):
        """
        Возвращает цвет фона для датасета (строка в таблице).

        Логика приоритета:
          1. Ошибка (status failed/error) -> красный
          2. Автообновление выключено     -> серый
          3. Автообновление включено, но "не запланировано" -> жёлтый
          4. Все остальные случаи         -> None (без подсветки)
        """
        # 1. Сначала ошибки (красный)
        status = dataset.get('status', 'unknown').lower()
        if status in ('failed', 'error'):
            return ThemeColors.get_error_color(theme)

        # 2. Получаем статус автообновления
        refresh_schedule = dataset.get('refresh_schedule', {})
        enabled = refresh_schedule.get('enabled') if isinstance(refresh_schedule, dict) else None

        # 3. Если автообновление выключено — серый
        if enabled is False:
            return ThemeColors.get_disabled_color(theme)

        # 4. Если автообновление включено — проверяем, есть ли расписание
        if enabled is True:
            next_refresh = dataset.get('nextRefreshTime', '')
            if isinstance(next_refresh, str) and next_refresh.strip().lower() == 'не запланировано':
                return ThemeColors.get_not_scheduled_color(theme)

        # 5. Все остальные случаи — без подсветки
        return None

    @staticmethod
    def get_pbirs_background_color(report, theme="Светлая"):
        """
        Возвращает цвет фона для отчёта Power BI Report Server (строка в таблице).

        Логика приоритета:
          1. Ошибка последнего обновления (LastStatus содержит error/failed/ошибку) -> красный
          2. Нет настроенного обновления (нет расписаний / следующее не запланировано) -> жёлтый
          3. Все остальные случаи -> None (без подсветки)
        """
        # 1. Сначала ошибки (красный)
        last_status = str(report.get('LastStatus', '') or '').lower()
        if ('error' in last_status or 'failed' in last_status
                or 'ошибк' in last_status or 'неудач' in last_status):
            return ThemeColors.get_error_color(theme)

        # 2. Проверяем наличие настроенного обновления (расписаний)
        refresh_plans = report.get('RefreshPlansList')
        if isinstance(refresh_plans, str):
            import json
            try:
                refresh_plans = json.loads(refresh_plans)
            except Exception:
                refresh_plans = []
        has_schedule = bool(refresh_plans) if isinstance(refresh_plans, list) else False

        # Дополнительно проверяем через NextRunDisplay как резервный индикатор
        next_run = str(report.get('NextRunDisplay', '') or '').strip().lower()
        if not has_schedule and (not next_run or next_run == 'не запланировано'):
            return ThemeColors.get_not_scheduled_color(theme)

        # 3. Все остальные случаи — без подсветки
        return None


def get_active_theme():
    """
    Возвращает имя активной темы.
    Если на приложении уже применена одна из известных тем, возвращает её.
    """
    app = QApplication.instance()
    if app is not None:
        sheet = app.styleSheet()
        for name, css in THEMES.items():
            if sheet == css:
                return name
        return design_theme.theme_manager.theme_name
    return design_theme.theme_manager.theme_name or DEFAULT_THEME_NAME


def apply_theme_to_app(theme_name=None):
    """
    Применяет тему ко всему приложению (Fusion, QPalette, QSS, переполировка).

    Args:
        theme_name: Имя темы (см. THEME_NAMES). Если None — применяется тема по умолчанию.
    """
    if theme_name is None:
        theme_name = DEFAULT_THEME_NAME
    design_theme.apply_theme(QApplication.instance(), tokens.normalize_theme_id(theme_name))
