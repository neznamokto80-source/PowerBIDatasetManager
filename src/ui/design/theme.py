#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Менеджер темы (по образцу CMDB).

Хранит активную тему, применяет QPalette и QSS, уведомляет подписчиков
сигналом theme_changed. Интерфейс совместим с прежним apply_theme_to_app:
имя темы можно передавать как «Светлая (Catppuccin Latte)» или «light».
"""

from __future__ import annotations

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication

from . import qss, tokens


def _qcolor(value: str) -> QColor:
    return QColor(value)


def build_palette(theme=None, app_palette: QPalette | None = None) -> QPalette:
    """QPalette для темы (стандартные роли Qt из палитры дизайн-системы)."""
    pal = tokens.palette(theme)
    result = QPalette(app_palette) if app_palette is not None else QPalette()
    roles = {
        QPalette.Window: pal.bg,
        QPalette.WindowText: pal.text,
        QPalette.Base: pal.input_bg,
        QPalette.AlternateBase: pal.table_alt,
        QPalette.ToolTipBase: pal.tooltip_bg,
        QPalette.ToolTipText: pal.tooltip_text,
        QPalette.Text: pal.input_text,
        QPalette.Button: pal.button_bg,
        QPalette.ButtonText: pal.button_text,
        QPalette.BrightText: pal.danger,
        QPalette.Light: pal.hover,
        QPalette.Midlight: pal.border,
        QPalette.Mid: pal.border_strong,
        QPalette.Dark: pal.sidebar,
        QPalette.Shadow: pal.sidebar,
        QPalette.Highlight: pal.accent,
        QPalette.HighlightedText: pal.accent_text,
        QPalette.Link: pal.link,
        QPalette.LinkVisited: pal.selected_hover,
        QPalette.PlaceholderText: pal.input_placeholder,
    }
    for role, color in roles.items():
        result.setColor(role, _qcolor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText,
                 QPalette.HighlightedText, QPalette.ToolTipText):
        result.setColor(QPalette.Disabled, role, _qcolor(pal.disabled_text))
    result.setColor(QPalette.Disabled, QPalette.Base, _qcolor(pal.disabled_bg))
    result.setColor(QPalette.Disabled, QPalette.Button, _qcolor(pal.disabled_bg))
    result.setColor(QPalette.Disabled, QPalette.Highlight, _qcolor(pal.disabled_bg))
    return result


class ThemeManager(QObject):
    """Активная тема приложения."""

    theme_changed = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._theme_id: str = tokens.DEFAULT_THEME_ID

    # -- состояние ------------------------------------------------------ #
    @property
    def theme_id(self) -> str:
        return self._theme_id

    @property
    def theme_name(self) -> str:
        return tokens.THEME_NAMES[self._theme_id]

    @property
    def palette(self) -> tokens.Palette:
        return tokens.get_palette(self._theme_id)

    def is_dark(self) -> bool:
        return self.palette.is_dark

    def current_theme(self) -> str:
        return self.theme_name

    def color(self, role: str) -> QColor:
        return QColor(self.palette.get(role))

    def color_hex(self, role: str) -> str:
        return self.palette.get(role)

    def set_theme(self, theme) -> str:
        """Только запоминает тему без применения к приложению."""
        self._theme_id = tokens.normalize_theme_id(theme, self._theme_id)
        return self.theme_name


theme_manager = ThemeManager()


def current_theme() -> str:
    """Каноническое имя активной темы."""
    return theme_manager.theme_name


def current_theme_id() -> str:
    return theme_manager.theme_id


def current_palette() -> tokens.Palette:
    return theme_manager.palette


def color(role: str) -> QColor:
    return theme_manager.color(role)


def color_hex(role: str) -> str:
    return theme_manager.color_hex(role)


def repolish(widget) -> None:
    """Перестраивает стиль виджета после смены темы."""
    if widget is None:
        return
    style = widget.style()
    if style is None:
        return
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def refresh_theme_widgets(app=None) -> None:
    """Переполировка всех виджетов приложения."""
    app = app or QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        repolish(widget)
        widget.update()


def apply_theme(target=None, theme=None, *, refresh: bool = True) -> str:
    """
    Применяет тему к QApplication (или к переданному виджету).

    target может быть QApplication/QWidget (как в прежнем apply_theme_to_app)
    или строкой с именем темы. Возвращает каноническое имя темы.
    """
    if isinstance(target, str):
        theme = target
        target = None
    app = QApplication.instance()
    name = tokens.normalize_theme_id(theme, theme_manager.theme_id)
    theme_manager._theme_id = name
    pal = tokens.palette(name)

    style = qss.render_qss(name)
    if isinstance(target, QApplication) or target is None:
        if app is not None:
            app.setStyle("Fusion")
            app.setPalette(build_palette(name, app.palette()))
            app.setStyleSheet(style)
    else:
        target.setPalette(build_palette(name))
        target.setStyleSheet(style)

    if refresh and app is not None:
        refresh_theme_widgets(app)
    theme_manager.theme_changed.emit(theme_manager.theme_name)
    return theme_manager.theme_name


__all__ = [
    "ThemeManager",
    "apply_theme",
    "build_palette",
    "color",
    "color_hex",
    "current_palette",
    "current_theme",
    "current_theme_id",
    "refresh_theme_widgets",
    "repolish",
    "theme_manager",
]
