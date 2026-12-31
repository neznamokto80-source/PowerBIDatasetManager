#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Модуль панелей инструментов пользовательского интерфейса.
"""

from PyQt5.QtWidgets import QToolBar, QWidget, QHBoxLayout, QLabel, QAction
from PyQt5.QtCore import Qt

from .widgets import create_button
from .icons import get_icon
from .theme_colors import ThemeColors


class UIToolbars:
    """Класс для создания панелей инструментов."""

    def __init__(self, main_window):
        """
        Инициализация с ссылкой на главное окно.

        Args:
            main_window: Экземпляр PowerBIMonitorUI
        """
        self.main = main_window

    def _icon(self, name):
        theme = getattr(self.main, 'current_theme', 'Тёмная')
        return get_icon(name, ThemeColors.get_icon_color(theme))

    def create_toolbar(self):
        """Создает панель инструментов."""
        toolbar = QToolBar("Основные инструменты")
        self.main.addToolBar(toolbar)

        connect_cloud_action = QAction(self._icon('cloud'), "Подключить Power BI Service (облако)", self.main)
        connect_cloud_action.triggered.connect(self.main.connect_to_powerbi)
        toolbar.addAction(connect_cloud_action)

        connect_server_action = QAction(self._icon('server'), "Подключить Power BI Report Server", self.main)
        connect_server_action.triggered.connect(self.main.connect_to_powerbi_report_server)
        toolbar.addAction(connect_server_action)

        toolbar.addSeparator()

        refresh_action = QAction(self._icon('refresh'), "Обновить данные", self.main)
        refresh_action.triggered.connect(self.main.refresh_data)
        toolbar.addAction(refresh_action)

        toolbar.addSeparator()

        help_action = QAction(self._icon('help'), "Справка", self.main)
        help_action.triggered.connect(self.main.show_help)
        toolbar.addAction(help_action)

        return toolbar

    def create_button_panel(self):
        """Создает панель с отдельными кнопками (замена панели инструментов)."""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(8)

        self.main.action_buttons = []

        # Кнопка сворачивания левой панели
        sidebar_btn = create_button(
            "",
            tooltip="Свернуть или развернуть левую панель",
            callback=self.main.toggle_sidebar,
            style="secondary",
            fixed_height=36,
            icon=self._icon('sidebar'),
        )
        sidebar_btn.setFixedWidth(40)
        self.main.sidebar_toggle_btn = sidebar_btn
        layout.addWidget(sidebar_btn)

        # Кнопка "Подключить Power BI Service (облако)" — выбранный режим подсвечен
        connect_cloud_btn = create_button(
            "Облако",
            tooltip="Режим Power BI Service (облако)",
            callback=self.main.connect_to_powerbi,
            style="primary",
            fixed_height=36,
            icon=self._icon('cloud'),
        )
        connect_cloud_btn.setCheckable(True)
        self.main.connect_cloud_btn = connect_cloud_btn
        layout.addWidget(connect_cloud_btn)
        self.main.action_buttons.append(connect_cloud_btn)

        # Кнопка "Подключить Power BI Report Server" — выбранный режим подсвечен
        connect_server_btn = create_button(
            "Сервер",
            tooltip="Режим Power BI Report Server (сервер)",
            callback=self.main.connect_to_powerbi_report_server,
            style="secondary",
            fixed_height=36,
            icon=self._icon('server'),
        )
        connect_server_btn.setCheckable(True)
        self.main.connect_server_btn = connect_server_btn
        layout.addWidget(connect_server_btn)
        self.main.action_buttons.append(connect_server_btn)

        # Кнопка "Обновить"
        refresh_btn = create_button(
            "Обновить",
            tooltip="Обновить данные (F5)",
            callback=self.main.refresh_data,
            style="secondary",
            fixed_height=36,
            icon=self._icon('refresh'),
        )
        self.main.refresh_btn = refresh_btn
        layout.addWidget(refresh_btn)
        self.main.action_buttons.append(refresh_btn)

        # Подсказка текущего шага работы
        self.main.workflow_label = QLabel("Шаг 1: подключитесь к облаку или серверу")
        self.main.workflow_label.setObjectName("subtitle")
        self.main.workflow_label.setToolTip(
            "Порядок работы: подключение → выбор → действие"
        )
        layout.addWidget(self.main.workflow_label)

        # Растягиваемое пространство между левыми и правыми кнопками
        layout.addStretch()

        # Кнопка "Настройки"
        settings_btn = create_button(
            "Настройки",
            tooltip="Тема, сырые данные, рассылка в Telegram и на Email",
            callback=self.main.show_settings,
            style="secondary",
            fixed_height=36,
            icon=self._icon('settings'),
        )
        layout.addWidget(settings_btn)
        self.main.action_buttons.append(settings_btn)

        # Кнопка "Тестовые данные"
        test_data_btn = create_button(
            "Тестовые данные",
            tooltip="Загрузить демонстрационные данные",
            callback=self.main.load_test_data,
            style="secondary",
            fixed_height=36,
            icon=self._icon('test'),
        )
        layout.addWidget(test_data_btn)
        self.main.action_buttons.append(test_data_btn)

        # Кнопка "Копировать в Excel"
        copy_excel_btn = create_button(
            "Копировать в Excel",
            tooltip="Скопировать содержимое активной вкладки результатов в буфер обмена (вставка в Excel)",
            callback=self.main.copy_active_table_to_excel,
            style="secondary",
            fixed_height=36,
            icon=self._icon('copy'),
        )
        layout.addWidget(copy_excel_btn)
        self.main.action_buttons.append(copy_excel_btn)

        # Кнопка "Документация"
        docs_btn = create_button(
            "Документация",
            tooltip="Создать документацию (Markdown, HTML) из шаблона .pbit",
            callback=lambda: self.main.show_pbit_documentation(),
            style="secondary",
            fixed_height=36,
            icon=self._icon('report'),
        )
        layout.addWidget(docs_btn)
        self.main.action_buttons.append(docs_btn)

        # Кнопка "Справка"
        help_btn = create_button(
            "Справка",
            tooltip="Краткая справка по работе с программой",
            callback=self.main.show_help,
            style="secondary",
            fixed_height=36,
            icon=self._icon('help'),
        )
        layout.addWidget(help_btn)
        self.main.action_buttons.append(help_btn)

        return panel
