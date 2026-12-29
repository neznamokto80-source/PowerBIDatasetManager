#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Мастер создания Telegram-бота: инструкция, открытие @BotFather,
проверка токена и определение Chat ID.
"""

from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QMessageBox, QCheckBox, QGroupBox, QWidget
)

from src.utils.telegram_client import TelegramClient


class TelegramBotWizard(QDialog):
    """Пошаговый помощник: создать бота в BotFather, проверить токен, найти Chat ID."""

    def __init__(self, parent=None, token: str = '', chat_id: str = ''):
        super().__init__(parent)
        self.setWindowTitle("Создание Telegram-бота")
        self.resize(560, 460)
        self._token = token or ''
        self._chat_id = chat_id or ''
        self._poll_timer = None
        self._poll_attempts = 0

        root = QVBoxLayout(self)

        # Шаг 1 — инструкция
        step1 = QGroupBox("Шаг 1. Создайте бота в @BotFather")
        l1 = QVBoxLayout(step1)
        info = QLabel(
            "1. Нажмите «Открыть @BotFather» (откроется Telegram).\n"
            "2. Отправьте команду /newbot.\n"
            "3. Задайте имя бота и username, заканчивающийся на «bot».\n"
            "4. Скопируйте токен, который пришлёт BotFather."
        )
        info.setWordWrap(True)
        l1.addWidget(info)
        open_btn = QPushButton("Открыть @BotFather")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://t.me/BotFather")))
        l1.addWidget(open_btn)
        root.addWidget(step1)

        # Шаг 2 — токен
        step2 = QGroupBox("Шаг 2. Проверьте токен")
        l2 = QVBoxLayout(step2)
        row2 = QHBoxLayout()
        self._token_edit = QLineEdit()
        self._token_edit.setPlaceholderText("Токен от BotFather (например, 123456:ABC-DEF...)")
        self._token_edit.setEchoMode(QLineEdit.Password)
        self._token_edit.setText(self._token)
        row2.addWidget(self._token_edit, 1)
        self._show_token = QCheckBox("Показать")
        self._show_token.toggled.connect(
            lambda checked: self._token_edit.setEchoMode(
                QLineEdit.Normal if checked else QLineEdit.Password
            )
        )
        row2.addWidget(self._show_token)
        l2.addLayout(row2)
        check_btn = QPushButton("Проверить токен")
        check_btn.clicked.connect(self._check_token)
        l2.addWidget(check_btn)
        self._token_status = QLabel("—")
        self._token_status.setWordWrap(True)
        l2.addWidget(self._token_status)
        root.addWidget(step2)

        # Шаг 3 — Chat ID
        step3 = QGroupBox("Шаг 3. Определите Chat ID")
        l3 = QVBoxLayout(step3)
        hint = QLabel(
            "Напишите боту любое сообщение (или добавьте его в нужный чат и "
            "отправьте сообщение). Затем нажмите «Определить Chat ID»."
        )
        hint.setWordWrap(True)
        l3.addWidget(hint)
        row3 = QHBoxLayout()
        self._chat_edit = QLineEdit()
        self._chat_edit.setPlaceholderText("Chat ID")
        self._chat_edit.setText(self._chat_id)
        row3.addWidget(self._chat_edit, 1)
        find_btn = QPushButton("Определить Chat ID")
        find_btn.clicked.connect(self._start_find_chat)
        row3.addWidget(find_btn)
        l3.addLayout(row3)
        self._chat_status = QLabel("—")
        self._chat_status.setWordWrap(True)
        l3.addWidget(self._chat_status)
        root.addWidget(step3)

        # Кнопки
        btns = QHBoxLayout()
        apply_btn = QPushButton("Применить")
        apply_btn.clicked.connect(self._on_apply)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(apply_btn)
        btns.addWidget(cancel_btn)
        root.addLayout(btns)

    def _on_apply(self):
        token = self._token_edit.text().strip()
        if not token:
            QMessageBox.warning(self, "Telegram-бот", "Введите токен бота.")
            return
        self._token = token
        self._chat_id = self._chat_edit.text().strip()
        self.accept()

    def get_token(self):
        return self._token

    def get_chat_id(self):
        return self._chat_id

    def _check_token(self):
        token = self._token_edit.text().strip()
        if not token:
            self._token_status.setText("Введите токен бота.")
            return
        try:
            me = TelegramClient(token).get_me()
            username = me.get('username', '')
            first_name = me.get('first_name', '')
            self._token = token
            self._token_status.setText(f"✓ Бот найден: @{username} ({first_name})")
        except Exception as e:
            self._token_status.setText(f"✗ {e}")

    def _start_find_chat(self):
        token = self._token_edit.text().strip()
        if not token:
            self._chat_status.setText("Сначала введите и проверьте токен.")
            return
        self._poll_attempts = 0
        self._chat_status.setText("Ожидание сообщения боту... Напишите боту сообщение.")
        if self._poll_timer is None:
            self._poll_timer = QTimer(self)
            self._poll_timer.timeout.connect(self._poll_chat)
        self._poll_timer.start(2000)
        self._poll_chat()

    def _poll_chat(self):
        self._poll_attempts += 1
        token = self._token_edit.text().strip()
        try:
            client = TelegramClient(token, timeout=10)
            found = client.find_chat()
            if found:
                chat_id, title = found
                self._chat_id = chat_id
                self._chat_edit.setText(chat_id)
                self._chat_status.setText(f"✓ Найден чат: {title or chat_id} (Chat ID: {chat_id})")
                self._stop_poll()
                return
        except Exception as e:
            self._chat_status.setText(f"✗ {e}")
            self._stop_poll()
            return
        if self._poll_attempts >= 30:
            self._chat_status.setText(
                "Chat ID не найден. Напишите боту сообщение и нажмите ещё раз."
            )
            self._stop_poll()
        else:
            self._chat_status.setText(
                f"Ожидание сообщения боту... (попытка {self._poll_attempts}/30)"
            )

    def _stop_poll(self):
        if self._poll_timer is not None:
            self._poll_timer.stop()

    def closeEvent(self, event):
        self._stop_poll()
        super().closeEvent(event)
