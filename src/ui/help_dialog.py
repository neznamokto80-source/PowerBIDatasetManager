#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Диалог «Справка»: руководство, README, ChangeLog, PBIRS и сведения о разработчике.

Устроен по образцу PowerBI DocGen: набор вкладок с HTML-документами.
README, ChangeLog и docs/PBIRS_GUIDE.md читаются с диска и показываются
свёрстанным HTML, поэтому справка совпадает с документацией репозитория.
"""

from __future__ import annotations

import html
import os
import re
import sys
import urllib.parse

from PyQt5.QtCore import QRectF, Qt, QUrl
from PyQt5.QtGui import (
    QDesktopServices,
    QFont,
    QPainter,
    QPainterPath,
    QPixmap,
    QTextCursor,
    QTextOption,
)
from PyQt5.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src import __version__
from src.ui.design import tokens
from src.utils.help_text import get_guide_html

APP_NAME = "Power BI Dataset Monitor & Manager"
APP_VERSION = __version__
APP_DATE = "декабрь 2026"

# Данные разработчика — те же, что в PowerBI DocGen.
DEVELOPER_NAME = "Береговой Д.В."
DEVELOPER_HANDLE = "@BDV_80"
DEVELOPER_EMAIL = "beregovoid80@gmail.com"
DEVELOPMENT_DATE = "декабрь 2026"
DEVELOPER_AVATAR = os.path.join("assets", "avatr.jpg")
REPOSITORY_URL = "https://github.com/neznamokto80-source/PowerBIDatasetManager"
AVATAR_SIZE = 132
AVATAR_RADIUS = 18

README_FILE = "README.md"
CHANGELOG_FILE = "CHANGELOG.md"
PBIRS_GUIDE_FILE = os.path.join("docs", "PBIRS_GUIDE.md")

def _help_css(theme_id: str) -> str:
    """CSS документа справки из палитры дизайн-системы."""
    pal = tokens.palette(theme_id)
    return f"""
