#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Главное окно приложения мониторинга Power BI.
Содержит основной интерфейс и управление состоянием приложения.
"""

import logging

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QSplitter, QStatusBar,
    QTableWidgetItem, QDialog, QFormLayout, QLabel, QPushButton, QTextEdit,
    QMessageBox, QApplication
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QUrl
from src.ui.widgets.components import PILL_ROLE, make_strip_icon, ToastNotification
from PyQt5.QtGui import QBrush, QDesktopServices, QFontMetrics

from src.ui.ui_components import UIComponents
from src.ui.theme_colors import ThemeColors, apply_theme_to_app, get_active_theme
from src.ui.themes import THEMES, DEFAULT_THEME_NAME
from src.ui.table_export import copy_table_to_clipboard_and_notify
from src.core.settings_manager import SettingsManager
from src.operations.notify_operations import NotifyOperations
from src.utils.report_links import cloud_dataset_url, pbirs_base_url, pbirs_report_url
from src.utils.stats_calculator import calc_refresh_state, format_duration

# Импорт классов операций (после рефакторинга)
from src.core.connection import ConnectionMethods
from src.core.connection_pbirs import PBIRSConnectionMethods
from src.core.powerbi_client import PowerBIClient
from src.core.powerbi_report_server_client import PowerBIReportServerClient
from src.operations.data_loading_ops import DataLoadingMethods
from src.operations.ui_operations import UIOperations
from src.operations.data_filtering_ops import DataFilteringOperations
from src.operations.refresh_operations import RefreshOperations, ProgressManager
from src.operations.pbirs_operations import PBIRSOperations
from src.utils.log_handler import QTextEditLogHandler
from src.utils.pbirs_data_enricher import enrich_reports_list, enrich_report_data
from src.utils.pbirs_formatter import format_report_details

logger = logging.getLogger(__name__)


class PowerBIMonitorUI(QMainWindow):
    """Главное окно приложения мониторинга Power BI."""
    
    # Сигналы для межпоточного взаимодействия (если понадобится)
    data_loaded = pyqtSignal()
    refresh_completed = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        self.client = None
        self.refresh_manager = None
        self.integration = None
        self.data_provider = None
        self.current_workspace = None
        self.current_dataset = None
        self.current_pbirs_report = None
        self.workspaces = []
        self.datasets = []
        self.auto_refresh_enabled = False  # Флаг автообновления
        self._refresh_watch_active = False
        self._refresh_watch_auto_started = False
        self._refresh_watch_items = []
        self._refresh_watch_completed = []
        # Текущая тема интерфейса (имя темы; по умолчанию — тёмная Catppuccin Mocha)
        self.current_theme = list(THEMES.keys())[0]
        self.current_mode = None  # 'service' или 'server'
        self._connected = False  # Флаг активного подключения
        self._busy = False
        self._toast = None
        self.debug_data_path = None  # Путь для сохранения сырых логов
        
        # Состояние сортировки для таблиц PBIRS
        self._pbirs_sort_states = {}
        
        # Реестр «вкладка → таблица результатов» (заполняется в create_center_panel)
        self.result_tables = {}

        # Настройки, отметки строк и защита от рекурсии при перерисовке таблиц
        self.settings_manager = SettingsManager()
        self.refresh_result_popup_enabled = True
        self.auto_refresh_on_refresh_enabled = True
        self.marked_ids = set()          # отмеченные датасеты (облако)
        self.marked_pbirs_ids = set()    # отмеченные отчёты (PBIRS)
        self._updating_tables = False
        self.pbirs_reports = []
        self.pbirs_folders = []
        self.datasets = []
        
        # Инициализация компонентов UI
        self.ui_components = UIComponents(self)
        
        # Инициализация классов методов
        self._init_method_classes()

        # Настройки применяем до построения UI (тема, путь сырых логов)
        self._apply_pre_ui_settings()
        
        self.init_ui()
        self.post_init_settings()
        self.initialize_backend()
    
    def _init_method_classes(self):
        """Инициализирует классы операций (после рефакторинга)."""
        self.connection_methods = ConnectionMethods(self)
        self.pbirs_connection_methods = PBIRSConnectionMethods(self)  # Для обратной совместимости
        self.pbirs_operations = PBIRSOperations(self)  # Новый модуль PBIRS операций
        self.data_loading_methods = DataLoadingMethods(self)
        self.ui_operations = UIOperations(self)
        self.data_filtering_operations = DataFilteringOperations(self)
        self.refresh_operations = RefreshOperations(self)
        self.progress_manager = ProgressManager(self)
        self.notify_operations = NotifyOperations(self)

    def _apply_pre_ui_settings(self):
        """Применяет настройки темы и сырых логов до создания интерфейса."""
        data = self.settings_manager.all()
        theme = data.get('theme')
        if theme and theme in THEMES:
            self.current_theme = theme
        else:
            self.current_theme = DEFAULT_THEME_NAME if DEFAULT_THEME_NAME in THEMES else list(THEMES.keys())[0]
        if data.get('raw_logs_enabled'):
            self.debug_data_path = data.get('raw_logs_path') or 'debug'
        else:
            self.debug_data_path = None

    def post_init_settings(self):
        """Применяет настройки после создания интерфейса (радио-интервал, таймер рассылки)."""
        self.apply_settings()
        if hasattr(self, 'notify_operations'):
            self.notify_operations.start_timer()
    
    def _update_workspace_group_title(self):
        """Обновляет заголовок группы 'Рабочие области' в зависимости от текущего режима."""
        if hasattr(self, 'workspace_group'):
            if self.current_mode == 'server':
                self.workspace_group.setTitle("Расположение отчетов")
            else:
                self.workspace_group.setTitle("Рабочие области")
    
    def _reset_backend_for_mode_switch(self, target_mode: str):
        """
        Сбрасывает бэкенд и UI при переключении между режимами Service и Server.
        
        Args:
            target_mode: 'service' или 'server'
        """
        if self.current_mode == target_mode:
            return  # Уже в нужном режиме, ничего не делаем
        
        logger.info(f"Переключение режима с {self.current_mode} на {target_mode}")
        
        # Очищаем данные
        self.workspaces = []
        self.datasets = []
        self.current_workspace = None
        self.current_dataset = None
        self.current_pbirs_report = None
        
        # Сбрасываем UI в состояние "не подключено"
        self.update_ui_for_disconnected_state()
        
        # Останавливаем таймер автообновления, если запущен
        if self.update_timer.isActive():
            self.update_timer.stop()
            self.log_message("Таймер автообновления остановлен при переключении режима.")
        
        # Сбрасываем клиент и менеджер (они будут созданы заново при инициализации)
        self.client = None
        self.refresh_manager = None
        self.integration = None
        self.data_provider = None
        
        # Обновляем текущий режим
        self.current_mode = target_mode

        # Сбрасываем общий фильтр по названию: в новом режиме другие имена
        self.set_name_filter_text('')

        # Подсвечиваем выбранную кнопку режима
        self.update_mode_badge()
        
        # Обновляем заголовок группы
        self._update_workspace_group_title()
        
        # Обновляем видимость вкладок
        self.update_tabs_visibility()
        
        self.log_message(f"Режим переключен на {target_mode}. Готов к подключению.")
    
    def init_ui(self):
        """Инициализация пользовательского интерфейса."""
        self.setWindowTitle("Power BI Dataset Monitor & Manager")
        # Минимальный размер и адаптация под 1366×768
        self.setMinimumSize(1160, 680)
        self.setGeometry(60, 40, 1366, 740)

        # Применяем текущую тему оформления (Catppuccin)
        apply_theme_to_app(self.current_theme)

        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Основной макет
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Панель с отдельными кнопками (вместо панели инструментов)
        button_panel = self.ui_components.create_button_panel()
        main_layout.addWidget(button_panel)
        
        # Вертикальный разделитель для основной области и логов
        vertical_splitter = QSplitter(Qt.Vertical)
        self.vertical_splitter = vertical_splitter

        # Горизонтальный разделитель для левой и центральной панели
        horizontal_splitter = QSplitter(Qt.Horizontal)
        self.horizontal_splitter = horizontal_splitter
        
        # Левая панель (навигация)
        left_panel = self.ui_components.create_left_panel()
        self.left_panel = left_panel
        horizontal_splitter.addWidget(left_panel)
        
        # Центральная панель (контент)
        center_panel = self.ui_components.create_center_panel()
        horizontal_splitter.addWidget(center_panel)
        
        horizontal_splitter.setSizes([300, 1066])
        horizontal_splitter.setStretchFactor(0, 0)
        horizontal_splitter.setStretchFactor(1, 1)
        vertical_splitter.addWidget(horizontal_splitter)
        
        # Панель логов (нижний блок, сжата до одной строки)
        logs_panel = self.ui_components.create_logs_panel()
        vertical_splitter.addWidget(logs_panel)
        vertical_splitter.setStretchFactor(0, 1)
        vertical_splitter.setStretchFactor(1, 0)
        vertical_splitter.setSizes([820, 44])
        
        main_layout.addWidget(vertical_splitter)
        
        # Статус бар
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Готов к работе")
        
        # Таймер для обновления данных (не запускается автоматически)
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.refresh_data)
        # Таймер не запускается - будет запускаться только при включении мониторинга
        
        # Настройка обработчика логов для отображения в панели логов
        self.setup_log_handler()
        
        # Обновляем видимость вкладок в соответствии с текущим режимом
        self.update_tabs_visibility()
        # Ширины колонок восстанавливаем после показа окна (нужна реальная ширина)
        QTimer.singleShot(0, self.restore_column_widths)
        # Подсвечиваем выбранную кнопку режима
        self.update_mode_badge()

    # ========== Настройки ==========

    def show_settings(self):
        """Открывает окно настроек."""
        from src.ui.settings_dialog import SettingsDialog
        dialog = SettingsDialog(self, self.settings_manager, main_window=self)
        dialog.exec()

    def apply_settings(self):
        """Применяет сохранённые настройки к интерфейсу и бэкенду."""
        try:
            data = self.settings_manager.all()

            theme = data.get('theme')
            if theme and theme in THEMES and theme != self.current_theme:
                self.current_theme = theme
                apply_theme_to_app(theme)
                if getattr(self, 'dataset_table', None) is not None and getattr(self, 'datasets', None):
                    try:
                        self.update_dataset_table(self.datasets)
                    except Exception:
                        pass
                if getattr(self, 'log_handler', None) is not None:
                    try:
                        self.log_handler.set_theme(theme)
                    except Exception:
                        pass
                if hasattr(self, 'update_mode_badge'):
                    self.update_mode_badge()

            if data.get('raw_logs_enabled'):
                self.debug_data_path = data.get('raw_logs_path') or 'debug'
            else:
                self.debug_data_path = None
            client = getattr(self, 'client', None)
            if client is not None and hasattr(client, 'set_debug_path'):
                try:
                    client.set_debug_path(self.debug_data_path)
                except Exception:
                    pass

            self.refresh_result_popup_enabled = bool(data.get('refresh_result_popup_enabled', True))
            self.auto_refresh_on_refresh_enabled = bool(data.get('auto_refresh_on_refresh_enabled', True))

            interval = data.get('monitor_interval_sec', 30)
            radios = {15: getattr(self, 'monitor_radio_15', None),
                      30: getattr(self, 'monitor_radio_30', None),
                      60: getattr(self, 'monitor_radio_60', None)}
            radio = radios.get(interval) or radios.get(30)
            if radio is not None:
                for r in radios.values():
                    if r is not None:
                        r.blockSignals(True)
                        r.setChecked(r is radio)
                        r.blockSignals(False)
                if hasattr(self, '_update_monitor_group_title'):
                    self._update_monitor_group_title()

            if hasattr(self, 'notify_operations'):
                self.notify_operations.apply_settings()
        except Exception as e:
            logger.error("Ошибка применения настроек: %s", e)

    # Делегирование методов классам методов
    
    def setup_log_handler(self):
        """Настраивает обработчик логов для вывода в панель логов."""
        # Убедимся, что logs_text существует
        if not hasattr(self, 'logs_text'):
            # logs_text создается в create_logs_panel, должен быть уже создан
            logger.warning("logs_text не найден, обработчик логов не будет настроен.")
            return
        
        if self.logs_text is None:
            logger.warning("logs_text равен None, обработчик логов не будет настроен.")
            return
        
        logger.info("Настройка обработчика логов для UI...")
        
        # Создаем обработчик и привязываем к logs_text
        handler = QTextEditLogHandler(self.logs_text)
        handler.setLevel(logging.INFO)
        handler.set_theme(self.current_theme)
        self.log_handler = handler
        
        # Добавляем обработчик к корневому логгеру
        root_logger = logging.getLogger()
        if root_logger.level == logging.NOTSET or root_logger.level > logging.INFO:
            root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)
        
        # Сообщения модуля доходят до root-логгера по propagate — без повторного добавления
        logger.info("Обработчик логов для UI настроен.")
    
    def initialize_backend(self):
        """Инициализация бэкенда приложения (без автоматического подключения)."""
        return self.connection_methods.initialize_backend()
    
    def connect_to_powerbi(self):
        """Подключение к Power BI."""
        # Проверяем, нужен ли переход между режимами
        if self.current_mode != 'service' or not isinstance(self.client, PowerBIClient):
            self._reset_backend_for_mode_switch('service')
            # После сброса клиент = None, нужно инициализировать бэкенд
            self.initialize_backend()
        return self.connection_methods.connect_to_powerbi()
    
    def connect_to_powerbi_report_server(self):
        """Подключение к Power BI Report Server."""
        # Проверяем, нужен ли переход между режимами
        if self.current_mode != 'server' or not isinstance(self.client, PowerBIReportServerClient):
            self._reset_backend_for_mode_switch('server')
            # После сброса клиент = None, бэкенд будет инициализирован в connect_to_powerbi_report_server
            # (там запрашиваются параметры сервера и вызывается initialize_backend_pbirs)
        return self.pbirs_operations.connect_to_powerbi_report_server()
    
    def load_pbirs_reports(self):
        """Загружает отчеты Power BI Report Server."""
        if hasattr(self, 'pbirs_operations'):
            return self.pbirs_operations.load_pbirs_reports()
    
    def update_folders_combo(self, folders):
        """
        Обновляет комбобокс папок (в режиме server) или рабочие области (в режиме service).
        
        Args:
            folders: Список путей папок (для режима server)
        """
        if not hasattr(self, 'workspace_combo'):
            return
        
        # Сохраняем текущий выбор
        current_text = self.workspace_combo.currentText()
        
        self.workspace_combo.clear()
        if self.current_mode == 'server':
            # Добавляем опцию "Все папки" в начало
            self.workspace_combo.addItem("Все папки")
            # Добавляем папки
            for folder in folders:
                self.workspace_combo.addItem(folder)
            # Если есть предыдущий выбор, пытаемся восстановить
            index = self.workspace_combo.findText(current_text)
            if index >= 0:
                self.workspace_combo.setCurrentIndex(index)
            else:
                self.workspace_combo.setCurrentIndex(0)  # По умолчанию "Все папки"
        else:
            # Для service комбобокс будет заполняться отдельно
            pass
    
    def update_pbirs_reports_table(self, reports, selected_folder=None, name_filter=None):
        """
        Заполняет таблицу отчётов PBIRS данными с фильтрацией по выбранной папке и названию.
        
        Args:
            reports: Список словарей с информацией об отчётах (уже обогащенные данные)
            selected_folder: Выбранная папка для фильтрации (None или "Все папки" - показывать все)
            name_filter: Строка для фильтрации по названию отчета (None или пустая - без фильтра)
        """
        if not hasattr(self, 'pbirs_reports_table'):
            return
        
        table = self.pbirs_reports_table
        self._updating_tables = True
        table.setRowCount(0)
        
        if not reports:
            self._updating_tables = False
            self._fit_pbirs_reports_columns()
            self.update_pbirs_stats([])
            self._update_pbirs_counts(0)
            if hasattr(self, 'pbirs_reports_stack'):
                empty = self.pbirs_reports_empty
                total_all = len(getattr(self, 'pbirs_reports', []) or [])
                if getattr(self, '_connected', False) and total_all > 0:
                    empty.set_state('not_found')
                elif getattr(self, '_connected', False):
                    empty.set_state('no_data')
                else:
                    empty.set_state('disconnected')
                self.pbirs_reports_stack.setCurrentIndex(0)
            return
        
        # Обогащаем данные отчетов, если они еще не обогащены
        # Проверяем, есть ли уже обогащенные поля
        if reports and 'DataSourcesBrief' not in reports[0]:
            reports = enrich_reports_list(reports)
        
        # Фильтруем отчеты по выбранной папке
        filtered_reports = []
        if selected_folder and selected_folder != "Все папки":
            # Нормализуем выбранную папку: добавляем ведущий слеш если отсутствует
            if not selected_folder.startswith('/'):
                selected_folder = '/' + selected_folder
            # Для каждой папки включаем ее подпапки
            for report in reports:
                path = report.get('Path', '')
                # Убедимся, что path - строка
                if not isinstance(path, str):
                    path = str(path)
                # Получаем папку отчета (убираем имя файла)
                report_folder = '/'.join(path.split('/')[:-1]) if '/' in path else '/'
                if not report_folder.startswith('/'):
                    report_folder = '/' + report_folder
                # Проверяем, начинается ли папка отчета с выбранной папки (включая подпапки)
                if report_folder == selected_folder or report_folder.startswith(selected_folder + '/'):
                    filtered_reports.append(report)
        else:
            filtered_reports = reports
        
        # Дополнительная фильтрация по названию отчета
        if name_filter and name_filter.strip():
            name_filter_lower = name_filter.strip().lower()
            filtered_reports = [r for r in filtered_reports if name_filter_lower in r.get('Name', '').lower()]
        
        # Устанавливаем количество строк
        table.setRowCount(len(filtered_reports))
        
        for row, report in enumerate(filtered_reports):
            # Колонка 0: отметка строки (галочка)
            mark_item = QTableWidgetItem("")
            mark_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            report_id = report.get('Id', '')
            mark_item.setCheckState(
                Qt.Checked if report_id in self.marked_pbirs_ids else Qt.Unchecked
            )
            table.setItem(row, 0, mark_item)

            # Колонка 1: Папка
            folder = report.get('FolderDisplay', '/')
            table.setItem(row, 1, QTableWidgetItem(folder))
            
            # Колонка 2: Название отчёта
            name = report.get('Name', 'Без имени')
            table.setItem(row, 2, QTableWidgetItem(name))
            
            # Колонка 3: Размер в МБ
            size_display = report.get('SizeDisplay', '0 МБ')
            table.setItem(row, 3, QTableWidgetItem(size_display))
            
            # Колонка 4: Тип отчёта
            report_type_display = report.get('ReportTypeDisplay', 'Unknown')
            table.setItem(row, 4, QTableWidgetItem(report_type_display))
            
            # Колонка 5: Источники данных (полный текст + tooltip)
            sources_brief = report.get('DataSourcesBrief', 'Нет источников')
            sources_item = QTableWidgetItem(sources_brief)
            table.setItem(row, 5, sources_item)
            # Tooltip с полными ConnectionString
            data_sources = report.get('DataSourcesList', [])
            if data_sources:
                tooltip_lines = []
                for ds in data_sources:
                    if ds is None:
                        continue
                    conn_str = ds.get('ConnectionString', '')
                    if conn_str:
                        tooltip_lines.append(f"• {conn_str}")
                if tooltip_lines:
                    sources_item.setToolTip("Полные строки подключения:\n" + "\n".join(tooltip_lines))
            
            # Колонка 6: Последний статус (полный текст + tooltip)
            last_status = report.get('LastStatus', 'Не запускался')
            last_run_time = report.get('LastRunTime')
            # Если есть планы обновления, но нет времени последнего запуска, показываем "Новое расписание обновления"
            if not last_run_time and report.get('RefreshPlansList'):
                last_status = 'Новое расписание обновления'
            
            status_item = QTableWidgetItem(last_status)
            status_item.setToolTip(f"{last_status}")
            table.setItem(row, 6, status_item)
            
            # Колонка 7: Последнее обновление (полный формат)
            last_run_display = report.get('LastRunDisplayFull', report.get('LastRunDisplay', 'Никогда'))
            table.setItem(row, 7, QTableWidgetItem(last_run_display))
            
            # Колонка 8: Следующее обновление (детализированный формат)
            next_run_display = report.get('NextRunDisplayDetailed', report.get('NextRunDisplay', 'Не запланировано'))
            table.setItem(row, 8, QTableWidgetItem(next_run_display))
            
            # Сохраняем полные данные отчета в userData (колонка 2 — Название)
            table.item(row, 2).setData(Qt.UserRole, report)

            # Колонка 9: прямая ссылка на отчёт
            try:
                report_url = self.get_report_url(report) or ''
            except Exception:
                report_url = ''
            url_item = QTableWidgetItem("Открыть" if report_url else "")
            if report_url:
                url_item.setData(Qt.UserRole, report_url)
                url_item.setToolTip(report_url)
                url_item.setForeground(QBrush(ThemeColors.get_link_color(self.current_theme)))
                font = url_item.font()
                font.setUnderline(True)
                url_item.setFont(font)
            table.setItem(row, 9, url_item)

            # Числа и даты — по правому краю
            for _col in (3, 7, 8):
                _it = table.item(row, _col)
                if _it:
                    _it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            # Статус — «пилюля»
            status_item.setData(PILL_ROLE, ThemeColors.pbirs_status_kind(report))

            # Спокойный статус: цветная полоса 4 px слева, без заливки строки
            kind = ThemeColors.pbirs_row_kind(report)
            if kind in ('error', 'no_schedule'):
                folder_item = table.item(row, 1)
                if folder_item:
                    folder_item.setIcon(make_strip_icon(
                        ThemeColors.get_status_color(kind, self.current_theme)
                    ))
        
        self._updating_tables = False
        self._fit_pbirs_reports_columns()
        self._update_pbirs_counts(len(filtered_reports))
        if hasattr(self, 'pbirs_reports_stack'):
            self.pbirs_reports_stack.setCurrentIndex(1 if filtered_reports else 0)
            if not filtered_reports:
                self.pbirs_reports_empty.set_state('not_found')
        
        # Обновляем статистику PBIRS на основе отфильтрованных данных
        self.update_pbirs_stats(filtered_reports)
        # Уведомления об ошибках (если включены в настройках)
        if hasattr(self, 'notify_operations'):
            try:
                self.notify_operations.check_errors(filtered_reports)
            except Exception:
                pass
    
    def _fit_pbirs_reports_columns(self):
        """
        Подгоняет ширины колонок таблицы отчётов PBIRS.

        Колонка «Размер (МБ)» — по ширине заголовка.
        «Тип», «Обновлено», «Следующее» — по максимуму из заголовка и значений.
        «Ссылка» — по слову «Открыть».
        «Папка» и «Название» растягиваются (режим Stretch в ui_panels).
        """
        table = getattr(self, 'pbirs_reports_table', None)
        if table is None:
            return
        try:
            from PyQt5.QtWidgets import QHeaderView
            header = table.horizontalHeader()
            fm = QFontMetrics(table.font())
            pad = 36  # отступы ячеек и заголовка + запас

            header_text = table.horizontalHeaderItem
            header_w = lambda col: fm.horizontalAdvance(
                header_text(col).text() if header_text(col) else "")

            def values_width(col: int) -> int:
                width = fm.horizontalAdvance(
                    header_text(col).text() if header_text(col) else "")
                for row in range(table.rowCount()):
                    item = table.item(row, col)
                    if item is not None and item.text():
                        width = max(width, fm.horizontalAdvance(item.text()))
                return width + pad

            # «Размер (МБ)» — только по заголовку
            table.setColumnWidth(3, header_w(3) + pad + 4)
            # «Тип», «Обновлено», «Следующее» — максимум из заголовка и значений
            for col in (4, 7, 8):
                table.setColumnWidth(col, values_width(col))
            # «Ссылка» — по слову «Открыть» (и заголовку, если он шире)
            link_w = max(fm.horizontalAdvance("Открыть"), header_w(9)) + pad
            table.setColumnWidth(9, link_w)
        except Exception as e:
            logger.error("Не удалось подогнать колонки отчётов PBIRS: %s", e)

    def update_pbirs_sources_table(self, sources_data, report_filter=None, source_filter=None, kind_filter=None, user_filter=None):
        """
        Заполняет таблицу источников данных PBIRS.
        
        Args:
            sources_data: Список словарей с информацией об источниках данных.
                Каждый словарь должен содержать ключи: Folder, ReportName, DataSource, ConnectionString
            report_filter: Строка для фильтрации по названию отчета (None - без фильтра)
            source_filter: Строка для фильтрации по ConnectionString (None - без фильтра)
            kind_filter: Строка для фильтрации по типу Kind (None - без фильтра, строгое соответствие)
            user_filter: Строка для фильтрации по пользователю (None - без фильтра, строгое соответствие)
        """
        if not hasattr(self, 'pbirs_sources_table'):
            return
        
        table = self.pbirs_sources_table
        table.setRowCount(0)
        
        if not sources_data:
            return
        
        # Фильтрация данных
        filtered_sources = []
        for source_item in sources_data:
            folder = source_item.get('Folder', '')
            report_name = source_item.get('ReportName', '')
            connection_string = source_item.get('ConnectionString', '')
            kind = source_item.get('Kind', '')
            username = source_item.get('Username', '')
            
            # Проверяем фильтр по названию отчета
            report_match = True
            if report_filter and report_filter.strip():
                report_match = report_filter.lower() in report_name.lower()
            
            # Проверяем фильтр по ConnectionString
            source_match = True
            if source_filter and source_filter.strip():
                filter_lower = source_filter.lower()
                connection_string_lower = connection_string.lower()
                source_match = filter_lower in connection_string_lower
            
            # Проверяем фильтр по типу (Kind) — строгое соответствие
            kind_match = True
            if kind_filter and kind_filter.strip():
                kind_match = kind.lower() == kind_filter.lower()
            
            # Проверяем фильтр по пользователю — строгое соответствие
            user_match = True
            if user_filter and user_filter.strip():
                user_match = username.lower() == user_filter.lower()
            
            if report_match and source_match and kind_match and user_match:
                filtered_sources.append(source_item)
        
        # Устанавливаем количество строк
        table.setRowCount(len(filtered_sources))
        
        for row, source_item in enumerate(filtered_sources):
            # Колонка 0: Папка
            folder = source_item.get('Folder', '/')
            table.setItem(row, 0, QTableWidgetItem(folder))
            
            # Колонка 1: Название отчета
            report_name = source_item.get('ReportName', 'Без имени')
            table.setItem(row, 1, QTableWidgetItem(report_name))
            
            # Колонка 2: ConnectionString (сокращенный вид) с дополнительной информацией в tooltip
            connection_string = source_item.get('ConnectionString', '')
            data_source_type = source_item.get('DataSourceType', '')
            created_by = source_item.get('CreatedBy', '')
            created_date = source_item.get('CreatedDateFormatted', '')
            modified_date = source_item.get('ModifiedDateFormatted', '')
            
            # Обрезаем длинные строки
            if len(connection_string) > 100:
                display_string = connection_string[:97] + '...'
            else:
                display_string = connection_string
            table.setItem(row, 2, QTableWidgetItem(display_string))
            
            # Колонка 3: Тип (Kind)
            kind = source_item.get('Kind', '')
            table.setItem(row, 3, QTableWidgetItem(kind))
            
            # Колонка 4: Дата изменения
            table.setItem(row, 4, QTableWidgetItem(modified_date))
            
            # Колонка 5: Пользователь
            username = source_item.get('Username', '')
            table.setItem(row, 5, QTableWidgetItem(username))
            
            # Колонка 6: Следующее обновление
            next_run = source_item.get('NextRunDisplay', 'Не запланировано')
            table.setItem(row, 6, QTableWidgetItem(next_run))
            
            # Создаем расширенный tooltip с дополнительной информацией
            tooltip_lines = []
            if connection_string:
                tooltip_lines.append(f"Источник: {connection_string}")
            if data_source_type:
                tooltip_lines.append(f"Тип источника: {data_source_type}")
            if kind:
                tooltip_lines.append(f"Тип: {kind}")
            if created_by:
                tooltip_lines.append(f"Создатель: {created_by}")
            if created_date:
                tooltip_lines.append(f"Создан: {created_date}")
            if modified_date:
                tooltip_lines.append(f"Изменён: {modified_date}")
            if username:
                tooltip_lines.append(f"Пользователь: {username}")
            
            if tooltip_lines:
                table.item(row, 2).setToolTip("\n".join(tooltip_lines))
        
        # Автоматически подгоняем ширину колонок
        #table.resizeColumnsToContents()
    
    def update_pbirs_details_table(self, reports, name_filter=None):
        """
        Обновляет таблицу детальной информации об отчетах PBIRS.
        
        Args:
            reports: Список отчетов с расширенными данными
            name_filter: Фильтр по названию отчета (часть строки)
        """
        if not hasattr(self, 'pbirs_details_table'):
            return
        
        table = self.pbirs_details_table
        table.setRowCount(0)
        
        # Фильтрация отчетов
        filtered_reports = []
        for report in reports:
            if name_filter:
                report_name = report.get('Name', '')
                if name_filter.lower() not in report_name.lower():
                    continue
            filtered_reports.append(report)
        
        # Сохраняем отфильтрованные данные для использования в фильтрации
        self.pbirs_details_data = filtered_reports
        
        table.setRowCount(len(filtered_reports))
        
        for row, report in enumerate(filtered_reports):
            # ID
            report_id = report.get('Id', '')
            table.setItem(row, 0, QTableWidgetItem(str(report_id)))
            
            # Название
            name = report.get('Name', '')
            table.setItem(row, 1, QTableWidgetItem(name))
            
            # Путь
            path = report.get('Path', '')
            table.setItem(row, 2, QTableWidgetItem(path))
            
            # Тип
            report_type = report.get('ReportTypeDisplay', report.get('Type', ''))
            table.setItem(row, 3, QTableWidgetItem(report_type))
            
            # Размер (МБ)
            size_mb = report.get('SizeDisplay', '0')
            table.setItem(row, 4, QTableWidgetItem(size_mb))
            
            # Источники данных
            data_sources = report.get('DataSourcesDisplay', '')
            table.setItem(row, 5, QTableWidgetItem(data_sources))
            
            # Последний статус
            last_status = report.get('LastStatusDisplay', '')
            table.setItem(row, 6, QTableWidgetItem(last_status))
            
            # Последнее обновление
            last_refresh = report.get('LastRefreshDisplay', '')
            table.setItem(row, 7, QTableWidgetItem(last_refresh))
            
            # Следующее обновление
            next_refresh = report.get('NextRefreshDisplay', '')
            table.setItem(row, 8, QTableWidgetItem(next_refresh))
            
            # Создатель
            created_by = report.get('CreatedBy', '')
            table.setItem(row, 9, QTableWidgetItem(created_by))
        
        # Автоматически подгоняем ширину колонок
        #table.resizeColumnsToContents()
    
    def sort_pbirs_table(self, table_key: str, column: int):
        """
        Сортирует таблицу PBIRS по выбранной колонке.
        Первый двойной клик — сортировка по возрастанию,
        повторный по той же колонке — по убыванию.
        
        Args:
            table_key: Ключ таблицы ('reports' или 'sources')
            column: Индекс колонки для сортировки
        """
        table_map = {
            'reports': getattr(self, 'pbirs_reports_table', None),
            'sources': getattr(self, 'pbirs_sources_table', None),
        }
        table = table_map.get(table_key)
        if not table:
            return
        
        state = self._pbirs_sort_states.get(table_key, {})
        prev_col = state.get('column')
        prev_order = state.get('order', Qt.AscendingOrder)
        
        if prev_col == column:
            # Та же колонка — инвертируем порядок
            new_order = (Qt.DescendingOrder
                         if prev_order == Qt.AscendingOrder
                         else Qt.AscendingOrder)
        else:
            # Другая колонка — сортируем по возрастанию
            new_order = Qt.AscendingOrder
        
        self._pbirs_sort_states[table_key] = {'column': column, 'order': new_order}
        table.sortItems(column, new_order)
    
    def update_pbirs_stats(self, reports):
        """
        Обновляет блок статистики PBIRS на основе отфильтрованных данных.
        Считает: всего отчётов, с ошибками, общий размер в МБ,
        обновления за сутки и состояние расписаний.
        
        Args:
            reports: Список отфильтрованных отчётов PBIRS
        """
        if not hasattr(self, 'pbirs_stats_total'):
            return
        
        total = len(reports)
        
        # Считаем отчёты с ошибками
        errors = 0
        total_size_mb = 0.0
        for report in reports:
            # Проверка статуса ошибки
            last_status = report.get('LastStatus', '')
            if last_status and ('error' in last_status.lower()
                                or 'failed' in last_status.lower()
                                or 'ошибк' in last_status.lower()):
                errors += 1
            
            # Суммируем размер
            size_str = report.get('SizeDisplay', '0 МБ')
            try:
                size_val = float(size_str.replace(' МБ', '').replace(',', '.').strip())
                total_size_mb += size_val
            except (ValueError, AttributeError):
                pass
        
        self.pbirs_stats_total.setText(f"Всего: {total}")
        self.pbirs_stats_errors.setText(f"С ошибками: {errors}")
        self.pbirs_stats_size.setText(f"Общий размер: {total_size_mb:.1f} МБ")

        stats = calc_refresh_state(reports, 'server')
        if hasattr(self, 'pbirs_stats_today'):
            self.pbirs_stats_today.setText(
                f"Сегодня OK: {stats['today_ok']} / ошибок: {stats['today_failed']}"
            )
        if hasattr(self, 'pbirs_stats_state'):
            self.pbirs_stats_state.setText(
                f"Обновились: {stats['refreshed']} / нет расписания: {stats['no_schedule']}"
            )

        # KPI-карточки на вкладке «Отчёты PBIRS»
        cards = getattr(self, 'pbirs_kpi_cards', {})
        if cards:
            if 'total' in cards:
                cards['total'].set_value(str(total))
                cards['total'].set_tooltip(f"Все отчёты. Общий размер: {total_size_mb:.1f} МБ")
            if 'refreshed' in cards:
                cards['refreshed'].set_value(str(stats['refreshed']))
            if 'errors' in cards:
                cards['errors'].set_value(str(errors))
            if 'no_schedule' in cards:
                cards['no_schedule'].set_value(str(stats['no_schedule']))
            if 'today' in cards:
                cards['today'].set_value(f"{stats['today_ok']} / {stats['today_failed']}")

    def _update_pbirs_counts(self, shown):
        """Обновляет счётчик «Показано N из M» для отчётов PBIRS."""
        label = getattr(self, 'pbirs_count_label', None)
        if label is None:
            return
        total_all = len(getattr(self, 'pbirs_reports', []) or [])
        label.setText(f"Показано {shown} из {total_all}")
    
    def update_tabs_visibility(self):
        """
        Обновляет видимость вкладок в зависимости от текущего режима.
        В режиме server скрывает вкладки "Обзор" и "Детали", показывает "Отчёты PBIRS", "Источники PBIRS" и "Детали PBIRS".
        В режиме service показывает "Обзор" и "Детали", скрывает вкладки PBIRS.
        """
        if not hasattr(self, 'tab_widget'):
            return
        
        if self.current_mode == 'server':
            # Скрываем вкладки 0, 1 и 5, показываем вкладки 2, 3 и 4
            self.tab_widget.setTabVisible(0, False)  # Обзор
            self.tab_widget.setTabVisible(1, False)  # Детали (облачная версия)
            self.tab_widget.setTabVisible(2, True)   # Отчёты PBIRS
            self.tab_widget.setTabVisible(3, True)   # Источники PBIRS
            self.tab_widget.setTabVisible(4, True)   # Детали PBIRS
            if self.tab_widget.count() > 5:
                self.tab_widget.setTabVisible(5, False)  # История
            # Открываем вкладку «Отчёты PBIRS»
            self.tab_widget.setCurrentIndex(2)
        else:
            # Показываем вкладки 0, 1 и 5, скрываем вкладки 2, 3 и 4
            self.tab_widget.setTabVisible(0, True)
            self.tab_widget.setTabVisible(1, True)
            self.tab_widget.setTabVisible(2, False)
            self.tab_widget.setTabVisible(3, False)
            self.tab_widget.setTabVisible(4, False)
            if self.tab_widget.count() > 5:
                self.tab_widget.setTabVisible(5, True)
            # По умолчанию открываем вкладку «Обзор»
            self.tab_widget.setCurrentIndex(0)
        
        # Блок статистики PBIRS в углу скрыт: статистика показывается в KPI-карточках
        if hasattr(self, 'pbirs_stats_widget'):
            self.pbirs_stats_widget.setVisible(False)
    
    def set_pbirs_filters_visible(self, visible: bool):
        """Переключает видимость PBIRS-фильтров в левой панели.
        
        Args:
            visible: True — показать PBIRS-фильтры (режим server),
                     False — показать Service-фильтры (режим service)
        """
        if hasattr(self, 'ui_components') and hasattr(self.ui_components, 'panels'):
            self.ui_components.panels._set_pbirs_filters_visible(visible)
    
    def start_refresh_watch(self, items):
        """Запускает наблюдение за обновлением отчётов/датасетов.

        items: список словарей {'mode': 'service'/'server', 'id': ..., 'name': ...}
        """
        if not items:
            return
        if not getattr(self, 'auto_refresh_on_refresh_enabled', True):
            # наблюдение за результатом всё равно можно вести, но автообновление не включаем
            pass
        if not hasattr(self, '_refresh_watch_items'):
            self._refresh_watch_items = []
        existing = {(w.get('mode'), w.get('id')) for w in self._refresh_watch_items}
        for it in items:
            key = (it.get('mode'), it.get('id'))
            if key not in existing:
                self._refresh_watch_items.append({
                    'mode': it.get('mode'),
                    'id': it.get('id'),
                    'name': it.get('name') or it.get('id'),
                })
                existing.add(key)
        self._refresh_watch_active = True
        if not hasattr(self, '_refresh_watch_completed'):
            self._refresh_watch_completed = []

        # Автоматически включаем автообновление (30 сек), если настройка включена
        if getattr(self, 'auto_refresh_on_refresh_enabled', True):
            if not getattr(self, 'auto_refresh_enabled', False):
                try:
                    self.update_timer.start(30000)
                    self.auto_refresh_enabled = True
                    self._refresh_watch_auto_started = True
                    if hasattr(self, 'start_monitor_btn'):
                        self.start_monitor_btn.setEnabled(False)
                    if hasattr(self, 'stop_monitor_btn'):
                        self.stop_monitor_btn.setEnabled(True)
                except Exception as e:
                    logger.error("Не удалось запустить автообновление: %s", e)

    def _check_refresh_watch_completion(self):
        """Проверяет, завершились ли все отслеживаемые обновления."""
        if not getattr(self, '_refresh_watch_active', False):
            return
        if not self._refresh_watch_items:
            self._refresh_watch_active = False
            return

        mode = 'server' if self.current_mode == 'server' else 'service'
        if mode == 'server':
            reports = getattr(self, 'pbirs_reports', []) or []
            status_map = {r.get('Id'): r.get('LastStatus', '') for r in reports}
            def is_progress(st):
                return 'refreshing' in (st or '').lower()
        else:
            datasets = getattr(self, 'datasets', []) or []
            status_map = {d.get('id'): d.get('status', '') for d in datasets}
            def is_progress(st):
                s = (st or '').lower()
                return ('unknown' in s or 'in progress' in s or 'refreshing' in s)

        remaining = []
        for w in list(self._refresh_watch_items):
            if w.get('mode') != mode:
                remaining.append(w)
                continue
            st = status_map.get(w.get('id'), '')
            if is_progress(st):
                remaining.append(w)
            else:
                self._refresh_watch_completed.append(
                    (w.get('name'), st or 'Завершено')
                )
        self._refresh_watch_items = remaining

        if remaining:
            return

        # Все завершены — показываем popup (если включено)
        if getattr(self, 'refresh_result_popup_enabled', True):
            lines = ["Результаты обновления:"]
            for name, st in self._refresh_watch_completed:
                lines.append(f"• {name}: {st}")
            try:
                from PyQt5.QtWidgets import QMessageBox
                QMessageBox.information(
                    self, "Обновление завершено", "\n".join(lines)
                )
            except Exception as e:
                logger.error("Не удалось показать popup: %s", e)

        # Останавливаем автообновление, если оно было запущено этим наблюдением
        if getattr(self, '_refresh_watch_auto_started', False):
            if getattr(self, 'auto_refresh_enabled', False):
                try:
                    self.update_timer.stop()
                    self.auto_refresh_enabled = False
                except Exception:
                    pass
            self._refresh_watch_auto_started = False
            if hasattr(self, 'start_monitor_btn'):
                self.start_monitor_btn.setEnabled(True)
            if hasattr(self, 'stop_monitor_btn'):
                self.stop_monitor_btn.setEnabled(False)

        self._refresh_watch_active = False
        self._refresh_watch_items = []
        self._refresh_watch_completed = []

    def refresh_data(self):
        """Обновление данных."""
        return self.data_loading_methods.refresh_data()
    
    def load_test_data(self):
        """Загружает тестовые данные (демо-режим) для скриншотов."""
        return self.data_loading_methods.load_test_data()
    
    def load_workspaces(self):
        """Загружает список рабочих областей из Power BI."""
        return self.data_loading_methods.load_workspaces()
    
    def load_datasets(self):
        """Загружает датасеты из выбранной рабочей области."""
        return self.data_loading_methods.load_datasets()
    
    def update_dataset_table(self, datasets):
        """Обновляет таблицу датасетов."""
        return self.data_loading_methods.update_dataset_table(datasets)
    
    def update_stats(self, datasets):
        """Обновляет статистику."""
        return self.data_loading_methods.update_stats(datasets)
    
    def get_workspace_name(self, workspace_id):
        """Возвращает имя рабочей области по ID."""
        return self.data_loading_methods.get_workspace_name(workspace_id)
    
    def update_dataset_details(self, dataset):
        """Обновляет детальную информацию о выбранном датасете."""
        return self.data_loading_methods.update_dataset_details(dataset)
    
    def update_ui_for_disconnected_state(self):
        """Обновляет UI для состояния 'не подключено'."""
        return self.ui_operations.update_ui_for_disconnected_state()
    
    def update_ui_for_connected_state(self):
        """Обновляет UI для состояния 'подключено'."""
        return self.ui_operations.update_ui_for_connected_state()
    
    def log_message(self, message: str):
        """Добавляет сообщение в лог."""
        return self.ui_operations.log_message(message)
    
    def on_workspace_selected(self, index):
        """Обработчик выбора рабочей области."""
        return self.ui_operations.on_workspace_selected(index)
    
    def on_dataset_selected(self, item, column):
        """Обработчик выбора датасета."""
        return self.ui_operations.on_dataset_selected(item, column)
    
    def on_pbirs_name_filter_changed(self):
        """Обработчик изменения текста в поле фильтра по названию отчета PBIRS."""
        return self.ui_operations.on_pbirs_name_filter_changed()
    
    def on_pbirs_sources_filter_changed(self):
        """Обработчик изменения фильтров на вкладке источников данных PBIRS."""
        return self.ui_operations.on_pbirs_sources_filter_changed()
    
    def on_pbirs_details_filter_changed(self):
        """Обработчик изменения фильтра на вкладке детальной информации PBIRS."""
        return self.ui_operations.on_pbirs_details_filter_changed()
    
    def on_pbirs_report_double_clicked(self, index):
        """Обработчик двойного клика на отчете PBIRS для открытия детальной информации."""
        # Определяем, из какой таблицы пришел сигнал
        sender_table = self.sender()
        if not sender_table:
            # Если sender не определен, используем таблицу отчетов по умолчанию
            if hasattr(self, 'pbirs_reports_table'):
                table = self.pbirs_reports_table
            else:
                return
        else:
            table = sender_table
        
        row = index.row()
        
        if row < 0 or row >= table.rowCount():
            return
        
        # Получаем данные отчета из userData (колонка 2 — Название)
        item = table.item(row, 2)
        if not item:
            return
        
        report_data = item.data(Qt.UserRole)
        if not report_data:
            return
        
        # Открываем диалоговое окно с детальной информацией
        self.show_report_details_dialog(report_data)
    
    # ========== Методы для вкладки "Детали PBIRS" ==========
    
    def on_pbirs_details_report_selected(self):
        """Обработчик выбора отчета в выпадающем списке на вкладке Детали PBIRS."""
        return self.ui_operations.on_pbirs_details_report_selected()
    
    def enable_pbirs_refresh(self):
        """Включение автоматического обновления для выбранного отчета PBIRS."""
        return self.ui_operations.enable_pbirs_refresh()
    
    def disable_pbirs_refresh(self):
        """Отключение автоматического обновления для выбранного отчета PBIRS."""
        return self.ui_operations.disable_pbirs_refresh()
    
    def trigger_pbirs_manual_refresh(self):
        """Ручной запуск обновления для выбранного отчета PBIRS."""
        return self.ui_operations.trigger_pbirs_manual_refresh()
    
    def add_pbirs_schedule_time(self):
        """Добавление нового времени в расписание PBIRS."""
        return self.ui_operations.add_pbirs_schedule_time()
    
    def remove_pbirs_schedule_time(self):
        """Удаление выбранного времени из расписания PBIRS."""
        return self.ui_operations.remove_pbirs_schedule_time()
    
    def save_pbirs_schedule(self):
        """Сохранение расписания для выбранного отчета PBIRS."""
        return self.ui_operations.save_pbirs_schedule()
    
    def delete_pbirs_schedule(self):
        """Удаление расписания для выбранного отчета PBIRS."""
        return self.ui_operations.delete_pbirs_schedule()

    def execute_pbirs_schedule(self):
        """Немедленный запуск выбранного расписания обновления кэша PBIRS."""
        return self.ui_operations.execute_pbirs_schedule()

    def show_pbirs_refresh_plans_context_menu(self, position):
        """Показывает контекстное меню для таблицы расписаний PBIRS."""
        return self.ui_operations.show_pbirs_refresh_plans_context_menu(position)
    
    def show_pbirs_reports_context_menu(self, position):
        """Показывает контекстное меню для таблицы отчётов PBIRS."""
        return self.ui_operations.show_pbirs_reports_context_menu(position)
    
    def show_pbirs_sources_context_menu(self, position):
        """Показывает контекстное меню для таблицы источников данных PBIRS."""
        return self.ui_operations.show_pbirs_sources_context_menu(position)
    
    def _get_current_pbirs_report(self):
        """Возвращает данные текущего выбранного отчёта PBIRS (или None)."""
        table = getattr(self, 'pbirs_reports_table', None)
        if table is None:
            return None
        row = table.currentRow()
        if row < 0:
            return None
        item = table.item(row, 2)
        if item is None:
            return None
        return item.data(Qt.UserRole)
    
    def download_pbirs_report(self, as_pbit=False):
        """Скачивание выбранного отчёта PBIRS (или шаблона .pbit)."""
        report = self._get_current_pbirs_report()
        if not report:
            self.log_message("Не выбран отчёт PBIRS")
            return
        report_type = report.get('ReportType', 'PowerBIReports')
        self.pbirs_operations.download_pbirs_report(
            report.get('Id', ''), report.get('Name', 'Без имени'),
            report_type, as_pbit=bool(as_pbit),
        )
    
    def delete_pbirs_report(self):
        """Удаление выбранного отчёта PBIRS."""
        report = self._get_current_pbirs_report()
        if not report:
            self.log_message("Не выбран отчёт PBIRS")
            return
        report_type = report.get('ReportType', 'PowerBIReports')
        self.pbirs_operations.delete_pbirs_report(
            report.get('Id', ''), report.get('Name', 'Без имени'), report_type
        )
    
    def upload_pbirs_report(self):
        """Загрузка .pbix-отчёта на сервер PBIRS."""
        return self.pbirs_operations.upload_pbirs_report()

    # ========== Отметки строк ==========

    def on_mark_changed(self, item):
        """Обработчик изменения галочки в таблице датасетов или отчётов PBIRS."""
        if self._updating_tables or item is None:
            return
        table = item.tableWidget()
        if table is getattr(self, 'dataset_table', None) and item.column() == 0:
            id_item = table.item(item.row(), 3)
            dataset_id = id_item.text() if id_item else ''
            if dataset_id:
                if item.checkState() == Qt.Checked:
                    self.marked_ids.add(dataset_id)
                else:
                    self.marked_ids.discard(dataset_id)
        elif table is getattr(self, 'pbirs_reports_table', None) and item.column() == 0:
            first = table.item(item.row(), 2)
            report = first.data(Qt.UserRole) if first else None
            if report:
                report_id = report.get('Id', '')
                if report_id:
                    if item.checkState() == Qt.Checked:
                        self.marked_pbirs_ids.add(report_id)
                    else:
                        self.marked_pbirs_ids.discard(report_id)
        self.update_marked_status()
        if getattr(self, 'filter_only_marked', None) is not None and self.filter_only_marked.isChecked():
            QTimer.singleShot(0, self.apply_filters)

    def update_marked_status(self):
        """Показывает количество отмеченных строк в статус-баре."""
        if not hasattr(self, 'status_bar'):
            return
        count = len(self.marked_pbirs_ids) if self.current_mode == 'server' else len(self.marked_ids)
        self.status_bar.showMessage(f"Отмечено: {count}", 3000)

    def mark_visible_rows(self):
        """Отмечает все видимые строки активной таблицы."""
        if self.current_mode == 'server':
            table = getattr(self, 'pbirs_reports_table', None)
            if table is None:
                return
            for row in range(table.rowCount()):
                first = table.item(row, 2)
                report = first.data(Qt.UserRole) if first else None
                if report and report.get('Id'):
                    self.marked_pbirs_ids.add(report['Id'])
        else:
            table = getattr(self, 'dataset_table', None)
            if table is None:
                return
            for row in range(table.rowCount()):
                id_item = table.item(row, 3)
                if id_item and id_item.text():
                    self.marked_ids.add(id_item.text())
        self.log_message(f"Отмечено строк: {len(self.marked_pbirs_ids) if self.current_mode == 'server' else len(self.marked_ids)}")
        self.apply_filters()

    def clear_marks(self):
        """Снимает все отметки в текущем режиме."""
        if self.current_mode == 'server':
            self.marked_pbirs_ids.clear()
        else:
            self.marked_ids.clear()
        self.log_message("Все отметки сняты")
        self.apply_filters()

    # ========== Прямые ссылки ==========

    def open_url(self, url):
        """Открывает ссылку в браузере."""
        if not url:
            self.log_message("Ссылка недоступна")
            return
        QDesktopServices.openUrl(QUrl(url))
        self.log_message(f"Открыто в браузере: {url}")

    def get_dataset_url(self, dataset):
        """Возвращает ссылку на датасет в Power BI Service."""
        if not dataset:
            return None
        workspace_id = (dataset.get('workspaceId') or dataset.get('workspace_id')
                        or dataset.get('workspace') or self.current_workspace)
        return cloud_dataset_url(workspace_id, dataset.get('id'))

    def open_selected_dataset_link(self, datasets=None):
        """Открывает ссылку на выбранный (или первый отмеченный) датасет."""
        dataset = None
        if datasets:
            dataset = datasets[0] if isinstance(datasets, (list, tuple)) else datasets
        elif self.current_dataset:
            dataset = self.current_dataset
        if dataset is None:
            self.log_message("Не выбран датасет для открытия ссылки")
            return
        url = self.get_dataset_url(dataset)
        if url:
            self.open_url(url)
        else:
            self.log_message("Не удалось построить ссылку на датасет")

    def get_report_url(self, report):
        """Возвращает ссылку на отчёт PBIRS."""
        if not report:
            return None
        base = pbirs_base_url(getattr(self, 'client', None))
        if not base:
            base = 'http://localhost/Reports'
        report_type = report.get('ReportType', 'PowerBIReports')
        if report_type == 'SSRSReport' or report.get('Type') == 'PaginatedReport':
            api_type = 'Reports'
        else:
            api_type = 'PowerBIReports'
        return pbirs_report_url(base, report.get('Path', ''), api_type)

    def open_selected_pbirs_report_link(self):
        """Открывает ссылку на выбранный отчёт PBIRS."""
        report = self._get_current_pbirs_report()
        if not report:
            self.log_message("Не выбран отчёт PBIRS")
            return
        url = self.get_report_url(report)
        if url:
            self.open_url(url)
        else:
            self.log_message("Не удалось построить ссылку на отчёт")

    def on_table_cell_clicked(self, row, col):
        """Клик по ячейке таблицы: «Ссылка» открывает URL, другая ячейка
        выбирает датасет или отчёт для вкладки «Детали»."""
        sender = self.sender()
        if sender is getattr(self, 'dataset_table', None):
            if col == 8:
                item = sender.item(row, col)
                url = ''
                if item is not None:
                    url = str(item.data(Qt.UserRole) or item.text() or '').strip()
                if url:
                    self.open_url(url)
            else:
                self._select_dataset_row(row)
            return
        if sender is getattr(self, 'pbirs_reports_table', None):
            if col == 9:
                item = sender.item(row, col)
                url = ''
                if item is not None:
                    url = str(item.data(Qt.UserRole) or item.text() or '').strip()
                if url:
                    self.open_url(url)
            else:
                item = sender.item(row, 2)
                report = item.data(Qt.UserRole) if item is not None else None
                if report:
                    self.current_pbirs_report = report
                    self.ui_operations.show_pbirs_details_for_report(report)
            return

    def _select_dataset_row(self, row):
        """Делает датасет из строки таблицы текущим для вкладки «Детали»."""
        table = getattr(self, 'dataset_table', None)
        if table is None or row < 0:
            return
        id_item = table.item(row, 3)
        dataset_id = id_item.text() if id_item is not None else ''
        dataset = None
        for ds in self.datasets or []:
            if str(ds.get('id', '')) == dataset_id:
                dataset = ds
                break
        if dataset is None:
            return
        self.current_dataset = dataset
        self.current_workspace = (
            dataset.get('workspaceId')
            or dataset.get('workspace_id')
            or dataset.get('workspace')
            or self.current_workspace
        )
        self.update_dataset_details(dataset)

    def on_dataset_table_selection_changed(self):
        """Синхронизирует выбранный датасет с вкладкой «Детали»."""
        table = getattr(self, 'dataset_table', None)
        if table is not None and table.currentRow() >= 0:
            self._select_dataset_row(table.currentRow())

    def on_pbirs_table_selection_changed(self):
        """Синхронизирует выбранный отчёт с вкладкой «Детали PBIRS»."""
        table = getattr(self, 'pbirs_reports_table', None)
        if table is None or table.currentRow() < 0:
            return
        item = table.item(table.currentRow(), 2)
        report = item.data(Qt.UserRole) if item is not None else None
        if report:
            self.current_pbirs_report = report
            self.ui_operations.show_pbirs_details_for_report(report)

    # ========== Пакетные действия / скачивание PBIRS ==========

    def refresh_pbirs_reports_batch(self, reports):
        return self.pbirs_operations.refresh_reports_batch(reports)

    def set_pbirs_reports_enabled_batch(self, reports, enabled):
        return self.pbirs_operations.set_reports_enabled_batch(reports, enabled)

    def download_pbirs_reports_batch(self, reports, as_pbit=False):
        return self.pbirs_operations.download_reports_batch(
            reports, as_pbit=bool(as_pbit)
        )

    def download_cloud_reports_batch(self, datasets, as_pbit=False):
        """Скачивает .pbix (или шаблон .pbit) для отчётов облака."""
        return self.pbirs_operations.download_cloud_reports_batch(
            datasets, as_pbit=bool(as_pbit)
        )

    def create_pbirs_report_documentation(self):
        """Документация по выбранному отчёту PBIRS (MD, HTML)."""
        report = self._get_current_pbirs_report()
        if not report:
            self.log_message("Не выбран отчёт PBIRS")
            return
        report_type = report.get('ReportType', 'PowerBIReports')
        self.pbirs_operations.create_pbirs_report_documentation(
            report.get('Id', ''), report.get('Name', 'Без имени'), report_type,
        )

    def create_pbirs_reports_documentation_batch(self, reports):
        return self.pbirs_operations.create_reports_documentation_batch(reports)

    def create_cloud_reports_documentation(self, datasets):
        """Документация по отчётам облака выбранных датасетов."""
        return self.pbirs_operations.create_cloud_reports_documentation(datasets)

    def show_pbit_documentation(self, path=None):
        """Диалог «Документация из PBIT» для локального файла .pbit."""
        from src.ui.pbit_doc_dialog import PbitDocumentationDialog
        initial = path if isinstance(path, str) else None
        dialog = PbitDocumentationDialog(self, initial_path=initial)
        dialog.exec()

    def get_name_filter(self):
        """Текст единого фильтра по названию (облако и сервер)."""
        combo = getattr(self, 'name_filter_combo', None)
        if combo is not None:
            return combo.filter_text()
        return (getattr(self, '_shared_report_filter', '') or '').strip()

    def get_shared_report_name_filter(self):
        """Текст общего фильтра по названию (совместимость)."""
        return self.get_name_filter()

    def set_name_filter_text(self, text):
        """Устанавливает текст единого фильтра без вызова обработчиков."""
        self._shared_report_filter = text or ''
        combo = getattr(self, 'name_filter_combo', None)
        if combo is not None:
            combo.set_filter_text(text or '')

    def on_name_filter_changed(self, text=None):
        """Обработчик изменения единого фильтра по названию."""
        self._shared_report_filter = (text or '').strip()
        self.apply_filters()

    def sync_report_name_filter(self, text, source=None):
        """Синхронизирует общий фильтр по названию (совместимость)."""
        self.set_name_filter_text(text)

    def update_name_filter_items(self, names):
        """Обновляет варианты автоподстановки единого фильтра."""
        combo = getattr(self, 'name_filter_combo', None)
        if combo is not None:
            combo.update_names(names)

    def edit_pbirs_schedule(self):
        return self.ui_operations.edit_pbirs_schedule()

    def copy_active_table_to_excel(self):
        """
        Копирует содержимое активной вкладки результатов в буфер обмена
        для вставки в Excel (заголовки + данные, только видимые колонки).
        """
        tables = getattr(self, 'result_tables', {})
        current_index = self.tab_widget.currentIndex() if hasattr(self, 'tab_widget') else -1
        table = tables.get(current_index)
        
        if table is None:
            self.status_bar.showMessage("На этой вкладке нет таблицы результатов", 3000)
            self.log_message("На этой вкладке нет таблицы результатов — копирование не выполнено")
            return
        
        count = copy_table_to_clipboard_and_notify(table)
        tab_name = self.tab_widget.tabText(current_index) if hasattr(self, 'tab_widget') else ''
        if count > 0:
            self.log_message(f"Скопировано в буфер обмена: {count} строк (вкладка «{tab_name}»)")
            self.show_toast(f"Скопировано строк: {count}", "success")
        else:
            self.log_message("Таблица пуста — скопированы только заголовки")
            self.show_toast("Таблица пуста", "info")
    
    def show_report_details_dialog(self, report_data):
        """Открывает диалоговое окно с детальной информацией об отчете."""
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Детали отчета: {report_data.get('Name', 'Без имени')}")
        dialog.setMinimumWidth(800)
        dialog.setMinimumHeight(600)
        
        layout = QVBoxLayout(dialog)
        
        # Текстовое поле с форматированными деталями
        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setFontFamily("Courier New")
        text_edit.setFontPointSize(10)
        
        # Форматируем детали отчёта
        formatted_text = format_report_details(report_data)
        text_edit.setPlainText(formatted_text)
        
        layout.addWidget(text_edit)
        
        # Кнопка закрытия
        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)
        
        dialog.exec()
    
    def update_details_dataset_combo(self, datasets):
        """Синхронизирует вкладку «Детали» со списком датасетов.

        Комбобокса выбора больше нет. Список уже отфильтрован общим
        фильтром по названию: показывается текущий датасет, если он прошёл
        фильтр, иначе первый подходящий. Если список пуст — поля очищаются.
        """
        datasets = list(datasets or [])
        current_id = self.current_dataset.get('id') if isinstance(self.current_dataset, dict) else None
        chosen = None
        same = False
        for ds in datasets:
            if current_id and ds.get('id') == current_id:
                chosen = ds
                same = True
                break
        if chosen is None and datasets:
            chosen = datasets[0]
        if chosen is None:
            self.clear_dataset_details()
            return
        self.current_dataset = chosen
        self.current_workspace = (
            chosen.get('workspaceId')
            or chosen.get('workspace_id')
            or chosen.get('workspace')
            or self.current_workspace
        )
        if not same:
            self.update_dataset_details(chosen)

    def clear_dataset_details(self):
        """Очищает поля деталей и историю, когда нет подходящего датасета."""
        self.current_dataset = None
        for name in ('detail_name', 'detail_id', 'detail_workspace',
                     'detail_refresh_status', 'detail_last_refresh',
                     'detail_next_refresh', 'detail_schedule',
                     'detail_auto_refresh', 'detail_last_refresh_details'):
            label = getattr(self, name, None)
            if label is not None:
                label.setText('-')
        for btn_name in ('enable_btn', 'disable_btn', 'manual_refresh_btn'):
            btn = getattr(self, btn_name, None)
            if btn is not None:
                btn.setEnabled(False)
        table = getattr(self, 'history_table', None)
        if table is not None:
            table.setRowCount(0)
        label = getattr(self, 'history_dataset_label', None)
        if label is not None:
            label.setText('—')
    
    def on_dataset_double_clicked(self, item):
        """Обработчик двойного клика по датасета."""
        return self.ui_operations.on_dataset_double_clicked(item)
    
    def show_context_menu(self, position):
        """Показывает контекстное меню для таблицы датасетов."""
        return self.ui_operations.show_context_menu(position)
    
    def apply_filters(self):
        """Применяет фильтры к списку датасетов."""
        return self.data_filtering_operations.apply_filters()
    
    def start_monitoring(self):
        """Запускает мониторинг в реальном времени."""
        return self.data_filtering_operations.start_monitoring()

    def stop_monitoring(self):
        """Останавливает мониторинг в реальном времени."""
        return self.data_filtering_operations.stop_monitoring()

    def get_monitor_interval(self) -> int:
        """Возвращает выбранный интервал мониторинга в миллисекундах."""
        if hasattr(self, 'monitor_radio_15') and self.monitor_radio_15.isChecked():
            return 15000
        elif hasattr(self, 'monitor_radio_60') and self.monitor_radio_60.isChecked():
            return 60000
        else:
            return 30000  # 30 сек по умолчанию

    def _update_monitor_group_title(self):
        """Обновляет заголовок группы мониторинга при смене периодичности и статуса."""
        if hasattr(self, 'monitor_group'):
            interval_sec = self.get_monitor_interval() // 1000
            if getattr(self, 'auto_refresh_enabled', False):
                self.monitor_group.setTitle("Мониторинг активен")
            else:
                self.monitor_group.setTitle("Мониторинг не активен")

        # Если мониторинг активен — перезапускаем таймер с новым интервалом
        if getattr(self, 'auto_refresh_enabled', False) and hasattr(self, 'update_timer'):
            self.update_timer.setInterval(self.get_monitor_interval())
            self.log_message(f"Интервал мониторинга изменён на {self.get_monitor_interval() // 1000} сек")

    def enable_auto_refresh(self):
        """Включает автоматическое обновление для выбранного датасета."""
        return self.refresh_operations.enable_auto_refresh()
    
    def disable_auto_refresh(self):
        """Отключает автоматическое обновление для выбранного датасета."""
        return self.refresh_operations.disable_auto_refresh()
    
    def trigger_manual_refresh(self):
        """Запускает ручное обновление выбранного датасета."""
        return self.refresh_operations.trigger_manual_refresh()

    def enable_auto_refresh_selected(self, datasets):
        """Включает автоматическое обновление для выбранных датасетов."""
        return self.refresh_operations.enable_auto_refresh_selected(datasets)

    def disable_auto_refresh_selected(self, datasets):
        """Отключает автоматическое обновление для выбранных датасетов."""
        return self.refresh_operations.disable_auto_refresh_selected(datasets)

    def trigger_manual_refresh_selected(self, datasets):
        """Запускает ручное обновление для выбранных датасетов."""
        return self.refresh_operations.trigger_manual_refresh_selected(datasets)

    def edit_refresh_schedule(self):
        """Диалог редактирования расписания обновления для выбранного датасета."""
        return self.refresh_operations.edit_refresh_schedule()

    def show_help(self):
        """Показывает справку."""
        return self.ui_operations.show_help()

    def toggle_debug_logging(self, state):
        """
        Включает/выключает сохранение сырых логов в каталог debug/.

        Args:
            state: Состояние чекбокса (0 - выключено, 2 - включено)
        """
        debug_enabled = state == 2  # Qt.Checked == 2
        debug_path = "debug" if debug_enabled else None
        
        # Сохраняем путь в главном окне для использования при создании клиентов
        self.debug_data_path = debug_path
        
        # Если клиент уже создан, обновляем его путь
        if hasattr(self, 'client') and self.client:
            self.client.set_debug_path(debug_path)
        
        self.log_message(f"Сохранение сырых логов {'включено' if debug_enabled else 'выключено'}")
        if debug_enabled:
            self.log_message(f"Сырые логи будут сохраняться в каталог: {debug_path}")

    def toggle_theme(self, state):
        """
        Переключает тему интерфейса между светлой и тёмной (совместимость).

        Args:
            state: Состояние чекбокса (0 - выключено/светлая, 2 - включено/тёмная)
        """
        dark_enabled = state == 2  # Qt.Checked == 2
        theme_names = list(THEMES.keys())
        new_theme = theme_names[0] if dark_enabled else theme_names[-1]
        self.current_theme = new_theme
        apply_theme_to_app(new_theme)
        self.log_message(f"Тема изменена на '{new_theme}'")

    def toggle_schedule_group(self):
        """Переключает видимость группы управления расписанием."""
        if hasattr(self, 'schedule_group'):
            self.schedule_group.setVisible(not self.schedule_group.isVisible())

    def add_schedule_time(self):
        """Добавляет время из выпадающих списков часов и минут в список."""
        if not hasattr(self, 'schedule_hours_combo') or not hasattr(self, 'schedule_minutes_combo'):
            return
        hours = self.schedule_hours_combo.currentText()
        minutes = self.schedule_minutes_combo.currentText()
        time_text = f"{hours}:{minutes}"
        self.schedule_times_list.addItem(time_text)

    def remove_schedule_time(self):
        """Удаляет выбранное время из списка."""
        if not hasattr(self, 'schedule_times_list'):
            return
        selected = self.schedule_times_list.currentRow()
        if selected >= 0:
            self.schedule_times_list.takeItem(selected)

    def save_schedule(self):
        """Сохраняет расписание для выбранного датасета."""
        if not self.current_dataset or not self.current_workspace:
            self.log_message("Не выбран датасет или рабочая область")
            return
        # Сбор данных из UI
        days = [api_name for api_name, cb in self.schedule_day_checks.items() if cb.isChecked()]
        times = []
        for i in range(self.schedule_times_list.count()):
            times.append(self.schedule_times_list.item(i).text().strip())
        local_time_zone_id = self.schedule_tz_combo.currentText().strip()
        notify_option = self.schedule_notify_combo.currentData()
        enabled = self.schedule_enabled_cb.isChecked()
        
        payload = {
            "enabled": enabled,
            "days": days,
            "times": times,
            "localTimeZoneId": local_time_zone_id,
            "notifyOption": notify_option,
        }
        
        # Делегируем сохранение в refresh_operations
        try:
            dataset_id = self.current_dataset.get('id')
            dataset_name = self.current_dataset.get('name', dataset_id)
            self.log_message(f"Сохранение расписания для {dataset_name}...")
            self.status_bar.showMessage("Сохранение расписания...")
            self.refresh_operations.update_refresh_schedule(
                self.current_workspace, dataset_id, payload
            )
            self.log_message("✓ Расписание сохранено")
            self.status_bar.showMessage("Расписание сохранено", 3000)
            self.refresh_data()
        except Exception as e:
            self.log_message(f"✗ Ошибка сохранения расписания: {e}")
            self.status_bar.showMessage("Ошибка сохранения расписания", 5000)

    def delete_schedule(self):
        """Удаляет расписание для выбранного датасета."""
        if not self.current_dataset or not self.current_workspace:
            self.log_message("Не выбран датасет или рабочая область")
            return
        try:
            dataset_id = self.current_dataset.get('id')
            dataset_name = self.current_dataset.get('name', dataset_id)
            self.log_message(f"Отключение расписания для {dataset_name}...")
            self.status_bar.showMessage("Удаление расписания...")
            self.refresh_operations.disable_auto_refresh(self.current_workspace, dataset_id)
            self.log_message("✓ Запланированное обновление отключено")
            self.status_bar.showMessage("Расписание отключено", 3000)
            self.refresh_data()
        except Exception as e:
            self.log_message(f"✗ Ошибка удаления расписания: {e}")
            self.status_bar.showMessage("Ошибка удаления расписания", 5000)

    def load_schedule_to_ui(self, schedule_data: dict):
        """
        Загружает данные расписания в элементы управления UI.
        
        Args:
            schedule_data: Словарь с данными расписания (ключи: enabled, days, times, localTimeZoneId, notifyOption)
        """
        if not schedule_data:
            # Если расписание отсутствует, сбрасываем UI
            self._clear_schedule_ui()
            return
        
        # enabled
        if hasattr(self, 'schedule_enabled_cb'):
            self.schedule_enabled_cb.setChecked(schedule_data.get('enabled', False))
        
        # days
        days = schedule_data.get('days', [])
        if hasattr(self, 'schedule_day_checks'):
            for api_name, cb in self.schedule_day_checks.items():
                cb.setChecked(api_name in days)
        
        # times
        times = schedule_data.get('times', [])
        if hasattr(self, 'schedule_times_list'):
            self.schedule_times_list.clear()
            for time_str in times:
                self.schedule_times_list.addItem(time_str)
        
        # localTimeZoneId
        tz_id = schedule_data.get('localTimeZoneId', 'UTC')
        if hasattr(self, 'schedule_tz_combo'):
            index = self.schedule_tz_combo.findText(tz_id)
            if index >= 0:
                self.schedule_tz_combo.setCurrentIndex(index)
            else:
                # Если часовой пояс не найден, добавляем его
                self.schedule_tz_combo.addItem(tz_id)
                self.schedule_tz_combo.setCurrentIndex(self.schedule_tz_combo.count() - 1)
        
        # notifyOption
        notify = schedule_data.get('notifyOption', 'MailOnFailure')
        if hasattr(self, 'schedule_notify_combo'):
            index = self.schedule_notify_combo.findData(notify)
            if index >= 0:
                self.schedule_notify_combo.setCurrentIndex(index)
            else:
                # Если опция не найдена, устанавливаем по умолчанию
                self.schedule_notify_combo.setCurrentIndex(0)

    # ========== Новые элементы UI: KPI, бейдж режима, логи, уведомления ==========

    def update_mode_badge(self):
        """Подсвечивает кнопку выбранного режима: «Облако» или «Сервер»."""
        mode = self.current_mode
        pairs = (
            (getattr(self, 'connect_cloud_btn', None), mode == 'service'),
            (getattr(self, 'connect_server_btn', None), mode == 'server'),
        )
        for btn, active in pairs:
            if btn is None:
                continue
            btn.blockSignals(True)
            btn.setCheckable(True)
            btn.setChecked(active)
            btn.setObjectName('primary' if active else 'secondary')
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()
            btn.blockSignals(False)

    def on_kpi_clicked(self, key):
        """Клик по KPI-карточке включает соответствующий фильтр."""
        if key == 'duration':
            if hasattr(self, 'tab_widget'):
                for idx in range(self.tab_widget.count()):
                    if (self.tab_widget.tabText(idx) == 'История'
                            and self.tab_widget.isTabVisible(idx)):
                        self.tab_widget.setCurrentIndex(idx)
                        break
            return

        if self.current_mode == 'server':
            mapping = {
                'refreshed': getattr(self, 'filter_pbirs_success', None),
                'errors': getattr(self, 'filter_pbirs_errors', None),
                'no_schedule': getattr(self, 'filter_pbirs_no_schedule', None),
                'today': getattr(self, 'filter_pbirs_errors', None),
            }
            all_filters = [
                getattr(self, 'filter_pbirs_no_schedule', None),
                getattr(self, 'filter_pbirs_no_auth', None),
                getattr(self, 'filter_pbirs_success', None),
                getattr(self, 'filter_pbirs_errors', None),
                getattr(self, 'filter_pbirs_in_progress', None),
                getattr(self, 'filter_pbirs_same_time', None),
            ]
        else:
            mapping = {
                'refreshed': getattr(self, 'filter_refreshed_today', None),
                'errors': getattr(self, 'filter_errors', None),
                'no_schedule': getattr(self, 'filter_no_schedule', None),
                'today': getattr(self, 'filter_errors', None),
            }
            all_filters = [
                getattr(self, 'filter_enabled', None),
                getattr(self, 'filter_recent', None),
                getattr(self, 'filter_errors', None),
                getattr(self, 'filter_except_not_use', None),
                getattr(self, 'filter_in_progress', None),
                getattr(self, 'filter_no_schedule', None),
                getattr(self, 'filter_refreshed_today', None),
            ]

        if key == 'total':
            for cb in all_filters:
                if cb is not None:
                    cb.blockSignals(True)
                    cb.setChecked(False)
                    cb.blockSignals(False)
            self.set_name_filter_text('')
            self.apply_filters()
            return

        target = mapping.get(key)
        if target is None:
            return
        target.blockSignals(True)
        target.setChecked(not target.isChecked())
        target.blockSignals(False)
        self.apply_filters()

    def toggle_sidebar(self):
        """Сворачивает или разворачивает левую панель."""
        panel = getattr(self, 'left_panel', None)
        if panel is not None:
            panel.setVisible(not panel.isVisible())

    def set_busy(self, busy: bool):
        """Блокирует кнопки на время операции и включает курсор ожидания."""
        self._busy = bool(busy)
        for btn in getattr(self, 'action_buttons', []) or []:
            if btn is not None:
                btn.setEnabled(not busy)
        if busy:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            if hasattr(self, 'status_bar'):
                self.status_bar.showMessage("Выполняется операция...")
        else:
            while QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

    def show_toast(self, text: str, kind: str = "info", timeout_ms: int = 3000):
        """Показывает короткое всплывающее уведомление внизу справа."""
        try:
            if getattr(self, '_toast', None) is not None:
                try:
                    self._toast.close()
                except Exception:
                    pass
            self._toast = ToastNotification(self, text, kind, timeout_ms)
        except Exception:
            if hasattr(self, 'status_bar'):
                self.status_bar.showMessage(text, timeout_ms)

    def toggle_logs_panel(self):
        """Разворачивает или сворачивает панель логов."""
        self.logs_expanded = not getattr(self, 'logs_expanded', False)
        if hasattr(self, 'logs_text'):
            self.logs_text.setVisible(self.logs_expanded)
        btn = getattr(self, 'logs_toggle_btn', None)
        if btn is not None:
            btn.setText("▾ Логи" if self.logs_expanded else "▸ Логи")
        splitter = getattr(self, 'vertical_splitter', None)
        if splitter is not None:
            total = sum(splitter.sizes()) or 800
            if self.logs_expanded:
                h = max(160, int(total * 0.32))
                splitter.setSizes([max(200, total - h), h])
            else:
                splitter.setSizes([max(200, total - 44), 44])

    def on_log_filter_changed(self, idx=None):
        """Применяет фильтр уровня логов."""
        combo = getattr(self, 'logs_filter_combo', None)
        key = combo.currentData() if combo is not None else ""
        handler = getattr(self, 'log_handler', None)
        if handler is not None:
            handler.set_filter(key or "")

    def copy_logs(self):
        """Копирует содержимое логов в буфер обмена."""
        text = self.logs_text.toPlainText() if hasattr(self, 'logs_text') else ''
        QApplication.clipboard().setText(text)
        self.show_toast("Логи скопированы", "success")

    def clear_logs(self):
        """Очищает панель логов."""
        if hasattr(self, 'logs_text'):
            self.logs_text.clear()
        handler = getattr(self, 'log_handler', None)
        if handler is not None:
            handler.clear()
        self.show_toast("Логи очищены", "info")

    def set_compact_view(self, table, compact: bool):
        """Переключает компактный вид таблицы."""
        if table is None:
            return
        header = table.verticalHeader()
        header.setVisible(not compact)
        header.setDefaultSectionSize(24 if compact else 34)
        table.setWordWrap(not compact)

    def save_column_widths(self):
        """Сохраняет ширины колонок таблиц в настройки."""
        try:
            data = {}
            for name in ('dataset_table', 'pbirs_reports_table',
                         'pbirs_sources_table', 'pbirs_refresh_plans_table',
                         'history_table'):
                table = getattr(self, name, None)
                if table is None:
                    continue
                data[name] = [table.columnWidth(i) for i in range(table.columnCount())]
            self.settings_manager.set('table_columns', data)
            self.settings_manager.save()
        except Exception as e:
            logger.error("Не удалось сохранить ширины колонок: %s", e)

    def restore_column_widths(self):
        """Восстанавливает сохранённые ширины колонок таблиц."""
        try:
            data = self.settings_manager.all().get('table_columns') or {}
        except Exception:
            data = {}
        if not isinstance(data, dict):
            return
        from PyQt5.QtWidgets import QHeaderView
        for name, widths in data.items():
            table = getattr(self, name, None)
            if table is None or not isinstance(widths, list):
                continue
            header = table.horizontalHeader()
            cols = list(range(min(len(widths), table.columnCount())))
            stretch_cols = [c for c in cols if not table.isColumnHidden(c)
                            and header.sectionResizeMode(c) == QHeaderView.Stretch]
            saved_sum = sum(widths[c] for c in cols
                            if c > 0 and isinstance(widths[c], int) and widths[c] > 0)
            viewport_w = table.viewport().width()
            # Старые сохранённые ширины не должны ломать растяжение колонок:
            # если они не помещаются в окно, остаются новые ширины по умолчанию
            if viewport_w > 100 and saved_sum > viewport_w - 160 * max(1, len(stretch_cols)):
                continue
            for col in cols:
                w = widths[col]
                if col == 0 or not isinstance(w, int) or w <= 0:
                    continue
                if header.sectionResizeMode(col) in (QHeaderView.Fixed,
                                                     QHeaderView.Stretch):
                    continue
                header.setSectionResizeMode(col, QHeaderView.Interactive)
                table.setColumnWidth(col, w)

    def closeEvent(self, event):
        self.save_column_widths()
        super(PowerBIMonitorUI, self).closeEvent(event)

    def _clear_schedule_ui(self):
        """Сбрасывает элементы управления расписанием в состояние по умолчанию."""
        if hasattr(self, 'schedule_enabled_cb'):
            self.schedule_enabled_cb.setChecked(False)
        if hasattr(self, 'schedule_day_checks'):
            for cb in self.schedule_day_checks.values():
                cb.setChecked(False)
        if hasattr(self, 'schedule_times_list'):
            self.schedule_times_list.clear()
        if hasattr(self, 'schedule_tz_combo'):
            self.schedule_tz_combo.setCurrentIndex(0)
        if hasattr(self, 'schedule_notify_combo'):
            self.schedule_notify_combo.setCurrentIndex(0)