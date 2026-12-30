"""Схема модели: расположение таблиц из ``DiagramLayout``.

Power BI хранит диаграмму модели отдельной частью пакета: координаты, размеры
и порядок наложения таблиц. Раздел «Схема модели» рисует её так же, как окно
«Модель»: таблицы блоками с полями, участвующими в связях, и связи — ломаными
линиями со сторонами кардинальности (``1``/``*``) и стрелкой направления
фильтра. Наведение на линию подсвечивает оба поля связи в блоках.
"""
from __future__ import annotations

import html
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .schema import DiagramDoc, DiagramNodeDoc, ModelDoc, RelationshipDoc

# Цвета блоков: факты и измерения различаются, как в Power BI.
FACT_FILL = "#e8f0fb"
DIM_FILL = "#f7f2e8"
BORDER = "#8fa9c9"
LINE = "#a9b6c9"
INACTIVE_LINE = "#c9a3a0"
ARROW = "#7f8a99"
# Поле, участвующее в связи: заливка строки, акцентная полоса и текст.
REL_FIELD_FILL = "#dbeafe"
REL_FIELD_ACCENT = "#0078d4"
REL_FIELD_TEXT = "#0b3d66"

# Геометрия блока: шапка с именем таблицы и строка на каждое поле связи.
HEADER_H = 30.0
ROW_H = 18.0
BOTTOM_PAD = 8.0
MIN_WIDTH = 150.0
MIN_HEIGHT = HEADER_H + BOTTOM_PAD


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def parse_diagram(raw: Dict[str, Any]) -> DiagramDoc:
    """Разобрать ``DiagramLayout`` в :class:`DiagramDoc`."""
    if not isinstance(raw, dict) or not raw:
        return DiagramDoc()
    diagrams = raw.get("diagrams")
    diagram: Dict[str, Any] = {}
    if isinstance(diagrams, list):
        for item in diagrams:
            if isinstance(item, dict):
                diagram = item
                break
    elif isinstance(raw.get("nodes"), list):
        diagram = raw

    nodes: List[DiagramNodeDoc] = []
    for node in diagram.get("nodes") or []:
        if not isinstance(node, dict):
            continue
        location = node.get("location") if isinstance(node.get("location"), dict) else {}
        size = node.get("size") if isinstance(node.get("size"), dict) else {}
        table = str(node.get("nodeIndex") or node.get("name") or "")
        if not table:
            continue
        nodes.append(DiagramNodeDoc(
            table=table,
            x=_number(location.get("x")),
            y=_number(location.get("y")),
            width=_number(size.get("width")),
            height=_number(size.get("height")),
            z=int(_number(node.get("zIndex"))),
        ))
    return DiagramDoc(
        nodes=nodes,
        name=str(diagram.get("name") or ""),
        selected=str(raw.get("selectedDiagram") or ""),
        zoom=_number(diagram.get("zoomValue")) or 100.0,
        tables_locked=bool(diagram.get("tablesLocked")),
    )


def package_info(metadata: Dict[str, Any], settings: Dict[str, Any],
                 version: Any) -> Dict[str, str]:
    """Паспорт пакета: чем и когда создан файл.

    ``Metadata`` хранит признак создания (``CreatedFrom``), ``Settings`` —
    версию Power BI Desktop, ``Version`` — формат контейнера.
    """
    info: Dict[str, str] = {}
    if version:
        info["Формат пакета"] = str(version).strip()
    if isinstance(metadata, dict):
        created = metadata.get("CreatedFrom")
        if created:
            info["Создан из"] = str(created)
        release = metadata.get("CreatedFromRelease")
        if release:
            info["Релиз создания"] = str(release)
    if isinstance(settings, dict):
        queries = settings.get("QueriesSettings")
        if isinstance(queries, dict) and queries.get("Version"):
            info["Версия Power BI Desktop"] = str(queries["Version"])
    return info


def layout_metrics(diagram: DiagramDoc) -> Tuple[float, float]:
    """Ширина и высота диаграммы по крайним блокам."""
    if not diagram.nodes:
        return 0.0, 0.0
    width = max(node.x + node.width for node in diagram.nodes)
    height = max(node.y + node.height for node in diagram.nodes)
    return width, height


