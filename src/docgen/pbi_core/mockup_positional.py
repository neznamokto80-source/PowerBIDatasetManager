"""Позиционный макет листа: блоки пропорционально координатам Layout.

Второй режим макета показывает, как элементы расположены на листе. Помимо
позиции и размера (в процентах от листа) блок получает оформление из Layout:
фон, прозрачность, рамку, радиус, цвет и выравнивание заголовка. Содержимое
блока схематично повторяет визуал: карточка — крупное значение, диаграмма —
столбики/линию/пончик, таблица — шапку и строки, срез — список выбора.

Данные отчёта в ``.pbit`` не сохраняются, поэтому значения показываются
заглушкой «—»; задача макета — расположение, оформление и состав полей.

Контейнер-группа на макете не рисуется: вместо неё выводятся все вложенные
визуалы по слоям. Координаты детей в Layout локальны внутри группы, поэтому
перед расчётом процентов они суммируются по цепочке родителей.
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

from .schema import (
    DEFAULT_PALETTE,
    BookmarkDoc,
    PageDoc,
    VisualDoc,
    grid_anchor,
    mockup_box_id,
)

# Цветовые семейства визуалов: (заливка, рамка, подпись)
FAMILIES: Dict[str, tuple] = {
    "chart": ("#e8f1fd", "#9dc3e6", "Диаграмма"),
    "table": ("#fff8e1", "#d6b656", "Таблица"),
    "slicer": ("#eaf4e4", "#a9d08e", "Срез"),
    "kpi": ("#fdeee6", "#f4b183", "Карточка/KPI"),
    "text": ("#f2f2f2", "#bfbfbf", "Текст/фигура"),
    "filter": ("#e9edf8", "#8ea9db", "Фильтр"),
    "image": ("#efefef", "#b7b7b7", "Изображение"),
    "group": ("#f7f7fa", "#8b93a1", "Группа"),
    "other": ("#f4f5f7", "#c9ced6", "Визуал"),
}

CHART_TYPES = {
    "barchart", "columnchart", "clusteredbarchart", "clusteredcolumnchart",
    "stackedbarchart", "stackedcolumnchart", "hundredpercentstackedbarchart",
    "hundredpercentstackedcolumnchart", "linechart", "areachart", "piechart",
    "donutchart", "combochart", "scatterchart", "funnel", "waterfallchart",
    "ribbonchart", "treemap", "map", "filledmap", "shapemap", "azuremap",
    "gauge", "kpi", "card", "multirowcard", "cardvisual", "slicer",
    "lineclusteredcolumncombochart", "clusteredcolumncombochart",
    "linestackedcolumncombochart",
    "lineandstackedcolumnchart", "lineandclusteredcolumnchart",
    "stackedareachart", "hundredpercentstackedareachart", "dotplot",
    "decompositiontreevisual", "keyinfluencers", "keydriversvisual",
    "qna", "esrivisual",
}
# Комбинированные диаграммы: столбцы и линия поверх них.
COMBO_TYPES = {"combochart", "lineclusteredcolumncombochart",
               "clusteredcolumncombochart", "linestackedcolumncombochart",
               "lineandstackedcolumnchart", "lineandclusteredcolumnchart"}
TABLE_TYPES = {"tableex", "pivottable", "matrix", "table"}
SLICER_TYPES = {"slicer", "advancedslicer"}
TEXT_TYPES = {"textbox", "shape", "basicshape", "actionbutton", "button",
              "pagenavigator", "image", "picture", "text"}
FILTER_TYPES = {"filter", "filtercard"}
CARD_TYPES = {"kpi", "card", "multirowcard", "cardvisual"}

# Роли полей, которые попадают в шапку таблицы/матрицы.
TABLE_ROLES = {"rows", "row", "columns", "column", "values", "value",
               "rowheaders", "columnheaders"}


def visual_family(visual_type: str) -> str:
    """Семейство визуала по типу."""
    key = (visual_type or "").strip().lower()
    if key in TABLE_TYPES:
        return "table"
    if key in SLICER_TYPES:
        return "slicer"
    if key in TEXT_TYPES:
        return "image" if key in {"image", "picture"} else "text"
    if key in FILTER_TYPES:
        return "filter"
    if key in CHART_TYPES:
        return "kpi" if key in CARD_TYPES else "chart"
    return "other"


def family_label(family: str) -> str:
    return FAMILIES.get(family, FAMILIES["other"])[2]


def visual_label(visual: VisualDoc, index: int = 0) -> str:
    """Подпись блока: «Название (тип · №)», как в структуре листа."""
    if visual.is_group:
        visual_type = "Группа"
    else:
        visual_type = (visual.visual_type or "").strip() or "Визуал"
    title = (visual.title or "").strip()
    suffix = f"{visual_type} · {index}" if index else visual_type
    if title:
        return f"{title} ({suffix})"
    return f"({suffix})"


def visible_visuals(page: PageDoc) -> List[VisualDoc]:
    """Элементы, которые рисуются на макете.

    Скрытые (``isHidden`` или ``display.mode = hidden``) не рисуются: в
    структуре и документе они остаются с пометкой «Скрыт». Дети скрытой
    группы тоже не рисуются. Группа с детьми на макет не попадает — вместо
    неё рисуется каждый вложенный элемент. Группа без детей остаётся рамкой.
    """
    hidden = {visual.visual_id for visual in page.visuals if visual.hidden}
    parents = {visual.visual_id: visual.parent_group_id
               for visual in page.visuals}

    def hidden_chain(visual_id: str) -> bool:
        seen: set = set()
        current = visual_id
        while current and current not in seen:
            if current in hidden:
                return True
            seen.add(current)
            current = parents.get(current, "")
        return False

    result: List[VisualDoc] = []
    for visual in page.visuals:
        if hidden_chain(visual.visual_id):
            continue
        if visual.is_group and page.children_of(visual.visual_id):
            continue
        result.append(visual)
    return result


def page_visual_count(page: PageDoc) -> int:
    """Количество визуальных элементов на макете листа."""
    return len(visible_visuals(page))


@dataclass
class Box:
    """Блок макета в процентах от размеров листа."""

    left: float = 0.0
    top: float = 0.0
    width: float = 0.0
    height: float = 0.0
    label: str = ""
    family: str = "other"
    title: str = ""
    visual_id: str = ""
    anchor: str = ""
    box_id: str = ""
    z: int = 0
    number: int = 0
    visual_type: str = ""
    # Внутренний id контейнера (``config.name``) — им адресуются закладки.
    internal_id: str = ""
    hidden: bool = False
    # Оформление из Layout.
    background: str = ""
    background_alpha: float = 1.0
    border_color: str = ""
    border_show: bool = True
    radius: float = 0.0
    title_color: str = ""
    title_align: str = ""
    title_size: float = 0.0
    show_title: bool = True
    text: str = ""
    text_align: str = ""
    text_size: float = 0.0
    shape_fill: str = ""
    palette: List[str] = field(default_factory=list)
    # Содержимое схемы: (роль, подпись поля), выбранные элементы среза,
    # фильтры визуала.
    roles: List[Tuple[str, str]] = field(default_factory=list)
    items: List[str] = field(default_factory=list)
    # Закладки, переключающие видимость блока (бейдж «по закладке»).
    bookmarks: List[str] = field(default_factory=list)
    # Навигатор закладок/страниц: имена кнопок и оформление из Layout.
    navigator_items: List[str] = field(default_factory=list)
    navigator_kind: str = ""
    navigator_selected: str = ""
    nav_background: str = ""
    nav_background_alpha: float = 0.1
    nav_selected_background: str = ""
    nav_selected_alpha: float = 0.0
    nav_text_color: str = ""
    nav_selected_text_color: str = ""
    nav_font_size: float = 0.0
    nav_outline_color: str = ""
    nav_outline_alpha: float = 1.0
    nav_outline_show: bool = True
    # На листе есть фон: визуалы без своего фона его пропускают.
    page_background: bool = False
    filters: List[Tuple[str, str, str]] = field(default_factory=list)
    # Срез: режим, ориентация (плитки), диапазон дат и подписи плиток.
    slicer_mode: str = ""
    slicer_orientation: str = ""
    slicer_start: str = ""
    slicer_end: str = ""
    slicer_values: List[str] = field(default_factory=list)
    slicer_items: List[str] = field(default_factory=list)
    # Размер листа: шрифты заголовков масштабируются от него (cqw).
    page_width: float = 1920.0

    @property
    def fill(self) -> str:
        return self.background or FAMILIES.get(self.family,
                                               FAMILIES["other"])[0]

    @property
    def border(self) -> str:
        return self.border_color or FAMILIES.get(self.family,
                                                 FAMILIES["other"])[1]


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _visual_roles(visual: VisualDoc) -> List[Tuple[str, str]]:
    """Роли визуала: (роль, подпись поля) без повторов подписей."""
    roles: List[Tuple[str, str]] = []
    seen: set = set()
    for item in visual.fields:
        name = (item.display_name or item.field or item.query_ref or "").strip()
        if not name:
            continue
        key = (item.role.casefold(), name.casefold())
        if key in seen:
            continue
        seen.add(key)
        roles.append((item.role, name))
    return roles


def _span(page: PageDoc, visual: VisualDoc) -> tuple:
    """Положение визуала в процентах листа: лево, верх, ширина, высота."""
    page_width = page.width or 1280.0
    page_height = page.height or 720.0
    x, y = page.absolute_geometry(visual)
    return (_clamp(x / page_width * 100), _clamp(y / page_height * 100),
            _clamp(visual.width / page_width * 100),
            _clamp(visual.height / page_height * 100))


def page_boxes(page: PageDoc,
               include_hidden: bool = False) -> List[Box]:
    """Блоки листа в процентах: позиция, размер, подписи и оформление.

    Порядок блоков — по слою (``z``): сначала фоновые фигуры, затем
    карточки и тексты поверх них; так же они рисуются в HTML и Excel.
    ``include_hidden`` добавляет скрытые визуалы — они нужны только
    переключателю закладок в HTML и по умолчанию остаются невидимыми.
    """
    page_width = page.width or 1280.0
    boxes: List[Box] = []
    source = page.visuals if include_hidden else visible_visuals(page)
    ordered = sorted(
        (visual for visual in source
         if not (visual.is_group and page.children_of(visual.visual_id))),
        key=lambda item: (item.z, round(page.absolute_geometry(item)[1], 2),
                          round(page.absolute_geometry(item)[0], 2),
                          item.visual_id),
    )
    # Номер для якоря — позиция контейнера в листе (группы тоже считаются).
    index_by_id = {visual.visual_id: number
                   for number, visual in enumerate(page.visuals, start=1)}
    for visual in ordered:
        number = index_by_id.get(visual.visual_id, 1)
        left, top, width, height = _span(page, visual)
        # Минимальный размер, чтобы мелкие элементы оставались видны.
        width = max(width, 3.0)
        height = max(height, 2.5)
        if left + width > 100:
            width = max(100 - left, 3.0)
        if top + height > 100:
            height = max(100 - top, 2.5)
        family = ("group" if visual.is_group
                  else visual_family(visual.visual_type))
        roles = _visual_roles(visual)
        boxes.append(Box(
            left=round(left, 2),
            top=round(top, 2),
            width=round(width, 2),
            height=round(height, 2),
            label=visual_label(visual, number),
            family=family,
            title=(visual.title or "").strip(),
            visual_id=visual.visual_id,
            anchor=grid_anchor(page, visual, number),
            box_id=mockup_box_id(visual),
            z=visual.z,
            number=number,
            visual_type=(visual.visual_type or "").strip(),
            internal_id=visual.internal_id,
            hidden=visual.hidden,
            background=visual.background,
            background_alpha=visual.background_alpha,
            border_color=visual.border_color,
            border_show=visual.border_show,
            radius=visual.border_radius,
            title_color=visual.title_color,
            title_align=visual.title_align,
            title_size=visual.title_size,
            show_title=visual.show_title,
            text=visual.body_text,
            text_align=visual.body_align,
            text_size=visual.text_size,
            shape_fill=visual.fill_color or visual.outline_color,
            palette=list(visual.palette) or list(page.data_colors),
            page_background=bool(page.background or page.background_image),
            roles=roles,
            items=list(visual.active_items),
            bookmarks=list(visual.bookmarks),
            navigator_items=list(visual.navigator_items),
            navigator_kind=visual.navigator_kind,
            navigator_selected=visual.navigator_selected,
            nav_background=visual.nav_background,
            nav_background_alpha=visual.nav_background_alpha,
            nav_selected_background=visual.nav_selected_background,
            nav_selected_alpha=visual.nav_selected_alpha,
            nav_text_color=visual.nav_text_color,
            nav_selected_text_color=visual.nav_selected_text_color,
            nav_font_size=visual.nav_font_size,
            nav_outline_color=visual.nav_outline_color,
            nav_outline_alpha=visual.nav_outline_alpha,
            nav_outline_show=visual.nav_outline_show,
            filters=[(item.entity, item.property_name, item.condition)
                     for item in visual.filters[:4]],
            slicer_mode=(visual.slicer_mode or visual.selection_mode),
            slicer_orientation=visual.slicer_orientation,
            slicer_start=visual.slicer_start,
            slicer_end=visual.slicer_end,
            slicer_values=list(visual.slicer_values),
            slicer_items=list(visual.slicer_items),
            page_width=page_width,
        ))
    return boxes


# --- HTML -----------------------------------------------------------------

def _escape(text: object) -> str:
    return html.escape(str(text or ""), quote=True)


def _rgb(color: str) -> Tuple[int, int, int]:
    value = str(color or "").strip().lstrip("#")
    if len(value) == 3:
        value = "".join(char * 2 for char in value)
    if len(value) != 6:
        return (255, 255, 255)
    try:
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    except ValueError:
        return (255, 255, 255)


def _rgba(color: str, alpha: float = 1.0) -> str:
    red, green, blue = _rgb(color)
    share = max(0.0, min(1.0, alpha))
    return f"rgba({red},{green},{blue},{share:g})"


def _palette(box: Box) -> List[str]:
    return box.palette or list(DEFAULT_PALETTE)


def _field_names(box: Box, roles: Sequence[str] = ()) -> List[str]:
    names = [name for role, name in box.roles
             if not roles or role.casefold() in roles]
    return names or [name for _, name in box.roles]


def _title_html(box: Box) -> str:
    if not box.show_title or not box.title:
        return ""
    styles = []
    if box.title_color:
        styles.append(f"color:{box.title_color}")
    if box.title_size:
        # Размер в Layout задан для листа (1920 px): при уменьшении макета
        # он должен уменьшаться вместе с ним, иначе заголовок наезжает
        # на содержимое блока.
        share = box.title_size / max(box.page_width, 1.0) * 100
        styles.append(f"font-size:clamp(9px,{share:.3f}cqw,16px)")
    if box.title_align:
        align = {"left": "left", "center": "center", "right": "right",
                 "middle": "center"}.get(box.title_align.casefold(), "left")
        styles.append(f"text-align:{align}")
    style = f' style="{";".join(styles)}"' if styles else ""
    return f'<div class="mockup-title"{style}>{_escape(box.title)}</div>'


# Роли полей, по которым видно, что диаграмма разбита легендой или осью.
SERIES_ROLES = {"series", "legend"}
CATEGORY_ROLES = {"category", "axis", "group", "rows", "columns"}


def _role_names(box: Box, roles: set) -> List[str]:
    """Подписи полей визуала в указанных ролях."""
    return [name for role, name in box.roles
            if (role or "").casefold() in roles]


def _split_bar(box: Box, shares: Sequence[int], vertical: bool = False) -> str:
    """Одна полоса, разбитая на доли.

    В 100%-ном столбике с легендой и без оси категорий данные — один
    столбик из сегментов, а не несколько отдельных полос.
    """
    colors = _palette(box)
    cells = "".join(
        f'<span style="flex:{share};'
        f'background:{colors[index % len(colors)]}"></span>'
        for index, share in enumerate(shares))
    css = "mockup-bar-stack" if vertical else "mockup-hbar-stack"
    return f'<div class="{css}">{cells}</div>'


def _bars(box: Box) -> str:
    kind = box.visual_type.casefold()
    colors = _palette(box)
    horizontal = kind in {"barchart", "clusteredbarchart", "stackedbarchart",
                          "hundredpercentstackedbarchart"}
    stacked = kind in {"stackedbarchart", "hundredpercentstackedbarchart",
                       "stackedcolumnchart", "hundredpercentstackedcolumnchart"}
    series = _role_names(box, SERIES_ROLES)
    category = _role_names(box, CATEGORY_ROLES)
    if stacked and series and not category:
        shares = ([29, 14, 13, 44] if kind.startswith("hundredpercent")
                  else [46, 26, 18, 10])
        return _split_bar(box, shares, vertical=not horizontal)
    if horizontal:
        heights = [62, 88, 45, 70, 34]
        rows = []
        for index, value in enumerate(heights):
            color = colors[index % len(colors)]
            rows.append(f'<div class="mockup-hbar" style="width:{value}%;'
                        f'background:{color}"></div>')
        return '<div class="mockup-hbars">' + "".join(rows) + "</div>"
    heights = [55, 78, 64, 92, 40, 68]
    rows = []
    for index, value in enumerate(heights):
        color = colors[index % len(colors)]
        rows.append(f'<div class="mockup-bar" style="height:{value}%;'
                    f'background:{color}"></div>')
    return '<div class="mockup-bars">' + "".join(rows) + "</div>"


def _waterfall(box: Box) -> str:
    """Каскадная диаграмма: рост и падение на плавающем основании.

    Рост и падение — разные цвета; последний столбец — итог от нуля,
    как в Power BI (без данных в шаблоне значения схематичны).
    """
    colors = _palette(box)
    up = colors[0]
    down = colors[2 % len(colors)]
    total = colors[1 % len(colors)]
    # (низ, высота, цвет): шаги поднимаются и опускаются от предыдущего.
    steps = [(0, 62, up), (62, 18, up), (80, 12, up), (92, 9, up),
             (78, 14, down), (72, 6, down)]
    columns = "".join(
        '<span class="mockup-wf-column">'
        f'<span class="mockup-wf-bar" style="bottom:{bottom}%;'
        f'height:{size}%;background:{color}"></span></span>'
        for bottom, size, color in steps)
    columns += ('<span class="mockup-wf-column">'
                f'<span class="mockup-wf-bar mockup-wf-total" '
                f'style="bottom:0;height:72%;background:{total}"></span>'
                "</span>")
    return f'<div class="mockup-waterfall">{columns}</div>'


def _line(box: Box) -> str:
    color = _palette(box)[0]
    points = "0,34 16,26 32,29 48,18 64,22 80,12 100,16"
    area = f"0,44 {points} 100,44"
    return ('<svg class="mockup-svg" viewBox="0 0 100 44" '
            'preserveAspectRatio="none">'
            f'<polygon points="{area}" fill="{_rgba(color, 0.18)}"/>'
            f'<polyline points="{points}" fill="none" stroke="{color}" '
            'stroke-width="2" vector-effect="non-scaling-stroke"/></svg>')


def _combo(box: Box) -> str:
    """Комбинированная диаграмма: столбцы и линия поверх них."""
    return ('<div class="mockup-combo">'
            f'{_bars(box)}'
            f'<div class="mockup-combo-line">{_line(box)}</div>'
            "</div>")


def _donut(box: Box) -> str:
    colors = _palette(box)
    pieces = [42, 24, 19, 15]
    stops = []
    start = 0.0
    for index, share in enumerate(pieces):
        end = start + share
        stops.append(f"{colors[index % len(colors)]} {start}% {end}%")
        start = end
    kind = "donut" if box.visual_type.casefold() == "donutchart" else "pie"
    hole = ('<span class="mockup-donut-hole"></span>' if kind == "donut"
            else "")
    return (f'<div class="mockup-donut" style="background:conic-gradient('
            f'{",".join(stops)})">{hole}</div>')


def _treemap_rects(values: Sequence[float], left: float = 0.0,
                   top: float = 0.0, width: float = 100.0,
                   height: float = 100.0
                   ) -> List[Tuple[float, float, float, float]]:
    """Блоки treemap: прямоугольник делится на две группы по площади.

    Раньше доли укладывались в ряд, и treemap выглядел полосами. Здесь
    каждая группа получает свою часть прямоугольника по длинной стороне,
    поэтому получается мозаика из блоков, как в отчёте.
    """
    if not values:
        return []
    if len(values) == 1:
        return [(left, top, width, height)]
    total = float(sum(values)) or 1.0
    half = total / 2.0
    accumulated = 0.0
    split = 1
    for index, value in enumerate(values[:-1], start=1):
        accumulated += value
        split = index
        if accumulated >= half:
            break
    head, tail = values[:split], values[split:]
    share = float(sum(head)) / total
    if width >= height:
        head_width = width * share
        return (_treemap_rects(head, left, top, head_width, height)
                + _treemap_rects(tail, left + head_width, top,
                                 width - head_width, height))
    head_height = height * share
    return (_treemap_rects(head, left, top, width, head_height)
            + _treemap_rects(tail, left, top + head_height,
                             width, height - head_height))


def _treemap(box: Box) -> str:
    colors = _palette(box)
    shares = [46, 22, 14, 10, 8]
    cells = "".join(
        f'<span style="left:{left:.2f}%;top:{top:.2f}%;'
        f'width:{width:.2f}%;height:{height:.2f}%;'
        f'background:{colors[index % len(colors)]}"></span>'
        for index, (left, top, width, height)
        in enumerate(_treemap_rects(shares)))
    return '<div class="mockup-treemap">' + cells + "</div>"


def _gauge(box: Box) -> str:
    color = _palette(box)[0]
    return ('<svg class="mockup-svg" viewBox="0 0 100 50">'
            f'<path d="M8,46 A42,42 0 0 1 92,46" fill="none" '
            'stroke="#e3e8ef" stroke-width="9"/>'
            f'<path d="M8,46 A42,42 0 0 1 72,20" fill="none" '
            f'stroke="{color}" stroke-width="9"/>'
            '<text x="50" y="40" text-anchor="middle" font-size="12" '
            'fill="#1f2430">—</text></svg>')


def _scatter(box: Box) -> str:
    color = _palette(box)[0]
    dots = [(14, 30), (24, 22), (35, 26), (44, 14), (55, 20), (66, 12),
            (74, 18), (84, 8)]
    circles = "".join(
        f'<circle cx="{x}" cy="{y}" r="2.4" fill="{_rgba(color, 0.75)}"/>'
        for x, y in dots)
    return ('<svg class="mockup-svg" viewBox="0 0 100 44" '
            f'preserveAspectRatio="none">{circles}</svg>')


def _map(box: Box) -> str:
    colors = _palette(box)
    blocks = "".join(
        f'<span style="left:{left}%;top:{top}%;width:{width}%;'
        f'height:{height}%;background:{_rgba(colors[index % len(colors)], 0.6)}">'
        "</span>"
        for index, (left, top, width, height) in enumerate(
            [(4, 8, 38, 44), (46, 14, 26, 30), (74, 6, 20, 24),
             (50, 50, 18, 26), (72, 60, 22, 20)]))
    return f'<div class="mockup-map">{blocks}</div>'


def _chart_body(box: Box) -> str:
    kind = box.visual_type.casefold()
    if kind in {"piechart", "donutchart"}:
        body = _donut(box)
    elif kind in COMBO_TYPES:
        body = _combo(box)
    elif kind in {"linechart", "areachart", "ribbonchart",
                  "stackedareachart", "hundredpercentstackedareachart"}:
        body = _line(box)
    elif kind == "treemap":
        body = _treemap(box)
    elif kind in {"gauge", "kpi"}:
        body = _gauge(box)
    elif kind in {"scatterchart"}:
        body = _scatter(box)
    elif kind in {"map", "filledmap", "shapemap", "azuremap",
                  "esrivisual"}:
        body = _map(box)
    elif kind == "waterfallchart":
        body = _waterfall(box)
    elif kind == "funnel":
        body = _bars(box)
    else:
        body = _bars(box)
    axis = _field_names(box)[:4]
    axis_html = (f'<div class="mockup-axis">{_escape(" · ".join(axis))}</div>'
                 if axis and box.height > 9 else "")
    return f'<div class="mockup-chart">{body}</div>{axis_html}'


def _kpi_body(box: Box) -> str:
    names = _field_names(box)
    if not names:
        return '<div class="mockup-kpi"><span class="mockup-kpi-value">—</span></div>'
    if box.visual_type.casefold() in {"multirowcard", "cardvisual",
                                      "card"} or len(names) > 1:
        rows = "".join(
            f'<div class="mockup-kpi-row"><span>{_escape(name)}</span>'
            '<b>—</b></div>' for name in names[:5])
        return f'<div class="mockup-kpi-list">{rows}</div>'
    return ('<div class="mockup-kpi">'
            '<span class="mockup-kpi-value">—</span>'
            f'<span class="mockup-kpi-label">{_escape(names[0])}</span></div>')


def _table_body(box: Box) -> str:
    names = _field_names(box, TABLE_ROLES) or _field_names(box)
    names = names[:5]
    if not names:
        return '<div class="mockup-table-empty">Таблица</div>'
    head = "".join(f"<th>{_escape(name)}</th>" for name in names)
    rows = "".join(
        "<tr>" + "".join('<td><span class="mockup-cell-dash">—</span></td>'
                         for _ in names) + "</tr>"
        for _ in range(3))
    return (f'<table class="mockup-mini-table"><thead><tr>{head}</tr></thead>'
            f"<tbody>{rows}</tbody></table>")


def _slicer_body(box: Box) -> str:
    mode = (box.slicer_mode or "").casefold()
    if mode in {"between", "range"} or box.slicer_start or box.slicer_end:
        start = box.slicer_start or "…"
        end = box.slicer_end or "…"
        return ('<div class="mockup-slicer mockup-slicer-range">'
                f'<span class="mockup-slicer-date">{_escape(start)}</span>'
                '<span class="mockup-slicer-sep">—</span>'
                f'<span class="mockup-slicer-date">{_escape(end)}</span>'
                "</div>")
    if mode in {"relative", "relativedate"}:
        conditions = []
        for entity, prop, condition in box.filters[:2]:
            reference = f"{entity}[{prop}]" if entity else prop
            text = f"{reference}: {condition}".strip(": ")
            if text:
                conditions.append(text)
        text = " · ".join(conditions) or "Относительная дата"
        return ('<div class="mockup-slicer mockup-slicer-range">'
                f'<span class="mockup-slicer-date">{_escape(text)}</span>'
                "</div>")
    if mode == "dropdown":
        value = (box.slicer_values or box.items or ["Все"])[0]
        return ('<div class="mockup-slicer mockup-slicer-range">'
                f'<span class="mockup-slicer-date">{_escape(value)} ▾</span>'
                "</div>")
    if box.slicer_orientation == "horizontal":
        labels = (box.slicer_items or box.slicer_values
                  or [item for item in box.items if item] or ["Все"])
        labels = sorted(dict.fromkeys(labels), key=str.casefold)
        active = {value.casefold() for value in box.slicer_values}
        tiles = "".join(
            f'<span class="mockup-slicer-tile'
            f'{" is-on" if label.casefold() in active else ""}">'
            f"{_escape(label)}</span>"
            for label in labels[:12])
        return ('<div class="mockup-slicer mockup-slicer-tiles">'
                f"{tiles}</div>")
    selected = [item for item in box.items if item][:5]
    values = selected or ["Все"]
    rows = []
    for index, value in enumerate(values):
        checked = " mockup-slicer-check-on" if index < len(selected) else ""
        rows.append('<div class="mockup-slicer-item">'
                    f'<span class="mockup-slicer-check{checked}"></span>'
                    f"{_escape(value)}</div>")
    field_name = _field_names(box)[:1]
    head = (f'<div class="mockup-slicer-head">{_escape(field_name[0])}</div>'
            if field_name else "")
    return f'<div class="mockup-slicer">{head}{"".join(rows)}</div>'


def _filter_body(box: Box) -> str:
    rows = []
    for entity, prop, condition in box.filters:
        field = f"{entity}[{prop}]" if entity else prop
        rows.append('<div class="mockup-slicer-item">'
                    f'<b>{_escape(field)}</b>'
                    f'<span>{_escape(condition or "…")}</span></div>')
    if not rows:
        rows = ['<div class="mockup-slicer-item">Все значения</div>']
    return f'<div class="mockup-slicer">{"".join(rows)}</div>'


def _text_body(box: Box) -> str:
    if not box.text:
        return ""
    text = _escape(box.text).replace("\n", "<br>")
    styles = []
    if box.shape_fill.startswith("#"):
        styles.append(f"color:{box.shape_fill}")
    if box.text_size:
        share = box.text_size / max(box.page_width, 1.0) * 100
        styles.append(f"font-size:clamp(9px,{share:.3f}cqw,26px)")
    if box.text_align in {"left", "center", "right", "justify"}:
        styles.append(f"text-align:{box.text_align}")
    style_attr = ";".join(styles)
    style = f' style="{style_attr}"' if styles else ""
    return f'<div class="mockup-text"{style}>{text}</div>'


def _navigator_body(box: Box) -> str:
    """Кнопки навигатора закладок/страниц с именами из файлов.

    Фон, цвет текста и прозрачность берутся из селекторов ``default`` и
    ``selected`` оформления навигатора; если настроек нет — остаются
    нейтральные значения, чтобы кнопки были читаемы.
    """
    if not box.navigator_items:
        return _button_body(box)
    background = _rgba(box.nav_background or "#605e5c",
                       box.nav_background_alpha)
    selected_background = _rgba(
        box.nav_selected_background or (box.nav_background or "#118dff"),
        box.nav_selected_alpha)
    text_color = box.nav_text_color or "#252423"
    selected_text = box.nav_selected_text_color or text_color
    outline = (f"1px solid {_rgba(box.nav_outline_color, box.nav_outline_alpha)}"
               if box.nav_outline_show and box.nav_outline_color else "none")
    size = box.nav_font_size or 12.0
    buttons = []
    for name in box.navigator_items:
        active = name == box.navigator_selected
        buttons.append(
            '<span class="mockup-nav-button'
            f'{" is-active" if active else ""}" '
            f'style="background:{selected_background if active else background};'
            f'color:{selected_text if active else text_color};'
            f'border:{outline};font-size:{size:g}px">{_escape(name)}</span>')
    kind = (box.navigator_kind or "navigator").casefold()
    return (f'<div class="mockup-nav mockup-nav-{_escape(kind)}">'
            f'{"".join(buttons)}</div>')


def _button_body(box: Box) -> str:
    """Кнопка действия или навигатор: подпись, иначе стрелка."""
    label = (box.text or "").strip()
    return ('<div class="mockup-button">'
            f"{_escape(label) if label else '→'}</div>")


def _placeholder_body(box: Box) -> str:
    """Заглушка для визуала без собственной схемы отрисовки."""
    return '<div class="mockup-placeholder">▧</div>'


def _body_html(box: Box) -> str:
    kind = (box.visual_type or "").casefold()
    if kind in {"bookmarknavigator", "pagenavigator"}:
        body = _navigator_body(box)
    elif kind in {"actionbutton", "button"}:
        body = _button_body(box)
    elif box.family == "text":
        body = _text_body(box)
    elif box.family == "kpi":
        body = _kpi_body(box)
    elif box.family == "table":
        body = _table_body(box)
    elif box.family == "slicer":
        body = _slicer_body(box)
    elif box.family == "chart":
        body = _chart_body(box)
    elif box.family == "filter":
        body = _filter_body(box)
    elif box.family == "image":
        body = '<div class="mockup-image">🖼</div>'
    else:
        body = _placeholder_body(box)
    return f'<div class="mockup-body">{body}</div>' if body else ""


def _bookmark_badge(box: Box) -> str:
    """Бейдж «по закладке»: визуалом управляет закладка отчёта."""
    if not box.bookmarks:
        return ""
    names = ", ".join(dict.fromkeys(box.bookmarks))
    return (f'<span class="mockup-bookmark-badge" '
            f'title="Закладки: {_escape(names)}">по закладке</span>')


def _render_box(box: Box, grid: bool) -> str:
    tooltip = f' title="{_escape(box.title or box.label)}"'
    target = f' href="#{_escape(box.anchor)}"' if box.anchor and grid else ""
    tag = "a" if target else "div"
    styles = [f"left:{box.left}%", f"top:{box.top}%",
              f"width:{box.width}%", f"height:{box.height}%",
              f"z-index:{box.z}"]
    # Фон визуала: из Layout, иначе белый непрозрачный — как в Power BI
    # по умолчанию. Прозрачными остаются только текст, фигура и группа.
    if box.background:
        background = _rgba(box.background, box.background_alpha)
    elif box.family in {"text", "image", "group"} or box.page_background:
        # Фон листа (цвет или картинка темы) должен просвечивать через
        # визуалы — так же, как в Power BI.
        background = "transparent"
    else:
        background = "rgba(255,255,255,1)"
    styles.append(f"background:{background}")
    if box.border_show and box.border_color:
        styles.append(f"border-color:{box.border_color}")
    if box.radius:
        styles.append(f"border-radius:{box.radius:g}px")
    classes = "mockup-box"
    if background == "transparent":
        classes += " mockup-ghost"
    if box.hidden:
        classes += " mockup-off"
    kind = box.visual_type or family_label(box.family)
    bookmark = (f' data-bookmark="{_escape(box.internal_id)}"'
                if box.internal_id else "")
    base_hidden = ' data-base-hidden="1"' if box.hidden else ""
    return (
        f'<{tag} class="{classes}" id="{_escape(box.box_id)}"{target} '
        f'data-family="{_escape(box.family)}" data-z="{box.z}"'
        f'{bookmark}{base_hidden} '
        f'style="{";".join(styles)}"{tooltip}>'
        f"{_title_html(box)}{_body_html(box)}{_bookmark_badge(box)}"
        f'<span class="mockup-box-type">{_escape(kind)} · {box.number}</span>'
        '<span class="mockup-raise" role="button" tabindex="0" '
        'title="На передний план" aria-label="На передний план">⤒</span>'
        '<span class="mockup-back" role="button" tabindex="0" '
        'title="На задний план" aria-label="На задний план">⤓</span>'
        f"</{tag}>"
    )


def _group_descendants(page: PageDoc, visual_id: str) -> List[str]:
    """ID всех вложенных визуалов группы."""
    result: List[str] = []
    for child in page.children_of(visual_id):
        if child.internal_id:
            result.append(child.internal_id)
        result.extend(_group_descendants(page, child.visual_id))
    return result


def _apply_alternative_groups(page: PageDoc, bookmark: BookmarkDoc,
                              states: List[dict]) -> None:
    """Связать состояния группы с альтернативными группами листа.

    В ``all/closed`` сами закладки меняют только фильтры, а на листе есть
    две наложенные группы ``All`` и ``Closed`` с графиками и таблицами.
    Если закладка ссылается на несколько групп, показываем группу по
    порядку слоя: первое состояние — первую, второе — вторую.
    """
    targets = set(bookmark.targets)
    groups = sorted(
        (visual for visual in page.visuals
         if visual.is_group and visual.internal_id in targets),
        key=lambda visual: (visual.z, visual.y, visual.x, visual.visual_id),
    )
    if len(groups) < 2 or len(groups) != len(states):
        return
    descendants = [_group_descendants(page, group.visual_id)
                   for group in groups]
    for index, state in enumerate(states):
        for group_index, ids in enumerate(descendants):
            target = "s" if group_index == index else "h"
            for visual_id in ids:
                if visual_id not in state[target]:
                    state[target].append(visual_id)


def _bookmark_state_index(page: PageDoc, states: List[dict]) -> int:
    """Индекс состояния группы, совпадающего с исходной видимостью.

    Нужен, чтобы первое нажатие сразу переключало на другое состояние, а
    не применяло уже показанное (иначе группа «срабатывает» со второго
    клика).
    """
    base_hidden = {visual.internal_id for visual in page.visuals
                   if visual.hidden}
    for index, state in enumerate(states):
        changed = (any(visual_id not in base_hidden
                       for visual_id in state.get("h", []))
                   or any(visual_id in base_hidden
                          for visual_id in state.get("s", [])))
        if not changed:
            return index
    return -1


def _bookmark_chips(page: PageDoc) -> str:
    """Переключатель закладок под листом: клик меняет видимость блоков.

    Состояние отчёта хранится в ``data-base-hidden`` блоков; закладка
    добавляет свои ``data-hidden``/``data-shown``, поэтому переключение
    между закладками не накапливает прошлые изменения. Группа хранит
    несколько состояний и переключает их по кругу.
    """
    if not page.bookmarks:
        return ""
    chips: List[str] = []
    for bookmark in page.bookmark_controls:
        if bookmark.is_group:
            states = [
                {
                    "h": list(state.hidden_visuals),
                    "s": list(state.shown_visuals),
                    "x": bool(state.suppress_display
                              and not state.hidden_visuals
                              and not state.shown_visuals),
                }
                for state in bookmark.leaf_bookmarks
            ]
            _apply_alternative_groups(page, bookmark, states)
            start = _bookmark_state_index(page, states)
            names = " / ".join(state.display_name
                               for state in bookmark.leaf_bookmarks)
            title = f"Группа закладок: {names}. Нажмите, чтобы переключить"
            # На кнопке — только имя родительской группы.
            label = bookmark.display_name or bookmark.name
            targets: List[str] = []
            for value in bookmark.targets:
                if value and value not in targets:
                    targets.append(value)
            for state in states:
                for value in state["h"] + state["s"]:
                    if value not in targets:
                        targets.append(value)
            chips.append(
                f'<button type="button" class="mockup-bookmark" '
                f'data-states="{_escape(json.dumps(states, ensure_ascii=False))}" '
                f'data-cycle="{start}" data-start="{start}" '
                f'data-targets="{_escape(" ".join(targets))}" '
                f'title="{_escape(title)}">{_escape(label)}</button>')
            continue
        details: List[str] = []
        if bookmark.hidden_visuals:
            details.append(
                f"скрывает визуалов: {len(bookmark.hidden_visuals)}")
        if bookmark.shown_visuals:
            details.append(
                f"показывает визуалов: {len(bookmark.shown_visuals)}")
        if bookmark.filter_count:
            details.append(f"фильтров: {bookmark.filter_count}")
        if bookmark.changes_page:
            details.append(f"лист: {bookmark.page_name or '—'}")
        title = "; ".join(details) or "без изменений"
        suppress = (' data-suppress="1"'
                    if bookmark.suppress_display
                    and not bookmark.hidden_visuals
                    and not bookmark.shown_visuals else "")
        targets: List[str] = []
        for value in (bookmark.targets + bookmark.hidden_visuals
                      + bookmark.shown_visuals):
            if value and value not in targets:
                targets.append(value)
        chips.append(
            f'<button type="button" class="mockup-bookmark" '
            f'data-hidden="{_escape(" ".join(bookmark.hidden_visuals))}" '
            f'data-shown="{_escape(" ".join(bookmark.shown_visuals))}" '
            f'data-targets="{_escape(" ".join(targets))}"'
            f"{suppress} title=\"{_escape(title)}\">"
            f"{_escape(bookmark.display_name or bookmark.name)}</button>")
    chips.append('<button type="button" class="mockup-bookmark '
                 'mockup-bookmark-reset" data-reset="1" '
                 'title="Вернуть исходную видимость">Исходно</button>')
    return ('<div class="mockup-bookmarks">'
            '<span class="mockup-bookmarks-label">Закладки:</span>'
            f'{"".join(chips)}</div>')


def _group_anchor(page: PageDoc, visual: VisualDoc) -> str:
    """Невидимый якорь группы в её координатах на листе."""
    left, top, width, height = _span(page, visual)
    return (
        f'<span class="mockup-anchor" id="{_escape(mockup_box_id(visual))}" '
        f'style="left:{left:.2f}%;top:{top:.2f}%;'
        f'width:{width:.2f}%;height:{height:.2f}%"></span>')


def _canvas_background(page: PageDoc) -> str:
    """CSS фона листа: цвет и картинка темы с её масштабом."""
    styles: List[str] = []
    if page.background:
        styles.append("background:"
                      f"{_rgba(page.background, page.background_alpha)}")
    if not page.background_image:
        return ";".join(styles)
    # Одинарные кавычки: весь style записан в атрибут с двойными, иначе
    # data: URL обрывает атрибут и background-image не применяется.
    image = page.background_image.replace("'", "%27")
    alpha = max(0.0, min(1.0, page.background_image_alpha))
    layers: List[str] = []
    if alpha < 1:
        layers.append("linear-gradient("
                      f"{_rgba(page.background or '#ffffff', 1 - alpha)},"
                      f"{_rgba(page.background or '#ffffff', 1 - alpha)})")
    layers.append(f"url('{image}')")
    scaling = (page.background_image_scaling or "").casefold()
    size = {"fit": "contain", "fill": "cover",
            "stretch": "100% 100%", "tile": "auto"}.get(scaling, "contain")
    repeat = "repeat" if scaling == "tile" else "no-repeat"
    styles.append(f"background-image:{','.join(layers)}")
    styles.append(f"background-size:{size}")
    styles.append(f"background-repeat:{repeat}")
    styles.append("background-position:center")
    return ";".join(styles)


def render_html(page: PageDoc, grid: bool = True) -> str:
    """HTML-контейнер позиционного макета листа.

    ``grid`` — есть ли в документе структура листа: без неё ссылки с блоков
    на структуру вели бы в пустоту.
    """
    boxes = page_boxes(page, include_hidden=True)
    if not boxes:
        return '<p class="mockup-note">На листе нет визуальных элементов.</p>'
    canvas_style = (f"aspect-ratio:{page.width or 1280:g} / "
                    f"{page.height or 720:g}")
    background = _canvas_background(page)
    if background:
        canvas_style += f";{background}"
    parts: List[str] = [
        f'<div class="mockup-page" data-page="{_escape(page.page_id)}">',
        f'<div class="mockup-canvas" style="{canvas_style}">',
    ]
    for box in boxes:
        parts.append(_render_box(box, grid))
    # Группа рисуется детьми, но ссылки из документа ведут на неё: без
    # невидимого якоря такие переходы были бы битыми.
    for visual in page.visuals:
        if visual.is_group and page.children_of(visual.visual_id):
            parts.append(_group_anchor(page, visual))
    parts.append("</div>")
    parts.append(_bookmark_chips(page))
    note = ("Блоки стоят по координатам листа "
            f"({page.size}); фон, рамки и заголовки — из настроек визуалов. "
            "Содержимое схематично: данные отчёта в шаблоне не сохраняются. "
            + ("Клик по блоку ведёт к строке в структуре листа. "
               if grid else "")
            + "Кнопка ⤒ поднимает блок на передний план, ⤓ — отправляет "
              "на задний.")
    parts.append(f'<p class="mockup-note">{_escape(note)}</p>')
    parts.append("</div>")
    return "".join(parts)


def excel_block(box: Box) -> tuple:
    """Блок на «холсте» Excel: строка, колонка, высота, ширина."""
    columns = 40
    rows = 26
    column = 1 + int(box.left / 100 * columns)
    row = 1 + int(box.top / 100 * rows)
    width = max(2, int(box.width / 100 * columns))
    height = max(1, int(box.height / 100 * rows))
    if column + width - 1 > columns:
        width = columns - column + 1
    if row + height - 1 > rows:
        height = rows - row + 1
    return row, column, height, width


def render_excel_blocks(page: PageDoc) -> List[tuple]:
    """Блоки для Excel: (строка, колонка, строк, колонок, подпись, цвет, ID)."""
    blocks: List[tuple] = []
    for box in page_boxes(page):
        row, column, height, width = excel_block(box)
        blocks.append((row, column, height, width, box.label, box.fill,
                       box.box_id))
    return blocks
