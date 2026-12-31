#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Неблокирующее окно «Результаты обновления».

Окно не модальное: пользователь может продолжать работу.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QHBoxLayout

from src.utils.stats_calculator import format_duration


class RefreshResultDialog(QDialog):
    """Показывает список результатов обновления и длительность наблюдения."""

    def __init__(self, parent, results, duration_sec=None):
        super().__init__(parent)
        self.setWindowTitle("Обновление завершено")
        self.setModal(False)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        title = QLabel("Результаты обновления")
        title.setObjectName("section_title")
        layout.addWidget(title)

        if duration_sec is not None:
            duration = QLabel(f"Длительность наблюдения: {format_duration(duration_sec)}")
            duration.setObjectName("subtitle")
            layout.addWidget(duration)

        body = QLabel("\n".join(f"• {name}: {status}" for name, status in results))
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(body)

        buttons = QHBoxLayout()
        buttons.addStretch()
        close_btn = QPushButton("Закрыть")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
