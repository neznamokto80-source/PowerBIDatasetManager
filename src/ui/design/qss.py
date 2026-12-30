#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор QSS (по образцу CMDB).

Один шаблон для всех тем: цвета подставляются из палитры темы
(ui.design.tokens). В QSS нет «сырых» hex-цветов.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

from . import tokens

_ASSETS_DIR = Path(__file__).resolve().parents[3] / "assets"


def _asset_url(filename: str) -> str:
    path = (_ASSETS_DIR / filename).as_posix()
    return f"url({path})"


QSS_TEMPLATE = Template(
    """
/* ------------------------------------------------------------------ */
/*  База                                                               */
/* ------------------------------------------------------------------ */
QMainWindow, QDialog, QWidget {
    background-color: $bg;
    color: $text;
    font-family: "$font_family";
    font-size: 12px;
}
QMainWindow {
    background-color: $bg;
}
QToolTip, QLabel#tooltip {
    background-color: $tooltip_bg;
    color: $tooltip_text;
    border: 1px solid $tooltip_border;
    border-radius: $radius_sm;
    padding: 6px 8px;
}

/* ------------------------------------------------------------------ */
/*  Боковая панель                                                     */
/* ------------------------------------------------------------------ */
#sidebar {
    background-color: $sidebar;
    border-right: 1px solid $sidebar_border;
}
#sidebar QWidget {
    background-color: transparent;
}
#sidebar_scroll {
    background-color: $sidebar;
    border: none;
}
#sidebar_scroll > QWidget > QWidget {
    background-color: $sidebar;
}
#sidebar_title {
    color: $text;
    font-size: 15px;
    font-weight: 600;
}
#sidebar QLabel {
    color: $text;
}
#sidebar_separator {
    background-color: $border;
    border: none;
    max-height: 1px;
    min-height: 1px;
}
#sidebar QPushButton {
    background-color: transparent;
    color: $sidebar_text;
    border: 1px solid transparent;
    border-radius: $radius_md;
    padding: 7px 10px;
    text-align: left;
    font-size: 14px;
}
#sidebar QPushButton:hover {
    background-color: $sidebar_hover;
    border: 1px solid $border;
}
#sidebar QPushButton:pressed {
    background-color: $pressed;
}
#sidebar QPushButton:checked {
    background-color: $sidebar_selected;
    color: $sidebar_selected_text;
    border: 1px solid $accent;
}
#sidebar QPushButton:disabled {
    color: $disabled_text;
    border-color: transparent;
}

#content_area {
    background-color: $bg;
}
#log_frame {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: $radius_lg;
}
#log_area {
    background-color: $bg;
    color: $code_text;
    border: none;
    font-family: "$font_mono";
    font-size: 12px;
    padding: 4px;
}

/* ------------------------------------------------------------------ */
/*  Группы, подписи, заголовки                                         */
/* ------------------------------------------------------------------ */
QGroupBox {
    background-color: $group_bg;
    border: 1px solid $group_border;
    border-radius: $radius_lg;
    margin-top: 12px;
    padding-top: 12px;
    padding-left: 8px;
    padding-right: 8px;
    padding-bottom: 8px;
    font-size: 14px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: $group_title;
    background-color: $bg;
}
QGroupBox#icon_group::title {
    left: 8px;
    padding: 0 6px 0 26px;
    color: $group_title;
}
#sidebar QGroupBox::title {
    background-color: $sidebar;
}
QLabel {
    background-color: transparent;
}
QLabel#subtitle {
    color: $muted_text;
    font-size: 12px;
}
QLabel#section_title {
    color: $text;
    font-size: 16px;
    font-weight: 600;
}
QLabel#hint, QLabel#muted {
    color: $muted_text;
}

/* ------------------------------------------------------------------ */
/*  Метрики, пустые состояния, уведомления                             */
/* ------------------------------------------------------------------ */
QFrame#kpi_card {
    background-color: $card_bg;
    border: 1px solid $card_border;
    border-radius: $radius_xl;
}
QFrame#kpi_card:hover {
    border: 1px solid $border_strong;
}
QLabel#kpi_value {
    color: $accent;
    font-size: 20px;
    font-weight: 600;
}
QLabel#kpi_caption {
    color: $muted_text;
    font-size: 12px;
}
QFrame#empty_state {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: $radius_lg;
}
QLabel#empty_title {
    color: $text;
    font-size: 20px;
    font-weight: 600;
}
QLabel#empty_hint {
    color: $muted_text;
    font-size: 13px;
}
QTextBrowser#help_text {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: $radius_lg;
    padding: 12px;
    font-size: 13px;
}
QLabel#toast {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    border-left: 4px solid $accent;
    border-radius: $radius_md;
    padding: 10px 14px;
    font-size: 14px;
}
QLabel#toast[kind="success"] {
    border-left: 4px solid $success;
}
QLabel#toast[kind="error"], QLabel#toast[kind="danger"] {
    border-left: 4px solid $danger;
}
QLabel#toast[kind="warning"] {
    border-left: 4px solid $warning;
}

/* ------------------------------------------------------------------ */
/*  Кнопки                                                             */
/* ------------------------------------------------------------------ */
QPushButton {
    background-color: $button_bg;
    color: $button_text;
    border: 1px solid $button_border;
    border-radius: $radius_md;
    padding: 8px 14px;
    font-size: 14px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: $button_hover;
    border: 1px solid $border_strong;
}
QPushButton:pressed {
    background-color: $button_pressed;
}
QPushButton:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $disabled_border;
}
QPushButton#primary {
    background-color: $accent;
    color: $accent_text;
    border: 1px solid $accent;
    font-weight: 600;
}
QPushButton#primary:hover {
    background-color: $accent_hover;
    border: 1px solid $accent_hover;
    color: $accent_text;
}
QPushButton#primary:pressed {
    background-color: $accent_pressed;
    border: 1px solid $accent_pressed;
}
QPushButton#primary:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $disabled_border;
}
QPushButton#secondary {
    background-color: $surface_2;
    color: $text;
    border: 1px solid $border;
}
QPushButton#secondary:hover {
    background-color: $hover;
    border: 1px solid $border_strong;
}
QPushButton#danger {
    background-color: $danger_button_bg;
    color: $danger_text;
    border: 1px solid $danger;
    font-weight: 600;
}
QPushButton#danger:hover {
    background-color: $danger_hover;
    border: 1px solid $danger_hover;
}
QPushButton#danger:pressed {
    background-color: $danger_pressed;
}
QPushButton#danger:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $disabled_border;
}
QPushButton:flat {
    background-color: transparent;
    border: none;
}

/* ------------------------------------------------------------------ */
/*  Поля ввода                                                         */
/* ------------------------------------------------------------------ */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit {
    background-color: $input_bg;
    color: $input_text;
    border: 1px solid $input_border;
    border-radius: $radius_md;
    padding: 6px 10px;
    selection-background-color: $accent;
    selection-color: $accent_text;
    font-size: 14px;
}
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover,
QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {
    border: 1px solid $input_hover_border;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus,
QComboBox:on {
    border: 1px solid $focus;
}
QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background-color: $input_disabled_bg;
    color: $input_disabled_text;
    border: 1px solid $disabled_border;
}
QLineEdit:read-only, QLineEdit[readOnly="true"] {
    background-color: $input_readonly_bg;
    color: $input_readonly_text;
}
QComboBox {
    background-color: $input_bg;
    color: $input_text;
    border: 1px solid $input_border;
    border-radius: $radius_md;
    padding: 6px 28px 6px 10px;
    font-size: 14px;
    min-height: 20px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
    background: transparent;
}
QComboBox::down-arrow {
    image: $arrow_down;
    width: 12px;
    height: 12px;
}
QComboBox#name_filter::drop-down {
    width: 0px;
    border: none;
}
QComboBox#name_filter::down-arrow {
    image: none;
    width: 0px;
    height: 0px;
}
QToolButton#name_filter_dropdown {
    background-color: transparent;
    border: none;
    border-radius: 4px;
}
QToolButton#name_filter_dropdown:hover {
    background-color: $hover;
}
QToolButton#name_filter_dropdown:pressed {
    background-color: $pressed;
}
QComboBox QAbstractItemView {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 4px;
    outline: none;
    selection-background-color: $selected;
    selection-color: $selected_text;
    font-size: 14px;
}
QComboBox QAbstractItemView::item {
    min-height: 28px;
    padding: 0 8px;
}
QComboBox QAbstractItemView::item:hover {
    background-color: $hover;
}
QComboBox QAbstractItemView::item:selected {
    background-color: $selected;
    color: $selected_text;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background-color: transparent;
    border: none;
    width: 18px;
}
QSpinBox::up-arrow, QSpinBox::down-arrow,
QDoubleSpinBox::up-arrow, QDoubleSpinBox::down-arrow {
    width: 10px;
    height: 10px;
}

/* ------------------------------------------------------------------ */
/*  Флажки и переключатели                                             */
/* ------------------------------------------------------------------ */
QCheckBox, QRadioButton {
    color: $text;
    spacing: 8px;
    font-size: 14px;
    background-color: transparent;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: 16px;
    height: 16px;
    background-color: $checkbox_bg;
    border: 1px solid $checkbox_border;
    border-radius: 4px;
}
QRadioButton::indicator {
    border-radius: 8px;
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {
    border: 1px solid $accent;
}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background-color: $checkbox_checked_bg;
    border: 1px solid $checkbox_checked_border;
}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {
    background-color: $disabled_bg;
    border: 1px solid $disabled_border;
}

/* ------------------------------------------------------------------ */
/*  Таблицы, деревья, списки                                           */
/* ------------------------------------------------------------------ */
QTableWidget, QTableView, QTreeWidget, QTreeView, QListWidget, QListView {
    background-color: $table_bg;
    alternate-background-color: $table_alt;
    color: $table_text;
    border: 1px solid $table_border;
    border-radius: $radius_lg;
    gridline-color: $table_grid;
    outline: none;
    selection-background-color: $table_selected;
    selection-color: $table_selected_text;
    font-size: 12px;
}
QTableWidget::item, QTableView::item {
    padding: 4px 6px;
}
QTableWidget::item:hover, QTableView::item:hover,
QTreeWidget::item:hover, QTreeView::item:hover,
QListWidget::item:hover, QListView::item:hover {
    background-color: $hover;
}
QTableWidget::item:selected, QTableView::item:selected,
QTreeWidget::item:selected, QTreeView::item:selected,
QListWidget::item:selected, QListView::item:selected {
    background-color: $selected;
    color: $selected_text;
}
QHeaderView {
    background-color: $table_header_bg;
    border: none;
}
QHeaderView::section {
    background-color: $table_header_bg;
    color: $table_header_text;
    border: none;
    border-right: 1px solid $table_grid;
    border-bottom: 1px solid $table_border;
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 600;
}
QHeaderView::section:last {
    border-right: none;
}
QHeaderView::section:hover {
    background-color: $surface_2;
}
QTableCornerButton::section {
    background-color: $table_header_bg;
    border: none;
    border-bottom: 1px solid $table_border;
}
QTreeView::branch {
    background-color: transparent;
}
QListWidget::item, QListView::item {
    padding: 4px 6px;
}

/* ------------------------------------------------------------------ */
/*  Вкладки                                                            */
/* ------------------------------------------------------------------ */
QTabWidget::pane {
    background-color: $tab_pane_bg;
    border: 1px solid $tab_border;
    border-radius: $radius_lg;
    top: -1px;
}
QTabBar {
    background-color: transparent;
    qproperty-drawBase: 0;
    font-size: 14px;
}
QTabBar::tab {
    background-color: $tab_bg;
    color: $tab_text;
    border: 1px solid $tab_border;
    border-bottom: 2px solid transparent;
    border-top-left-radius: $radius_md;
    border-top-right-radius: $radius_md;
    padding: 8px 16px;
    margin-right: 2px;
    font-size: 14px;
    min-height: 20px;
}
QTabBar::tab:hover {
    background-color: $tab_hover_bg;
    color: $tab_hover_text;
}
QTabBar::tab:selected {
    background-color: $tab_pane_bg;
    color: $tab_selected_text;
    border: 1px solid $tab_border;
    border-bottom: 2px solid $accent;
}
QTabBar::tab:disabled {
    color: $disabled_text;
}

/* ------------------------------------------------------------------ */
/*  Разделители, прогресс, статус, меню                                */
/* ------------------------------------------------------------------ */
QSplitter::handle {
    background-color: $splitter;
}
QSplitter::handle:horizontal {
    width: 1px;
}
QSplitter::handle:vertical {
    height: 1px;
}
QSplitter::handle:hover {
    background-color: $splitter_hover;
}
QProgressBar {
    background-color: $input_bg;
    border: 1px solid $border;
    border-radius: $radius_sm;
    text-align: center;
    color: $text;
    font-size: 11px;
}
QProgressBar::chunk {
    background-color: $accent;
    border-radius: $radius_sm;
}
QStatusBar {
    background-color: $statusbar_bg;
    color: $statusbar_text;
    border-top: 1px solid $statusbar_border;
    font-size: 12px;
}
QStatusBar QLabel {
    color: $statusbar_muted;
}
QMenuBar {
    background-color: $menubar_bg;
    color: $menubar_text;
    border-bottom: 1px solid $border;
}
QMenuBar::item {
    background-color: transparent;
    padding: 6px 10px;
}
QMenuBar::item:selected {
    background-color: $menu_selected_bg;
}
QMenu {
    background-color: $menu_bg;
    color: $menu_text;
    border: 1px solid $menu_border;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 12px;
    border-radius: $radius_sm;
    background-color: transparent;
}
QMenu::item:selected {
    background-color: $menu_selected_bg;
    color: $menu_selected_text;
}
QMenu::item:disabled {
    color: $disabled_text;
}
QMenu::separator {
    height: 1px;
    background-color: $border;
    margin: 4px 8px;
}

/* ------------------------------------------------------------------ */
/*  Диалоги                                                            */
/* ------------------------------------------------------------------ */
QDialog, QMessageBox {
    background-color: $bg;
    color: $text;
}
QMessageBox QLabel {
    color: $text;
}

/* ------------------------------------------------------------------ */
/*  Полосы прокрутки                                                   */
/* ------------------------------------------------------------------ */
QScrollBar:vertical {
    background: $scrollbar_bg;
    width: 12px;
    margin: 2px;
    border: none;
}
QScrollBar::handle:vertical {
    background: $scrollbar_handle;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: $scrollbar_handle_hover;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
    background: none;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}
QScrollBar:horizontal {
    background: $scrollbar_bg;
    height: 12px;
    margin: 2px;
    border: none;
}
QScrollBar::handle:horizontal {
    background: $scrollbar_handle;
    min-width: 28px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal:hover {
    background: $scrollbar_handle_hover;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
    background: none;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
}
"""
)


def render_qss(theme=None) -> str:
    """Собирает QSS для темы (None — тема по умолчанию)."""
    pal = tokens.palette(theme)
    values = pal.as_dict()
    values.update(
        {
            "font_family": tokens.FONT_FAMILY,
            "font_mono": tokens.FONT_MONO,
            "radius_sm": f"{tokens.RADIUS['sm']}px",
            "radius_md": f"{tokens.RADIUS['md']}px",
            "radius_lg": f"{tokens.RADIUS['lg']}px",
            "radius_xl": f"{tokens.RADIUS['xl']}px",
            "arrow_down": _asset_url(
                "arrow_down_light.png" if pal.is_dark else "arrow_down_dark.png"
            ),
        }
    )
    return QSS_TEMPLATE.substitute(values)


__all__ = ["QSS_TEMPLATE", "render_qss"]
