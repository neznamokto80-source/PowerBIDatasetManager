#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Обработчик логов для вывода в QTextEdit с цветовой кодировкой и иконками.

Технические строки логгера сокращаются: время + иконка уровня + сообщение.
Поддерживается фильтр по уровню (Все / INFO / WARN / ERROR).
"""

import logging
import time

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtGui import QColor, QTextCursor

from ..ui.themes import get_log_colors, DEFAULT_THEME_NAME

_ICONS = {
    "ok": "✓",
    "error": "✖",
    "warning": "⚠",
    "info": "•",
}

_FILTER_ALLOWED = {
    "": {"ok", "info", "warning", "error"},
    "info": {"ok", "info"},
    "warning": {"warning"},
    "error": {"error"},
}


class QTextEditLogHandler(logging.Handler, QObject):
    """Обработчик логов, который отправляет сообщения в QTextEdit через сигнал."""

    log_signal = pyqtSignal(str, str)  # (текст, уровень)

    def __init__(self, text_edit=None, theme_name=DEFAULT_THEME_NAME):
        logging.Handler.__init__(self)
        QObject.__init__(self)
        self.text_edit = text_edit
        self.theme_name = theme_name
        self.log_colors = get_log_colors(theme_name)
        self._history = []          # [(line, level_key), ...]
        self._filter_key = ""       # "", "info", "warning", "error"
        self._max_history = 2000
        self.log_signal.connect(self._append_log)
        # Атрибут, необходимый для корректного завершения logging.shutdown
        self.flushOnClose = False

    def set_text_edit(self, text_edit):
        """Установить QTextEdit для вывода логов."""
        self.text_edit = text_edit
        self._rerender()

    def set_theme(self, theme_name: str):
        """Обновляет палитру цветов логов при смене темы интерфейса."""
        self.theme_name = theme_name
        self.log_colors = get_log_colors(theme_name)
        self._rerender()

    def set_filter(self, filter_key: str):
        """Устанавливает фильтр по уровню и перерисовывает лог."""
        self._filter_key = filter_key or ""
        self._rerender()

    def clear(self):
        """Очищает историю и текстовое поле."""
        self._history = []
        if self.text_edit is not None:
            self.text_edit.clear()

    @staticmethod
    def _level_to_key(levelno: int) -> str:
        """Преобразует числовой уровень logging в ключ палитры LOG_COLORS."""
        if levelno >= logging.ERROR:
            return "error"
        if levelno == logging.WARNING:
            return "warning"
        return "info"

    def emit(self, record):
        """Переопределение emit для отправки сообщения в UI."""
        try:
            raw = record.getMessage()
            level_key = self._level_to_key(record.levelno)
            if level_key == "info" and raw.strip().startswith("✓"):
                level_key = "ok"
            stamp = time.strftime("%H:%M:%S", time.localtime(record.created))
            icon = _ICONS.get(level_key, "•")
            line = f"{stamp}  {icon} {raw}"
            self._history.append((line, level_key))
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history:]
            if self._passes_filter(level_key):
                self.log_signal.emit(line, level_key)
        except Exception:
            self.handleError(record)

    def _passes_filter(self, level_key: str) -> bool:
        allowed = _FILTER_ALLOWED.get(self._filter_key, _FILTER_ALLOWED[""])
        return level_key in allowed

    def close(self):
        """Корректно закрыть обработчик, отключив сигнал."""
        try:
            self.log_signal.disconnect()
        except Exception:
            pass
        self.text_edit = None
        logging.Handler.close(self)

    def _append_log(self, msg, level_key):
        """Добавить сообщение в QTextEdit с цветом по уровню (в основном потоке)."""
        if self.text_edit is None:
            return
        color_hex = self.log_colors.get(level_key, self.log_colors.get("info", "#6c7086"))
        self.text_edit.setTextColor(QColor(color_hex))
        self.text_edit.append(msg)

        # Прокрутка вниз
        cursor = self.text_edit.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.text_edit.setTextCursor(cursor)
        self.text_edit.ensureCursorVisible()

    def _rerender(self):
        """Перерисовывает лог из истории с учётом фильтра и темы."""
        if self.text_edit is None:
            return
        self.text_edit.clear()
        for line, level_key in self._history:
            if self._passes_filter(level_key):
                self._append_log(line, level_key)
