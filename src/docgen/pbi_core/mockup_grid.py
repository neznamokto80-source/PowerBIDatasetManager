"""Макет листа отчёта: структурная сетка блоков.

Макет повторяет логику бумажного макета BO_API: полоса листа (зона), затем
блоки визуалов и строки их полей. Каждая строка помечена видом — от вида
зависит заливка в Excel и класс в HTML. Ячейка может нести ссылку: визуал
ведёт к блоку расположения, поле — к столбцу или мере документации.

Сетка заменяет раздел «Визуальные элементы»: раздел выводится только там,
где структуры листа в документе нет (режим макета без сетки).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from .fields import FIELD_KIND_LEGEND, field_cell, visual_extras
from .mockup_positional import page_visual_count
from .schema import (PageDoc, VisualDoc, field_anchor, grid_anchor,
                         is_service_table_name, mockup_box_id)

KIND_ZONE = "zone"
KIND_SECTION = "section"
KIND_HEADER = "header"
KIND_ROW = "row"
KIND_NOTE = "note"

GRID_HEADERS = ["№", "Тип / Роль", "Заголовок / Поле", "Расположение",
                 "Роли", "Слой", "Группа", "Примечание"]


@dataclass
class GridRow:
    """Строка макета."""

    kind: str
    cells: List[str] = field(default_factory=list)
    links: List[str] = field(default_factory=list)
    visual_id: str = ""
    anchor: str = ""
    # Колонки с полем, которого нет в модели: в HTML — предупреждающим цветом.
    missing: List[int] = field(default_factory=list)


def _visual_roles(visual: VisualDoc) -> str:
    roles = visual.roles
    return ", ".join(roles) if roles else "—"


def _field_link(item) -> str:
    """Ссылка поля визуала; у служебных автотаблиц дат строк нет."""
    if is_service_table_name(str(getattr(item, "table", "") or "")):
        return ""
    return field_anchor(item.field_id)


def _placement(page: PageDoc, visual: VisualDoc) -> str:
    """Координаты на листе (у вложенных в группу — абсолютные)."""
    x, y = page.absolute_geometry(visual)
    return f"x:{x:g} y:{y:g} w:{visual.width:g} h:{visual.height:g}"


def _filter_cell(item) -> str:
    """«Поле: условие» — без слоя и прочих свойств визуала."""
    condition = getattr(item, "condition", "") or item.expression
    target = getattr(item, "field_ref", "") or ""
    if target and condition:
        return f"{target}: {condition}"
    return condition or target


def _field_cell(item) -> str:
    """Поле так, как оно записано в модели: ``Таблица[Поле] · вид``.

    Полное имя нужно для полей-параметров и одноимённых столбцов: в
    ``Параметр[Параметр]`` видно и таблицу, и поле. Уровень иерархии и
    неявная агрегация выводятся своим видом (см. ``core.fields``).
    """
    return field_cell(item)


def _field_ref(item) -> str:
    """Поле визуала в записи ``Таблица[Поле]`` — ключ для УФ."""
    table = str(getattr(item, "table", "") or "").strip()
    name = str(getattr(item, "field", "") or "").strip()
    if table and name:
        return f"{table}[{name}]"
    return str(getattr(item, "query_ref", "") or name).strip()


def _format_text(item) -> str:
    """Короткая запись правила для примечания в структуре."""
    return f"{item.element}: {item.rule}" if item.element else item.rule


def _visual_note(visual: VisualDoc) -> str:
    """Особенности визуала: скрытость, сортировка, тултипы."""
    parts: List[str] = []
    if visual.hidden:
        parts.append("Скрыт")
    if visual.hidden_slicer:
        parts.append("Скрытый срез: на листе не виден, условие действует")
    if visual.sort_by:
        parts.append(f"Сортировка: {visual.sort_by}"
                     + (" (по убыванию)" if visual.sort_desc else ""))
    tooltips: List[str] = []
    for item in visual.fields:
        if (item.role or "").casefold() != "tooltips":
            continue
        name = item.display_name or item.field
        if name and name not in tooltips:
            tooltips.append(name)
    if tooltips:
        parts.append("Тултипы: " + "; ".join(tooltips))
    parts.extend(visual_extras(visual))
    return " · ".join(parts)


def visual_row_label(visual: VisualDoc, index: int) -> str:
    """Подпись элемента в структуре: «Название (тип · №)».

    Без названия остаются только тип и номер в скобках — так строка
    структуры и блок на расположении читаются одинаково.
    """
    if getattr(visual, "is_group", False):
        visual_type = "Группа"
    else:
        visual_type = (visual.visual_type or "Визуал").strip() or "Визуал"
    title = (visual.title or "").strip()
    if title:
        return f"{title} ({visual_type} · {index})"
    return f"({visual_type} · {index})"


def visual_link(page: PageDoc, visual: VisualDoc, index: int,
                positional: bool = True) -> str:
    """Куда ведёт строка структуры: на блок расположения или никуда.

    Без расположения и без раздела «Визуальные элементы» цели для ссылки
    нет: сама строка структуры и есть место визуала в документе.
    """
    if positional:
        return f"#{mockup_box_id(visual)}"
    return ""


def build_grid(page: PageDoc,
               positional: bool = True) -> List[GridRow]:
    """Структурная сетка листа: зона → визуалы → поля → фильтры."""
    rows: List[GridRow] = [
        GridRow(KIND_ZONE, [
            f"Лист: {page.name}",
            f"Размер: {page.size}",
            f"Визуалов: {page_visual_count(page)}",
            f"Видимость: {page.visibility}",
        ]),
        GridRow(KIND_HEADER, list(GRID_HEADERS)),
        # Легенда значков: ▦ и Σ стоят в колонке «Заголовок / Поле».
        GridRow(KIND_NOTE, ["", "Значки полей", FIELD_KIND_LEGEND, "", "",
                            "", "", ""]),
    ]

    # Фильтры листа — до визуалов: они действуют на все элементы листа.
    for page_filter in page.filters:
        rows.append(GridRow(KIND_NOTE, [
            "", "Фильтр листа", _filter_cell(page_filter), "", "", "", "",
            "",
        ]))

    index_by_id = {visual.visual_id: number
                   for number, visual in enumerate(page.visuals, start=1)}
    for index, visual in enumerate(page.visuals, start=1):
        # Правило УФ привязывается к полю из условия: одно правило может
        # относиться к мере, а первым в визуале стоять совсем другое поле.
        known = {_field_ref(item).casefold() for item in visual.fields}
        notes_by_field: Dict[str, List[str]] = {}
        unmatched: List[str] = []
        for fmt in visual.conditional_formats:
            key = str(getattr(fmt, "field", "") or "").casefold()
            if key and key in known:
                notes_by_field.setdefault(key, []).append(_format_text(fmt))
            else:
                unmatched.append(_format_text(fmt))
        visual_type = ("Группа" if getattr(visual, "is_group", False)
                       else (visual.visual_type or "—"))
        target = visual_link(page, visual, index, positional)
        rows.append(GridRow(
            KIND_SECTION,
            [
                str(index),
                visual_type,
                visual_row_label(visual, index),
                _placement(page, visual),
                _visual_roles(visual),
                str(visual.z),
                visual.group_name or "—",
                _visual_note(visual),
            ],
            links=[target, "", target, "", "", "", "", ""],
            visual_id=visual.visual_id,
            anchor=grid_anchor(page, visual, index),
        ))
        for field_index, item in enumerate(visual.fields):
            href = _field_link(item)
            # Поле без ссылки, не уровень и не агрегат — не найдено в модели.
            unresolved = (not href and not item.is_level
                          and not (item.aggregation or ""))
            # Комментарий стоит в строке того поля, к которому относится
            # правило; если поле не найдено среди полей визуала — у первого.
            parts = list(notes_by_field.get(_field_ref(item).casefold(), []))
            if field_index == 0:
                parts.extend(unmatched)
            note = ("Условное форматирование: " + "; ".join(parts)
                    if parts else "")
            rows.append(GridRow(
                KIND_ROW,
                [
                    "",
                    item.role,
                    _field_cell(item),
                    "",
                    "",
                    str(visual.z),
                    visual.group_name or "—",
                    note,
                ],
                links=["", "", href, "", "", "", "", ""],
                visual_id=visual.visual_id,
                missing=[2] if unresolved else [],
            ))
        for visual_filter in visual.filters:
            rows.append(GridRow(KIND_NOTE, [
                "", "Фильтр визуала", _filter_cell(visual_filter), "", "",
                str(visual.z), visual.group_name or "—", "",
            ]))
        if visual.is_group:
            members = page.children_of(visual.visual_id)
            if not members:
                rows.append(GridRow(
                    KIND_NOTE,
                    ["", "Группа", "Нет вложенных элементов", "", "",
                     str(visual.z), visual.title or "—", ""],
                    visual_id=visual.visual_id,
                ))
            for member in members:
                number = index_by_id.get(member.visual_id, 1)
                rows.append(GridRow(
                    KIND_ROW,
                    [
                        str(number),
                        "в группе",
                        visual_row_label(member, number),
                        _placement(page, member),
                        _visual_roles(member),
                        str(member.z),
                        visual.title or "—",
                        _visual_note(member),
                    ],
                    links=["", "",
                           visual_link(page, member, number, positional),
                           "", "", "", "", ""],
                    visual_id=member.visual_id,
                ))
    if not page.visuals:
        rows.append(GridRow(KIND_NOTE, ["", "На листе нет визуальных элементов"]))
    return rows


def grid_columns(rows: Sequence[GridRow]) -> int:
    """Максимальная ширина сетки."""
    return max((len(row.cells) for row in rows), default=0)
