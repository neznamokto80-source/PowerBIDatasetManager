#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Пути данных приложения: настройки, логи, локальная история обновлений.
"""

import os
import sys


def is_frozen() -> bool:
    """True, если программа запущена как собранный .exe (PyInstaller)."""
    return bool(getattr(sys, 'frozen', False))


def app_data_dir() -> str:
    """Каталог данных пользователя (%APPDATA%/PowerBIDatasetManager)."""
    base = os.environ.get('APPDATA')
    if not base:
        base = os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, 'PowerBIDatasetManager')


def log_file_path() -> str:
    """Путь к файлу лога."""
    return os.path.join(app_data_dir(), 'logs', 'powerbi_monitor.log')


def history_db_path() -> str:
    """Путь к локальной базе результатов обновлений."""
    return os.path.join(app_data_dir(), 'refresh_history.sqlite3')
