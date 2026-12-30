#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Переиспользуемые UI-компоненты:
  - KpiCard — кликабельная KPI-карточка (крупное число + подпись)
  - EmptyStateWidget — пустое состояние таблицы с кнопками подключения
  - IconGroupBox — QGroupBox с SVG-иконкой в заголовке
  - StatusPillDelegate — делегат отрисовки статуса «пилюлей»
  - ToastNotification — всплывающее уведомление внизу справа
  - make_strip_icon — цветная полоса слева (4 px) для строки таблицы
"""

from PyQt5.QtWidgets import (
    QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QGroupBox,
    QStyle, QStyleOptionGroupBox, QStyleOptionViewItem, QApplication
)
from PyQt5.QtCore import Qt, pyqtSignal, QRect, QSize, QTimer
from PyQt5.QtGui import QPainter, QColor, QPixmap, QIcon, QFont


class KpiCard(QFrame):
    """Кликабельная KPI-карточка: крупное значение и подпись."""

    clicked = pyqtSignal(str)

    def __init__(self, key: str, caption: str, parent=None):
        super(KpiCard, self).__init__(parent)
        self.key = key
        self.setObjectName("kpi_card")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(76)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)

        self.value_label = QLabel("—", self)
        self.value_label.setObjectName("kpi_value")
        self.caption_label = QLabel(caption, self)
        self.caption_label.setObjectName("kpi_caption")
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

    def set_value(self, text: str):
        self.value_label.setText(str(text))

    def set_caption(self, text: str):
        self.caption_label.setText(text)

    def set_tooltip(self, text: str):
        self.setToolTip(text or "")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.key)
        super(KpiCard, self).mouseReleaseEvent(event)


class EmptyStateWidget(QFrame):
    """Пустое состояние: заголовок, подсказка, кнопки подключения."""

    connect_cloud = pyqtSignal()
    connect_server = pyqtSignal()

    def __init__(self, parent=None):
        super(EmptyStateWidget, self).__init__(parent)
        self.setObjectName("empty_state")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch()

        self.title_label = QLabel("", self)
        self.title_label.setObjectName("empty_title")
        self.title_label.setAlignment(Qt.AlignCenter)
        outer.addWidget(self.title_label)

        self.hint_label = QLabel("", self)
        self.hint_label.setObjectName("empty_hint")
        self.hint_label.setAlignment(Qt.AlignCenter)
        self.hint_label.setWordWrap(True)
        outer.addWidget(self.hint_label)

        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(16)
        buttons_layout.addStretch()
        self.cloud_btn = QPushButton("Подключить Power BI Service (облако)", self)
        self.cloud_btn.setObjectName("primary")
        self.cloud_btn.setMinimumHeight(40)
        self.cloud_btn.setCursor(Qt.PointingHandCursor)
        self.cloud_btn.setToolTip("Подключение к облаку Power BI Service")
        self.cloud_btn.clicked.connect(self.connect_cloud.emit)
        buttons_layout.addWidget(self.cloud_btn)

        self.server_btn = QPushButton("Подключить PBIRS (сервер)", self)
        self.server_btn.setObjectName("secondary")
        self.server_btn.setMinimumHeight(40)
        self.server_btn.setCursor(Qt.PointingHandCursor)
        self.server_btn.setToolTip("Подключение к Power BI Report Server")
        self.server_btn.clicked.connect(self.connect_server.emit)
        buttons_layout.addWidget(self.server_btn)
        buttons_layout.addStretch()
        outer.addSpacing(16)
        outer.addLayout(buttons_layout)
        outer.addStretch()

    def set_state(self, mode: str):
        """mode: 'disconnected', 'not_found', 'no_data'."""
        if mode == 'not_found':
            self.title_label.setText("Ничего не найдено")
            self.hint_label.setText("Измените фильтр или поиск.")
            self.cloud_btn.setVisible(False)
            self.server_btn.setVisible(False)
        elif mode == 'no_data':
            self.title_label.setText("Нет данных")
            self.hint_label.setText("Нажмите «Обновить», чтобы загрузить данные.")
            self.cloud_btn.setVisible(False)
            self.server_btn.setVisible(False)
        else:
            self.title_label.setText("Подключитесь к Power BI или PBIRS")
            self.hint_label.setText(
                "1. Нажмите кнопку подключения.\n"
                "2. Введите данные доступа.\n"
                "3. Выберите рабочую область или папку."
            )
            self.cloud_btn.setVisible(True)
            self.server_btn.setVisible(True)


class IconGroupBox(QGroupBox):
    """QGroupBox с иконкой в заголовке."""

    def __init__(self, title: str, parent=None):
        super(IconGroupBox, self).__init__(title, parent)
        self.setObjectName("icon_group")
        self._icon = None

    def setIcon(self, icon):
        self._icon = icon
        self.update()

    def paintEvent(self, event):
        super(IconGroupBox, self).paintEvent(event)
        if self._icon is None or self._icon.isNull():
            return
        opt = QStyleOptionGroupBox()
        self.initStyleOption(opt)
        rect = self.style().subControlRect(
            QStyle.CC_GroupBox, opt, QStyle.SC_GroupBoxLabel, self)
        pm = self._icon.pixmap(14, 14)
        x = max(12, rect.left() - pm.width() - 4)
        y = rect.top() + (rect.height() - pm.height()) // 2
        painter = QPainter(self)
        painter.drawPixmap(x, max(0, y), pm)
        painter.end()


from PyQt5.QtWidgets import QStyledItemDelegate

PILL_ROLE = Qt.UserRole + 5


class StatusPillDelegate(QStyledItemDelegate):
    """Рисует значение ячейки как «пилюлю» (бейдж с закруглением)."""

    def __init__(self, theme_getter, parent=None):
        super(StatusPillDelegate, self).__init__(parent)
        self._theme_getter = theme_getter

    def paint(self, painter, option, index):
        kind = index.data(PILL_ROLE)
        if not kind:
            super(StatusPillDelegate, self).paint(painter, option, index)
            return

        from src.ui.theme_colors import ThemeColors
        theme = self._theme_getter() if callable(self._theme_getter) else "Тёмная"
        text = str(index.data(Qt.DisplayRole) or "")
        bg, fg = ThemeColors.get_pill_colors(kind, theme)

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, widget)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        fm = painter.fontMetrics()
        max_w = max(24, option.rect.width() - 12)
        w = min(fm.horizontalAdvance(text) + 18, max_w)
        h = min(fm.height() + 6, max(18, option.rect.height() - 6))
        rect = QRect(
            option.rect.left() + 6,
            option.rect.top() + (option.rect.height() - h) // 2,
            w, h
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, h / 2.0, h / 2.0)
        painter.setPen(fg)
        painter.drawText(
            rect.adjusted(6, 0, -6, 0),
            Qt.AlignVCenter | Qt.AlignLeft,
            fm.elidedText(text, Qt.ElideRight, max(10, rect.width() - 12))
        )
        painter.restore()

    def sizeHint(self, option, index):
        size = super(StatusPillDelegate, self).sizeHint(option, index)
        return QSize(size.width() + 16, max(size.height(), 28))


_strip_cache = {}


def make_strip_icon(color_hex: str) -> QIcon:
    """Возвращает иконку-полосу 4 px слева для выделения строки."""
    key = color_hex
    icon = _strip_cache.get(key)
    if icon is not None:
        return icon
    pm = QPixmap(4, 18)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color_hex))
    painter.drawRoundedRect(0, 1, 4, 16, 2, 2)
    painter.end()
    icon = QIcon(pm)
    _strip_cache[key] = icon
    return icon


class ToastNotification(QLabel):
    """Короткое всплывающее уведомление внизу справа."""

    def __init__(self, parent, text: str, kind: str = "info", timeout_ms: int = 3000):
        super(ToastNotification, self).__init__(text, parent)
        self.setObjectName("toast")
        self.setProperty("kind", kind)
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(False)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        QTimer.singleShot(timeout_ms, self.close)

    def _reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 16
        self.adjustSize()
        x = max(margin, parent.width() - self.width() - margin)
        y = max(margin, parent.height() - self.height() - margin - 28)
        self.move(x, y)
