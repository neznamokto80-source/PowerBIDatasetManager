"""Разделы документации — общий слой для Excel и HTML.

Здесь строится один набор строк, который затем одинаково выгружается в книгу
Excel и в HTML-фрагмент: расхождений между форматами не возникает.

Раздел состоит из блоков: блок — группа строк с общим заголовком (таблица
модели, лист отчёта, визуал). Блоки могут быть вложенными, поэтому название
таблицы не повторяется в каждой строке: оно стоит один раз в заголовке
группы, а ниже идут все столбцы или меры этой таблицы.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, List, NamedTuple, Sequence

from .fields import FIELD_KIND_ICONS, field_kind, field_text, visual_extras
from .lineage import RELATION_LINK, name_key
from .schema import (
    EMPTY,
    AnalysisResult,
    data_type_label,
    field_anchor,
    grid_anchor,
    is_service_table_name,
    mockup_box_id,
    mockup_page_anchor,
    page_anchor,
    section_anchor,
    text_or_dash,
    visual_anchor,
)

# Иконки типов объектов — те же, что в названиях ссылок.
ICONS = {"Таблица": "📊", "Столбец": "📋", "Мера": "📐"}


class Link(NamedTuple):
    """Ячейка-ссылка на строку другого раздела."""

    text: Any
    href: str


class RichText(NamedTuple):
    """Ячейка из нескольких фрагментов: текст и ссылки."""

    parts: Sequence[Any]


class Muted(NamedTuple):
    """Второстепенный текст: пояснение рядом с названием (не само название)."""

    text: Any


@dataclass
class Block:
    """Группа строк раздела: таблица модели, лист отчёта, визуал."""

    title: str = ""
    anchor: str = ""
    note: str = ""
    subtitle: str = ""
    # Переход с заголовка группы — например, на блок макета листа.
    link: str = ""
    rows: List[Sequence[Any]] = field(default_factory=list)
    anchors: List[str] = field(default_factory=list)
    blocks: List["Block"] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.rows) + sum(block.count for block in self.blocks)

    def add(self, row: Sequence[Any], anchor: str = "") -> None:
        self.rows.append(row)
        self.anchors.append(anchor)

    def add_block(self, title: str = "", anchor: str = "",
                  note: str = "", subtitle: str = "",
                  link: str = "") -> "Block":
        block = Block(title=title, anchor=anchor, note=note,
                      subtitle=subtitle, link=link)
        self.blocks.append(block)
        return block


@dataclass
class Section:
    """Табличный раздел документа."""

    name: str
    headers: List[str]
    blocks: List[Block] = field(default_factory=list)
    anchor: str = ""

    @property
    def rows(self) -> List[Sequence[Any]]:
        """Плоский список строк — для поиска по документу и просмотра в GUI."""
        collected: List[Sequence[Any]] = []

        def walk(block: Block) -> None:
            collected.extend(block.rows)
            for child in block.blocks:
                walk(child)

        for block in self.blocks:
            walk(block)
        return collected

    @property
    def count(self) -> int:
        return sum(block.count for block in self.blocks)

    def add(self, row: Sequence[Any], anchor: str = "") -> None:
        """Добавить строку в первую (безымянную) группу раздела."""
        if not self.blocks or self.blocks[0].title:
            self.blocks.insert(0, Block())
        self.blocks[0].add(row, anchor)

    def add_block(self, title: str = "", anchor: str = "",
                  note: str = "", subtitle: str = "",
                  link: str = "") -> Block:
        block = Block(title=title, anchor=anchor, note=note,
                      subtitle=subtitle, link=link)
        self.blocks.append(block)
        return block


def cell_text(value: Any) -> str:
    """Плоский текст ячейки — для Excel и для поиска ID."""
    if value is None:
        return EMPTY
    if isinstance(value, (Link, Muted)):
        return cell_text(value.text)
    if isinstance(value, RichText):
        text = "".join(cell_text(part) for part in value.parts)
        # Пустые строки между ссылками не нужны ни в Excel, ни в поиске.
        return "\n".join(line for line in text.splitlines() if line.strip())
    text = str(value)
    # Переводы строк — разделители фрагментов (например, списка зависимостей):
    # их нельзя затирать прочерком, иначе ссылки склеиваются в одну строку.
    if "\n" in text:
        return text
    return text if text.strip() else EMPTY


def node_link(node_id: str, node_type: str, name: str) -> Link:
    """Ссылка на объект модели в стиле «📊 S1»."""
    icon = ICONS.get(node_type, "•")
    label = node_id.replace("VIS:", "VIS ") if node_type not in ICONS else node_id
    if node_type == "Таблица":
        label = node_id.upper()
    text = f"{icon} {label}"
    if name and node_type != "Таблица":
        text = f"{icon} {label} · {name}"
    return Link(text, f"#row-{node_id.replace(':', '-')}")


_COLUMN_QUOTED_REF = re.compile(r"'([^']+)'\s*\[([^\]]+)\]")
_COLUMN_BARE_REF = re.compile(r"(?<![\w\]])([A-Za-zА-Яа-я_][\w.]*)\s*\[([^\]]+)\]")
_BRACKET_REF = re.compile(r"\[([^\]]+)\]")


def _formula_links(result: AnalysisResult, expression: str,
                   owner_id: str = "") -> Any:
    """Формула с ссылками на используемые поля, меры и таблицы.

    Ссылки в DAX ведут к строкам разделов «Столбцы»/«Меры»; в Excel остаётся
    текст (одна ячейка — одна гиперссылка), а в HTML — все переходы.
    """
    text = (expression or "").strip()
    if not text:
        return EMPTY
    model = result.model
    columns = {f"{column.table}[{column.name}]".casefold(): column
               for column in model.all_columns}
    tables = {table.name.casefold(): table for table in model.tables}
    measures = {name_key(measure.name): measure for measure in model.all_measures}
    by_name: dict = {}
    for column in model.all_columns:
        by_name.setdefault(name_key(column.name), []).append(column)

    matches = []
    consumed = []
    for match in _COLUMN_QUOTED_REF.finditer(text):
        column = columns.get(f"{match.group(1)}[{match.group(2)}]".casefold())
        if column is not None:
            matches.append((match.start(), match.end(), column.column_id))
            consumed.append(match.span())
    for match in _COLUMN_BARE_REF.finditer(text):
        if any(start <= match.start() < end for start, end in consumed):
            continue
        table = tables.get(match.group(1).casefold())
        if table is None:
            continue
        column = columns.get(f"{table.name}[{match.group(2)}]".casefold())
        if column is not None:
            matches.append((match.start(), match.end(), column.column_id))
            consumed.append(match.span())
    for match in _BRACKET_REF.finditer(text):
        if any(start <= match.start() < end for start, end in consumed):
            continue
        name = match.group(1)
        measure = measures.get(name_key(name))
        if measure is not None:
            matches.append((match.start(), match.end(), measure.measure_id))
            continue
        candidates = by_name.get(name_key(name), [])
        if len(candidates) == 1:
            matches.append((match.start(), match.end(), candidates[0].column_id))

    matches = [item for item in matches if item[2] != owner_id]
    if not matches:
        return text
    parts: List[Any] = []
    position = 0
    for start, end, node_id in sorted(matches):
        if start < position:
            continue
        if start > position:
            parts.append(text[position:start])
        parts.append(Link(text[start:end], f"#row-{node_id}"))
        position = end
    if position < len(text):
        parts.append(text[position:])
    return RichText(parts)


def visual_label(visual: Any) -> str:
    """Подпись визуала: сначала название, в скобках — тип.

    Так же нумеруются блоки на макете и строки структуры: «Название
    (columnChart)», а не «columnChart (Название)».
    """
    visual_type = str(visual.visual_type or "").strip() or "Визуал"
    title = str(visual.title or "").strip()
    if getattr(visual, "is_group", False):
        return f"{title} (Группа)" if title else "Группа"
    return f"{title} ({visual_type})" if title else visual_type


def _table_description(table: Any) -> str:
    """Описание таблицы одной строкой (пусто, если описания нет)."""
    return " ".join((table.description or "").split())


def _table_link(table: Any) -> Any:
    """Название таблицы — ссылка на её группу в «Столбцах» или «Мерах».

    В «Справочнике таблиц» описание уже есть отдельной колонкой, поэтому
    в скобках оно не повторяется.
    """
    if _is_service_table(table):
        return table.name
    if table.columns:
        return Link(table.name, f"#cols-{table.table_id}")
    if table.measures:
        return Link(table.name, f"#measures-{table.table_id}")
    return table.name


def _data_type_text(column: Any) -> str:
    """Тип данных столбца; у вычисляемых — с пометкой «(DAX)»."""
    label = data_type_label(column.data_type)
    calculated = (column.column_type in ("calculated", "calculatedTableColumn")
                  or column.is_calculated)
    return f"{label} (DAX)" if calculated else label


def _field_href(item: Any, model: Any) -> str:
    """Ссылка поля визуала на строку столбца или меры."""
    anchor = field_anchor(item.field_id)
    if anchor:
        return anchor
    table = model.table(item.table) if item.table else None
    if table is None or _is_service_table(table):
        return ""
    for column in table.columns:
        if column.name == item.field:
            return f"#row-{column.column_id}"
    for measure in table.measures:
        if measure.name == item.field:
            return f"#row-{measure.measure_id}"
    return ""


def _filter_text(item: Any) -> str:
    """Правило фильтра: поле и условие (без области видимости)."""
    target = "".join(part for part in (item.entity, item.property_name) if part)
    condition = getattr(item, "condition", "") or item.expression
    if target and condition:
        return f"{target}: {condition}"
    return target or condition or item.raw or ""


def _filter_href(item: Any, model: Any) -> str:
    """Ссылка поля фильтра на строку столбца документации."""
    column = None
    if item.entity:
        column = model.column(item.entity, item.property_name)
    if column is None:
        matches = [column for column in model.all_columns
                   if column.name == item.property_name]
        column = matches[0] if len(matches) == 1 else None
    if column is None or _is_service_table(model.table(column.table)):
        return ""
    return f"#row-{column.column_id}"


ANNOTATION_NOTES = {
    "UnderlyingDateTimeDataType": "дата/время",
    "SummarizationSetBy": "итог",
    "PBI_FormatHint": "подсказка формата",
    "TemplateId": "шаблон",
}


def _column_notes(column: Any) -> str:
    """Пометки столбца из аннотаций модели.

    ``SummarizationSetBy`` отдельно говорит, что итог задан вручную:
    это решение автора, а не выбор по умолчанию.
    """
    notes: List[str] = []
    for name, value in (column.annotations or {}).items():
        label = ANNOTATION_NOTES.get(name)
        if not label:
            continue
        if name == "SummarizationSetBy":
            # Автоматический итог — не решение автора, его не помечаем.
            if value.casefold() == "user":
                notes.append("итог задан вручную")
            continue
        notes.append(label)
    return ", ".join(dict.fromkeys(notes))


def _refresh_policy_text(policy: Any) -> str:
    """Политика добавочного обновления в читаемом виде."""
    if not isinstance(policy, dict) or not policy:
        return ""
    from .schema import as_multiline

    parts: List[str] = []
    labels = (("policyType", "Тип"), ("rollingWindowPeriods", "Окно"),
              ("rollingWindowGranularity", "Гранулярность окна"),
              ("incrementalPeriods", "Приращение"),
              ("incrementalGranularity", "Гранулярность приращения"))
    for key, label in labels:
        value = policy.get(key)
        if value not in (None, ""):
            parts.append(f"{label}: {value}")
    source = policy.get("sourceExpression")
    if source:
        parts.append("Источник: " + as_multiline(source))
    return "; ".join(parts)


def _has_partition_details(result: AnalysisResult) -> bool:
    """Нужен ли раздел партиций: несколько партиций, режим не Import, политика."""
    for table in _visible_tables(result):
        if len(table.partitions) > 1:
            return True
        for partition in table.partitions:
            if partition.mode and partition.mode.casefold() != "import":
                return True
            if partition.refresh_policy:
                return True
            if partition.state and partition.state.casefold() not in ("ready", ""):
                return True
    return False


def _is_service_table(table: Any) -> bool:
    """Служебная автотаблица дат (``LocalDateTable…`` и подобные)."""
    return is_service_table_name(getattr(table, "name", ""))


def _visible_tables(result: AnalysisResult) -> List[Any]:
    """Таблицы модели без служебных автотаблиц дат.

    Скрытые пользовательские таблицы остаются: на их поля ссылаются
    визуалы, и без строк «Столбцов»/«Мер» ссылки в документе битые.
    Признак скрытия выводится в «Источниках» и в заголовках групп.
    """
    return [table for table in result.model.tables
            if not _is_service_table(table)]


def _source_label(result: AnalysisResult, table_name: str) -> str:
    from .pbit_model import source_type_label

    table = result.model.table(table_name)
    if table is None:
        return ""
    return source_type_label(table.source_type, table.is_calculated)


def _conditional_anchor(result: AnalysisResult, item: Any,
                        mockup: str) -> str:
    """Якорь визуала, к которому применено условное форматирование."""
    if mockup == "none":
        return ""
    for page in result.report.pages:
        if page.name != item.page:
            continue
        for index, visual in enumerate(page.visuals, start=1):
            if visual.visual_id != item.visual_id:
                continue
            if mockup in ("both", "positional"):
                return f"#{mockup_box_id(visual)}"
            return f"#{grid_anchor(page, visual, index)}"
    return ""


def _conditional_field_icon(result: AnalysisResult, item: Any) -> str:
    """Значок вида поля из визуала: агрегат, мера или столбец."""
    reference = str(item.field or "").strip().casefold()
    for page in result.report.pages:
        if page.name != item.page:
            continue
        for visual in page.visuals:
            if visual.visual_id != item.visual_id:
                continue
            for visual_field in visual.fields:
                table = str(visual_field.table or "").strip()
                name = str(visual_field.field or "").strip()
                if table and name and \
                        f"{table}[{name}]".casefold() == reference:
                    return FIELD_KIND_ICONS.get(field_kind(visual_field), "")
    return ""


def _conditional_field_value(result: AnalysisResult, item: Any) -> str:
    """Поле условного форматирования с значком вида: ``Таблица[Поле] ▦``."""
    text = str(item.field or "").strip()
    if not text:
        return ""
    icon = _conditional_field_icon(result, item)
    if not icon:
        match = re.match(r"^(.*)\[([^\]]+)\]$", text)
        if match:
            table_name = match.group(1).strip().casefold()
            field_name = match.group(2).strip().casefold()
            for table in result.model.tables:
                if table.name.casefold() != table_name:
                    continue
                if any(column.name.casefold() == field_name
                       for column in table.columns):
                    icon = FIELD_KIND_ICONS["столбец"]
                elif any(measure.name.casefold() == field_name
                         for measure in table.measures):
                    icon = FIELD_KIND_ICONS["мера"]
                break
    return f"{text} {icon}".strip()


def _bookmark_visuals(ids: Sequence[str], visuals: dict) -> Any:
    """Подписи визуалов закладки; неизвестный id остаётся как есть."""
    labels = [visual_label(visuals[visual_id]) if visual_id in visuals
              else visual_id for visual_id in ids]
    return "; ".join(dict.fromkeys(labels)) if labels else EMPTY


def build_sections(result: AnalysisResult, mockup: str = "both") -> List[Section]:
    """Полный набор разделов документа.

    ``mockup`` — режим макетов (``both``/``grid``/``positional``/``none``):
    от него зависит, куда ведут ссылки листов и визуалов — на блок макета
    или на строку структуры; при ``none`` ссылок на макет нет.
    """
    model = result.model
    graph = result.lineage
    sections: List[Section] = []

    # 1. Параметры M: значения правятся в окне «Выгрузка» -----------------
    parameter_section = Section(
        "Параметры M",
        ["Имя параметра", "Тип", "Значение по умолчанию", "Выражение M",
         "Описание"])
    for expression in model.parameters:
        parameter_section.add([
            expression.name,
            text_or_dash(expression.param_type),
            text_or_dash(expression.default_value),
            _formula_links(result, expression.expression),
            text_or_dash(expression.description),
        ])
    sections.append(parameter_section)

    # 2. Источники: справочник таблиц и их источники — один раздел ---------
    source_section = Section(
        "Источники",
        ["Таблица", "Описание", "Тип источника", "Как создается",
         "Шаг навигации (M)", "Скрыта"])
    for table in _visible_tables(result):
        source_section.add([
            _table_link(table),
            text_or_dash(table.description),
            text_or_dash(_source_label(result, table.name)),
            _formula_links(result, table.source_expression),
            text_or_dash(table.navigation_step),
            "Да" if table.is_hidden else "Нет",
        ], anchor=f"row-src-{table.table_id}")
    sections.append(source_section)

    # 2.1 Партиции и политики обновления: только если есть особенности -----
    if _has_partition_details(result):
        partition_section = Section(
            "Партиции и политики обновления",
            ["Таблица", "Партиция", "Режим", "Тип источника", "Состояние",
             "Выражение", "Политика обновления"])
        for table in _visible_tables(result):
            for partition in table.partitions:
                partition_section.add([
                    table.name,
                    text_or_dash(partition.name),
                    text_or_dash(partition.mode),
                    text_or_dash(partition.source_type),
                    text_or_dash(partition.state),
                    _formula_links(result, partition.expression),
                    text_or_dash(_refresh_policy_text(partition.refresh_policy)),
                ])
        sections.append(partition_section)

    # 3. Столбцы: группа на таблицу, внутри — её столбцы ------------------
    visible_columns = [column for table in _visible_tables(result)
                       for column in table.columns]
    has_column_folder = any(column.display_folder for column in visible_columns)
    has_column_key = any(column.is_key for column in visible_columns)
    column_headers = [
        "Столбец", "Описание", "Тип данных", "Формат",
        "Сортировка по столбцу", "Агрегация по умолчанию",
        "Формула (если вычисляемый)", "Скрыт",
    ]
    if has_column_folder:
        column_headers.append("Папка отображения")
    if has_column_key:
        column_headers.append("Ключевой")
    column_headers.append("Пометки")
    columns_section = Section("Столбцы таблиц", column_headers)
    for table in _visible_tables(result):
        if not table.columns:
            continue
        block = columns_section.add_block(
            title=table.name, subtitle=_table_description(table),
            anchor=f"cols-{table.table_id}",
            note=(f"Столбцов: {len(table.columns)}"
                  + (" · Скрыта" if table.is_hidden else "")))
        for column in table.columns:
            row: List[Any] = [
                column.name,
                text_or_dash(column.description),
                _data_type_text(column),
                text_or_dash(column.format_string),
                text_or_dash(column.sort_by),
                text_or_dash(column.summarize_by),
                _formula_links(result, column.expression, column.column_id),
                "Да" if column.is_hidden else "Нет",
            ]
            if has_column_folder:
                row.append(text_or_dash(column.display_folder))
            if has_column_key:
                row.append("Да" if column.is_key else "Нет")
            row.append(text_or_dash(_column_notes(column)))
            block.add(row, anchor=f"row-{column.column_id}")
    sections.append(columns_section)

    # 3. Меры: группа на таблицу -----------------------------------------
    visible_measures = [measure for table in _visible_tables(result)
                        for measure in table.measures]
    has_measure_hidden = any(measure.is_hidden for measure in visible_measures)
    has_measure_kpi = any(measure.kpi_status or measure.kpi_target
                          or measure.kpi_trend for measure in visible_measures)
    has_measure_detail = any(measure.detail_rows for measure in visible_measures)
    measure_headers = ["Мера", "Описание", "Формула (DAX)", "Формат",
                       "Папка отображения"]
    if has_measure_hidden:
        measure_headers.append("Скрыт")
    if has_measure_kpi:
        measure_headers.append("KPI")
    if has_measure_detail:
        measure_headers.append("Детализация (Detail rows)")
    measures_section = Section("Меры", measure_headers)
    for table in _visible_tables(result):
        if not table.measures:
            continue
        block = measures_section.add_block(
            title=table.name, subtitle=_table_description(table),
            anchor=f"measures-{table.table_id}",
            note=(f"Мер: {len(table.measures)}"
                  + (" · Скрыта" if table.is_hidden else "")))
        for measure in table.measures:
            row: List[Any] = [
                measure.name,
                text_or_dash(measure.description),
                _formula_links(result, measure.dax, measure.measure_id),
                text_or_dash(measure.format_string),
                text_or_dash(measure.display_folder),
            ]
            if has_measure_hidden:
                row.append("Да" if measure.is_hidden else "Нет")
            if has_measure_kpi:
                kpi_parts = []
                if measure.kpi_status:
                    kpi_parts.append("Статус: " + measure.kpi_status)
                if measure.kpi_target:
                    kpi_parts.append("Цель: " + measure.kpi_target)
                if measure.kpi_trend:
                    kpi_parts.append("Тренд: " + measure.kpi_trend)
                row.append("; ".join(kpi_parts) if kpi_parts else EMPTY)
            if has_measure_detail:
                row.append(_formula_links(result, measure.detail_rows)
                           if measure.detail_rows else EMPTY)
            block.add(row, anchor=f"row-{measure.measure_id}")
    sections.append(measures_section)

    # 3.1 Иерархии: уровни таблиц модели ----------------------------------
    if model.hierarchies:
        hierarchy_section = Section("Иерархии",
                                    ["Иерархия", "Таблица", "Уровни"])
        for hierarchy in model.hierarchies:
            table = model.table(hierarchy.table)
            if table is None or _is_service_table(table):
                continue
            table_cell: Any = hierarchy.table
            if table is not None:
                table_cell = Link(table.name, f"#row-src-{table.table_id}")
            hierarchy_section.add([
                hierarchy.name,
                table_cell,
                " → ".join(hierarchy.levels) or EMPTY,
            ])
        sections.append(hierarchy_section)

    # 3.1a Группы вычислений: элементы и формулы ---------------------------
    if getattr(model, "calculation_groups", None):
        group_section = Section(
            "Группы вычислений",
            ["Группа", "Приоритет", "Элемент", "Порядок", "Формат",
             "Формула (DAX)", "Описание"])
        for group in model.calculation_groups:
            items = group.get("items") or []
            if not items:
                group_section.add([
                    group.get("table", ""),
                    text_or_dash(group.get("precedence")),
                    EMPTY, EMPTY, EMPTY, EMPTY,
                    text_or_dash(group.get("description")),
                ])
                continue
            for item in items:
                group_section.add([
                    group.get("table", ""),
                    text_or_dash(group.get("precedence")),
                    item.get("name", ""),
                    text_or_dash(item.get("ordinal")),
                    text_or_dash(item.get("format")),
                    _formula_links(result, item.get("expression", "")),
                    text_or_dash(item.get("description")),
                ])
        sections.append(group_section)

    # 3.1b Параметры полей: таблица-переключатель полей --------------------
    if getattr(model, "field_parameters", None):
        param_section = Section(
            "Параметры полей",
            ["Таблица", "Описание", "Поля", "Элементы", "Выражение"])
        for param in model.field_parameters:
            param_section.add([
                param.get("name", ""),
                text_or_dash(param.get("description")),
                ", ".join(param.get("columns") or []) or EMPTY,
                ", ".join(param.get("items") or []) or EMPTY,
                _formula_links(result, param.get("expression", "")),
            ])
        sections.append(param_section)

    # 3.1c Перспективы: видимые в перспективе объекты ----------------------
    if getattr(model, "perspectives", None):
        perspective_section = Section(
            "Перспективы",
            ["Перспектива", "Таблица", "Столбцы", "Меры", "Иерархии"])
        for perspective in model.perspectives:
            for table in perspective.get("tables") or []:
                perspective_section.add([
                    perspective.get("name", ""),
                    table.get("table", ""),
                    ", ".join(table.get("columns") or []) or EMPTY,
                    ", ".join(table.get("measures") or []) or EMPTY,
                    ", ".join(table.get("hierarchies") or []) or EMPTY,
                ])
            if not perspective.get("tables"):
                perspective_section.add([perspective.get("name", ""), EMPTY, EMPTY, EMPTY, EMPTY])
        sections.append(perspective_section)

    # 3.1d Переводы: культуры и переведённые подписи -----------------------
    if getattr(model, "translations", None):
        translation_section = Section(
            "Переводы", ["Культура", "Тип объекта", "Объект", "Перевод"])
        for item in model.translations:
            translation_section.add([
                item.get("culture", ""),
                item.get("object_type", ""),
                item.get("name", ""),
                text_or_dash(item.get("caption")),
            ])
        sections.append(translation_section)

    # 3.2 Сохранённые в отчёте DAX-запросы --------------------------------
    if result.report.dax_queries:
        query_section = Section("Сохранённые DAX-запросы",
                                ["Запрос", "Текст"])
        for name, text in result.report.dax_queries:
            query_section.add([name, text])
        sections.append(query_section)

    # 4. Связи: откуда, куда, состояние, тип и направление ---------------
    relation_section = Section(
        "Связи",
        ["Откуда", "Куда", "Состояние", "Тип связи",
         "Направление фильтра"])

    def _column_link(table: Any, reference: str) -> Any:
        """Ссылка на группу столбцов таблицы связи."""
        if table is None or _is_service_table(table):
            return reference
        if table.columns:
            return Link(reference, f"#cols-{table.table_id}")
        if table.measures:
            return Link(reference, f"#measures-{table.table_id}")
        return reference

    for relation in model.relationships:
        relation_section.add([
            _column_link(model.table(relation.from_table), relation.from_ref),
            _column_link(model.table(relation.to_table), relation.to_ref),
            relation.state,
            relation.type_label,
            relation.direction_label,
        ])
    sections.append(relation_section)

    # 4.1 Схема модели: расположение таблиц как в окне «Модель» ------------
    if result.diagram.nodes:
        from .diagram import rows as diagram_rows

        schema_section = Section(
            "Схема модели",
            ["Таблица", "X", "Y", "Ширина", "Высота", "Слой", "В связях"])
        anchors = {table.name.casefold(): f"#row-src-{table.table_id}"
                   for table in _visible_tables(result)}
        for row in diagram_rows(result.diagram, model.relationships):
            anchor = anchors.get(row[0].casefold(), "")
            cells: List[Any] = list(row)
            if anchor:
                cells[0] = Link(row[0], anchor)
            schema_section.add(cells)
        sections.append(schema_section)

    # 5. Листы: имя листа — ссылка на его макет --------------------------
    pages_section = Section(
        "Листы",
        ["№ листа", "Имя листа", "ID листа", "Видимость",
         "Количество визуалов", "Размеры", "Режим отображения"])
    for index, page in enumerate(result.report.pages, start=1):
        page_name: Any = page.name
        if mockup != "none":
            page_name = Link(page.name, f"#{mockup_page_anchor(page)}")
        pages_section.add([
            index,
            page_name,
            page.page_id,
            page.visibility,
            len(page.visuals),
            page.size,
            text_or_dash(page.display_option),
        ], anchor=page_anchor(page))
    sections.append(pages_section)

    # Карта «лист + визуал → строка документа»: нужна для ссылок из фильтров.
    # При макете со структурой ссылки ведут в строку сетки листа: отдельного
    # раздела «Визуальные элементы» тогда нет.
    has_grid = mockup in ("both", "grid") and result.report.has_report_layer
    visual_links = {}
    for page in result.report.pages:
        for index, visual in enumerate(page.visuals, start=1):
            anchor = (grid_anchor(page, visual, index) if has_grid
                      else visual_anchor(page, visual, index))
            visual_links[(page.page_id, visual.visual_id)] = f"#{anchor}"

    # 9. Фильтры: у отчёта, листа и визуала — свои ------------------------
    filter_section = Section("Фильтры",
                             ["Область", "Элемент", "Поле", "Условие",
                              "Значения"])
    filter_rows = 0
    for item in result.report.filters:
        anchor = _filter_href(item, model)
        filter_section.add([
            "Отчёт",
            text_or_dash(result.file_name),
            Link(item.field_ref, anchor) if anchor else item.field_ref,
            text_or_dash(item.condition or item.expression),
            text_or_dash(", ".join(item.values)),
        ])
        filter_rows += 1
    for page in result.report.pages:
        for item in page.filters:
            anchor = _filter_href(item, model)
            filter_section.add([
                "Лист",
                Link(page.name, f"#{page_anchor(page)}"),
                Link(item.field_ref, anchor) if anchor else item.field_ref,
                text_or_dash(item.condition or item.expression),
                text_or_dash(", ".join(item.values)),
            ])
            filter_rows += 1
        for visual in page.visuals:
            for item in visual.filters:
                anchor = _filter_href(item, model)
                href = visual_links.get((page.page_id, visual.visual_id), "")
                element: Any = visual_label(visual)
                if href:
                    element = Link(element, href)
                condition = text_or_dash(item.condition or item.expression)
                if visual.hidden_slicer:
                    # Срез не виден на листе, но его условие действует:
                    # без пометки фильтр выглядел чужим или потерянным.
                    condition = f"{condition} · скрытый срез"
                filter_section.add([
                    "Визуал",
                    element,
                    Link(item.field_ref, anchor) if anchor else item.field_ref,
                    condition,
                    text_or_dash(", ".join(item.values)),
                ])
                filter_rows += 1
    if not filter_rows:
        filter_section.add(["—", "Действующих фильтров нет", EMPTY, EMPTY, EMPTY])
    sections.append(filter_section)

    # 10. Визуальные элементы: лист → визуал → поля ------------------------
    # Раздел выводится, только когда структуры листа в документе нет:
    # сетка «Структура» (см. core/mockup_grid.py) повторяет его полностью.
    visual_section = Section("Визуальные элементы",
                             ["Роль", "Порядок", "Поле", "Отображаемое имя",
                              "Слой (Z)", "Группа"])
    for page in result.report.pages:
        page_block = visual_section.add_block(
            title=f"Лист: {page.name}",
            anchor=f"{page_anchor(page)}-visuals",
            note=f"Визуалов: {len(page.visuals)}")
        for visual_index, visual in enumerate(page.visuals, start=1):
            title = visual_label(visual)
            note = " · ".join(part for part in (
                visual.visual_type, visual.placement) if part)
            if visual.z:
                note += f" · Слой: {visual.z}"
            if visual.hidden:
                note += " · Скрыт"
            if visual.sort_by:
                note += (f" · Сортировка: {visual.sort_by}"
                         + (" (по убыванию)" if visual.sort_desc else ""))
            filters = [_filter_text(item) for item in visual.filters]
            filters = [item for item in filters if item]
            if filters:
                note += " · Фильтры: " + "; ".join(filters)
            extras = visual_extras(visual)
            if extras:
                note += " · " + " · ".join(extras)
            tooltips = [item.display_name or item.field
                        for item in visual.fields
                        if (item.role or "").casefold() == "tooltips"]
            tooltips = [item for item in tooltips if item]
            if tooltips:
                note += " · Тултипы: " + "; ".join(tooltips)
            # Заголовок ведёт на блок расположения (или структуры — если
            # размещение на макете отключено). Группа не рисуется: её
            # заголовок ведёт к первому вложенному элементу.
            link_target = ""
            if mockup in ("both", "positional"):
                link_target = mockup_box_id(visual)
                if visual.is_group:
                    members = page.children_of(visual.visual_id)
                    if members:
                        link_target = mockup_box_id(members[0])
                link_target = f"#{link_target}"
            elif mockup == "grid":
                link_target = f"#{grid_anchor(page, visual, visual_index)}"
            block = page_block.add_block(
                title=title,
                anchor=visual_anchor(page, visual, visual_index),
                note=note,
                link=link_target)
            group = text_or_dash(visual.group_name)
            for item in visual.fields:
                href = _field_href(item, model)
                name = field_text(item) or item.display_name or EMPTY
                block.add([
                    text_or_dash(item.role),
                    item.order if item.order else "",
                    Link(name, href) if href else name,
                    text_or_dash(item.display_name),
                    visual.z,
                    group,
                ])
            if visual.is_group:
                members = page.children_of(visual.visual_id)
                if not members:
                    block.add(["Группа", "", EMPTY, "Нет вложенных элементов",
                               visual.z, group])
                for member in members:
                    member_href = visual_links.get(
                        (page.page_id, member.visual_id), "")
                    label: Any = visual_label(member)
                    if member_href:
                        label = Link(label, member_href)
                    block.add(["Группа", "", label,
                               text_or_dash(member.visual_type),
                               member.z, text_or_dash(visual.title)])
    if not has_grid:
        sections.append(visual_section)

    # 11. Закладки: лист, видимость визуалов и фильтры --------------------
    if result.report.bookmarks:
        bookmark_section = Section("Закладки", [
            "Закладка", "Группа", "Лист", "Что меняет", "Скрывает",
            "Показывает"])
        visuals = {visual.internal_id: visual
                   for page in result.report.pages
                   for visual in page.visuals if visual.internal_id}
        for bookmark in result.report.bookmarks:
            changes = []
            if bookmark.is_group:
                count = len(bookmark.children)
                changes.append(f"группа: {count} "
                               f"{'закладка' if count == 1 else 'закладки'}")
                if bookmark.filter_count:
                    changes.append(f"фильтров: {bookmark.filter_count}")
                if bookmark.hidden_visuals:
                    changes.append(
                        f"скрывает: {len(bookmark.hidden_visuals)}")
                if bookmark.shown_visuals:
                    changes.append(
                        f"показывает: {len(bookmark.shown_visuals)}")
            else:
                if bookmark.changes_page:
                    changes.append("лист")
                if bookmark.filter_count:
                    changes.append(f"фильтров: {bookmark.filter_count}")
                if bookmark.hidden_visuals:
                    changes.append(
                        f"скрывает: {len(bookmark.hidden_visuals)}")
                if bookmark.shown_visuals:
                    changes.append(
                        f"показывает: {len(bookmark.shown_visuals)}")
            label = bookmark.display_name or bookmark.name
            if bookmark.is_group:
                name = "▾ " + label
            elif bookmark.group_name:
                name = "↳ " + label
            else:
                name = label
            bookmark_section.add([
                name,
                "—" if bookmark.is_group
                else text_or_dash(bookmark.group_name),
                text_or_dash(bookmark.page_name),
                "; ".join(changes) or "без изменений",
                _bookmark_visuals(bookmark.hidden_visuals, visuals),
                _bookmark_visuals(bookmark.shown_visuals, visuals),
            ])
        sections.append(bookmark_section)

    # 10. Условное форматирование: группировка по листам ------------------
    format_section = Section("Условное форматирование",
                             ["Поле", "Элемент", "Правило", "Цвет"])
    formats_by_page: dict = {}
    for item in result.report.conditional_formats:
        formats_by_page.setdefault(item.page, []).append(item)
    for page_name, items in formats_by_page.items():
        block = format_section.add_block(
            title=f"Лист: {page_name}", note=f"Правил: {len(items)}")
        for item in items:
            # Поле ведёт к самому визуалу на макете листа: по названию
            # правила иначе не найти, к какому элементу оно применено.
            href = _conditional_anchor(result, item, mockup)
            value = _conditional_field_value(result, item)
            field_cell: Any = Link(value, href) if (href and value) else value
            block.add([
                field_cell if field_cell else EMPTY,
                text_or_dash(item.element),
                text_or_dash(item.rule),
                text_or_dash(item.color),
            ])
    sections.append(format_section)

    # 11. RLS/OLS ---------------------------------------------------------
    role_section = Section(
        "Безопасность (RLS/OLS)",
        ["Роль", "Разрешение модели", "Таблица", "Правило RLS",
         "Объектные ограничения"])
    for role in model.roles:
        if not role.table_permissions and not role.column_permissions:
            role_section.add([role.name, text_or_dash(role.model_permission),
                              EMPTY, EMPTY, EMPTY])
            continue
        for permission in role.table_permissions:
            role_section.add([
                role.name,
                text_or_dash(role.model_permission),
                text_or_dash(permission.table),
                _formula_links(result, permission.filter),
                "\n".join(role.column_permissions) if role.column_permissions else EMPTY,
            ])
        for restriction in role.column_permissions:
            role_section.add([
                role.name,
                text_or_dash(role.model_permission),
                EMPTY, EMPTY, restriction,
            ])
    sections.append(role_section)

    # 12. Линейдж ---------------------------------------------------------
    lineage_headers = ["Тип источника", "ID источника", "Имя источника",
                       "Тип приемника", "ID приемника", "Имя приемника",
                       "Тип связи", "Контекст"]
    lineage_section = Section("Линейдж", lineage_headers)
    for row in (graph.rows() if graph is not None else []):
        lineage_section.add(row)
    sections.append(lineage_section)

    focus_headers = ["ID фокуса", "Тип фокуса", "Имя фокуса"] + lineage_headers
    upstream_section = Section("Lineage_Upstream", focus_headers)
    downstream_section = Section("Lineage_Downstream", focus_headers)
    if graph is not None:
        # Как в эталонном документе: зависимости по каждому объекту модели.
        for node_id, node_type, _name in graph.focus_options():
            if node_type not in ICONS:
                continue
            for row in graph.rows(node_id, "up"):
                upstream_section.add(row)
            for row in graph.rows(node_id, "down"):
                downstream_section.add(row)
    sections.append(upstream_section)
    sections.append(downstream_section)

    # 13. Риски публикации и аудит модели --------------------------------
    sections.append(build_risks_section(result))
    sections.append(build_audit_section(result))

    # 14. Статистика ------------------------------------------------------
    statistics = Section("Статистика", ["Параметр", "Значение"])
    for row in result.statistics_rows():
        statistics.add(row)
    sections.append(statistics)

    sections.append(build_gaps_section(result))
    sections.append(build_unused_section(result))
    return sections


def build_risks_section(result: AnalysisResult) -> Section:
    """«Риски публикации»: секреты, токены, пути и PII в выражениях."""
    from .leaks import find_risks

    section = Section("Риски публикации",
                      ["Уровень", "Что найдено", "Объект", "Фрагмент",
                       "Описание"])
    risks = result.risks if result.risks is not None else find_risks(result)
    if not risks:
        section.add(["—", "Рисков не найдено", EMPTY, EMPTY, EMPTY])
        return section
    for risk in risks:
        label: Any = risk.object
        if risk.href:
            label = Link(risk.object, risk.href)
        section.add([risk.level, risk.rule, label, risk.fragment,
                     text_or_dash(risk.description)])
    return section


def build_audit_section(result: AnalysisResult) -> Section:
    """«Аудит модели»: рискованные и неполные решения."""
    from .audit import audit_model

    section = Section("Аудит модели",
                      ["Уровень", "Область", "Замечание", "Объект"])
    findings = audit_model(result)
    if not findings:
        section.add(["—", "—", "Замечаний нет", EMPTY])
        return section
    for finding in findings:
        label: Any = finding.object or EMPTY
        if finding.object and finding.href:
            label = Link(finding.object, finding.href)
        section.add([finding.level, finding.area, finding.message, label])
    return section


def build_gaps_section(result: AnalysisResult) -> Section:
    """«Что дополнить»: объекты модели без описания."""
    section = Section("Что дополнить", ["Объект", "Что дополнить"])
    groups = (
        ("Таблицы", [(table.name, f"#row-src-{table.table_id}")
                       for table in _visible_tables(result)
                       if not (table.description or "").strip()],
         "Описание таблицы"),
        ("Столбцы", [(f"{column.table}[{column.name}]",
                       f"#row-{column.column_id}")
                      for table in _visible_tables(result)
                      for column in table.columns
                      if not (column.description or "").strip()],
         "Описание столбца"),
        ("Меры", [(measure.name, f"#row-{measure.measure_id}")
                   for table in _visible_tables(result)
                   for measure in table.measures
                   if not (measure.description or "").strip()],
         "Описание меры"),
    )
    for title, items, what in groups:
        if not items:
            continue
        block = section.add_block(title=f"{title} · {len(items)}")
        for label, href in items:
            block.add([Link(label, href), what])
    if not section.blocks:
        section.add(["Все объекты модели описаны", EMPTY])
    return section


def _field_parameter_columns(model: Any) -> set:
    """Служебные столбцы параметра поля: ``Поля: Параметр``.

    Таблица-параметр поля (вычисляемая таблица с ``NAMEOF``) хранит рядом
    с подписью служебный столбец со ссылками на поля. В визуалах он не
    используется, но и неиспользуемым объектом модели не является.
    """
    result = set()
    for table in model.tables:
        if not table.is_calculated or "NAMEOF" not in (table.source_expression or "").upper():
            continue
        for column in table.columns:
            if column.name.casefold().startswith("поля:"):
                result.add((table.name, column.name))
    return result


def build_unused_section(result: AnalysisResult) -> Section:
    """«Неиспользуемые объекты»: нет рёбер — значит нигде не участвует."""
    section = Section("Неиспользуемые объекты",
                      ["Объект", "Тип", "Почему считается неиспользуемым"])
    graph = result.lineage
    if graph is None:
        section.add(["Граф зависимостей недоступен", EMPTY, EMPTY])
        return section

    used = set()
    for edge in graph.edges:
        used.add(edge.source_id)
        if edge.relation == RELATION_LINK:
            used.add(edge.target_id)

    model = result.model
    hidden_tables = {table.name for table in model.tables if table.is_hidden}
    helpers = _field_parameter_columns(model)
    columns = [(f"{column.table}[{column.name}]", column.column_id)
               for table in model.tables for column in table.columns
               if column.column_id not in used
               and column.table not in hidden_tables
               and (column.table, column.name) not in helpers]
    measures = [(measure.name, measure.measure_id)
                for table in model.tables for measure in table.measures
                if measure.measure_id not in used
                and measure.table not in hidden_tables]
    reason = ("Нет ссылок в формулах, визуалах и привязках оформления "
              "(включая текст фигуры и Style → Text)"
              if result.report.has_report_layer
              else "Нет ссылок в формулах (слой отчёта недоступен)")
    for title, items, kind in (("Столбцы", columns, "Столбец"),
                               ("Меры", measures, "Мера")):
        if not items:
            continue
        block = section.add_block(
            title=f"{title} · {len(items)}",
            note="Привязки мер и столбцов в тексте фигур и в блоке "
                 "Style → Text учитываются как использование;")
        for label, node_id in items:
            block.add([Link(label, f"#row-{node_id}"), kind, reason])
    if not section.blocks:
        section.add(["Все объекты модели используются", EMPTY, EMPTY])
    return section


def build_focus_sections(result: AnalysisResult, focus: str) -> List[Section]:
    """Разделы Lineage_Upstream/Downstream для выбранного фокуса."""
    graph = result.lineage
    headers = ["ID фокуса", "Тип фокуса", "Имя фокуса",
               "Тип источника", "ID источника", "Имя источника",
               "Тип приемника", "ID приемника", "Имя приемника",
               "Тип связи", "Контекст"]
    if graph is None:
        return [Section("Lineage_Upstream", headers, []),
                Section("Lineage_Downstream", headers, [])]
    node_id = graph.find_id(focus) or focus
    return [
        Section("Lineage_Upstream", headers,
                blocks=_rows_block(graph.rows(node_id, "up"))),
        Section("Lineage_Downstream", headers,
                blocks=_rows_block(graph.rows(node_id, "down"))),
    ]


def _rows_block(rows: Sequence[Sequence[Any]]) -> List[Block]:
    block = Block()
    for row in rows:
        block.add(row)
    return [block]


def build_contents(sections: Sequence[Section]) -> Section:
    """Раздел «Содержание отчета»: номер и имя раздела со ссылкой."""
    contents = Section("Содержание отчета", ["№ раздела", "Имя раздела"])
    block = contents.add_block()
    for index, section in enumerate(sections, start=1):
        title = (Link(section.name, f"#{section.anchor}")
                 if section.anchor else section.name)
        block.add([index, title])
    return contents


def build_document(result: AnalysisResult,
                   focus: str = "", mockup: str = "both") -> List[Section]:
    """Документ целиком: содержание + разделы (+ линедж по фокусу)."""
    base = build_sections(result, mockup=mockup)
    if focus:
        focus_sections = build_focus_sections(result, focus)
        by_name = {section.name: section for section in base}
        by_name["Lineage_Upstream"] = focus_sections[0]
        by_name["Lineage_Downstream"] = focus_sections[1]
    # Якоря разделов — по названию, а не по порядку: вставка раздела
    # в середину не ломает внешние ссылки на документ.
    for section in base:
        section.anchor = section_anchor(section.name)
    contents = build_contents(base)
    contents.anchor = section_anchor(contents.name)
    return [contents] + base