def layout_bounds(diagram: DiagramDoc) -> Tuple[float, float, float, float]:
    """Границы блоков без пустых полей слева и сверху."""
    if not diagram.nodes:
        return 0.0, 0.0, 0.0, 0.0
    left = min(node.x for node in diagram.nodes)
    top = min(node.y for node in diagram.nodes)
    right = max(node.x + node.width for node in diagram.nodes)
    bottom = max(node.y + node.height for node in diagram.nodes)
    return left, top, right, bottom


def _escape(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _cut(text: str, limit: int) -> str:
    """Обрезать подпись по ширине блока."""
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: max(limit - 1, 1)].rstrip() + "…"


def _card(value: str, default: str) -> str:
    """Сторона кардинальности: ``1`` или ``*``."""
    side = str(value or "").strip().casefold() or default
    return "1" if side == "one" else "*"


@dataclass
class _Node:
    """Блок схемы с полями связей и их координатами."""

    table: str
    x: float
    y: float
    width: float
    height: float
    z: int
    rows: List[Tuple[str, Tuple[int, ...]]] = field(default_factory=list)
    row_y: Dict[str, float] = field(default_factory=dict)


def _relation_fields(table_key: str,
                     relations: Sequence[RelationshipDoc]
                     ) -> List[Tuple[str, Tuple[int, ...]]]:
    """Поля таблицы, участвующие в связях: ``(имя, номера связей)``.

    Одно поле может быть стороной нескольких связей (например, ``Order_ID``
    в цепочке) — тогда строка одна, а номера связей перечислены.
    """
    order: List[str] = []
    indexes: Dict[str, List[int]] = {}
    for number, relation in enumerate(relations):
        pairs = (
            ((relation.from_table or "").casefold(), relation.from_column),
            ((relation.to_table or "").casefold(), relation.to_column),
        )
        for owner, column in pairs:
            name = str(column or "").strip()
            if owner != table_key or not name:
                continue
            key = name.casefold()
            if key not in indexes:
                indexes[key] = []
                order.append(name)
            if number not in indexes[key]:
                indexes[key].append(number)
    return [(name, tuple(indexes[name.casefold()])) for name in order]


def _node_order(diagram: DiagramDoc) -> List[Any]:
    return sorted(diagram.nodes, key=lambda node: (node.z, node.y, node.x,
                                                   node.table))


def _nodes(diagram: DiagramDoc,
           relations: Sequence[RelationshipDoc]) -> List[_Node]:
    """Блоки по содержимому: шапка и строки полей связей."""
    result: List[_Node] = []
    for node in _node_order(diagram):
        key = node.table.casefold()
        rows = _relation_fields(key, relations)
        width = max(node.width, MIN_WIDTH)
        height = max(HEADER_H + len(rows) * ROW_H + BOTTOM_PAD, MIN_HEIGHT)
        row_y: Dict[str, float] = {}
        for index, (name, _numbers) in enumerate(rows):
            row_y[name.casefold()] = node.y + HEADER_H + index * ROW_H + ROW_H / 2
        result.append(_Node(table=node.table, x=node.x, y=node.y, width=width,
                            height=height, z=node.z, rows=rows, row_y=row_y))
    return result


def _connector(source: _Node, target: _Node,
               from_column: str, to_column: str) -> List[Tuple[float, float]]:
    """Ломаная связи: выход из поля источника, вход в поле цели.

    Как в Power BI, линия выходит из строки поля и идёт по ортогональным
    отрезкам, а не по прямой через центры блоков.
    """
    y1 = source.row_y.get(from_column.casefold(), source.y + HEADER_H / 2)
    y2 = target.row_y.get(to_column.casefold(), target.y + HEADER_H / 2)
    if target.x >= source.x + source.width:
        x1, x2 = source.x + source.width, target.x
        middle = (x1 + x2) / 2
        return [(x1, y1), (middle, y1), (middle, y2), (x2, y2)]
    if target.x + target.width <= source.x:
        x1, x2 = source.x, target.x + target.width
        middle = (x1 + x2) / 2
        return [(x1, y1), (middle, y1), (middle, y2), (x2, y2)]
    # Блоки стоят друг над другом — соединяем по вертикали.
    top = source.y + source.height if target.y >= source.y else source.y
    bottom = target.y if target.y >= source.y else target.y + target.height
    x1 = source.x + source.width / 2
    x2 = target.x + target.width / 2
    middle = (top + bottom) / 2
    return [(x1, top), (x1, middle), (x2, middle), (x2, bottom)]


