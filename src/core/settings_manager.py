#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Хранилище настроек приложения.
Настройки хранятся в JSON-файле в профиле пользователя
(%APPDATA%/PowerBIDatasetManager/settings.json на Windows).
"""

import copy
import json
import logging
import os
import tempfile

from src.utils.secrets import protect, unprotect

logger = logging.getLogger(__name__)

# Секретные поля: шифруются при записи на диск (Windows DPAPI).
SECRET_FIELDS = (('telegram', 'bot_token'), ('email', 'password'))


def protect_secrets(data: dict) -> dict:
    """Возвращает копию словаря с зашифрованными секретами."""
    result = copy.deepcopy(data)
    for section_name, key in SECRET_FIELDS:
        section = result.get(section_name)
        if isinstance(section, dict) and section.get(key):
            section[key] = protect(str(section[key]))
    return result


def unprotect_secrets(data: dict) -> dict:
    """Расшифровывает секреты в словаре на месте и возвращает его."""
    for section_name, key in SECRET_FIELDS:
        section = data.get(section_name)
        if isinstance(section, dict) and section.get(key):
            section[key] = unprotect(str(section[key]))
    return data

DEFAULT_SETTINGS = {
    "theme": None,  # None = тема по умолчанию из themes.py
    "raw_logs_enabled": False,
    "raw_logs_path": "debug",
    "pbi_tools_path": "",
    "monitor_interval_sec": 30,
    "refresh_result_popup_enabled": True,
    "auto_refresh_on_refresh_enabled": True,
    "telegram": {
        "enabled": False,
        "bot_token": "",
        "chat_id": "",
        "parse_mode": "HTML",
    },
    "email": {
        "enabled": False,
        "smtp_host": "",
        "smtp_port": 587,
        "use_tls": True,
        "use_ssl": False,
        "username": "",
        "password": "",
        "from": "",
        "to": "",
        "subject_prefix": "[Power BI Monitor]",
    },
    "notify": {
        "channel": "telegram",
        "auto_enabled": False,
        "daily_time": "09:00",
        "send_on_finish_monitoring": True,
        "send_on_errors": True,
    },
}


def _deep_merge(base, override):
    result = copy.deepcopy(base)
    if isinstance(override, dict):
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = _deep_merge(result[key], value)
            else:
                result[key] = value
    return result


class SettingsManager:
    """Синглтон для чтения и записи настроек приложения."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if getattr(self, '_initialized', False):
            return
        self._initialized = True
        self._data = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    @staticmethod
    def get_settings_dir():
        appdata = os.environ.get('APPDATA')
        if appdata:
            base = appdata
        else:
            base = os.path.join(os.path.expanduser('~'), '.config')
        return os.path.join(base, 'PowerBIDatasetManager')

    @staticmethod
    def get_settings_path():
        return os.path.join(SettingsManager.get_settings_dir(), 'settings.json')

    def load(self):
        path = self.get_settings_path()
        data = copy.deepcopy(DEFAULT_SETTINGS)
        if os.path.isfile(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    stored = json.load(f)
                data = unprotect_secrets(_deep_merge(DEFAULT_SETTINGS, stored))
            except Exception as e:
                logger.warning("Не удалось прочитать настройки %s: %s", path, e)
        self._data = data
        return self._data

    def save(self):
        path = self.get_settings_path()
        directory = os.path.dirname(path)
        try:
            os.makedirs(directory, exist_ok=True)
            tmp_fd, tmp_path = tempfile.mkstemp(dir=directory, suffix='.tmp')
            payload = protect_secrets(self._data)
            with os.fdopen(tmp_fd, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, path)
            logger.info("Настройки сохранены: %s", path)
            return True
        except Exception as e:
            logger.error("Ошибка сохранения настроек %s: %s", path, e)
            return False

    def all(self):
        return copy.deepcopy(self._data)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value

    def section(self, name):
        return self._data.get(name, {})

    def update_section(self, name, values):
        if name not in self._data or not isinstance(self._data[name], dict):
            self._data[name] = {}
        self._data[name].update(values)

    def reset(self):
        self._data = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()

    @staticmethod
    def mask_secret(value):
        if not value:
            return '***'
        return '***'
