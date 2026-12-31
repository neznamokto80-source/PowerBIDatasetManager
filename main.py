#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Точка входа приложения Power BI Dataset Monitor & Manager.
Запускает графический интерфейс на основе PyQt5 (тема Catppuccin).
"""

import logging
import os
import subprocess
import sys

# Добавляем текущую директорию в путь для импорта src
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.utils.app_paths import is_frozen, log_file_path


def setup_logging():
    """Лог пишется в каталог данных пользователя. Консоль — только не для exe."""
    handlers = []
    try:
        path = log_file_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        handlers.append(logging.FileHandler(path, encoding='utf-8'))
    except OSError:
        pass
    if not is_frozen():
        handlers.append(logging.StreamHandler())
    if not handlers:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=handlers,
    )


setup_logging()


def ensure_dependencies():
    """Проверяет зависимости. В собранном exe установка пакетов не нужна."""
    if is_frozen():
        return True

    required_packages = {
        "PyQt5": "PyQt5",
        "azure-identity": "azure.identity",
        "azure-core": "azure.core",
        "msal": "msal",
        "requests": "requests",
        "python-dateutil": "dateutil",
        "requests_ntlm": "requests_ntlm",
        "pbixray": "pbixray",
        "pandas": "pandas",
    }
    missing = []
    for package, module_name in required_packages.items():
        try:
            __import__(module_name)
        except ImportError:
            missing.append(package)

    if not missing:
        logging.info("Все зависимости уже установлены.")
        return True

    logging.warning(f"Отсутствуют пакеты: {missing}. Установка...")
    try:
        for pkg in missing:
            logging.info(f"Установка {pkg}...")
            subprocess.check_call([
                sys.executable, "-m", "pip", "install",
                "--disable-pip-version-check", pkg
            ])
        logging.info("Все пакеты установлены успешно.")
        return True
    except (subprocess.CalledProcessError, OSError) as e:
        logging.error(f"Ошибка установки пакетов: {e}")
        return False


if not ensure_dependencies():
    logging.error("Не удалось установить необходимые пакеты. Завершение.")
    if not is_frozen() and sys.stdin is not None:
        try:
            input("Нажмите Enter для выхода...")
        except EOFError:
            pass
    sys.exit(1)

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtGui import QIcon
from src.ui.main_window import PowerBIMonitorUI
from src.ui.theme_colors import apply_theme_to_app
from src.ui.themes import DEFAULT_THEME_NAME


def main():
    """Точка входа в приложение."""
    app = QApplication(sys.argv)
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'PowerBI_Doc_Gen.ico')
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    # Применяем тему по умолчанию (Catppuccin) до создания окна
    apply_theme_to_app(DEFAULT_THEME_NAME)
    try:
        window = PowerBIMonitorUI()
    except Exception as exc:  # noqa: BLE001
        logging.exception("Ошибка запуска приложения")
        if is_frozen():
            QMessageBox.critical(None, "Ошибка запуска", str(exc))
        raise
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
