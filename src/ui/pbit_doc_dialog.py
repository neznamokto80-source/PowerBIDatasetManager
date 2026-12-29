#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Диалог «Документация из PBIT»: выбор шаблона .pbit, папки результата,
генерация Markdown и HTML самостоятельным модулем src.docgen.
"""

import os

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QPushButton, QTextEdit, QProgressBar, QFileDialog, QMessageBox
)

from src.docgen import PbitParseError, generate_documentation

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def default_docs_dir() -> str:
    """Папка документации по умолчанию."""
    generated = os.path.join(_PROJECT_ROOT, 'docs', 'generated')
    os.makedirs(generated, exist_ok=True)
    return generated


class PbitDocumentationDialog(QDialog):
    """Диалог создания документации из шаблона Power BI (.pbit)."""

    def __init__(self, parent=None, initial_path=None):
        super().__init__(parent)
        self.setWindowTitle("Документация из PBIT")
        self.setMinimumSize(720, 500)
        self.generated = None
        self.html_path = ''
        self.output_dir = ''

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(10)

        title = QLabel("Документация из шаблона Power BI (.pbit)")
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        root.addWidget(title)
        hint = QLabel(
            "Разбирает модель, меры, связи, источники, страницы и визуалы. "
            "Строит lineage и создаёт файлы Markdown и HTML. "
            "Модуль самостоятельный: pbi-tools и PBIT-Analyzer не нужны."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(mid);")
        root.addWidget(hint)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)

        grid.addWidget(QLabel("Шаблон (.pbit):"), 0, 0)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Выберите файл .pbit")
        self.path_edit.textChanged.connect(self._update_buttons)
        grid.addWidget(self.path_edit, 0, 1)
        self.browse_file_btn = QPushButton("Обзор…")
        self.browse_file_btn.setObjectName("secondary")
        self.browse_file_btn.clicked.connect(self._browse_file)
        grid.addWidget(self.browse_file_btn, 0, 2)

        grid.addWidget(QLabel("Папка для документов:"), 1, 0)
        self.output_edit = QLineEdit(default_docs_dir())
        self.output_edit.setPlaceholderText("Папка для файлов .md и .html")
        grid.addWidget(self.output_edit, 1, 1)
        self.browse_output_btn = QPushButton("Обзор…")
        self.browse_output_btn.setObjectName("secondary")
        self.browse_output_btn.clicked.connect(self._browse_output)
        grid.addWidget(self.browse_output_btn, 1, 2)
        root.addLayout(grid)

        note = QLabel(
            "Поддерживается только .pbit. Для .pbix сначала сохраните шаблон "
            "через pbi-tools (кнопка «Скачать шаблон .pbit» или пункт контекстного меню)."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(mid);")
        root.addWidget(note)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        self.log_edit.setPlaceholderText("Здесь появится результат генерации.")
        root.addWidget(self.log_edit, 1)

        buttons = QHBoxLayout()
        self.generate_btn = QPushButton("Создать документацию")
        self.generate_btn.setObjectName("primary")
        self.generate_btn.clicked.connect(self._generate)
        buttons.addWidget(self.generate_btn)
        self.open_folder_btn = QPushButton("Открыть папку")
        self.open_folder_btn.setObjectName("secondary")
        self.open_folder_btn.setEnabled(False)
        self.open_folder_btn.clicked.connect(self._open_folder)
        buttons.addWidget(self.open_folder_btn)
        self.open_html_btn = QPushButton("Открыть HTML")
        self.open_html_btn.setObjectName("secondary")
        self.open_html_btn.setEnabled(False)
        self.open_html_btn.clicked.connect(self._open_html)
        buttons.addWidget(self.open_html_btn)
        buttons.addStretch()
        close_btn = QPushButton("Закрыть")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        root.addLayout(buttons)

        if isinstance(initial_path, str) and initial_path.strip():
            self.path_edit.setText(os.path.abspath(initial_path))
        self._update_buttons()

    def _update_buttons(self):
        has_path = bool(self.path_edit.text().strip())
        self.generate_btn.setEnabled(has_path and not self.progress.isVisible())
        self.browse_file_btn.setEnabled(not self.progress.isVisible())

    def _browse_file(self):
        start_dir = ''
        current = self.path_edit.text().strip()
        if current:
            start_dir = os.path.dirname(current) if os.path.isfile(current) else current
        if not start_dir:
            start_dir = os.path.dirname(os.path.abspath(self.path_edit.text().strip())) \
                if self.path_edit.text().strip() else default_docs_dir()
        if not os.path.isdir(start_dir):
            start_dir = ''
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите шаблон Power BI", start_dir,
            "Шаблоны Power BI (*.pbit);;Все файлы (*)"
        )
        if path:
            self.path_edit.setText(path)
            if not self.output_edit.text().strip():
                self.output_edit.setText(default_docs_dir())

    def _browse_output(self):
        start_dir = self.output_edit.text().strip() or default_docs_dir()
        if not os.path.isdir(start_dir):
            start_dir = default_docs_dir()
        directory = QFileDialog.getExistingDirectory(
            self, "Папка для документации", start_dir
        )
        if directory:
            self.output_edit.setText(directory)

    def _append_log(self, text: str):
        self.log_edit.append(text)
        QApplication.processEvents()

    def _generate(self):
        path = os.path.expanduser(self.path_edit.text().strip())
        if not path:
            return
        if not path.lower().endswith('.pbit'):
            QMessageBox.warning(
                self, "Документация из PBIT",
                "Выберите файл шаблона с расширением .pbit.\n"
                "Для .pbix сначала сохраните шаблон через pbi-tools."
            )
            return
        if not os.path.isfile(path):
            QMessageBox.warning(self, "Документация из PBIT",
                                f"Файл не найден:\n{path}")
            return
        output_dir = os.path.expanduser(self.output_edit.text().strip()) or default_docs_dir()
        self.log_edit.clear()
        self._append_log(f"Файл: {path}")
        self._append_log(f"Папка: {output_dir}")
        self._append_log("Генерация документации…")
        self.progress.setVisible(True)
        self._update_buttons()
        self.generate_btn.setEnabled(False)
        self.open_folder_btn.setEnabled(False)
        self.open_html_btn.setEnabled(False)
        try:
            result = generate_documentation(path, output_dir=output_dir,
                                            formats=("md", "html"))
        except PbitParseError as error:
            self.progress.setVisible(False)
            self._update_buttons()
            self._append_log(f"Ошибка: {error}")
            QMessageBox.warning(self, "Документация из PBIT", str(error))
            return
        except Exception as error:  # noqa: BLE001
            self.progress.setVisible(False)
            self._update_buttons()
            self._append_log(f"Ошибка генерации: {error}")
            QMessageBox.warning(self, "Документация из PBIT",
                                f"Не удалось создать документацию:\n{error}")
            return
        self.progress.setVisible(False)
        self.generated = result
        self.output_dir = result.get('output_dir', output_dir)
        self.html_path = result.get('html_path', '')
        self._append_log('')
        self._append_log(result.get('summary', 'Документация создана'))
        for warning in result.get('warnings') or []:
            self._append_log(f"Предупреждение: {warning}")
        for file_path in result.get('files') or []:
            self._append_log(f"Файл: {file_path}")
        self._append_log('')
        self._append_log("Готово. Откройте HTML в браузере или папку с файлами.")
        self.open_folder_btn.setEnabled(bool(self.output_dir))
        self.open_html_btn.setEnabled(bool(self.html_path and os.path.isfile(self.html_path)))
        self._update_buttons()

    def _open_folder(self):
        if self.output_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.output_dir))

    def _open_html(self):
        if self.html_path and os.path.isfile(self.html_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.html_path))


__all__ = ["PbitDocumentationDialog", "default_docs_dir"]
