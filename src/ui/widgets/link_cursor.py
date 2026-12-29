#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Курсор «рука» при наведении на столбец со ссылкой.
"""

from PyQt5.QtCore import QObject, QEvent, Qt


class LinkCursorFilter(QObject):
    """Меняет курсор на указатель над ячейками указанного столбца (ссылки)."""

    def __init__(self, table, link_column, parent=None):
        super(LinkCursorFilter, self).__init__(parent or table)
        self._table = table
        self._column = link_column
        viewport = table.viewport()
        viewport.setMouseTracking(True)
        viewport.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseMove:
            pos = event.pos()
            index = self._table.indexAt(pos)
            if index.isValid() and index.column() == self._column:
                item = self._table.item(index.row(), index.column())
                if item is not None and item.text().strip():
                    self._table.viewport().setCursor(Qt.PointingHandCursor)
                    return False
            self._table.viewport().setCursor(Qt.ArrowCursor)
        elif event.type() == QEvent.Leave:
            self._table.viewport().setCursor(Qt.ArrowCursor)
        return super(LinkCursorFilter, self).eventFilter(obj, event)


def install_link_cursor(table, link_column):
    """Устанавливает курсор-указатель на столбец ссылки."""
    if table is None:
        return
    attr = '_link_cursor_filter'
    if getattr(table, attr, None) is not None:
        return
    cursor_filter = LinkCursorFilter(table, link_column, table)
    setattr(table, attr, cursor_filter)
