#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Модуль панелей пользовательского интерфейса.
Содержит методы создания левой, центральной панелей и вкладок.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox,
    QGroupBox, QTreeWidget, QCheckBox, QRadioButton, QTableWidget, QHeaderView,
    QAbstractItemView, QTabWidget, QTextEdit, QFormLayout,
    QProgressBar, QLineEdit, QListWidget, QGridLayout, QFrame,
    QSizePolicy, QStackedWidget
)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QFont, QColor

from .icons import get_icon
from .theme_colors import ThemeColors
from .widgets.components import (
    KpiCard, EmptyStateWidget, IconGroupBox, StatusPillDelegate, PILL_ROLE
)


from .widgets import (
    create_group_box,
    create_button,
    create_table_widget,
    create_tree_widget,
    create_label,
    create_progress_bar,
    create_text_edit,
    create_combo_box,
    create_check_box,
    create_tab_widget
)
from .table_export import install_table_export
from .widgets.workspace_tree import WorkspaceTree
from .widgets.link_cursor import install_link_cursor


class UIPanels:
    """Класс для создания панелей интерфейса."""
    
    def __init__(self, main_window):
        """
        Инициализация с ссылкой на главное окно.
        
        Args:
            main_window: Экземпляр PowerBIMonitorUI
        """
        self.main = main_window

    def _icon(self, name):
        """Возвращает SVG-иконку в цвете текущей темы."""
        theme = getattr(self.main, 'current_theme', 'Тёмная')
        return get_icon(name, ThemeColors.get_icon_color(theme))
    
    def create_left_panel(self):
        """Создает левую панель навигации."""
        panel = QWidget()
        panel.setObjectName("sidebar")
        panel.setMinimumWidth(240)
        panel.setMaximumWidth(320)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        
        # Кнопка подключения теперь в верхней панели
        
        # Группа "Рабочие области"
        workspace_layout = QVBoxLayout()
        workspace_layout.setContentsMargins(8, 8, 8, 8)
        workspace_layout.setSpacing(8)
        
        self.main.workspace_combo = WorkspaceTree()
        self.main.workspace_combo.currentIndexChanged.connect(self.main.on_workspace_selected)
        workspace_layout.addWidget(self.main.workspace_combo)
        
        refresh_workspaces_btn = create_button(
            "Обновить список",
            tooltip="Загрузить список рабочих областей или папок",
            callback=self.main.load_workspaces,
            icon=self._icon('refresh'),
        )
        workspace_layout.addWidget(refresh_workspaces_btn)
        
        workspace_group = IconGroupBox("Рабочие области")
        workspace_group.setIcon(self._icon('folder'))
        workspace_group.setLayout(workspace_layout)
        self.main.workspace_group = workspace_group  # сохраняем для изменения заголовка
        layout.addWidget(workspace_group)
        
        # Группа "Датасеты" удалена по требованию
        # (выбор датасета теперь только через таблицу в центральной панели)
        # Создаем дерево датасетов как заглушку (не отображается) для совместимости кода
        self.main.dataset_tree = QTreeWidget()
        self.main.dataset_tree.setHeaderLabels(["Название", "Статус", "Обновление"])
        
        # Группа "Фильтры"
        filter_layout = QVBoxLayout()
        filter_layout.setContentsMargins(8, 8, 8, 8)
        filter_layout.setSpacing(8)
        
        # === Фильтры для Power BI Service (облако) ===
        self.main.filter_enabled = create_check_box("Только с включенным обновлением")
        self.main.filter_enabled.stateChanged.connect(lambda state, cb=self.main.filter_enabled: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_enabled)
        
        self.main.filter_recent = create_check_box("Только с выключенным обновлением")
        self.main.filter_recent.stateChanged.connect(lambda state, cb=self.main.filter_recent: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_recent)
        
        # Новые фильтры
        self.main.filter_errors = create_check_box("С ошибками при обновлении")
        self.main.filter_errors.stateChanged.connect(lambda state, cb=self.main.filter_errors: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_errors)
        
        self.main.filter_except_not_use = create_check_box("Все кроме not_use")
        self.main.filter_except_not_use.stateChanged.connect(lambda state, cb=self.main.filter_except_not_use: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_except_not_use)

        self.main.filter_no_schedule = create_check_box("Нет расписания")
        self.main.filter_no_schedule.stateChanged.connect(lambda state, cb=self.main.filter_no_schedule: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_no_schedule)

        self.main.filter_refreshed_today = create_check_box("Обновились сегодня")
        self.main.filter_refreshed_today.stateChanged.connect(lambda state, cb=self.main.filter_refreshed_today: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_refreshed_today)
        
        self.main.filter_in_progress = create_check_box("В процессе обновления")
        self.main.filter_in_progress.stateChanged.connect(lambda state, cb=self.main.filter_in_progress: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_in_progress)
        
        # === Фильтры для PBIRS (сервер) ===
        self.main.filter_pbirs_no_schedule = create_check_box("Без расписаний")
        self.main.filter_pbirs_no_schedule.stateChanged.connect(lambda state, cb=self.main.filter_pbirs_no_schedule: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_pbirs_no_schedule)
        
        self.main.filter_pbirs_no_auth = create_check_box("Без аутентификации")
        self.main.filter_pbirs_no_auth.stateChanged.connect(lambda state, cb=self.main.filter_pbirs_no_auth: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_pbirs_no_auth)
        
        self.main.filter_pbirs_success = create_check_box("Успешно обновлённые")
        self.main.filter_pbirs_success.stateChanged.connect(lambda state, cb=self.main.filter_pbirs_success: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_pbirs_success)
        
        self.main.filter_pbirs_errors = create_check_box("С ошибками последнего обновления")
        self.main.filter_pbirs_errors.stateChanged.connect(lambda state, cb=self.main.filter_pbirs_errors: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_pbirs_errors)
        
        self.main.filter_pbirs_in_progress = create_check_box("В процессе обновления")
        self.main.filter_pbirs_in_progress.stateChanged.connect(lambda state, cb=self.main.filter_pbirs_in_progress: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_pbirs_in_progress)
        
        self.main.filter_pbirs_same_time = create_check_box("Одинаковое время обновления")
        self.main.filter_pbirs_same_time.stateChanged.connect(lambda state, cb=self.main.filter_pbirs_same_time: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_pbirs_same_time)
        
        # === Общий фильтр: только отмеченные ===
        self.main.filter_only_marked = create_check_box("Только отмеченные")
        self.main.filter_only_marked.stateChanged.connect(lambda state, cb=self.main.filter_only_marked: self.main.apply_filters())
        filter_layout.addWidget(self.main.filter_only_marked)

        marks_layout = QHBoxLayout()
        marks_layout.setSpacing(8)
        mark_visible_btn = create_button(
            "Отметить видимые",
            tooltip="Отметить все строки, показанные в таблице",
            callback=self.main.mark_visible_rows,
            icon=self._icon('check'),
        )
        clear_marks_btn = create_button(
            "Снять отметки",
            tooltip="Снять все отметки",
            callback=self.main.clear_marks,
        )
        marks_layout.addWidget(mark_visible_btn)
        marks_layout.addWidget(clear_marks_btn)
        filter_layout.addLayout(marks_layout)
        
        filter_group = IconGroupBox("Фильтры")
        filter_group.setIcon(self._icon('filter'))
        filter_group.setLayout(filter_layout)
        layout.addWidget(filter_group)
        
        # По умолчанию скрываем PBIRS-фильтры (показываются только в режиме server)
        self._set_pbirs_filters_visible(False)

        # Группа "Мониторинг"
        monitor_layout = QVBoxLayout()
        monitor_layout.setContentsMargins(8, 8, 8, 8)
        monitor_layout.setSpacing(8)

        # RadioButton для выбора периодичности (единичный выбор)
        period_layout = QHBoxLayout()
        period_layout.setSpacing(8)

        self.main.monitor_radio_15 = QRadioButton("15 сек")
        self.main.monitor_radio_30 = QRadioButton("30 сек")
        self.main.monitor_radio_60 = QRadioButton("60 сек")

        # По умолчанию выбран 30 сек
        self.main.monitor_radio_30.setChecked(True)

        # При клике на radio button обновляем заголовок группы и интервал
        self.main.monitor_radio_15.clicked.connect(self.main._update_monitor_group_title)
        self.main.monitor_radio_30.clicked.connect(self.main._update_monitor_group_title)
        self.main.monitor_radio_60.clicked.connect(self.main._update_monitor_group_title)

        period_layout.addWidget(self.main.monitor_radio_15)
        period_layout.addWidget(self.main.monitor_radio_30)
        period_layout.addWidget(self.main.monitor_radio_60)
        monitor_layout.addLayout(period_layout)

        self.main.start_monitor_btn = create_button(
            "Запустить мониторинг",
            tooltip="Запустить периодическое обновление данных",
            callback=self.main.start_monitoring,
            style="primary",
            icon=self._icon('play'),
        )
        monitor_layout.addWidget(self.main.start_monitor_btn)

        self.main.stop_monitor_btn = create_button(
            "Остановить мониторинг",
            tooltip="Остановить периодическое обновление данных",
            callback=self.main.stop_monitoring,
            style="secondary",
            icon=self._icon('stop'),
        )
        self.main.stop_monitor_btn.setEnabled(False)
        monitor_layout.addWidget(self.main.stop_monitor_btn)

        self.main.monitor_group = IconGroupBox("Мониторинг (периодичность опроса 30 сек)")
        self.main.monitor_group.setIcon(self._icon('monitor'))
        self.main.monitor_group.setLayout(monitor_layout)
        layout.addWidget(self.main.monitor_group)

        # Группа "Настройки" перенесена в отдельное окно (кнопка «Настройки» на верхней панели)

        layout.addStretch()
        return panel
        
    def create_center_panel(self):
        """Создает центральную панель с информацией."""
        panel = QWidget()
        panel.setObjectName("content_area")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 8, 16, 16)
        layout.setSpacing(8)
        
        # Вкладки
        self.main.tab_widget = QTabWidget()
        self.main.tab_widget.setIconSize(QSize(16, 16))
        
        # Вкладка "Обзор"
        overview_tab = self.create_overview_tab()
        self.main.tab_widget.addTab(overview_tab, self._icon('overview'), "Обзор")
        
        # Вкладка "Детали"
        details_tab = self.create_details_tab()
        self.main.tab_widget.addTab(details_tab, self._icon('details'), "Детали")
        
        # Вкладка "Отчёты PBIRS" (скрыта по умолчанию, показывается только в режиме server)
        pbirs_reports_tab = self.create_pbirs_reports_tab()
        self.main.tab_widget.addTab(pbirs_reports_tab, self._icon('report'), "Отчёты PBIRS")
        
        # Вкладка "Источники PBIRS" (скрыта по умолчанию, показывается только в режиме server)
        pbirs_sources_tab = self.create_pbirs_sources_tab()
        self.main.tab_widget.addTab(pbirs_sources_tab, self._icon('sources'), "Источники PBIRS")
        
        # Вкладка "Детали PBIRS" (скрыта по умолчанию, показывается только в режиме server)
        pbirs_details_tab = self.create_pbirs_details_tab()
        self.main.tab_widget.addTab(pbirs_details_tab, self._icon('details'), "Детали PBIRS")
        
        # Вкладка "История обновлений" (для облака, индекс 5)
        history_tab = self.create_history_tab()
        self.main.tab_widget.addTab(history_tab, self._icon('history'), "История")
        
        # Вкладка "Логи" удалена - логи теперь в нижнем блоке
        # logs_tab = self.create_logs_tab()
        # self.main.tab_widget.addTab(logs_tab, "Логи")
        
        # Блок статистики PBIRS (справа от заголовков вкладок, только для режима server)
        self.main.pbirs_stats_widget = QWidget()
        stats_layout = QHBoxLayout(self.main.pbirs_stats_widget)
        stats_layout.setContentsMargins(5, 0, 5, 0)
        stats_layout.setSpacing(10)
        
        self.main.pbirs_stats_total = QLabel("Всего: 0")
        self.main.pbirs_stats_errors = QLabel("С ошибками: 0")
        self.main.pbirs_stats_size = QLabel("Общий размер: 0 МБ")
        self.main.pbirs_stats_today = QLabel("Сегодня OK: 0 / ошибок: 0")
        self.main.pbirs_stats_state = QLabel("Обновились: 0 / нет расписания: 0")
        
        for label in [self.main.pbirs_stats_total, self.main.pbirs_stats_errors,
                      self.main.pbirs_stats_size, self.main.pbirs_stats_today,
                      self.main.pbirs_stats_state]:
            label.setVisible(False)
            stats_layout.addWidget(label)
        
        self.main.tab_widget.setCornerWidget(self.main.pbirs_stats_widget, Qt.TopRightCorner)
        self.main.pbirs_stats_widget.setVisible(False)  # Скрыт: статистика теперь в KPI-карточках
        
        # Реестр «вкладка → таблица результатов» для копирования в Excel
        self.main.result_tables = {
            0: getattr(self.main, 'dataset_table', None),
            2: getattr(self.main, 'pbirs_reports_table', None),
            3: getattr(self.main, 'pbirs_sources_table', None),
            4: getattr(self.main, 'pbirs_refresh_plans_table', None),
            5: getattr(self.main, 'history_table', None),
        }
        
        layout.addWidget(self.main.tab_widget)
        return panel
        
    def create_overview_tab(self):
        """Создает вкладку обзора."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        
        # KPI-карточки: крупное число и подпись, клик включает фильтр
        kpi_layout = QHBoxLayout()
        kpi_layout.setSpacing(8)
        self.main.kpi_cards = {}
        kpi_defs = [
            ('total', 'Всего', 'Все датасеты. Клик — сбросить фильтры'),
            ('refreshed', 'Обновились', 'Обновились сегодня. Клик — фильтр'),
            ('errors', 'Ошибки', 'С ошибкой обновления. Клик — фильтр'),
            ('no_schedule', 'Нет расписания', 'Без расписания. Клик — фильтр'),
            ('today', 'Сегодня OK / ошибок', 'Обновления за сегодня. Клик — фильтр ошибок'),
            ('duration', 'Средняя длительность', 'Средняя длительность обновления'),
        ]
        for key, caption, tip in kpi_defs:
            card = KpiCard(key, caption)
            card.set_tooltip(tip)
            card.clicked.connect(self.main.on_kpi_clicked)
            self.main.kpi_cards[key] = card
            kpi_layout.addWidget(card, 1)
        layout.addLayout(kpi_layout)

        # Скрытые метки старой статистики (для совместимости)
        self.main.total_datasets_label = QLabel("")
        self.main.enabled_refresh_label = QLabel("")
        self.main.failed_refresh_label = QLabel("")
        self.main.last_update_label = QLabel("")
        self.main.today_ok_label = QLabel("")
        self.main.refresh_state_label = QLabel("")
        self.main.avg_duration_label = QLabel("")
        for _lbl in (self.main.total_datasets_label, self.main.enabled_refresh_label,
                     self.main.failed_refresh_label, self.main.last_update_label,
                     self.main.today_ok_label, self.main.refresh_state_label,
                     self.main.avg_duration_label):
            _lbl.setVisible(False)
            layout.addWidget(_lbl)
        
        # Фильтр по названию датасета
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(8)
        filter_label = QLabel("Фильтр по названию:")
        self.main.dataset_name_filter = QLineEdit()
        self.main.dataset_name_filter.setPlaceholderText("Введите часть названия...")
        self.main.dataset_name_filter.textChanged.connect(self.main.apply_filters)
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self.main.dataset_name_filter)
        layout.addLayout(filter_layout)
        
        # Строка над таблицей: счётчик «Показано N из M» и компактный вид
        count_layout = QHBoxLayout()
        count_layout.setSpacing(8)
        self.main.dataset_count_label = QLabel("Показано 0 из 0")
        self.main.dataset_count_label.setObjectName("subtitle")
        count_layout.addWidget(self.main.dataset_count_label)
        count_layout.addStretch()
        self.main.dataset_compact_btn = QPushButton("Компактный вид")
        self.main.dataset_compact_btn.setObjectName("secondary")
        self.main.dataset_compact_btn.setCheckable(True)
        self.main.dataset_compact_btn.setIcon(self._icon('compact'))
        self.main.dataset_compact_btn.setIconSize(QSize(16, 16))
        self.main.dataset_compact_btn.setCursor(Qt.PointingHandCursor)
        self.main.dataset_compact_btn.setToolTip("Скрыть номера строк и уменьшить высоту строк")
        self.main.dataset_compact_btn.toggled.connect(
            lambda checked: self.main.set_compact_view(self.main.dataset_table, checked)
        )
        count_layout.addWidget(self.main.dataset_compact_btn)
        layout.addLayout(count_layout)

        # Таблица датасетов
        self.main.dataset_table = QTableWidget()
        self.main.dataset_table.setColumnCount(9)
        self.main.dataset_table.setHorizontalHeaderLabels([
            "", "Название", "Рабочая область", "ID датасета", "Status",
            "Последнее обновление", "Следующее", "Автообновление", "Ссылка"
        ])
        # Скрыть столбец ID датасета
        self.main.dataset_table.setColumnHidden(3, True)
        # Зебра и подсветка при наведении; шапка закреплена по умолчанию
        self.main.dataset_table.setAlternatingRowColors(True)
        self.main.dataset_table.setMouseTracking(True)
        self.main.dataset_table.viewport().setMouseTracking(True)
        self.main.dataset_table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        # Настройка ширины колонок: колонка отметки — узкая, первая
        ds_header = self.main.dataset_table.horizontalHeader()
        ds_header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.main.dataset_table.setColumnWidth(0, 32)
        ds_header.setSectionResizeMode(1, QHeaderView.Interactive)
        ds_header.setSectionResizeMode(2, QHeaderView.Interactive)
        ds_header.setSectionResizeMode(4, QHeaderView.Interactive)
        ds_header.setSectionResizeMode(5, QHeaderView.Interactive)
        ds_header.setSectionResizeMode(6, QHeaderView.Interactive)
        ds_header.setSectionResizeMode(7, QHeaderView.Interactive)
        ds_header.setSectionResizeMode(8, QHeaderView.Interactive)
        for _col, _w in ((1, 240), (2, 160), (4, 130), (5, 160), (6, 160), (7, 120), (8, 240)):
            self.main.dataset_table.setColumnWidth(_col, _w)
        # «Пилюли» статусов в колонке Status
        self.main.dataset_status_delegate = StatusPillDelegate(
            lambda: self.main.current_theme, self.main.dataset_table
        )
        self.main.dataset_table.setItemDelegateForColumn(4, self.main.dataset_status_delegate)
        self.main.dataset_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.main.dataset_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.main.dataset_table.itemDoubleClicked.connect(self.main.on_dataset_double_clicked)
        self.main.dataset_table.itemChanged.connect(self.main.on_mark_changed)
        self.main.dataset_table.cellClicked.connect(self.main.on_table_cell_clicked)
        # Контекстное меню
        self.main.dataset_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.main.dataset_table.customContextMenuRequested.connect(self.main.show_context_menu)
        
        # Горячие клавиши Ctrl+A (выделить все) / Ctrl+C (копировать в Excel)
        install_table_export(self.main.dataset_table)
        # Курсор-указатель над столбцом «Ссылка»
        install_link_cursor(self.main.dataset_table, 8)

        # Пустое состояние вместо пустой таблицы
        self.main.dataset_empty = EmptyStateWidget()
        self.main.dataset_empty.connect_cloud.connect(self.main.connect_to_powerbi)
        self.main.dataset_empty.connect_server.connect(self.main.connect_to_powerbi_report_server)
        self.main.dataset_empty.set_state('disconnected')
        self.main.dataset_stack = QStackedWidget()
        self.main.dataset_stack.addWidget(self.main.dataset_empty)  # index 0
        self.main.dataset_stack.addWidget(self.main.dataset_table)  # index 1
        self.main.dataset_stack.setCurrentIndex(0)
        layout.addWidget(self.main.dataset_stack, 1)
        
        # Прогресс-бар скрыт, пока операции не выполняются
        self.main.progress_bar = QProgressBar()
        self.main.progress_bar.setVisible(False)
        self.main.progress_bar.setMinimumHeight(8)
        self.main.progress_bar.setMaximumHeight(8)
        self.main.progress_bar.setTextVisible(False)
        self.main.progress_bar.setRange(0, 100)
        self.main.progress_bar.setValue(0)
        layout.addWidget(self.main.progress_bar)
        
        return tab
        
    def create_details_tab(self):
        """Создает вкладку детальной информации."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # Фильтр выбора датасета с кнопками управления
        filter_layout = QHBoxLayout()
        filter_label = QLabel("Выберите датасет:")
        self.main.details_dataset_combo = QComboBox()
        self.main.details_dataset_combo.setPlaceholderText("-- Выберите датасет --")
        self.main.details_dataset_combo.currentIndexChanged.connect(self.main.on_details_dataset_selected)
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self.main.details_dataset_combo)
        
        # Кнопки управления
        self.main.enable_btn = QPushButton("Включить обновление")
        self.main.enable_btn.setObjectName("primary")
        self.main.enable_btn.setIcon(self._icon('check'))
        self.main.enable_btn.setIconSize(QSize(16, 16))
        self.main.enable_btn.setCursor(Qt.PointingHandCursor)
        self.main.enable_btn.setToolTip("Включить автоматическое обновление датасета")
        self.main.enable_btn.clicked.connect(self.main.enable_auto_refresh)
        self.main.enable_btn.setEnabled(False)
        filter_layout.addWidget(self.main.enable_btn)
        
        self.main.disable_btn = QPushButton("Отключить обновление")
        self.main.disable_btn.setObjectName("secondary")
        self.main.disable_btn.setIcon(self._icon('stop'))
        self.main.disable_btn.setIconSize(QSize(16, 16))
        self.main.disable_btn.setCursor(Qt.PointingHandCursor)
        self.main.disable_btn.setToolTip("Отключить автоматическое обновление датасета")
        self.main.disable_btn.clicked.connect(self.main.disable_auto_refresh)
        self.main.disable_btn.setEnabled(False)
        filter_layout.addWidget(self.main.disable_btn)
        
        self.main.manual_refresh_btn = QPushButton("Запустить обновление")
        self.main.manual_refresh_btn.setObjectName("primary")
        self.main.manual_refresh_btn.setIcon(self._icon('refresh'))
        self.main.manual_refresh_btn.setIconSize(QSize(16, 16))
        self.main.manual_refresh_btn.setCursor(Qt.PointingHandCursor)
        self.main.manual_refresh_btn.setToolTip("Запустить обновление датасета сейчас")
        self.main.manual_refresh_btn.clicked.connect(self.main.trigger_manual_refresh)
        self.main.manual_refresh_btn.setEnabled(False)
        filter_layout.addWidget(self.main.manual_refresh_btn)
        
        filter_layout.addStretch()
        layout.addLayout(filter_layout)
        
        # Информация о выбранном датасете (два столбца)
        self.main.details_group = QGroupBox("Информация о датасете")
        details_layout = QHBoxLayout()
        
        # Левый столбец (основная информация)
        left_form = QFormLayout()
        self.main.detail_name = QLabel("-")
        left_form.addRow("Название:", self.main.detail_name)
        
        self.main.detail_id = QLabel("-")
        left_form.addRow("ID:", self.main.detail_id)
        
        self.main.detail_workspace = QLabel("-")
        left_form.addRow("Рабочая область:", self.main.detail_workspace)
        
        self.main.detail_refresh_status = QLabel("-")
        left_form.addRow("Статус обновления:", self.main.detail_refresh_status)
        
        self.main.detail_last_refresh = QLabel("-")
        left_form.addRow("Последнее обновление:", self.main.detail_last_refresh)
        
        self.main.detail_next_refresh = QLabel("-")
        left_form.addRow("Следующее обновление:", self.main.detail_next_refresh)
        
        # Правый столбец (дополнительная информация)
        right_form = QFormLayout()
        self.main.detail_schedule = QLabel("-")
        right_form.addRow("Расписание:", self.main.detail_schedule)
        
        self.main.detail_auto_refresh = QLabel("-")
        right_form.addRow("Автообновление:", self.main.detail_auto_refresh)
        
        self.main.detail_last_refresh_details = QLabel("-")
        right_form.addRow("Детали последнего обновления:", self.main.detail_last_refresh_details)
        
        # Добавляем формы в горизонтальный layout
        details_layout.addLayout(left_form)
        
        # Разделитель в виде вертикальной линии
        separator = QFrame()
        separator.setFrameShape(QFrame.VLine)
        separator.setFrameShadow(QFrame.Sunken)
        separator.setLineWidth(1)
        separator.setMidLineWidth(0)
        separator.setFixedWidth(3)
        details_layout.addWidget(separator)
        
        details_layout.addLayout(right_form)
        # Удален addStretch, чтобы столбцы были одинаковой ширины
        # Устанавливаем stretch factors: левый и правый layout растягиваются одинаково, разделитель фиксирован
        details_layout.setStretch(0, 1)  # left_form
        details_layout.setStretch(1, 0)  # separator (фиксированная ширина)
        details_layout.setStretch(2, 1)  # right_form
        
        self.main.details_group.setLayout(details_layout)
        layout.addWidget(self.main.details_group)
        
        
        # Группа управления расписанием (теперь постоянно видима)
        self.main.schedule_group = QGroupBox("Управление расписанием")
        self.main.schedule_group.setVisible(True)
        schedule_layout = QHBoxLayout()
        
        # Дни недели
        days_group = QGroupBox("Дни недели")
        days_layout = QGridLayout()
        self.main.schedule_day_checks = {}
        DAY_LABELS_RU = [
            "Воскресенье", "Понедельник", "Вторник", "Среда",
            "Четверг", "Пятница", "Суббота"
        ]
        DAY_NAMES_API = [
            "Sunday", "Monday", "Tuesday", "Wednesday",
            "Thursday", "Friday", "Saturday"
        ]
        # Размещаем в две колонки: 4 в первой, 3 во второй
        for i, (api_name, ru) in enumerate(zip(DAY_NAMES_API, DAY_LABELS_RU)):
            cb = QCheckBox(ru)
            self.main.schedule_day_checks[api_name] = cb
            row = i % 4  # 4 строки в первой колонке
            col = 0 if i < 4 else 1
            days_layout.addWidget(cb, row, col)
        days_group.setLayout(days_layout)
        schedule_layout.addWidget(days_group)
        
        # Время срабатывания
        times_group = QGroupBox("Время срабатывания (локальное время выбранного пояса)")
        times_layout = QHBoxLayout()  # Горизонтальный layout: список слева, управление справа
        
        # Список времени в две колонки
        self.main.schedule_times_list = QListWidget()
        self.main.schedule_times_list.setViewMode(QListWidget.IconMode)
        self.main.schedule_times_list.setFlow(QListWidget.LeftToRight)
        self.main.schedule_times_list.setWrapping(True)
        self.main.schedule_times_list.setGridSize(QSize(80, 25))
        self.main.schedule_times_list.setFixedHeight(180)  # 6 строк * 30 высота
        times_layout.addWidget(self.main.schedule_times_list, 2)  # растягиваем
        
        # Панель управления временем справа
        time_edit_panel = QWidget()
        time_edit_layout = QVBoxLayout(time_edit_panel)
        time_edit_layout.setContentsMargins(5, 5, 5, 5)
        
        # Часы и минуты
        hours_minutes_layout = QHBoxLayout()
        hours_minutes_layout.addWidget(QLabel("Часы:"))
        self.main.schedule_hours_combo = QComboBox()
        self.main.schedule_hours_combo.addItems([f"{i:02d}" for i in range(24)])  # 00-23
        hours_minutes_layout.addWidget(self.main.schedule_hours_combo)
        hours_minutes_layout.addWidget(QLabel("Минуты:"))
        self.main.schedule_minutes_combo = QComboBox()
        self.main.schedule_minutes_combo.addItems(["00", "30"])  # только 00 и 30
        hours_minutes_layout.addWidget(self.main.schedule_minutes_combo)
        time_edit_layout.addLayout(hours_minutes_layout)
        
        # Кнопки
        self.main.schedule_add_time_btn = QPushButton("Добавить время")
        self.main.schedule_add_time_btn.clicked.connect(self.main.add_schedule_time)
        time_edit_layout.addWidget(self.main.schedule_add_time_btn)
        
        self.main.schedule_remove_time_btn = QPushButton("Удалить выбранное")
        self.main.schedule_remove_time_btn.clicked.connect(self.main.remove_schedule_time)
        time_edit_layout.addWidget(self.main.schedule_remove_time_btn)
        
        time_edit_layout.addStretch()
        times_layout.addWidget(time_edit_panel, 1)
        
        times_group.setLayout(times_layout)
        schedule_layout.addWidget(times_group)
        
        # Настройки расписания (часовой пояс, уведомления, кнопки)
        settings_group = QGroupBox("Настройки расписания")
        settings_layout = QVBoxLayout()
        
        # Часовой пояс и уведомления
        form_layout = QFormLayout()
        self.main.schedule_tz_combo = QComboBox()
        self.main.schedule_tz_combo.setEditable(True)
        DEFAULT_TIMEZONES = [
            "UTC", "Russian Standard Time", "Central Asia Standard Time",
            "Ekaterinburg Standard Time", "W. Europe Standard Time",
            "Central European Standard Time", "GMT Standard Time",
            "Eastern Standard Time", "Pacific Standard Time"
        ]
        self.main.schedule_tz_combo.addItems(DEFAULT_TIMEZONES)
        self.main.schedule_tz_combo.setCurrentText("Central Asia Standard Time")
        form_layout.addRow("Часовой пояс (Windows):", self.main.schedule_tz_combo)
        
        self.main.schedule_notify_combo = QComboBox()
        self.main.schedule_notify_combo.addItem("Без уведомлений", "NoNotification")
        self.main.schedule_notify_combo.addItem("Почта при ошибке", "MailOnFailure")
        self.main.schedule_notify_combo.addItem("Почта по завершении", "MailOnCompletion")
        self.main.schedule_notify_combo.setCurrentIndex(1)  # MailOnFailure по умолчанию
        form_layout.addRow("Уведомления:", self.main.schedule_notify_combo)
        
        self.main.schedule_enabled_cb = QCheckBox("Расписание включено")
        self.main.schedule_enabled_cb.setChecked(True)
        form_layout.addRow(self.main.schedule_enabled_cb)
        
        settings_layout.addLayout(form_layout)
        settings_layout.addStretch()
        
        # Кнопки сохранения/удаления
        schedule_buttons_layout = QHBoxLayout()
        self.main.schedule_save_btn = QPushButton("Сохранить расписание")
        self.main.schedule_save_btn.setObjectName("primary")
        self.main.schedule_save_btn.setIcon(self._icon('check'))
        self.main.schedule_save_btn.setIconSize(QSize(16, 16))
        self.main.schedule_save_btn.setCursor(Qt.PointingHandCursor)
        self.main.schedule_save_btn.setToolTip("Сохранить расписание обновления")
        self.main.schedule_save_btn.clicked.connect(self.main.save_schedule)
        self.main.schedule_delete_btn = QPushButton("Удалить расписание")
        self.main.schedule_delete_btn.setObjectName("danger")
        self.main.schedule_delete_btn.setIcon(self._icon('trash'))
        self.main.schedule_delete_btn.setIconSize(QSize(16, 16))
        self.main.schedule_delete_btn.setCursor(Qt.PointingHandCursor)
        self.main.schedule_delete_btn.setToolTip("Удалить расписание обновления")
        self.main.schedule_delete_btn.clicked.connect(self.main.delete_schedule)
        schedule_buttons_layout.addWidget(self.main.schedule_save_btn)
        schedule_buttons_layout.addWidget(self.main.schedule_delete_btn)
        schedule_buttons_layout.addStretch()
        settings_layout.addLayout(schedule_buttons_layout)
        
        settings_group.setLayout(settings_layout)
        schedule_layout.addWidget(settings_group)
        
        self.main.schedule_group.setLayout(schedule_layout)
        layout.addWidget(self.main.schedule_group)
        
        layout.addStretch()
        return tab
    
    def create_pbirs_reports_tab(self):
        """Создает вкладку для отображения отчетов Power BI Report Server."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        
        # KPI-карточки PBIRS: крупное число и подпись, клик включает фильтр
        rs_kpi_layout = QHBoxLayout()
        rs_kpi_layout.setSpacing(8)
        self.main.pbirs_kpi_cards = {}
        rs_kpi_defs = [
            ('total', 'Всего', 'Все отчёты. Клик — сбросить фильтры'),
            ('refreshed', 'Обновились', 'Успешно обновлённые. Клик — фильтр'),
            ('errors', 'Ошибки', 'С ошибкой последнего обновления. Клик — фильтр'),
            ('no_schedule', 'Нет расписания', 'Без расписаний. Клик — фильтр'),
            ('today', 'Сегодня OK / ошибок', 'Обновления за сегодня. Клик — фильтр ошибок'),
        ]
        for key, caption, tip in rs_kpi_defs:
            card = KpiCard(key, caption)
            card.set_tooltip(tip)
            card.clicked.connect(self.main.on_kpi_clicked)
            self.main.pbirs_kpi_cards[key] = card
            rs_kpi_layout.addWidget(card, 1)
        layout.addLayout(rs_kpi_layout)

        # Фильтр по папке (уже есть в левой панели) - здесь можно добавить поиск
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(8)
        filter_label = QLabel("Фильтр по названию:")
        self.main.pbirs_report_name_filter = QLineEdit()
        self.main.pbirs_report_name_filter.setPlaceholderText("Поиск по названию отчёта (общий для всех вкладок)...")
        # Подключаем фильтр
        if hasattr(self.main, 'on_pbirs_name_filter_changed'):
            self.main.pbirs_report_name_filter.textChanged.connect(self.main.on_pbirs_name_filter_changed)
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self.main.pbirs_report_name_filter)
        layout.addLayout(filter_layout)
        
        # Строка над таблицей: счётчик «Показано N из M» и компактный вид
        rs_count_layout = QHBoxLayout()
        rs_count_layout.setSpacing(8)
        self.main.pbirs_count_label = QLabel("Показано 0 из 0")
        self.main.pbirs_count_label.setObjectName("subtitle")
        rs_count_layout.addWidget(self.main.pbirs_count_label)
        rs_count_layout.addStretch()
        self.main.pbirs_compact_btn = QPushButton("Компактный вид")
        self.main.pbirs_compact_btn.setObjectName("secondary")
        self.main.pbirs_compact_btn.setCheckable(True)
        self.main.pbirs_compact_btn.setIcon(self._icon('compact'))
        self.main.pbirs_compact_btn.setIconSize(QSize(16, 16))
        self.main.pbirs_compact_btn.setCursor(Qt.PointingHandCursor)
        self.main.pbirs_compact_btn.setToolTip("Скрыть номера строк и уменьшить высоту строк")
        self.main.pbirs_compact_btn.toggled.connect(
            lambda checked: self.main.set_compact_view(self.main.pbirs_reports_table, checked)
        )
        rs_count_layout.addWidget(self.main.pbirs_compact_btn)
        layout.addLayout(rs_count_layout)

        # Таблица отчетов
        self.main.pbirs_reports_table = QTableWidget()
        self.main.pbirs_reports_table.setColumnCount(10)
        self.main.pbirs_reports_table.setHorizontalHeaderLabels([
            "", "Папка", "Название отчета", "Размер (МБ)", "Тип отчета", "Источники данных",
            "Последний статус", "Последнее обновление", "Следующее обновление", "Ссылка"
        ])
        # Зебра и подсветка при наведении
        self.main.pbirs_reports_table.setAlternatingRowColors(True)
        self.main.pbirs_reports_table.setMouseTracking(True)
        self.main.pbirs_reports_table.viewport().setMouseTracking(True)
        self.main.pbirs_reports_table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        # Настройка ширины колонок (можно менять мышью, ширины сохраняются)
        header = self.main.pbirs_reports_table.horizontalHeader()
        # Колонка 0 — отметка: без названия, шириной в чекбокс
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.main.pbirs_reports_table.setColumnWidth(0, 32)
        for _col in range(1, 10):
            header.setSectionResizeMode(_col, QHeaderView.Interactive)
        for _col, _w in ((1, 110), (2, 240), (3, 100), (4, 110), (5, 220), (6, 150), (7, 160), (8, 160), (9, 230)):
            self.main.pbirs_reports_table.setColumnWidth(_col, _w)
        header.setStretchLastSection(False)
        # «Пилюли» статусов в колонке «Последний статус»
        self.main.pbirs_status_delegate = StatusPillDelegate(
            lambda: self.main.current_theme, self.main.pbirs_reports_table
        )
        self.main.pbirs_reports_table.setItemDelegateForColumn(6, self.main.pbirs_status_delegate)

        # Автоперенос текста в ячейках (как в Excel), чтобы динамические колонки
        # всегда полностью отображали содержимое
        self.main.pbirs_reports_table.setWordWrap(True)
        self.main.pbirs_reports_table.setTextElideMode(Qt.ElideNone)
        # Вертикальное выравнивание по центру для многострочных ячеек
        self.main.pbirs_reports_table.verticalHeader().setDefaultSectionSize(
            self.main.pbirs_reports_table.verticalHeader().defaultSectionSize() * 2
        )

        self.main.pbirs_reports_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.main.pbirs_reports_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        # Подключаем обработчик двойного клика
        self.main.pbirs_reports_table.doubleClicked.connect(self.main.on_pbirs_report_double_clicked)
        self.main.pbirs_reports_table.itemChanged.connect(self.main.on_mark_changed)
        self.main.pbirs_reports_table.cellClicked.connect(self.main.on_table_cell_clicked)
        # Подключаем сортировку по двойному клику на заголовок колонки
        self.main.pbirs_reports_table.horizontalHeader().sectionDoubleClicked.connect(
            lambda col: self.main.sort_pbirs_table('reports', col)
        )
        # Контекстное меню (скачать/удалить/загрузить отчёт, экспорт в Excel)
        self.main.pbirs_reports_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.main.pbirs_reports_table.customContextMenuRequested.connect(self.main.show_pbirs_reports_context_menu)
        
        # Горячие клавиши Ctrl+A (выделить все) / Ctrl+C (копировать в Excel)
        install_table_export(self.main.pbirs_reports_table)
        # Курсор-указатель над столбцом «Ссылка»
        install_link_cursor(self.main.pbirs_reports_table, 9)

        # Пустое состояние вместо пустой таблицы
        self.main.pbirs_reports_empty = EmptyStateWidget()
        self.main.pbirs_reports_empty.connect_cloud.connect(self.main.connect_to_powerbi)
        self.main.pbirs_reports_empty.connect_server.connect(self.main.connect_to_powerbi_report_server)
        self.main.pbirs_reports_empty.set_state('disconnected')
        self.main.pbirs_reports_stack = QStackedWidget()
        self.main.pbirs_reports_stack.addWidget(self.main.pbirs_reports_empty)  # index 0
        self.main.pbirs_reports_stack.addWidget(self.main.pbirs_reports_table)  # index 1
        self.main.pbirs_reports_stack.setCurrentIndex(0)
        layout.addWidget(self.main.pbirs_reports_stack, 1)
        
        return tab
    
    def create_pbirs_sources_tab(self):
        """Создает вкладку для отображения источников данных Power BI Report Server."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # Панель фильтров
        filter_layout = QHBoxLayout()
        
        # Фильтр по названию отчета
        report_filter_label = QLabel("Название отчета:")
        self.main.pbirs_sources_report_filter = QLineEdit()
        self.main.pbirs_sources_report_filter.setPlaceholderText("Поиск по названию отчёта (общий для всех вкладок)...")
        # Подключаем фильтрацию по мере ввода
        self.main.pbirs_sources_report_filter.textChanged.connect(self.main.on_pbirs_sources_filter_changed)
        filter_layout.addWidget(report_filter_label)
        filter_layout.addWidget(self.main.pbirs_sources_report_filter)
        
        # Фильтр по источникам данных (ConnectionString)
        source_filter_label = QLabel("Источники:")
        self.main.pbirs_sources_source_filter = QComboBox()
        self.main.pbirs_sources_source_filter.setEditable(True)
        self.main.pbirs_sources_source_filter.setPlaceholderText("введите часть строки подключения...")
        # Подключаем фильтрацию по мере ввода
        self.main.pbirs_sources_source_filter.currentIndexChanged.connect(self.main.on_pbirs_sources_filter_changed)
        self.main.pbirs_sources_source_filter.editTextChanged.connect(self.main.on_pbirs_sources_filter_changed)
        filter_layout.addWidget(source_filter_label)
        filter_layout.addWidget(self.main.pbirs_sources_source_filter)
        
        # Фильтр по типу (Kind) с редактируемым полем и строгим соответствием
        kind_filter_label = QLabel("Тип:")
        self.main.pbirs_sources_kind_filter = QComboBox()
        self.main.pbirs_sources_kind_filter.setEditable(True)
        self.main.pbirs_sources_kind_filter.setPlaceholderText("введите тип...")
        # Подключаем фильтрацию по мере ввода
        self.main.pbirs_sources_kind_filter.currentIndexChanged.connect(self.main.on_pbirs_sources_filter_changed)
        self.main.pbirs_sources_kind_filter.editTextChanged.connect(self.main.on_pbirs_sources_filter_changed)
        filter_layout.addWidget(kind_filter_label)
        filter_layout.addWidget(self.main.pbirs_sources_kind_filter)
        
        # Фильтр по пользователю (Username)
        user_filter_label = QLabel("Пользователь:")
        self.main.pbirs_sources_user_filter = QComboBox()
        self.main.pbirs_sources_user_filter.setEditable(True)
        self.main.pbirs_sources_user_filter.setPlaceholderText("введите имя пользователя...")
        # Подключаем фильтрацию по мере ввода
        self.main.pbirs_sources_user_filter.currentIndexChanged.connect(self.main.on_pbirs_sources_filter_changed)
        self.main.pbirs_sources_user_filter.editTextChanged.connect(self.main.on_pbirs_sources_filter_changed)
        filter_layout.addWidget(user_filter_label)
        filter_layout.addWidget(self.main.pbirs_sources_user_filter)
        
        # Настраиваем пропорциональное распределение ширины
        filter_layout.setStretch(0, 1)  # Метка "Название отчета"
        filter_layout.setStretch(1, 2)  # Поле ввода названия отчета
        filter_layout.setStretch(2, 1)  # Метка "Источники"
        filter_layout.setStretch(3, 2)  # Комбобокс ConnectionString
        filter_layout.setStretch(4, 1)  # Метка "Тип"
        filter_layout.setStretch(5, 2)  # Комбобокс Тип
        filter_layout.setStretch(6, 1)  # Метка "Пользователь"
        filter_layout.setStretch(7, 2)  # Комбобокс Пользователь
        
        layout.addLayout(filter_layout)
        
        # Таблица источников данных
        self.main.pbirs_sources_table = QTableWidget()
        self.main.pbirs_sources_table.setColumnCount(7)
        self.main.pbirs_sources_table.setHorizontalHeaderLabels([
            "Папка", "Название отчета", "Источник", "Тип", "Дата изменения", "Пользователь", "Следующее обновление"
        ])
        # Настройка ширины колонок
        header = self.main.pbirs_sources_table.horizontalHeader()
        # Динамическая ширина (растягиваются) с переносом текста:
        #   0 - Папка, 1 - Название отчета, 2 - Источник
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        # Статичная ширина по содержимому/заголовку для остальных колонок
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)  # Тип (Kind)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)  # Дата изменения
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)  # Пользователь
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)  # Следующее обновление
        header.setStretchLastSection(False)

        # Автоперенос текста в ячейках (как в Excel), чтобы динамические колонки
        # всегда полностью отображали содержимое
        self.main.pbirs_sources_table.setWordWrap(True)
        self.main.pbirs_sources_table.setTextElideMode(Qt.ElideNone)
        # Вертикальное выравнивание по центру для многострочных ячеек
        self.main.pbirs_sources_table.verticalHeader().setDefaultSectionSize(
            self.main.pbirs_sources_table.verticalHeader().defaultSectionSize() * 2
        )

        self.main.pbirs_sources_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.main.pbirs_sources_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        # Подключаем сортировку по двойному клику на заголовок колонки
        self.main.pbirs_sources_table.horizontalHeader().sectionDoubleClicked.connect(
            lambda col: self.main.sort_pbirs_table('sources', col)
        )
        # Контекстное меню (выделить все / копировать в Excel)
        self.main.pbirs_sources_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.main.pbirs_sources_table.customContextMenuRequested.connect(self.main.show_pbirs_sources_context_menu)
        
        # Горячие клавиши Ctrl+A (выделить все) / Ctrl+C (копировать в Excel)
        install_table_export(self.main.pbirs_sources_table)
        
        layout.addWidget(self.main.pbirs_sources_table)
        
        return tab
    
    def create_history_tab(self):
        """Создает вкладку истории обновлений."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        self.main.history_table = QTableWidget()
        self.main.history_table.setColumnCount(5)
        self.main.history_table.setHorizontalHeaderLabels([
            "Время начала", "Время окончания", "Статус", "Тип", "Длительность"
        ])
        self.main.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.main.history_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.main.history_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        install_table_export(self.main.history_table)
        
        layout.addWidget(self.main.history_table)
        return tab
    
    def create_logs_tab(self):
        """Создает вкладку логов."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        self.main.logs_text = QTextEdit()
        self.main.logs_text.setReadOnly(True)
        self.main.logs_text.setFont(QFont("Courier", 10))
        
        layout.addWidget(self.main.logs_text)
        return tab
    def create_pbirs_details_tab(self):
        """Создает вкладку детальной информации для отчетов PBIRS с таблицей расписаний."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # Верхняя панель выбора отчета
        top_panel = QWidget()
        top_layout = QHBoxLayout(top_panel)
        report_label = QLabel("Выберите Отчет:")
        self.main.pbirs_details_report_combo = QComboBox()
        self.main.pbirs_details_report_combo.setPlaceholderText("-- Выберите отчет --")
        self.main.pbirs_details_report_combo.currentIndexChanged.connect(
            self.main.on_pbirs_details_report_selected
        )
        top_layout.addWidget(report_label)
        top_layout.addWidget(self.main.pbirs_details_report_combo, 2)
        top_layout.addStretch()
        layout.addWidget(top_panel)

        # Блок информации об отчете (две колонки)
        info_group = QGroupBox("Информация об Отчете")
        info_layout = QHBoxLayout()

        # Левая колонка
        left_form = QFormLayout()
        self.main.pbirs_detail_name = QLabel("-")
        self.main.pbirs_detail_name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("Название:", self.main.pbirs_detail_name)
        self.main.pbirs_detail_id = QLabel("-")
        self.main.pbirs_detail_id.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("PowerBIReport ID:", self.main.pbirs_detail_id)
        self.main.pbirs_detail_folder = QLabel("-")
        self.main.pbirs_detail_folder.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("Расположение отчета:", self.main.pbirs_detail_folder)
        self.main.pbirs_detail_creator = QLabel("-")
        self.main.pbirs_detail_creator.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("Создатель:", self.main.pbirs_detail_creator)
        # Новые поля
        self.main.pbirs_detail_created_date = QLabel("-")
        self.main.pbirs_detail_created_date.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("Дата создания:", self.main.pbirs_detail_created_date)
        self.main.pbirs_detail_modified_by = QLabel("-")
        self.main.pbirs_detail_modified_by.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("Кем изменён:", self.main.pbirs_detail_modified_by)
        self.main.pbirs_detail_modified_date = QLabel("-")
        self.main.pbirs_detail_modified_date.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left_form.addRow("Дата изменения:", self.main.pbirs_detail_modified_date)
        # Правая колонка
        right_form = QFormLayout()
        #self.main.pbirs_detail_sources = QLabel("-")
        #self.main.pbirs_detail_sources.setWordWrap(True)
        self.main.pbirs_detail_sources = QLabel("-")
        self.main.pbirs_detail_sources.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.main.pbirs_detail_sources.setWordWrap(True)
        self.main.pbirs_detail_sources.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_form.addRow("Источники данных:", self.main.pbirs_detail_sources)
        #right_form.addRow("Источники данных:", self.main.pbirs_detail_sources)
        self.main.pbirs_detail_refresh_status = QLabel("-")
        self.main.pbirs_detail_refresh_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.main.pbirs_detail_refresh_status.setWordWrap(True)  # Перенос текста для длинных статусов
        right_form.addRow("Статус обновления:", self.main.pbirs_detail_refresh_status)
        self.main.pbirs_detail_last_refresh = QLabel("-")
        self.main.pbirs_detail_last_refresh.setTextInteractionFlags(Qt.TextSelectableByMouse)
        right_form.addRow("Последнее обновление:", self.main.pbirs_detail_last_refresh)
        self.main.pbirs_detail_next_refresh = QLabel("-")
        self.main.pbirs_detail_next_refresh.setTextInteractionFlags(Qt.TextSelectableByMouse)
        right_form.addRow("Следующее обновление:", self.main.pbirs_detail_next_refresh)
        self.main.pbirs_detail_link = QLabel("-")
        self.main.pbirs_detail_link.setOpenExternalLinks(True)
        self.main.pbirs_detail_link.setTextFormat(Qt.RichText)
        self.main.pbirs_detail_link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        right_form.addRow("Ссылка на отчёт:", self.main.pbirs_detail_link)
        


        info_layout.addLayout(left_form)
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Sunken)
        info_layout.addWidget(sep)
        info_layout.addLayout(right_form)
        # Устанавливаем stretch-факторы для равномерного распределения колонок
        info_layout.setStretch(0, 1)  # Левая колонка
        info_layout.setStretch(1, 0)  # Разделитель (фиксированная ширина)
        info_layout.setStretch(2, 1)  # Правая колонка
        info_group.setLayout(info_layout)
        layout.addWidget(info_group, 4)

        # Блок расписаний обновления
        plans_group = QGroupBox("Расписания обновления (Cache Refresh Plans)")
        plans_layout = QVBoxLayout()
        
        self.main.pbirs_refresh_plans_table = QTableWidget()
        self.main.pbirs_refresh_plans_table.setColumnCount(5)
        self.main.pbirs_refresh_plans_table.setHorizontalHeaderLabels([
            "Название", "Расписание", "Последний запуск", "Статус", "Следующий запуск"
        ])
        header = self.main.pbirs_refresh_plans_table.horizontalHeader()
        # Колонки 0, 1, 3 — растягиваются; колонки 2, 4 — фиксированная ширина
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setStretchLastSection(False)
        self.main.pbirs_refresh_plans_table.verticalHeader().setVisible(False)
        self.main.pbirs_refresh_plans_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.main.pbirs_refresh_plans_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.main.pbirs_refresh_plans_table.setEditTriggers(QTableWidget.NoEditTriggers)
        # Включаем контекстное меню
        self.main.pbirs_refresh_plans_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.main.pbirs_refresh_plans_table.customContextMenuRequested.connect(
            self.main.show_pbirs_refresh_plans_context_menu
        )
        
        # Горячие клавиши Ctrl+A (выделить все) / Ctrl+C (копировать в Excel)
        install_table_export(self.main.pbirs_refresh_plans_table)
        
        plans_layout.addWidget(self.main.pbirs_refresh_plans_table)
        plans_group.setLayout(plans_layout)
        layout.addWidget(plans_group, 4)

        # Информационное сообщение о создании/удалении расписания
        info_widget = QWidget()
        info_layout = QHBoxLayout(info_widget)
        info_label = QLabel("Для создания/удаления расписания используйте контекстное меню")
        info_label.setStyleSheet("color: #888; font-style: italic;")
        info_layout.addWidget(info_label)
        info_layout.addStretch()
        layout.addWidget(info_widget, 1)

        return tab

    def create_logs_panel(self):
        """Создает сворачиваемую панель логов: по умолчанию сжата до одной строки."""
        panel = QWidget()
        panel.setObjectName("log_frame")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Шапка панели логов (видна всегда)
        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 8, 16, 8)
        header_layout.setSpacing(8)
        
        self.main.logs_toggle_btn = QPushButton("Логи")
        self.main.logs_toggle_btn.setObjectName("secondary")
        self.main.logs_toggle_btn.setIcon(self._icon('logs'))
        self.main.logs_toggle_btn.setIconSize(QSize(16, 16))
        self.main.logs_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.main.logs_toggle_btn.setToolTip("Развернуть или свернуть панель логов")
        self.main.logs_toggle_btn.clicked.connect(self.main.toggle_logs_panel)
        header_layout.addWidget(self.main.logs_toggle_btn)
        
        header_layout.addStretch()
        
        self.main.logs_filter_combo = QComboBox()
        self.main.logs_filter_combo.addItem("Все уровни", "")
        self.main.logs_filter_combo.addItem("INFO", "info")
        self.main.logs_filter_combo.addItem("WARN", "warning")
        self.main.logs_filter_combo.addItem("ERROR", "error")
        self.main.logs_filter_combo.setToolTip("Фильтр логов по уровню")
        self.main.logs_filter_combo.currentIndexChanged.connect(self.main.on_log_filter_changed)
        header_layout.addWidget(self.main.logs_filter_combo)
        
        self.main.logs_copy_btn = create_button(
            "Копировать",
            tooltip="Копировать все логи в буфер обмена",
            callback=self.main.copy_logs,
            style="secondary",
            icon=self._icon('copy'),
        )
        header_layout.addWidget(self.main.logs_copy_btn)
        
        self.main.logs_clear_btn = create_button(
            "Очистить",
            tooltip="Очистить панель логов",
            callback=self.main.clear_logs,
            style="secondary",
            icon=self._icon('trash'),
        )
        header_layout.addWidget(self.main.logs_clear_btn)
        
        layout.addWidget(header)
        self.main.logs_header = header
        
        # Текстовое поле логов (скрыто, пока панель сжата)
        if not hasattr(self.main, 'logs_text'):
            self.main.logs_text = QTextEdit()
            self.main.logs_text.setReadOnly(True)
        self.main.logs_text.setObjectName("log_area")
        self.main.logs_text.setFont(QFont("Cascadia Code", 9))
        self.main.logs_text.setVisible(False)
        layout.addWidget(self.main.logs_text, 1)
        
        self.main.logs_panel = panel
        self.main.logs_expanded = False
        return panel
    
    def _set_pbirs_filters_visible(self, visible: bool):
        """
        Переключает видимость PBIRS-фильтров и Service-фильтров.
        
        Args:
            visible: True - показать PBIRS-фильтры (режим server),
                     False - показать Service-фильтры (режим service)
        """
        # Фильтры для Power BI Service
        if hasattr(self.main, 'filter_enabled'):
            self.main.filter_enabled.setVisible(not visible)
        if hasattr(self.main, 'filter_recent'):
            self.main.filter_recent.setVisible(not visible)
        if hasattr(self.main, 'filter_errors'):
            self.main.filter_errors.setVisible(not visible)
        if hasattr(self.main, 'filter_except_not_use'):
            self.main.filter_except_not_use.setVisible(not visible)
        if hasattr(self.main, 'filter_in_progress'):
            self.main.filter_in_progress.setVisible(not visible)
        if hasattr(self.main, 'filter_no_schedule'):
            self.main.filter_no_schedule.setVisible(not visible)
        if hasattr(self.main, 'filter_refreshed_today'):
            self.main.filter_refreshed_today.setVisible(not visible)
        
        # Фильтры для PBIRS
        if hasattr(self.main, 'filter_pbirs_no_schedule'):
            self.main.filter_pbirs_no_schedule.setVisible(visible)
        if hasattr(self.main, 'filter_pbirs_no_auth'):
            self.main.filter_pbirs_no_auth.setVisible(visible)
        if hasattr(self.main, 'filter_pbirs_success'):
            self.main.filter_pbirs_success.setVisible(visible)
        if hasattr(self.main, 'filter_pbirs_errors'):
            self.main.filter_pbirs_errors.setVisible(visible)
        if hasattr(self.main, 'filter_pbirs_in_progress'):
            self.main.filter_pbirs_in_progress.setVisible(visible)
        if hasattr(self.main, 'filter_pbirs_same_time'):
            self.main.filter_pbirs_same_time.setVisible(visible)
        
        # Блокируем сигналы на время сброса чекбоксов, чтобы избежать лишних вызовов apply_filters()
        if visible:
            # Сбрасываем Service-фильтры
            if hasattr(self.main, 'filter_enabled'):
                self.main.filter_enabled.blockSignals(True)
                self.main.filter_enabled.setChecked(False)
                self.main.filter_enabled.blockSignals(False)
            if hasattr(self.main, 'filter_recent'):
                self.main.filter_recent.blockSignals(True)
                self.main.filter_recent.setChecked(False)
                self.main.filter_recent.blockSignals(False)
            if hasattr(self.main, 'filter_errors'):
                self.main.filter_errors.blockSignals(True)
                self.main.filter_errors.setChecked(False)
                self.main.filter_errors.blockSignals(False)
            if hasattr(self.main, 'filter_except_not_use'):
                self.main.filter_except_not_use.blockSignals(True)
                self.main.filter_except_not_use.setChecked(False)
                self.main.filter_except_not_use.blockSignals(False)
            if hasattr(self.main, 'filter_in_progress'):
                self.main.filter_in_progress.blockSignals(True)
                self.main.filter_in_progress.setChecked(False)
                self.main.filter_in_progress.blockSignals(False)
            if hasattr(self.main, 'filter_no_schedule'):
                self.main.filter_no_schedule.blockSignals(True)
                self.main.filter_no_schedule.setChecked(False)
                self.main.filter_no_schedule.blockSignals(False)
            if hasattr(self.main, 'filter_refreshed_today'):
                self.main.filter_refreshed_today.blockSignals(True)
                self.main.filter_refreshed_today.setChecked(False)
                self.main.filter_refreshed_today.blockSignals(False)
        else:
            # Сбрасываем PBIRS-фильтры
            if hasattr(self.main, 'filter_pbirs_no_schedule'):
                self.main.filter_pbirs_no_schedule.blockSignals(True)
                self.main.filter_pbirs_no_schedule.setChecked(False)
                self.main.filter_pbirs_no_schedule.blockSignals(False)
            if hasattr(self.main, 'filter_pbirs_no_auth'):
                self.main.filter_pbirs_no_auth.blockSignals(True)
                self.main.filter_pbirs_no_auth.setChecked(False)
                self.main.filter_pbirs_no_auth.blockSignals(False)
            if hasattr(self.main, 'filter_pbirs_success'):
                self.main.filter_pbirs_success.blockSignals(True)
                self.main.filter_pbirs_success.setChecked(False)
                self.main.filter_pbirs_success.blockSignals(False)
            if hasattr(self.main, 'filter_pbirs_errors'):
                self.main.filter_pbirs_errors.blockSignals(True)
                self.main.filter_pbirs_errors.setChecked(False)
                self.main.filter_pbirs_errors.blockSignals(False)
            if hasattr(self.main, 'filter_pbirs_in_progress'):
                self.main.filter_pbirs_in_progress.blockSignals(True)
                self.main.filter_pbirs_in_progress.setChecked(False)
                self.main.filter_pbirs_in_progress.blockSignals(False)
            if hasattr(self.main, 'filter_pbirs_same_time'):
                self.main.filter_pbirs_same_time.blockSignals(True)
                self.main.filter_pbirs_same_time.setChecked(False)
                self.main.filter_pbirs_same_time.blockSignals(False)