def _path(points: Sequence[Tuple[float, float]]) -> str:
    head, *tail = points
    parts = [f"M {head[0]:.1f} {head[1]:.1f}"]
    parts.extend(f"L {x:.1f} {y:.1f}" for x, y in tail)
    return " ".join(parts)


def _point_at(points: Sequence[Tuple[float, float]], fraction: float
              ) -> Tuple[float, float, float, float]:
    """Точка на ломаной: координаты и направление текущего отрезка."""
    lengths: List[float] = []
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        lengths.append(math.hypot(x2 - x1, y2 - y1))
    total = sum(lengths) or 1.0
    want = total * fraction
    for index, length in enumerate(lengths):
        if want <= length or index == len(lengths) - 1:
            (x1, y1), (x2, y2) = points[index], points[index + 1]
            ratio = 0.0 if not length else min(want / length, 1.0)
            return (x1 + (x2 - x1) * ratio, y1 + (y2 - y1) * ratio,
                    x2 - x1, y2 - y1)
        want -= length
    x, y = points[-1]
    return x, y, 0.0, 0.0


def _arrow(points: Sequence[Tuple[float, float]], reverse: bool = False) -> str:
    """Треугольник направления фильтра на середине линии."""
    x, y, dx, dy = _point_at(points, 0.5)
    if reverse:
        dx, dy = -dx, -dy
    length = math.hypot(dx, dy)
    if not length:
        return ""
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    size = 5.0
    tip = (x + ux * size, y + uy * size)
    left = (x - ux * size * 0.6 + px * size * 0.8,
            y - uy * size * 0.6 + py * size * 0.8)
    right = (x - ux * size * 0.6 - px * size * 0.8,
             y - uy * size * 0.6 - py * size * 0.8)
    return (f'<path class="pbi-link-arrow" d="M {tip[0]:.1f} {tip[1]:.1f} '
            f"L {left[0]:.1f} {left[1]:.1f} L {right[0]:.1f} {right[1]:.1f} Z\" "
            f'fill="{ARROW}" pointer-events="none"/>')


def _filter_direction(relation: RelationshipDoc) -> int:
    """Куда идёт фильтр: ``1`` — от ``from`` к ``to``, ``-1`` — обратно,
    ``0`` — в обе стороны (двунаправленная связь)."""
    cross = str(relation.cross_filter or "").strip().casefold()
    if cross in {"bothdirections", "both"}:
        return 0
    left = (str(relation.from_cardinality or "").strip().casefold() or "many")
    right = (str(relation.to_cardinality or "").strip().casefold() or "one")
    if left == "one" and right != "one":
        return 1
    if right == "one" and left != "one":
        return -1
    return 1


def _card_label(x: float, y: float, text: str, anchor: str,
                rel: str) -> str:
    """Подпись стороны кардинальности у края блока."""
    return (f'<text class="pbi-rel-label" data-rel="{rel}" x="{x:.0f}" '
            f'y="{y:.0f}" text-anchor="{anchor}" font-size="10" '
            'font-weight="600" font-family="Segoe UI, Arial" fill="#5b6472" '
            f'pointer-events="none">{text}</text>')


def _links(nodes: Sequence[_Node],
           relations: Sequence[RelationshipDoc]) -> Tuple[str, str]:
    """Связи: ломаные линии со стрелкой и отдельно — подписи ``1``/``*``.

    Подписи рисуются поверх блоков отдельным слоем: у края блока они иначе
    уходят под его заливку.

    У каждой линии есть подсказка с парой полей, состоянием, типом и
    направлением фильтра; ``data-rel`` связывает линию со строками полей,
    чтобы при наведении подсветить оба поля в блоках.
    """
    boxes = {node.table.casefold(): node for node in nodes}
    parts: List[str] = []
    labels: List[str] = []
    for number, relation in enumerate(relations):
        source = boxes.get((relation.from_table or "").casefold())
        target = boxes.get((relation.to_table or "").casefold())
        if source is None or target is None:
            continue
        if not (relation.from_column or "") or not (relation.to_column or ""):
            continue
        points = _connector(source, target, relation.from_column,
                            relation.to_column)
        color = LINE if relation.is_active else INACTIVE_LINE
        dash = "" if relation.is_active else ' stroke-dasharray="6 4"'
        start, end = points[0], points[-1]
        goes_right = target.x >= source.x
        parts.append(f'<g class="pbi-diagram-link" data-rel="r{number}">')
        parts.append("<title>" + _escape(_link_tip(relation)) + "</title>")
        # Широкая прозрачная линия — чтобы связь ловилась курсором.
        parts.append(f'<path class="pbi-link-hit" d="{_path(points)}" '
                     'fill="none" stroke="transparent" stroke-width="12" '
                     'pointer-events="stroke"/>')
        parts.append(f'<path class="pbi-link-line" d="{_path(points)}" '
                     f'fill="none" stroke="{color}" stroke-width="1.8"{dash}/>')
        direction = _filter_direction(relation)
        if direction in (1, 0):
            parts.append(_arrow(points))
        if direction in (-1, 0):
            parts.append(_arrow(points, reverse=True))
        parts.append("</g>")
        # Стороны кардинальности — снаружи блока, у самой линии.
        labels.append(_card_label(
            start[0] + (6 if goes_right else -6), start[1] - 5,
            _card(relation.from_cardinality, "many"),
            "start" if goes_right else "end", f"r{number}"))
        labels.append(_card_label(
            end[0] + (-6 if goes_right else 6), end[1] - 5,
            _card(relation.to_cardinality, "one"),
            "end" if goes_right else "start", f"r{number}"))
    return "".join(parts), "".join(labels)


