#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Поле фильтра по названию с выпадающим списком и автоподстановкой.

Пользователь вводит часть слова — выпадающий список показывает названия,
которые содержат этот текст. Регистр не важен. Справа есть кнопка со
стрелкой вниз: нажатие открывает полный список названий.
"""

from PyQt5.QtWidgets import QComboBox, QCompleter, QToolButton
from PyQt5.QtCore import Qt, QSize

from ..icons import get_icon
from ..theme_colors import ThemeColors, get_active_theme


class NameFilterCombo(QComboBox):
    """Редактируемый выпадающий список для фильтра по названию."""

    def __init__(self, parent=None, placeholder=""):
        super(NameFilterCombo, self).__init__(parent)
        self.setObjectName("name_filter")
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMaxVisibleItems(12)
        self.setPlaceholderText(placeholder)
        self.setMinimumWidth(240)
        if self.lineEdit() is not None:
            self.lineEdit().setClearButtonEnabled(True)
            self.lineEdit().setPlaceholderText(placeholder)
            self.lineEdit().setTextMargins(0, 0, 32, 0)
        self._names = []
        self._configure_completer()

        # Кнопка со стрелкой вниз: открывает список названий
        self.dropdown_btn = QToolButton(self)
        self.dropdown_btn.setObjectName("name_filter_dropdown")
        self.dropdown_btn.setCursor(Qt.PointingHandCursor)
        self.dropdown_btn.setToolTip("Показать список названий")
        self.dropdown_btn.setFocusPolicy(Qt.NoFocus)
        self.dropdown_btn.setFixedSize(28, 28)
        self.dropdown_btn.setIconSize(QSize(16, 16))
        self._update_dropdown_icon()
        self.dropdown_btn.clicked.connect(self._show_dropdown)
        self._place_dropdown()

    def _update_dropdown_icon(self):
        color = ThemeColors.get_icon_color(get_active_theme())
        self.dropdown_btn.setIcon(get_icon('chevron_down', color))

    def _show_dropdown(self):
        """Открывает выпадающий список всех названий."""
        self.setFocus()
        completer = self.completer()
        if completer is not None:
            # Пустой префикс при MatchContains показывает все названия.
            completer.setCompletionPrefix("")
            completer.complete()
        else:
            self.showPopup()

    def _place_dropdown(self):
        if not hasattr(self, 'dropdown_btn'):
            return
        size = self.dropdown_btn.size()
        x = max(0, self.width() - size.width() - 4)
        y = max(0, (self.height() - size.height()) // 2)
        self.dropdown_btn.move(x, y)
        self.dropdown_btn.raise_()

    def resizeEvent(self, event):
        super(NameFilterCombo, self).resizeEvent(event)
        self._place_dropdown()

    def _configure_completer(self):
        """Автоподстановка: без учёта регистра, вхождение в любом месте."""
        completer = self.completer()
        if completer is None:
            completer = QCompleter(self.model(), self)
            self.setCompleter(completer)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)

    def update_names(self, names):
        """Обновляет варианты, сохраняя введённый текст."""
        text = self.currentText()
        unique = sorted({str(name) for name in names if name})
        self._names = unique
        self.blockSignals(True)
        self.clear()
        self.addItems(unique)
        self.setCurrentIndex(-1)
        self.setEditText(text)
        self.blockSignals(False)
        self._configure_completer()

    def names(self):
        """Текущий список вариантов."""
        return list(self._names)

    def filter_text(self):
        """Текст фильтра без пробелов по краям."""
        return (self.currentText() or '').strip()

    def set_filter_text(self, text):
        """Устанавливает текст без вызова обработчиков."""
        self.blockSignals(True)
        self.setCurrentIndex(-1)
        self.setEditText(text or '')
        self.blockSignals(False)