body {{ color: {pal.text}; background-color: {pal.surface}; }}
h1 {{ color: {pal.accent}; font-size: 16px; margin: 16px 0 8px 0; }}
h2 {{ color: {pal.accent}; font-size: 14px; margin: 14px 0 6px 0; }}
h3 {{ color: {pal.accent}; font-size: 13px; margin: 12px 0 4px 0; }}
p {{ margin: 6px 0; }}
li {{ margin: 3px 0; }}
code {{ background-color: {pal.code_bg}; color: {pal.warning}; }}
pre {{ background-color: {pal.bg}; border: 1px solid {pal.border}; padding: 8px; white-space: pre-wrap; }}
th {{ background-color: {pal.sidebar}; color: {pal.accent}; border: 1px solid {pal.border}; padding: 6px; }}
td {{ border: 1px solid {pal.border}; padding: 6px; }}
a {{ color: {pal.link}; }}
"""


HELP_CSS_DARK = _help_css("dark")
HELP_CSS_LIGHT = _help_css("light")

DEVELOPER_MODULES = [
    ("PyQt5", "интерфейс: единое окно, вкладки, таблицы, KPI-карточки, SVG-иконки"),
    ("requests", "запросы к Power BI REST API и PBIRS"),
    ("msal", "вход в Power BI Service (Azure AD)"),
    ("azure-identity", "вход через Azure CLI и учётные данные"),
    ("python-dateutil", "разбор дат обновлений и расписаний"),
    ("pbixray", "чтение бинарной модели из .pbix"),
    ("pandas", "таблицы данных для pbixray"),
    ("smtplib / email", "уведомления на Email"),
    ("Telegram Bot API", "уведомления в Telegram"),
    ("pytest / ruff", "проверки (по необходимости)"),
]


def _slugify(text: str) -> str:
    """Якорь заголовка как на GitHub: строчные буквы, пробелы — дефис."""
    plain = re.sub(r"[`*_~]", "", text.strip().lower())
    plain = re.sub(r"[^\w\s-]", "", plain, flags=re.UNICODE)
    return re.sub(r"\s+", "-", plain)


def _inline_markdown(text: str) -> str:
    """Инлайн-разметка Markdown → HTML: жирный, код, ссылки."""
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', text)
    return text


def _table_html(rows: list) -> str:
    """Markdown-таблица → HTML-таблица для QTextBrowser."""
    cells = []
    for row in rows:
        if re.fullmatch(r"\|[\s:|-]+\|", row.strip()):
            continue
        parts = re.split(r"(?<!\\)\|", row.strip().strip("|"))
        cells.append([part.strip().replace("\\|", "|") for part in parts])
    if not cells:
        return ""
    parts = ['<table border="1" cellspacing="0" cellpadding="4" width="100%">']
    head, *body = cells
    parts.append("<tr>" + "".join(
        f"<th>{_inline_markdown(cell)}</th>" for cell in head) + "</tr>")
    for row in body:
        parts.append("<tr>" + "".join(
            f"<td>{_inline_markdown(cell)}</td>" for cell in row) + "</tr>")
    parts.append("</table>")
    return "".join(parts)


def markdown_to_html(text: str) -> str:
    """Минимальный конвертер Markdown для вкладок справки."""
    out = []
    paragraph = []
    table = []
    code = []
    in_code = False
    in_list = False

    def flush_paragraph():
        if paragraph:
            line = " ".join(item.strip() for item in paragraph)
            out.append("<p>" + _inline_markdown(line) + "</p>")
            paragraph.clear()

    def flush_table():
        if table:
            out.append(_table_html(table))
            table.clear()

    def flush_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            flush_paragraph()
            flush_table()
            flush_list()
            if in_code:
                out.append('<pre style="white-space: pre-wrap;">'
                           + html.escape("\n".join(code)) + "</pre>")
                code.clear()
            in_code = not in_code
            continue
        if in_code:
            code.append(line)
            continue
        if not stripped:
            flush_paragraph()
            flush_table()
            flush_list()
            continue
        if in_list and line[:1].isspace() and not stripped.startswith("- "):
            if out and out[-1].startswith("<li>"):
                out[-1] = (out[-1][:-len("</li>")] + " "
                           + _inline_markdown(stripped) + "</li>")
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            flush_paragraph()
            flush_list()
            table.append(stripped)
            continue
        flush_table()
        if stripped.startswith(">"):
            flush_list()
            paragraph.append(stripped.lstrip(">").strip())
            continue
        if stripped.startswith("#"):
            flush_paragraph()
            flush_list()
            level = min(len(stripped) - len(stripped.lstrip("#")), 3)
            heading = stripped[level:].strip()
            out.append(f'<a name="{_slugify(heading)}"></a>'
                       f"<h{level}>{_inline_markdown(heading)}</h{level}>")
            continue
        if stripped.startswith("- "):
            flush_paragraph()
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline_markdown(stripped[2:])}</li>")
            continue
        flush_list()
        paragraph.append(stripped)

    flush_paragraph()
    flush_table()
    flush_list()
    if in_code:
        out.append('<pre style="white-space: pre-wrap;">'
                   + html.escape("\n".join(code)) + "</pre>")
    return "\n".join(out)


class HelpDialog(QDialog):
    """Диалог справки с вкладками, как в PowerBI DocGen."""

    def __init__(self, parent=None, theme_name: str = ""):
        super(HelpDialog, self).__init__(parent)
        self._theme_name = theme_name or ""
        self._root = self._find_root()
        self.setWindowTitle(f"Справка — {APP_NAME} {APP_VERSION}")
        self.setMinimumSize(860, 640)
        self.resize(980, 720)
        self._build_ui()

    @staticmethod
    def _find_root() -> str:
        """Корень проекта: рядом с пакетом src (или _MEIPASS у EXE)."""
        if getattr(sys, "frozen", False):
            return sys._MEIPASS
        return os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))

    def _theme_id(self) -> str:
        return tokens.normalize_theme_id(self._theme_name or tokens.DEFAULT_THEME_ID)

    def _is_light(self) -> bool:
        return self._theme_id() == "light"

    def _css(self) -> str:
        return HELP_CSS_LIGHT if self._is_light() else HELP_CSS_DARK

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel(f"Справка — {APP_NAME} {APP_VERSION}")
        title.setObjectName("section_title")
        header.addWidget(title, 1)
        self.update_btn = QPushButton("Проверить обновления")
        self.update_btn.setObjectName("secondary")
        self.update_btn.clicked.connect(self._check_updates)
        header.addWidget(self.update_btn)
        layout.addLayout(header)

        note = QLabel(
            f"Руководство, документы проекта и сведения о разработчике. "
            f"Версия {APP_VERSION} от {APP_DATE}."
        )
        note.setObjectName("subtitle")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.tabs = QTabWidget()
        bar = self.tabs.tabBar()
        bar.setElideMode(Qt.ElideNone)
        bar.setUsesScrollButtons(True)
        bar.setExpanding(True)

        self.guide_text = self._create_browser()
        self.guide_text.setHtml(get_guide_html())
        self.tabs.addTab(self.guide_text, "Справка")

        self.readme_text = self._create_browser()
        self.tabs.addTab(self.readme_text, "README")

        self.changelog_text = self._create_browser()
        self.tabs.addTab(self.changelog_text, "ChangeLog")

        self.pbirs_text = self._create_browser()
        self.tabs.addTab(self.pbirs_text, "PBIRS")

        self.tabs.addTab(self._create_developer_tab(), "Разработчик")
        layout.addWidget(self.tabs, 1)

        self._show_file(self.readme_text, README_FILE)
        self._show_file(self.changelog_text, CHANGELOG_FILE)
        self._show_file(self.pbirs_text, PBIRS_GUIDE_FILE)

    def _check_updates(self) -> None:
        """Проверяет новую версию на GitHub в фоновом потоке."""
        from src.utils.background import run_in_background
        from src.utils.update_checker import check_latest_release, is_newer

        self.update_btn.setEnabled(False)
        self.update_btn.setText("Проверка…")

        def reset_button():
            self.update_btn.setEnabled(True)
            self.update_btn.setText("Проверить обновления")

        def done(info):
            reset_button()
            tag = info.get('tag', '')
            url = info.get('url', REPOSITORY_URL)
            if is_newer(tag, APP_VERSION):
                QMessageBox.information(
                    self, "Обновления",
                    f"Доступна новая версия {tag}.\nТекущая версия: {APP_VERSION}.\n"
                    f"Страница загрузки: {url}"
                )
            else:
                QMessageBox.information(
                    self, "Обновления",
                    f"Установлена последняя версия {APP_VERSION}."
                )

        def fail(error):
            reset_button()
            QMessageBox.warning(
                self, "Обновления",
                f"Не удалось проверить обновления:\n{error}"
            )

        run_in_background(self, check_latest_release, done, fail)

    def _create_browser(self) -> QTextBrowser:
        browser = QTextBrowser()
        browser.setObjectName("help_text")
        browser.setOpenExternalLinks(True)
        browser.setLineWrapMode(QTextBrowser.WidgetWidth)
        browser.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        browser.setFont(QFont("Segoe UI", 10))
        browser.document().setDefaultStyleSheet(self._css())
        return browser

    def _show_file(self, browser: QTextBrowser, rel_path: str) -> None:
        """Показать Markdown-файл проекта в браузере вкладки."""
        path = os.path.normpath(os.path.join(self._root, rel_path))
        try:
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
        except OSError:
            browser.setPlainText(f"Файл документации не найден: {rel_path}")
            return
        browser.setHtml(markdown_to_html(content))
        browser.moveCursor(QTextCursor.Start)

    def _rounded_pixmap(self, rel_path: str) -> QPixmap:
        """Аватар со скруглёнными углами; отсутствующий файл — пустой."""
        path = os.path.join(self._root, rel_path)
        pixmap = QPixmap(path)
        if pixmap.isNull():
            pixmap = QPixmap(AVATAR_SIZE, AVATAR_SIZE)
            pixmap.fill(Qt.transparent)
        scaled = pixmap.scaled(AVATAR_SIZE, AVATAR_SIZE,
                               Qt.KeepAspectRatioByExpanding,
                               Qt.SmoothTransformation)
        result = QPixmap(AVATAR_SIZE, AVATAR_SIZE)
        result.fill(Qt.transparent)
        painter = QPainter(result)
        painter.setRenderHint(QPainter.Antialiasing, True)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, AVATAR_SIZE, AVATAR_SIZE),
                            AVATAR_RADIUS, AVATAR_RADIUS)
        painter.setClipPath(clip)
        painter.drawPixmap(0, 0, scaled)
        painter.end()
        return result

    def _developer_info_html(self) -> str:
        """Подписи и значения одной таблицей — как в PowerBI DocGen."""
        pal = tokens.palette(self._theme_id())
        link = pal.link
        caption = pal.text_muted
        rows = [
            ("Репозиторий:",
             f'<a href="{REPOSITORY_URL}" style="color:{link};">'
             f"{REPOSITORY_URL}</a>"),
            ("E-mail:",
             f'<a href="mailto:{DEVELOPER_EMAIL}" style="color:{link};">'
             f"{DEVELOPER_EMAIL}</a>"),
            ("Дата разработки:", DEVELOPMENT_DATE),
            ("Версия:", f"{APP_NAME} {APP_VERSION} ({APP_DATE})"),
        ]
        cells = "".join(
            f'<tr><td align="right" style="color:{caption};">{label}</td>'
            f'<td style="padding-left:10px;">{value}</td></tr>'
            for label, value in rows
        )
        return f'<table cellspacing="0" cellpadding="2">{cells}</table>'

    def _create_developer_tab(self) -> QWidget:
        """Вкладка «Разработчик»: автор, репозиторий, версия, библиотеки."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        card = QHBoxLayout()
        card.setSpacing(20)
        avatar = QLabel()
        avatar.setPixmap(self._rounded_pixmap(DEVELOPER_AVATAR))
        card.addWidget(avatar, 0, Qt.AlignTop)

        info = QVBoxLayout()
        info.setSpacing(6)
        name = QLabel(DEVELOPER_NAME)
        name.setObjectName("section_title")
        info.addWidget(name)
        handle = QLabel(DEVELOPER_HANDLE)
        handle.setObjectName("subtitle")
        info.addWidget(handle)

        self.developer_info_text = QLabel()
        self.developer_info_text.setObjectName("subtitle")
        self.developer_info_text.setTextFormat(Qt.RichText)
        self.developer_info_text.setOpenExternalLinks(True)
        self.developer_info_text.setTextInteractionFlags(
            Qt.TextBrowserInteraction)
        self.developer_info_text.setWordWrap(True)
        self.developer_info_text.setText(self._developer_info_html())
        info.addWidget(self.developer_info_text)

        card.addLayout(info, 1)
        layout.addLayout(card)

        title = QLabel("Использованные модули")
        title.setObjectName("section_title")
        layout.addWidget(title)

        self.developer_modules_text = self._create_browser()
        self.developer_modules_text.setHtml(self._modules_html())
        layout.addWidget(self.developer_modules_text, 1)
        return page

    def _modules_html(self) -> str:
        """Таблица модулей: названия в одной колонке, описания — в другой."""
        pal = tokens.palette(self._theme_id())
        rows = "".join(
            f'<tr><td style="color:{pal.accent}; padding: 3px 18px 3px 0; '
            f'white-space: nowrap;">{html.escape(name)}</td>'
            f'<td style="padding: 3px 0;">{html.escape(desc)}</td></tr>'
            for name, desc in DEVELOPER_MODULES
        )
        return (
            "<p>Технологии и библиотеки, на которых построен "
            "Power BI Dataset Monitor &amp; Manager:</p>"
            '<table cellspacing="0" cellpadding="0" width="100%">'
            f"{rows}</table>"
        )