def _link_tip(relation: RelationshipDoc) -> str:
    """Подсказка связи: куда идёт фильтр, состояние, тип и направление.

    Пара полей показывается в порядке фильтрации, а не в порядке записи
    связи: у связи «*:1» фильтр идёт от стороны «1» к стороне «*», и
    прежняя подсказка читалась наоборот — будто фильтр течёт от фактов
    к измерению.
    """
    direction = _filter_direction(relation)
    if direction < 0:
        flow = f"{relation.to_ref} → {relation.from_ref}"
    elif direction > 0:
        flow = f"{relation.from_ref} → {relation.to_ref}"
    else:
        flow = f"{relation.from_ref} ↔ {relation.to_ref}"
    return (f"{flow} · {relation.state} · {relation.type_label} · "
            f"{relation.direction_label}")


def _node_html(node: _Node, facts: set, href: str) -> str:
    """Блок таблицы: шапка и поля, участвующие в связях."""
    fill = FACT_FILL if node.table.casefold() in facts else DIM_FILL
    tag_open = (f'<a href="{_escape(href)}" class="pbi-diagram-node">'
                if href else '<g class="pbi-diagram-node">')
    tag_close = "</a>" if href else "</g>"
    parts: List[str] = [tag_open]
    parts.append(
        f'<rect class="pbi-node-body" x="{node.x:.0f}" y="{node.y:.0f}" '
        f'width="{node.width:.0f}" height="{node.height:.0f}" rx="3" '
        f'fill="{fill}" stroke="{BORDER}" stroke-width="1.2"/>')
    # Значок таблицы и её имя — как в шапке блока Power BI.
    parts.append(
        f'<rect x="{node.x + 8:.0f}" y="{node.y + 9:.0f}" width="13" '
        'height="13" rx="2" fill="#eef2f7" stroke="#a9b6c9" stroke-width="1"/>')
    parts.append(
        f'<text x="{node.x + 27:.0f}" y="{node.y + 19:.0f}" font-size="12" '
        'font-weight="600" font-family="Segoe UI, Arial" fill="#1f2a37">'
        f'{_escape(_cut(node.table, max(int((node.width - 40) / 7), 6)))}</text>')
    parts.append(
        f'<line x1="{node.x:.0f}" y1="{node.y + HEADER_H:.0f}" '
        f'x2="{node.x + node.width:.0f}" y2="{node.y + HEADER_H:.0f}" '
        'stroke="#dfe3e8" stroke-width="1"/>')
    limit = max(int((node.width - 34) / 6.4), 6)
    for index, (name, numbers) in enumerate(node.rows):
        top = node.y + HEADER_H + index * ROW_H
        rel = " ".join(f"r{number}" for number in numbers)
        parts.append(f'<g class="pbi-rel-field" data-rel="{rel}">')
        # Поле связи выделено и без наведения: заливка строки, акцентная
        # полоса и жирный текст. Раньше подсветка появлялась только при
        # наведении на линию, и поля связей терялись среди остальных.
        parts.append(
            f'<rect class="pbi-field-bg" x="{node.x + 1:.0f}" y="{top:.0f}" '
            f'width="{node.width - 2:.0f}" height="{ROW_H:.0f}" rx="2" '
            f'fill="{REL_FIELD_FILL}"/>')
        parts.append(
            f'<rect class="pbi-field-accent" x="{node.x + 2:.0f}" '
            f'y="{top + 2:.0f}" width="3" height="{ROW_H - 4:.0f}" rx="1.5" '
            f'fill="{REL_FIELD_ACCENT}"/>')
        parts.append(
            f'<rect x="{node.x + 9:.0f}" y="{top + 5:.0f}" width="8" '
            'height="8" rx="1.5" fill="#dbeafe" stroke="#0078d4" '
            'stroke-width="1"/>')
        parts.append(
            f'<text x="{node.x + 23:.0f}" y="{top + ROW_H / 2 + 4:.0f}" '
            'font-size="11" font-family="Segoe UI, Arial" font-weight="600" '
            f'fill="{REL_FIELD_TEXT}">'
            f"{_escape(_cut(name, limit))}</text>")
        parts.append("</g>")
    parts.append(tag_close)
    return "".join(parts)


