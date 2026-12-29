#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Виджет «дерево рабочих областей / папок отчётов».
Совместим по API с QComboBox (addItem, clear, currentIndex, itemText и т.д.),
но отображает элементы как иерархическое дерево путей.
"""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QAbstractItemView
)


class WorkspaceTree(QWidget):
    currentIndexChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []          # [{text, data, widget_item}]
        self._current_index = -1
        self._rebuilding = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tree.setMinimumHeight(160)
        layout.addWidget(self.tree)

        self.tree.currentItemChanged.connect(self._on_current_item_changed)

    # ---------- QComboBox-совместимый API ----------

    def clear(self):
        self._rebuilding = True
        try:
            self._items = []
            self._current_index = -1
            self.tree.clear()
        finally:
            self._rebuilding = False

    def addItem(self, text, data=None):
        self._items.append({'text': str(text), 'data': data})
        self._rebuild()

    def addItems(self, texts):
        for t in texts:
            self._items.append({'text': str(t), 'data': None})
        self._rebuild()

    def count(self):
        return len(self._items)

    def itemText(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]['text']
        return ''

    def itemData(self, index, role=None):
        if 0 <= index < len(self._items):
            return self._items[index]['data']
        return None

    def currentIndex(self):
        return self._current_index

    def currentText(self):
        return self.itemText(self._current_index)

    def findText(self, text):
        for i, item in enumerate(self._items):
            if item['text'] == text:
                return i
        return -1

    def setCurrentIndex(self, index):
        if index < 0 or index >= len(self._items):
            return
        if index == self._current_index:
            return
        self._current_index = index
        self._select_widget_item(index)
        self.currentIndexChanged.emit(index)

    def setEnabled(self, enabled):
        self.tree.setEnabled(enabled)
        super().setEnabled(enabled)

    # ---------- Внутренняя логика дерева ----------

    def _rebuild(self):
        self._rebuilding = True
        try:
            selected_text = self.itemText(self._current_index) if self._current_index >= 0 else None
            self.tree.clear()
            path_items = {}
            for idx, entry in enumerate(self._items):
                text = entry['text']
                widget_item = QTreeWidgetItem([text])
                widget_item.setData(0, Qt.UserRole, idx)
                entry['widget_item'] = widget_item
                parent_path = None
                if text.startswith('/') and text != '/':
                    parent_path = text.rsplit('/', 1)[0] or '/'
                if parent_path and parent_path in path_items:
                    path_items[parent_path].addChild(widget_item)
                else:
                    self.tree.addTopLevelItem(widget_item)
                if text.startswith('/'):
                    path_items[text] = widget_item
            self.tree.expandAll()
            if selected_text is not None:
                idx = self.findText(selected_text)
                if idx >= 0:
                    self._current_index = idx
                    self._select_widget_item(idx)
        finally:
            self._rebuilding = False

    def _select_widget_item(self, index):
        if index < 0 or index >= len(self._items):
            return
        widget_item = self._items[index].get('widget_item')
        if widget_item is not None:
            self.tree.blockSignals(True)
            try:
                self.tree.setCurrentItem(widget_item)
                widget_item.setSelected(True)
            finally:
                self.tree.blockSignals(False)

    def _on_current_item_changed(self, current, previous):
        if self._rebuilding or current is None:
            return
        idx = current.data(0, Qt.UserRole)
        if idx is None or idx == self._current_index:
            return
        self._current_index = int(idx)
        self.currentIndexChanged.emit(self._current_index)
