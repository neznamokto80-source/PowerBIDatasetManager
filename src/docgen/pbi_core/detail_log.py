"""Детальный лог: части пакета и журнал действий.

Включается в настройках. Пишет в ``<папка выгрузки>/_debug``: распакованные
части ``.pbit`` (Report/Layout, DataModelSchema, DiagramLayout и остальные) и
общий журнал действий и ошибок. Без папки все записи игнорируются.
"""
from __future__ import annotations

import os
import re
import zipfile
from datetime import datetime
from typing import Any, List

# Агрегат в queryRef: ``Sum(Таблица.Столбец)`` без ID модели.
_AGGREGATE_REF = re.compile(r"^\s*([A-Za-z]+)\(\s*(.+?)\.([^.()]+)\s*\)\s*$")

LOG_NAME = "actions.log"
DETAILS_NAME = "details.log"
PACKAGE_DIR = "package"


class ActionLog:
    """Журнал действий; без папки ничего не делает."""

    def __init__(self, directory: str = ""):
        self.directory = directory or ""
        self.path = (os.path.join(self.directory, LOG_NAME)
                     if self.directory else "")
        if self.directory:
            try:
                os.makedirs(self.directory, exist_ok=True)
            except OSError:
                # Лог не должен мешать работе: без папки просто не пишем.
                self.directory = ""
                self.path = ""

    @property
    def enabled(self) -> bool:
        return bool(self.path)

    def write(self, message: str, level: str = "info") -> None:
        """Дописать строку; сбой записи не должен ломать анализ."""
        if not self.path:
            return
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        text = " ".join(str(message).splitlines())
        try:
            with open(self.path, "a", encoding="utf-8") as file:
                file.write(f"{stamp} [{level}] {text}\n")
        except OSError:
            pass


def _yes(value: bool) -> str:
    return "да" if value else "нет"


def _block(text: str, indent: str = "      ") -> str:
    """Многострочное выражение с отступом, чтобы лог читался построчно."""
    lines = [line.rstrip() for line in str(text or "").splitlines() if line.strip()]
    return ("\n" + indent).join(lines) if lines else "—"


def _field_origin(item: Any, model: Any,
                  columns: dict, measures: dict) -> str:
    """Откуда взято поле: таблица, столбец/мера, ID или «не найдено»."""
    source = f"{item.table}[{item.field}]" if item.table and item.field else "—"
    if item.is_level:
        return (f"уровень иерархии «{item.hierarchy}» → «{item.level}» "
                f"({source})")
    if item.field_id in columns:
        column = columns[item.field_id]
        return (f"столбец «{column.table}»[{column.name}] "
                f"({column.column_id}, таблица {column.table_id})")
    if item.field_id in measures:
        measure = measures[item.field_id]
        return (f"мера «{measure.name}» ({measure.measure_id}, "
                f"таблица {measure.table_id})")
    if item.parameter:
        return f"поле-параметр → «{item.parameter}»"
    aggregate = _AGGREGATE_REF.match(str(getattr(item, "query_ref", "") or ""))
    if aggregate:
        function, table_name, name = aggregate.groups()
        column = next((column for column in model.all_columns
                       if column.table == table_name and column.name == name),
                      None)
        if column is not None:
            return (f"агрегат {function} → столбец «{table_name}»[{name}] "
                    f"({column.column_id}, таблица {column.table_id})")
    if item.aggregation:
        column = next((column for column in model.all_columns
                       if column.table == item.table
                       and column.name == item.field), None)
        if column is not None:
            return (f"агрегат {item.aggregation} → столбец "
                    f"«{column.table}»[{column.name}] ({column.column_id})")
        return f"агрегат {item.aggregation} → строка «{source}»"
    # Одноимённые столбцы в разных таблицах — самая частая причина
    # неоднозначности: показываем кандидатов, а не только «не найдено».
    candidates = [column for column in model.all_columns
                  if column.name.casefold() == (item.field or "").casefold()]
    if candidates:
        preview = "; ".join(f"{column.table}[{column.name}] "
                            f"({column.column_id})" for column in candidates[:4])
        return (f"НЕ НАЙДЕНО однозначно → кандидаты: {preview}")
    return f"НЕ НАЙДЕНО в модели → строка «{source}»"