def render_html(diagram: DiagramDoc, model: ModelDoc,
                anchors: Optional[Dict[str, str]] = None) -> str:
    """SVG-схема модели: блоки таблиц с полями связей и связи.

    ``anchors`` — якоря строк «Источников» (имя таблицы → ``#row-src-…``):
    блок схемы ведёт на описание таблицы.
    """
    if not diagram.nodes:
        return '<p class="pbi-empty">В файле нет диаграммы модели.</p>'
    anchors = anchors or {}
    nodes = _nodes(diagram, model.relationships)
    left = min(node.x for node in nodes)
    top = min(node.y for node in nodes)
    # Смещение: пустые поля диаграммы не занимают места в документе.
    shift_x, shift_y = -left, -top
    for node in nodes:
        node.x += shift_x
        node.y += shift_y
        for name, value in node.row_y.items():
            node.row_y[name] = value + shift_y
    width = max(node.x + node.width for node in nodes)
    height = max(node.y + node.height for node in nodes)
    facts = {table.name.casefold() for table in model.tables
             if table.columns and not table.measures}
    links, labels = _links(nodes, model.relationships)
    parts: List[str] = [
        f'<div class="pbi-diagram"><svg viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" '
        'xmlns="http://www.w3.org/2000/svg">',
        links,
    ]
    for node in sorted(nodes, key=lambda item: (item.z, item.y, item.x,
                                                item.table)):
        parts.append(_node_html(node, facts, anchors.get(node.table.casefold(),
                                                         "")))
    parts.append('<g class="pbi-card-labels">' + labels + "</g>")
    parts.append("</svg></div>")
    # Легенда раскраски: цвет блока иначе нигде не объяснён.
    parts.append(
        '<div class="mockup-legend">'
        f'<span class="legend-chip" style="border-left-color:{FACT_FILL}">'
        "Таблица фактов</span>"
        f'<span class="legend-chip" style="border-left-color:{DIM_FILL}">'
        "Таблица измерений</span>"
        f'<span class="legend-chip" style="border-left-color:{REL_FIELD_ACCENT}">'
        "Поле связи</span>"
        "</div>")
    parts.append(
        '<p class="mockup-note">Таблицы расположены как на диаграмме модели '
        f'Power BI{"" if not diagram.name else f" («{_escape(diagram.name)}»)"}. '
        "В блоках — поля, участвующие в связях; у линии стороны кардинальности "
        "(«1» и «*»), стрелка — направление фильтра, неактивная связь — "
        "штриховая. Наведите курсор на линию или на поле: подсветятся оба "
        "поля связи и сама связь.</p>")
    return "".join(parts)


def rows(diagram: DiagramDoc,
         relations: Sequence[RelationshipDoc] = ()) -> List[List[str]]:
    """Строки схемы для Excel: положение таблиц в координатах диаграммы."""
    linked = {(relation.from_table or "").casefold() for relation in relations}
    linked |= {(relation.to_table or "").casefold() for relation in relations}
    result: List[List[str]] = []
    for node in _node_order(diagram):
        result.append([
            node.table,
            f"{node.x:.0f}",
            f"{node.y:.0f}",
            f"{node.width:.0f}",
            f"{node.height:.0f}",
            str(node.z),
            "Да" if node.table.casefold() in linked else "Нет",
        ])
    return result
