#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Окно настроек приложения: общие (тема, сырые логи, интервал мониторинга),
Telegram, Email, рассылки.
"""

import logging

from PyQt5.QtCore import QTime, Qt
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QTabWidget,
    QLabel, QLineEdit, QPushButton, QCheckBox, QComboBox, QTimeEdit,
    QFileDialog, QMessageBox, QTextEdit, QWidget, QSpinBox, QRadioButton
)

from src.core.settings_manager import SettingsManager
from src.ui.themes import THEMES
from src.ui.telegram_bot_wizard import TelegramBotWizard
from src.utils.telegram_client import TelegramClient
from src.utils.mailer import EmailSender
from src.utils.notifier import build_daily_summary

logger = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    def __init__(self, parent=None, settings_manager=None, main_window=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.resize(620, 560)
        self.settings = settings_manager or SettingsManager()
        self.main_window = main_window

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self.tabs.addTab(self._create_general_tab(), "Общие")
        self.tabs.addTab(self._create_telegram_tab(), "Telegram")
        self.tabs.addTab(self._create_email_tab(), "Email")
        self.tabs.addTab(self._create_notify_tab(), "Рассылки")

        btns = QHBoxLayout()
        btns.addStretch()
        save_btn = QPushButton("Сохранить")
        save_btn.clicked.connect(self._on_save)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(save_btn)
        btns.addWidget(cancel_btn)
        root.addLayout(btns)

        self._load_values()

    # ---------- Вкладка «Общие» ----------

    def _create_general_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        theme_group = QGroupBox("Оформление")
        theme_form = QFormLayout(theme_group)
        self._theme_combo = QComboBox()
        for name in THEMES.keys():
            self._theme_combo.addItem(name)
        theme_form.addRow("Тема:", self._theme_combo)
        layout.addWidget(theme_group)

        logs_group = QGroupBox("Сырые данные (отладка)")
        logs_layout = QVBoxLayout(logs_group)
        self._raw_logs_cb = QCheckBox("Сохранять сырые логи API (debug)")
        logs_layout.addWidget(self._raw_logs_cb)
        path_row = QHBoxLayout()
        path_row.addWidget(QLabel("Каталог:"))
        self._raw_logs_path_edit = QLineEdit()
        self._raw_logs_path_edit.setPlaceholderText("debug")
        path_row.addWidget(self._raw_logs_path_edit, 1)
        browse_btn = QPushButton("Обзор…")
        browse_btn.clicked.connect(self._browse_raw_logs_path)
        path_row.addWidget(browse_btn)
        logs_layout.addLayout(path_row)
        layout.addWidget(logs_group)

        monitor_group = QGroupBox("Мониторинг")
        monitor_form = QFormLayout(monitor_group)
        self._interval_combo = QComboBox()
        self._interval_combo.addItem("15 сек", 15)
        self._interval_combo.addItem("30 сек", 30)
        self._interval_combo.addItem("60 сек", 60)
        monitor_form.addRow("Периодичность опроса:", self._interval_combo)
        layout.addWidget(monitor_group)

        refresh_group = QGroupBox("Обновление отчётов")
        refresh_layout = QVBoxLayout(refresh_group)
        self._refresh_popup_cb = QCheckBox("Показывать результат обновления (popup)")
        self._auto_refresh_on_refresh_cb = QCheckBox(
            "Автообновление при запуске обновления отчётов"
        )
        refresh_layout.addWidget(self._refresh_popup_cb)
        refresh_layout.addWidget(self._auto_refresh_on_refresh_cb)
        layout.addWidget(refresh_group)

        pbit_group = QGroupBox("Конвертация PBIX → PBIT (pbi-tools)")
        pbit_layout = QVBoxLayout(pbit_group)
        pbit_row = QHBoxLayout()
        pbit_row.addWidget(QLabel("pbi-tools.exe:"))
        self._pbi_tools_path_edit = QLineEdit()
        self._pbi_tools_path_edit.setPlaceholderText(
            "Путь к pbi-tools.exe (если пусто — поиск в PATH)"
        )
        pbit_row.addWidget(self._pbi_tools_path_edit, 1)
        pbit_browse_btn = QPushButton("Обзор…")
        pbit_browse_btn.clicked.connect(self._browse_pbi_tools_path)
        pbit_row.addWidget(pbit_browse_btn)
        pbit_layout.addLayout(pbit_row)
        pbit_hint = QLabel(
            "Нужны pbi-tools (Desktop Edition) и Power BI Desktop. "
            "Шаблон .pbit не содержит данных; при открытии Desktop попросит "
            "параметры и выполнит обновление."
        )
        pbit_hint.setWordWrap(True)
        pbit_layout.addWidget(pbit_hint)
        layout.addWidget(pbit_group)

        layout.addStretch()
        return tab

    def _browse_pbi_tools_path(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Файл pbi-tools", "",
            "pbi-tools (pbi-tools.exe pbi-tools.core.exe);;Все файлы (*)"
        )
        if file_path:
            self._pbi_tools_path_edit.setText(file_path)

    def _browse_raw_logs_path(self):
        directory = QFileDialog.getExistingDirectory(self, "Каталог для сырых логов")
        if directory:
            self._raw_logs_path_edit.setText(directory)

    # ---------- Вкладка «Telegram» ----------

    def _create_telegram_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        self._tg_enabled = QCheckBox("Включить рассылку в Telegram")
        layout.addWidget(self._tg_enabled)

        form = QFormLayout()
        token_row = QHBoxLayout()
        self._tg_token = QLineEdit()
        self._tg_token.setPlaceholderText("Токен бота от @BotFather")
        self._tg_token.setEchoMode(QLineEdit.Password)
        token_row.addWidget(self._tg_token, 1)
        self._tg_show_token = QCheckBox("Показать")
        self._tg_show_token.toggled.connect(
            lambda checked: self._tg_token.setEchoMode(
                QLineEdit.Normal if checked else QLineEdit.Password
            )
        )
        token_row.addWidget(self._tg_show_token)
        form.addRow("Токен бота:", token_row)

        self._tg_chat_id = QLineEdit()
        self._tg_chat_id.setPlaceholderText("Chat ID (личный чат, группа или канал)")
        form.addRow("Chat ID:", self._tg_chat_id)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        create_btn = QPushButton("Создать бота")
        create_btn.clicked.connect(self._create_bot)
        check_btn = QPushButton("Проверить бота")
        check_btn.clicked.connect(self._check_bot)
        find_btn = QPushButton("Определить Chat ID")
        find_btn.clicked.connect(self._find_chat_id)
        test_btn = QPushButton("Отправить тестовое сообщение")
        test_btn.clicked.connect(self._test_telegram)
        for b in (create_btn, check_btn, find_btn, test_btn):
            btn_row.addWidget(b)
        layout.addLayout(btn_row)

        self._tg_status = QLabel("—")
        self._tg_status.setWordWrap(True)
        layout.addWidget(self._tg_status)
        layout.addStretch()
        return tab

    def _create_bot(self):
        wizard = TelegramBotWizard(
            self,
            token=self._tg_token.text().strip(),
            chat_id=self._tg_chat_id.text().strip(),
        )
        if wizard.exec() == QDialog.Accepted:
            self._tg_token.setText(wizard.get_token())
            if wizard.get_chat_id():
                self._tg_chat_id.setText(wizard.get_chat_id())
            self._tg_enabled.setChecked(True)
            self._tg_status.setText("✓ Данные бота заполнены")

    def _check_bot(self):
        token = self._tg_token.text().strip()
        if not token:
            self._tg_status.setText("Введите токен бота.")
            return
        try:
            me = TelegramClient(token).get_me()
            username = me.get('username', '')
            self._tg_status.setText(f"✓ Бот найден: @{username}")
        except Exception as e:
            self._tg_status.setText(f"✗ {e}")

    def _find_chat_id(self):
        token = self._tg_token.text().strip()
        if not token:
            self._tg_status.setText("Введите токен бота.")
            return
        try:
            found = TelegramClient(token).find_chat()
            if found:
                chat_id, title = found
                self._tg_chat_id.setText(chat_id)
                self._tg_status.setText(f"✓ Найден чат: {title or chat_id} (Chat ID: {chat_id})")
            else:
                self._tg_status.setText(
                    "Chat ID не найден. Напишите боту сообщение и нажмите ещё раз."
                )
        except Exception as e:
            self._tg_status.setText(f"✗ {e}")

    def _test_telegram(self):
        token = self._tg_token.text().strip()
        chat_id = self._tg_chat_id.text().strip()
        if not token or not chat_id:
            self._tg_status.setText("Введите токен и Chat ID.")
            return
        try:
            TelegramClient(token).send_message(
                chat_id, "Тестовое сообщение от Power BI Dataset Monitor"
            )
            self._tg_status.setText("✓ Тестовое сообщение отправлено")
        except Exception as e:
            self._tg_status.setText(f"✗ {e}")

    # ---------- Вкладка «Email» ----------

    def _create_email_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        self._em_enabled = QCheckBox("Включить рассылку на Email")
        layout.addWidget(self._em_enabled)

        form = QFormLayout()
        self._em_host = QLineEdit()
        self._em_host.setPlaceholderText("smtp.example.com")
        form.addRow("SMTP-сервер:", self._em_host)

        self._em_port = QLineEdit()
        self._em_port.setPlaceholderText("587")
        form.addRow("Порт:", self._em_port)

        flags_row = QHBoxLayout()
        self._em_tls = QCheckBox("STARTTLS (обычно порт 587)")
        self._em_ssl = QCheckBox("SSL (обычно порт 465)")
        flags_row.addWidget(self._em_tls)
        flags_row.addWidget(self._em_ssl)
        form.addRow("Шифрование:", flags_row)

        self._em_username = QLineEdit()
        self._em_username.setPlaceholderText("Логин (часто совпадает с адресом)")
        form.addRow("Логин:", self._em_username)

        self._em_password = QLineEdit()
        self._em_password.setEchoMode(QLineEdit.Password)
        form.addRow("Пароль:", self._em_password)

        self._em_from = QLineEdit()
        self._em_from.setPlaceholderText("Адрес отправителя")
        form.addRow("От кого:", self._em_from)

        self._em_to = QLineEdit()
        self._em_to.setPlaceholderText("Адреса получателей через ;")
        form.addRow("Кому:", self._em_to)

        self._em_prefix = QLineEdit()
        self._em_prefix.setPlaceholderText("[Power BI Monitor]")
        form.addRow("Тема (префикс):", self._em_prefix)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        check_btn = QPushButton("Проверить подключение")
        check_btn.clicked.connect(self._check_email)
        test_btn = QPushButton("Отправить тестовое письмо")
        test_btn.clicked.connect(self._test_email)
        btn_row.addWidget(check_btn)
        btn_row.addWidget(test_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self._em_status = QLabel("—")
        self._em_status.setWordWrap(True)
        layout.addWidget(self._em_status)
        layout.addStretch()
        return tab

    def _email_config_from_ui(self):
        try:
            port = int(self._em_port.text().strip() or 587)
        except ValueError:
            port = 587
        return {
            "enabled": self._em_enabled.isChecked(),
            "smtp_host": self._em_host.text().strip(),
            "smtp_port": port,
            "use_tls": self._em_tls.isChecked(),
            "use_ssl": self._em_ssl.isChecked(),
            "username": self._em_username.text().strip(),
            "password": self._em_password.text(),
            "from": self._em_from.text().strip(),
            "to": self._em_to.text().strip(),
            "subject_prefix": self._em_prefix.text().strip() or "[Power BI Monitor]",
        }

    def _check_email(self):
        cfg = self._email_config_from_ui()
        if not cfg["smtp_host"]:
            self._em_status.setText("Введите SMTP-сервер.")
            return
        try:
            EmailSender(cfg).test_connection()
            self._em_status.setText("✓ Подключение к SMTP успешно")
        except Exception as e:
            self._em_status.setText(f"✗ {e}")

    def _test_email(self):
        cfg = self._email_config_from_ui()
        if not cfg["smtp_host"] or not cfg["to"]:
            self._em_status.setText("Введите SMTP-сервер и получателя.")
            return
        try:
            EmailSender(cfg).send(
                f"{cfg['subject_prefix']} Тестовое письмо",
                "Это тестовое письмо от приложения Power BI Dataset Monitor."
            )
            self._em_status.setText("✓ Тестовое письмо отправлено")
        except Exception as e:
            self._em_status.setText(f"✗ {e}")

    # ---------- Вкладка «Рассылки» ----------

    def _create_notify_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        form = QFormLayout()
        self._notify_channel = QComboBox()
        self._notify_channel.addItem("Telegram", "telegram")
        self._notify_channel.addItem("Email", "email")
        self._notify_channel.addItem("Telegram и Email", "both")
        form.addRow("Канал:", self._notify_channel)
        layout.addLayout(form)

        self._notify_errors = QCheckBox("Отправлять уведомление при появлении ошибок")
        layout.addWidget(self._notify_errors)

        self._notify_finish = QCheckBox("Отправлять сводку при остановке мониторинга")
        layout.addWidget(self._notify_finish)

        daily_row = QHBoxLayout()
        self._daily_enabled = QCheckBox("Ежедневная сводка в")
        self._daily_time = QTimeEdit()
        self._daily_time.setDisplayFormat("HH:mm")
        daily_row.addWidget(self._daily_enabled)
        daily_row.addWidget(self._daily_time)
        daily_row.addStretch()
        layout.addLayout(daily_row)

        send_row = QHBoxLayout()
        send_now_btn = QPushButton("Отправить сводку сейчас")
        send_now_btn.clicked.connect(self._send_now)
        send_row.addWidget(send_now_btn)
        send_row.addStretch()
        layout.addLayout(send_row)

        layout.addWidget(QLabel("Предпросмотр сводки:"))
        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        layout.addWidget(self._preview)
        return tab

    def _send_now(self):
        if not self._save(close=False):
            return
        handler = getattr(self.main_window, 'notify_operations', None)
        if handler is None:
            QMessageBox.information(self, "Рассылка", "Отправка недоступна.")
            return
        results = handler.send_summary_now()
        lines = []
        for ch, (ok, msg) in (results or {}).items():
            mark = '✓' if ok else '✗'
            lines.append(f"{mark} {ch}: {msg}")
        QMessageBox.information(self, "Рассылка", "\n".join(lines) or "Нет каналов для отправки.")

    # ---------- Загрузка/сохранение ----------

    def _load_values(self):
        data = self.settings.all()
        theme = data.get('theme')
        if theme and theme in THEMES:
            idx = self._theme_combo.findText(theme)
            if idx >= 0:
                self._theme_combo.setCurrentIndex(idx)
        self._raw_logs_cb.setChecked(bool(data.get('raw_logs_enabled')))
        self._raw_logs_path_edit.setText(data.get('raw_logs_path') or 'debug')
        if hasattr(self, '_pbi_tools_path_edit'):
            self._pbi_tools_path_edit.setText(data.get('pbi_tools_path') or '')

        interval = data.get('monitor_interval_sec', 30)
        idx = self._interval_combo.findData(interval)
        self._interval_combo.setCurrentIndex(idx if idx >= 0 else 1)

        self._refresh_popup_cb.setChecked(
            bool(data.get('refresh_result_popup_enabled', True))
        )
        self._auto_refresh_on_refresh_cb.setChecked(
            bool(data.get('auto_refresh_on_refresh_enabled', True))
        )

        tg = data.get('telegram', {})
        self._tg_enabled.setChecked(bool(tg.get('enabled')))
        self._tg_token.setText(tg.get('bot_token', '') or '')
        self._tg_chat_id.setText(tg.get('chat_id', '') or '')

        em = data.get('email', {})
        self._em_enabled.setChecked(bool(em.get('enabled')))
        self._em_host.setText(em.get('smtp_host', '') or '')
        self._em_port.setText(str(em.get('smtp_port', 587) or 587))
        self._em_tls.setChecked(bool(em.get('use_tls', True)))
        self._em_ssl.setChecked(bool(em.get('use_ssl', False)))
        self._em_username.setText(em.get('username', '') or '')
        self._em_password.setText(em.get('password', '') or '')
        self._em_from.setText(em.get('from', '') or '')
        self._em_to.setText(em.get('to', '') or '')
        self._em_prefix.setText(em.get('subject_prefix', '[Power BI Monitor]') or '[Power BI Monitor]')

        notify = data.get('notify', {})
        idx = self._notify_channel.findData(notify.get('channel', 'telegram'))
        self._notify_channel.setCurrentIndex(idx if idx >= 0 else 0)
        self._notify_errors.setChecked(bool(notify.get('send_on_errors', True)))
        self._notify_finish.setChecked(bool(notify.get('send_on_finish_monitoring', True)))
        self._daily_enabled.setChecked(bool(notify.get('auto_enabled', False)))
        daily_time = QTime.fromString(notify.get('daily_time', '09:00') or '09:00', 'HH:mm')
        if daily_time.isValid():
            self._daily_time.setTime(daily_time)

        if self.main_window is not None:
            try:
                self._preview.setPlainText(build_daily_summary(self.main_window))
            except Exception:
                self._preview.setPlainText("Нет данных для сводки.")

    def _collect(self):
        try:
            port = int(self._em_port.text().strip() or 587)
        except ValueError:
            port = 587
        return {
            'theme': self._theme_combo.currentText(),
            'raw_logs_enabled': self._raw_logs_cb.isChecked(),
            'raw_logs_path': self._raw_logs_path_edit.text().strip() or 'debug',
            'pbi_tools_path': (self._pbi_tools_path_edit.text().strip()
                               if hasattr(self, '_pbi_tools_path_edit') else ''),
            'monitor_interval_sec': self._interval_combo.currentData(),
            'refresh_result_popup_enabled': self._refresh_popup_cb.isChecked(),
            'auto_refresh_on_refresh_enabled': self._auto_refresh_on_refresh_cb.isChecked(),
            'telegram': {
                'enabled': self._tg_enabled.isChecked(),
                'bot_token': self._tg_token.text().strip(),
                'chat_id': self._tg_chat_id.text().strip(),
            },
            'email': self._email_config_from_ui(),
            'notify': {
                'channel': self._notify_channel.currentData(),
                'auto_enabled': self._daily_enabled.isChecked(),
                'daily_time': self._daily_time.time().toString('HH:mm'),
                'send_on_finish_monitoring': self._notify_finish.isChecked(),
                'send_on_errors': self._notify_errors.isChecked(),
            },
        }

    def _validate(self, data):
        tg = data['telegram']
        if tg['enabled']:
            if not tg['bot_token']:
                return "Включена рассылка Telegram, но не задан токен бота."
            if ':' not in tg['bot_token']:
                return "Токен Telegram выглядит неверно (пример: 123456:ABC-DEF...)."
            if not tg['chat_id']:
                return "Включена рассылка Telegram, но не задан Chat ID."
        em = data['email']
        if em['enabled']:
            if not em['smtp_host']:
                return "Включена рассылка Email, но не задан SMTP-сервер."
            if not em['to']:
                return "Включена рассылка Email, но не задан получатель."
        return None

    def _on_save(self):
        self._save(close=True)

    def _save(self, close=True):
        data = self._collect()
        error = self._validate(data)
        if error:
            QMessageBox.warning(self, "Настройки", error)
            return False
        self.settings.set('theme', data['theme'])
        self.settings.set('raw_logs_enabled', data['raw_logs_enabled'])
        self.settings.set('raw_logs_path', data['raw_logs_path'])
        if 'pbi_tools_path' in data:
            self.settings.set('pbi_tools_path', data['pbi_tools_path'])
        self.settings.set('monitor_interval_sec', data['monitor_interval_sec'])
        self.settings.set('refresh_result_popup_enabled', data['refresh_result_popup_enabled'])
        self.settings.set('auto_refresh_on_refresh_enabled', data['auto_refresh_on_refresh_enabled'])
        self.settings.update_section('telegram', data['telegram'])
        self.settings.update_section('email', data['email'])
        self.settings.update_section('notify', data['notify'])
        if not self.settings.save():
            QMessageBox.warning(self, "Настройки", "Не удалось сохранить файл настроек.")
            return False
        if self.main_window is not None and hasattr(self.main_window, 'apply_settings'):
            self.main_window.apply_settings()
        if close:
            self.accept()
        return True