def _detail_lines(result: Any) -> List[str]:
    """Подробный разбор: модель, отчёт и источник каждого поля."""
    model = result.model
    report = result.report
    columns = {column.column_id: column for column in model.all_columns}
    measures = {measure.measure_id: measure for measure in model.all_measures}
    lines: List[str] = [
        f"=== Детальный разбор: {result.source_path}",
        f"Тип файла: {result.file_kind} · сформировано: {result.generated_at}",
        "",
        f"== МОДЕЛЬ · таблиц: {len(model.tables)}",
    ]
    for table in model.tables:
        lines.append(
            f"Таблица «{table.name}» [{table.table_id}] · скрыта: "
            f"{_yes(table.is_hidden)} · вычисляемая: {_yes(table.is_calculated)} "
            f"· источник: {table.source_type or '—'} · столбцов: "
            f"{len(table.columns)} · мер: {len(table.measures)}")
        for column in table.columns:
            lines.append(
                f"  столбец «{column.name}» [{column.column_id}] · тип: "
                f"{column.data_type or '—'} · формат: {column.format_string or '—'} "
                f"· скрыт: {_yes(column.is_hidden)} · вычисляемый: "
                f"{_yes(bool(column.expression))}")
            if column.expression:
                lines.append(f"    выражение: {_block(column.expression)}")
        for measure in table.measures:
            lines.append(
                f"  мера «{measure.name}» [{measure.measure_id}] · формат: "
                f"{measure.format_string or '—'} · папка: "
                f"{measure.display_folder or '—'} · скрыта: "
                f"{_yes(measure.is_hidden)}")
            lines.append(f"    DAX: {_block(measure.dax)}")

    if model.relationships:
        lines.append("")
        lines.append(f"== СВЯЗИ · {len(model.relationships)}")
        for relation in model.relationships:
            lines.append(
                f"Связь «{relation.name or '—'}»: {relation.from_ref} → "
                f"{relation.to_ref} · {relation.state} · {relation.type_label} "
                f"· фильтр: {relation.direction_label}")

    if model.expressions:
        lines.append("")
        lines.append(f"== M-ВЫРАЖЕНИЯ · {len(model.expressions)}")
        for expression in model.expressions:
            kind = "параметр" if expression.is_parameter else "запрос"
            lines.append(f"{kind} «{expression.name}»: "
                         f"{_block(expression.expression)}")

    if model.roles:
        lines.append("")
        lines.append(f"== РОЛИ · {len(model.roles)}")
        for role in model.roles:
            lines.append(f"Роль «{role.name}»")
            for permission in role.table_permissions:
                lines.append(f"  таблица «{permission.table}»: "
                             f"{_block(permission.filter)}")

    lines.append("")
    lines.append(f"== ОТЧЁТ · листов: {len(report.pages)}")
    for page in report.pages:
        lines.append(
            f"Лист «{page.name}» [{page.page_id}] · {page.size} · "
            f"скрыт: {_yes(page.hidden)} · визуалов: {len(page.visuals)}")
        for page_filter in page.filters:
            lines.append(f"  фильтр листа: {page_filter.field_ref}: "
                         f"{page_filter.condition or page_filter.expression}")
        for visual in page.visuals:
            lines.append(
                f"  Визуал «{visual.visual_id}» · {visual.visual_type or '—'} "
                f"· заголовок: {visual.title or '—'} · скрыт: "
                f"{_yes(visual.hidden)} · x:{visual.x:g} y:{visual.y:g} "
                f"w:{visual.width:g} h:{visual.height:g} z:{visual.z}")
            for item in visual.fields:
                lines.append(
                    f"    поле {item.role or '—'}: queryRef "
                    f"«{item.query_ref or '—'}» → "
                    f"{_field_origin(item, model, columns, measures)}")
                if item.display_name and item.display_name != item.field:
                    lines.append(f"      подпись: «{item.display_name}»")
                if item.aggregation:
                    lines.append(f"      агрегация: {item.aggregation}")
            for visual_filter in visual.filters:
                lines.append(
                    f"    фильтр визуала: {visual_filter.field_ref}: "
                    f"{visual_filter.condition or visual_filter.expression}")
            if visual.sort_by:
                direction = "по убыванию" if visual.sort_desc else "по возрастанию"
                lines.append(f"    сортировка: {visual.sort_by} ({direction})")
            if visual.slicer_mode or visual.slicer_values or visual.slicer_items:
                lines.append(
                    f"    срез: режим {visual.slicer_mode or '—'}, "
                    f"значения: {', '.join(visual.slicer_values) or '—'}, "
                    f"плитки: {', '.join(visual.slicer_items) or '—'}")
            for fmt in visual.conditional_formats:
                lines.append(f"    условное форматирование: {fmt.field} · "
                             f"{fmt.element} · {fmt.rule} · цвет {fmt.color or '—'}")
            if visual.bookmarks:
                lines.append(f"    закладки: {', '.join(visual.bookmarks)}")
    if result.warnings:
        lines.append("")
        lines.append("== ПРЕДУПРЕЖДЕНИЯ")
        lines.extend(f"- {warning}" for warning in result.warnings)
    return lines


def dump_details(result: Any, directory: str) -> str:
    """Записать подробный разбор в ``details.log``; вернуть путь."""
    path = os.path.join(directory, DETAILS_NAME)
    try:
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write("\n".join(_detail_lines(result)) + "\n")
    except OSError:
        return ""
    return path


def _safe_name(name: str) -> str:
    """Имя части ZIP без переходов вверх по каталогам."""
    parts = [part for part in name.replace("\\", "/").split("/")
             if part not in {"", ".", ".."}]
    return "/".join(parts)


def dump_package(path: str, directory: str) -> List[str]:
    """Распаковать все части пакета в ``directory/package``."""
    target_root = os.path.join(directory, PACKAGE_DIR)
    saved: List[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                name = _safe_name(info.filename)
                if not name or info.is_dir():
                    continue
                target = os.path.join(target_root, *name.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as file:
                    file.write(source.read())
                saved.append(name)
    except (OSError, zipfile.BadZipFile):
        return saved
    return saved
