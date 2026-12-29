#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Темы оформления для GUI Power BI Dataset Monitor & Manager.

Спокойные палитры: приглушённые цвета, без сплошной заливки строк,
без рамок по умолчанию у полей и таблиц. Шкала шрифтов 12/14/16/20 px.
"""

# ======================================================================
# ТЁМНАЯ ТЕМА (спокойная)
# ======================================================================

DARK_THEME = """
QMainWindow { background-color: #1e1f29; }
QWidget { background-color: #1e1f29; color: #d5d9e8; font-size: 12px; }

/* --- Боковая панель --- */
#sidebar { background-color: #191a23; border-right: none; }
#sidebar QPushButton { background-color: transparent; color: #d5d9e8; border: none; border-radius: 8px; padding: 8px 12px; text-align: left; font-size: 14px; font-weight: 400; }
#sidebar QPushButton:hover { background-color: #262838; }
#sidebar QPushButton:checked { background-color: #2a2d42; color: #7aa2f7; font-weight: 600; border-left: 3px solid #7aa2f7; }
#sidebar_title { color: #d5d9e8; font-size: 16px; font-weight: 700; padding: 16px; }
#sidebar_separator { background-color: #2c2e40; max-height: 1px; min-height: 1px; }
#content_area { background-color: #1e1f29; }
#log_frame { background-color: #191a23; border-top: none; }

/* --- Группы --- */
QGroupBox { background-color: #232532; border: none; border-radius: 10px; margin-top: 16px; padding: 16px 12px 12px 12px; font-size: 14px; font-weight: 600; color: #d5d9e8; }
QGroupBox::title { subcontrol-origin: margin; left: 16px; padding: 0 8px; color: #b8bfd6; }
QGroupBox#icon_group::title { left: 30px; }

/* --- Метки --- */
QLabel { background-color: transparent; color: #d5d9e8; font-size: 12px; }
QLabel#subtitle { color: #8c91a8; font-size: 12px; }
QLabel#section_title { color: #d5d9e8; font-size: 16px; font-weight: 700; }
QLabel#tooltip { color: #8c91a8; font-size: 12px; }

/* --- KPI-карточки --- */
QFrame#kpi_card { background-color: #262838; border: none; border-radius: 10px; }
QFrame#kpi_card:hover { background-color: #2c2f44; }
QLabel#kpi_value { font-size: 20px; font-weight: 700; color: #e6e9f4; }
QLabel#kpi_caption { font-size: 12px; color: #8c91a8; }

/* --- Пустые состояния --- */
QFrame#empty_state { background-color: #232532; border-radius: 10px; }
QLabel#empty_title { font-size: 20px; font-weight: 700; color: #e6e9f4; }
QLabel#empty_hint { font-size: 14px; color: #8c91a8; }

/* --- Бейдж режима --- */
QLabel#mode_badge { border-radius: 10px; padding: 4px 12px; font-size: 12px; font-weight: 600; background-color: #2c2e40; color: #8c91a8; }
QLabel#mode_badge[mode="cloud"] { background-color: rgba(122, 162, 247, 0.18); color: #7aa2f7; }
QLabel#mode_badge[mode="server"] { background-color: rgba(143, 191, 138, 0.18); color: #8fbf8a; }

/* --- Кнопки --- */
QPushButton { background-color: #2c2e40; color: #d5d9e8; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; }
QPushButton:hover { background-color: #363950; }
QPushButton:pressed { background-color: #40445e; }
QPushButton:disabled { background-color: #252736; color: #6b7088; }
QPushButton#primary { background-color: #5b7fd6; color: #ffffff; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; font-weight: 600; }
QPushButton#primary:hover { background-color: #6b8fe6; }
QPushButton#primary:pressed { background-color: #4d6fc4; }
QPushButton#primary:disabled { background-color: #2c2e40; color: #6b7088; }
QPushButton#secondary { background-color: #2c2e40; color: #d5d9e8; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; }
QPushButton#secondary:hover { background-color: #363950; }
QPushButton#danger { background-color: rgba(224, 138, 151, 0.14); color: #e08a97; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; font-weight: 600; }
QPushButton#danger:hover { background-color: rgba(224, 138, 151, 0.28); }
QPushButton#danger:pressed { background-color: rgba(224, 138, 151, 0.4); }

/* --- Поля ввода (без обводок по умолчанию) --- */
QLineEdit { background-color: #2a2c3c; color: #d5d9e8; border: none; border-radius: 8px; padding: 8px 12px; font-size: 14px; selection-background-color: #5b7fd6; }
QLineEdit:focus { background-color: #303348; }
QTextEdit, QPlainTextEdit { background-color: #232532; color: #d5d9e8; border: none; border-radius: 8px; padding: 8px; font-size: 12px; selection-background-color: #5b7fd6; }
QSpinBox, QDoubleSpinBox { background-color: #2a2c3c; color: #d5d9e8; border: none; border-radius: 8px; padding: 4px 8px; font-size: 14px; }
QComboBox { background-color: #2a2c3c; color: #d5d9e8; border: none; border-radius: 8px; padding: 8px 12px; font-size: 14px; min-width: 120px; }
QComboBox:hover { background-color: #303348; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background-color: #2a2c3c; color: #d5d9e8; border: none; selection-background-color: #363950; outline: none; }

/* --- Флажки и переключатели --- */
QCheckBox { background-color: transparent; color: #d5d9e8; spacing: 8px; font-size: 14px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4a4e68; background-color: transparent; }
QCheckBox::indicator:checked { border-color: #5b7fd6; background-color: #5b7fd6; }
QCheckBox::indicator:hover { border-color: #7aa2f7; }
QRadioButton { background-color: transparent; color: #d5d9e8; spacing: 8px; font-size: 14px; }
QRadioButton::indicator { width: 16px; height: 16px; border-radius: 8px; border: 1px solid #4a4e68; background-color: transparent; }
QRadioButton::indicator:checked { border-color: #5b7fd6; background-color: #5b7fd6; }
QRadioButton::indicator:hover { border-color: #7aa2f7; }

/* --- Таблицы --- */
QTableWidget, QTableView { background-color: #232532; alternate-background-color: #262939; color: #d5d9e8; border: none; border-radius: 10px; gridline-color: transparent; font-size: 12px; selection-background-color: rgba(91, 127, 214, 0.28); outline: none; }
QTableWidget::item, QTableView::item { padding: 8px; border: none; }
QTableWidget::item:hover, QTableView::item:hover { background-color: rgba(122, 162, 247, 0.10); }
QTableWidget::item:selected, QTableView::item:selected { background-color: rgba(91, 127, 214, 0.28); color: #eef0f8; }
QHeaderView::section { background-color: #1c1d28; color: #b8bfd6; border: none; border-bottom: 1px solid #2c2e40; padding: 8px; font-weight: 600; font-size: 12px; }
QTableCornerButton::section { background-color: #1c1d28; border: none; }

/* --- Дерево --- */
QTreeWidget, QTreeView { background-color: #232532; alternate-background-color: #262939; color: #d5d9e8; border: none; border-radius: 10px; font-size: 12px; selection-background-color: rgba(91, 127, 214, 0.28); outline: none; }
QTreeWidget::item, QTreeView::item { padding: 8px; }
QTreeWidget::item:selected, QTreeView::item:selected { background-color: rgba(91, 127, 214, 0.28); color: #eef0f8; }
QTreeWidget::branch, QTreeView::branch { background-color: transparent; }

/* --- Списки --- */
QListWidget, QListView { background-color: #232532; color: #d5d9e8; border: none; border-radius: 8px; font-size: 14px; selection-background-color: rgba(91, 127, 214, 0.28); outline: none; }
QListWidget::item, QListView::item { padding: 8px; }
QListWidget::item:selected, QListView::item:selected { background-color: rgba(91, 127, 214, 0.28); color: #eef0f8; }

/* --- Вкладки --- */
QTabWidget::pane { border: none; border-radius: 10px; background-color: #1e1f29; }
QTabBar::tab { background-color: transparent; color: #8c91a8; border: none; border-bottom: 3px solid transparent; padding: 8px 16px; font-size: 14px; font-weight: 400; margin-right: 8px; }
QTabBar::tab:selected { color: #e6e9f4; font-weight: 600; border-bottom-color: #7aa2f7; background-color: #262838; border-top-left-radius: 8px; border-top-right-radius: 8px; }
QTabBar::tab:hover { color: #d5d9e8; }

/* --- Сплиттер --- */
QSplitter::handle { background-color: #2c2e40; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }
QSplitter::handle:hover { background-color: #5b7fd6; }

/* --- Прогресс-бар --- */
QProgressBar { background-color: #2a2c3c; color: #d5d9e8; border: none; border-radius: 6px; text-align: center; font-size: 12px; }
QProgressBar::chunk { background-color: #5b7fd6; border-radius: 6px; }

/* --- Статус-бар --- */
QStatusBar { background-color: #191a23; color: #8c91a8; border-top: none; font-size: 12px; padding: 4px 16px; }
QStatusBar::item { border: none; }

/* --- Диалоги --- */
QDialog { background-color: #1e1f29; }
QMessageBox { background-color: #1e1f29; }
QMessageBox QLabel { color: #d5d9e8; }

/* --- Подсказки --- */
QToolTip { background-color: #2c2e40; color: #e6e9f4; border: none; border-radius: 6px; padding: 6px; font-size: 12px; }

/* --- Поле лога --- */
#log_area { background-color: #161720; border: none; border-radius: 0; font-family: 'Cascadia Code', 'Consolas', monospace; font-size: 12px; color: #c8cde0; padding: 8px 16px; }

/* --- Всплывающие уведомления --- */
QLabel#toast { background-color: #2c2e40; color: #e6e9f4; border-radius: 8px; padding: 8px 16px; font-size: 14px; font-weight: 600; border-left: 4px solid #7aa2f7; }
QLabel#toast[kind="success"] { border-left-color: #8fbf8a; }
QLabel#toast[kind="error"] { border-left-color: #e08a97; }

/* --- Прокрутки --- */
QScrollBar:vertical { background-color: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background-color: #3a3d55; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background-color: #4a4e68; }
QScrollBar:horizontal { background-color: transparent; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background-color: #3a3d55; min-width: 24px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background-color: #4a4e68; }
QScrollBar::add-line, QScrollBar::sub-line { background: none; border: none; height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
"""

# ======================================================================
# СВЕТЛАЯ ТЕМА (спокойная)
# ======================================================================

LIGHT_THEME = """
QMainWindow { background-color: #f4f6fa; }
QWidget { background-color: #f4f6fa; color: #2f3342; font-size: 12px; }

/* --- Боковая панель --- */
#sidebar { background-color: #eaeef5; border-right: none; }
#sidebar QPushButton { background-color: transparent; color: #2f3342; border: none; border-radius: 8px; padding: 8px 12px; text-align: left; font-size: 14px; font-weight: 400; }
#sidebar QPushButton:hover { background-color: #dce3ee; }
#sidebar QPushButton:checked { background-color: #dbe5f7; color: #2f6fde; font-weight: 600; border-left: 3px solid #2f6fde; }
#sidebar_title { color: #2f3342; font-size: 16px; font-weight: 700; padding: 16px; }
#sidebar_separator { background-color: #d3dae6; max-height: 1px; min-height: 1px; }
#content_area { background-color: #f4f6fa; }
#log_frame { background-color: #eaeef5; border-top: none; }

/* --- Группы --- */
QGroupBox { background-color: #ffffff; border: none; border-radius: 10px; margin-top: 16px; padding: 16px 12px 12px 12px; font-size: 14px; font-weight: 600; color: #2f3342; }
QGroupBox::title { subcontrol-origin: margin; left: 16px; padding: 0 8px; color: #4a4f63; }
QGroupBox#icon_group::title { left: 30px; }

/* --- Метки --- */
QLabel { background-color: transparent; color: #2f3342; font-size: 12px; }
QLabel#subtitle { color: #6f7587; font-size: 12px; }
QLabel#section_title { color: #2f3342; font-size: 16px; font-weight: 700; }
QLabel#tooltip { color: #6f7587; font-size: 12px; }

/* --- KPI-карточки --- */
QFrame#kpi_card { background-color: #ffffff; border: none; border-radius: 10px; }
QFrame#kpi_card:hover { background-color: #eef2f9; }
QLabel#kpi_value { font-size: 20px; font-weight: 700; color: #22263a; }
QLabel#kpi_caption { font-size: 12px; color: #6f7587; }

/* --- Пустые состояния --- */
QFrame#empty_state { background-color: #ffffff; border-radius: 10px; }
QLabel#empty_title { font-size: 20px; font-weight: 700; color: #22263a; }
QLabel#empty_hint { font-size: 14px; color: #6f7587; }

/* --- Бейдж режима --- */
QLabel#mode_badge { border-radius: 10px; padding: 4px 12px; font-size: 12px; font-weight: 600; background-color: #dfe4ee; color: #6f7587; }
QLabel#mode_badge[mode="cloud"] { background-color: rgba(47, 111, 222, 0.14); color: #2f6fde; }
QLabel#mode_badge[mode="server"] { background-color: rgba(46, 125, 50, 0.14); color: #2e7d32; }

/* --- Кнопки --- */
QPushButton { background-color: #e4e9f2; color: #2f3342; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; }
QPushButton:hover { background-color: #d8dfeb; }
QPushButton:pressed { background-color: #ccd5e4; }
QPushButton:disabled { background-color: #e9edf4; color: #a0a5b5; }
QPushButton#primary { background-color: #2f6fde; color: #ffffff; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; font-weight: 600; }
QPushButton#primary:hover { background-color: #3c7eee; }
QPushButton#primary:pressed { background-color: #275fbe; }
QPushButton#primary:disabled { background-color: #d8dfeb; color: #a0a5b5; }
QPushButton#secondary { background-color: #e4e9f2; color: #2f3342; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; }
QPushButton#secondary:hover { background-color: #d8dfeb; }
QPushButton#danger { background-color: rgba(201, 59, 77, 0.10); color: #c93b4d; border: none; border-radius: 8px; padding: 8px 16px; font-size: 14px; font-weight: 600; }
QPushButton#danger:hover { background-color: rgba(201, 59, 77, 0.20); }
QPushButton#danger:pressed { background-color: rgba(201, 59, 77, 0.30); }

/* --- Поля ввода (без обводок по умолчанию) --- */
QLineEdit { background-color: #eef1f7; color: #2f3342; border: none; border-radius: 8px; padding: 8px 12px; font-size: 14px; selection-background-color: #2f6fde; }
QLineEdit:focus { background-color: #e5eaf4; }
QTextEdit, QPlainTextEdit { background-color: #ffffff; color: #2f3342; border: none; border-radius: 8px; padding: 8px; font-size: 12px; selection-background-color: #2f6fde; }
QSpinBox, QDoubleSpinBox { background-color: #eef1f7; color: #2f3342; border: none; border-radius: 8px; padding: 4px 8px; font-size: 14px; }
QComboBox { background-color: #eef1f7; color: #2f3342; border: none; border-radius: 8px; padding: 8px 12px; font-size: 14px; min-width: 120px; }
QComboBox:hover { background-color: #e5eaf4; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background-color: #ffffff; color: #2f3342; border: none; selection-background-color: #e4e9f2; outline: none; }

/* --- Флажки и переключатели --- */
QCheckBox { background-color: transparent; color: #2f3342; spacing: 8px; font-size: 14px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #aab3c5; background-color: transparent; }
QCheckBox::indicator:checked { border-color: #2f6fde; background-color: #2f6fde; }
QCheckBox::indicator:hover { border-color: #2f6fde; }
QRadioButton { background-color: transparent; color: #2f3342; spacing: 8px; font-size: 14px; }
QRadioButton::indicator { width: 16px; height: 16px; border-radius: 8px; border: 1px solid #aab3c5; background-color: transparent; }
QRadioButton::indicator:checked { border-color: #2f6fde; background-color: #2f6fde; }
QRadioButton::indicator:hover { border-color: #2f6fde; }

/* --- Таблицы --- */
QTableWidget, QTableView { background-color: #ffffff; alternate-background-color: #f5f8fc; color: #2f3342; border: none; border-radius: 10px; gridline-color: transparent; font-size: 12px; selection-background-color: rgba(47, 111, 222, 0.15); outline: none; }
QTableWidget::item, QTableView::item { padding: 8px; border: none; }
QTableWidget::item:hover, QTableView::item:hover { background-color: rgba(47, 111, 222, 0.06); }
QTableWidget::item:selected, QTableView::item:selected { background-color: rgba(47, 111, 222, 0.15); color: #22263a; }
QHeaderView::section { background-color: #edf1f7; color: #4a4f63; border: none; border-bottom: 1px solid #dfe4ee; padding: 8px; font-weight: 600; font-size: 12px; }
QTableCornerButton::section { background-color: #edf1f7; border: none; }

/* --- Дерево --- */
QTreeWidget, QTreeView { background-color: #ffffff; alternate-background-color: #f5f8fc; color: #2f3342; border: none; border-radius: 10px; font-size: 12px; selection-background-color: rgba(47, 111, 222, 0.15); outline: none; }
QTreeWidget::item, QTreeView::item { padding: 8px; }
QTreeWidget::item:selected, QTreeView::item:selected { background-color: rgba(47, 111, 222, 0.15); color: #22263a; }
QTreeWidget::branch, QTreeView::branch { background-color: transparent; }

/* --- Списки --- */
QListWidget, QListView { background-color: #ffffff; color: #2f3342; border: none; border-radius: 8px; font-size: 14px; selection-background-color: rgba(47, 111, 222, 0.15); outline: none; }
QListWidget::item, QListView::item { padding: 8px; }
QListWidget::item:selected, QListView::item:selected { background-color: rgba(47, 111, 222, 0.15); color: #22263a; }

/* --- Вкладки --- */
QTabWidget::pane { border: none; border-radius: 10px; background-color: #f4f6fa; }
QTabBar::tab { background-color: transparent; color: #6f7587; border: none; border-bottom: 3px solid transparent; padding: 8px 16px; font-size: 14px; font-weight: 400; margin-right: 8px; }
QTabBar::tab:selected { color: #22263a; font-weight: 600; border-bottom-color: #2f6fde; background-color: #ffffff; border-top-left-radius: 8px; border-top-right-radius: 8px; }
QTabBar::tab:hover { color: #2f3342; }

/* --- Сплиттер --- */
QSplitter::handle { background-color: #dfe4ee; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }
QSplitter::handle:hover { background-color: #2f6fde; }

/* --- Прогресс-бар --- */
QProgressBar { background-color: #e4e9f2; color: #2f3342; border: none; border-radius: 6px; text-align: center; font-size: 12px; }
QProgressBar::chunk { background-color: #2f6fde; border-radius: 6px; }

/* --- Статус-бар --- */
QStatusBar { background-color: #eaeef5; color: #6f7587; border-top: none; font-size: 12px; padding: 4px 16px; }
QStatusBar::item { border: none; }

/* --- Диалоги --- */
QDialog { background-color: #f4f6fa; }
QMessageBox { background-color: #f4f6fa; }
QMessageBox QLabel { color: #2f3342; }

/* --- Подсказки --- */
QToolTip { background-color: #2f3342; color: #ffffff; border: none; border-radius: 6px; padding: 6px; font-size: 12px; }

/* --- Поле лога --- */
#log_area { background-color: #ffffff; border: none; border-radius: 0; font-family: 'Cascadia Code', 'Consolas', monospace; font-size: 12px; color: #3a3f52; padding: 8px 16px; }

/* --- Всплывающие уведомления --- */
QLabel#toast { background-color: #2f3342; color: #ffffff; border-radius: 8px; padding: 8px 16px; font-size: 14px; font-weight: 600; border-left: 4px solid #2f6fde; }
QLabel#toast[kind="success"] { border-left-color: #4a9a52; }
QLabel#toast[kind="error"] { border-left-color: #d96577; }

/* --- Прокрутки --- */
QScrollBar:vertical { background-color: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background-color: #c3ccdb; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background-color: #aeb9cc; }
QScrollBar:horizontal { background-color: transparent; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background-color: #c3ccdb; min-width: 24px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background-color: #aeb9cc; }
QScrollBar::add-line, QScrollBar::sub-line { background: none; border: none; height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
"""

# ======================================================================
# СЛОВАРИ ТЕМ
# ======================================================================

THEMES = {
    "Тёмная (Catppuccin Mocha)": DARK_THEME,
    "Светлая (Catppuccin Latte)": LIGHT_THEME,
}

THEME_NAMES = list(THEMES.keys())
DEFAULT_THEME_NAME = "Тёмная (Catppuccin Mocha)"

# ======================================================================
# ЦВЕТА ЛОГА ДЛЯ РАЗНЫХ ТЕМ
# ======================================================================

LOG_COLORS = {
    "dark": {"ok": "#9fcf9a", "error": "#e08a97", "warning": "#dfc07a", "info": "#b9bfd4"},
    "light": {"ok": "#2e7d32", "error": "#c93b4d", "warning": "#a86f1c", "info": "#4f5466"},
}


def get_log_colors(theme_name: str = DEFAULT_THEME_NAME):
    """Возвращает словарь цветов логов для заданной темы."""
    if "Светлая" in theme_name:
        return LOG_COLORS["light"]
    return LOG_COLORS["dark"]
