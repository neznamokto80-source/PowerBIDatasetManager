#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Схема модели (ER) и макеты листов отчёта для документации.

Схема модели строится по ``DiagramLayout`` (координаты таблиц из Power BI
Desktop) или автоматической сеткой, если диаграммы в файле нет. Связи рисуются
ломаными линиями с подписями кардинальности (``1`` / ``*``) и стрелкой
направления фильтра.

Макет листа повторяет расположение визуалов из Layout в процентах листа.
"""
from __future__ import annotations

import html
from typing import Any, Dict, List, Sequence, Tuple

from .parser import PbitDocument

# --- Схема модели ---------------------------------------------------------- #

HEADER_H = 28.0
ROW_H = 18.0
BOTTOM_PAD = 8.0
MIN_WIDTH = 170.0
MIN_NODE_HEIGHT = 44.0
FACT_FILL = "#e8f0fb"
DIM_FILL = "#f7f2e8"
BORDER = "#8fa9c9"
LINE = "#a9b6c9"
INACTIVE_LINE = "#c9a3a0"
ARROW = "#7f8a99"
REL_FIELD_FILL = "#dbeafe"
REL_FIELD_ACCENT = "#0078d4"
REL_FIELD_TEXT = "#0b3d66"

# --- Макет листа ----------------------------------------------------------- #

FAMILY_STYLES: Dict[str, Tuple[str, str, str]] = {
    "chart": ("#e8f1fd", "#9dc3e6", "Диаграмма"),
    "table": ("#fff8e1", "#d6b656", "Таблица"),
    "slicer": ("#eaf4e4", "#a9d08e", "Срез"),
    "kpi": ("#fdeee6", "#f4b183", "Карточка/KPI"),
    "text": ("#f2f2f2", "#bfbfbf", "Текст/фигура"),
    "image": ("#efefef", "#b7b7b7", "Изображение"),
    "filter": ("#e9edf8", "#8ea9db", "Фильтр"),
    "other": ("#f4f5f7", "#c9ced6", "Визуал"),
}

CHART_TYPES = {
    "barchart", "columnchart", "clusteredbarchart", "clusteredcolumnchart",
    "stackedbarchart", "stackedcolumnchart", "hundredpercentstackedbarchart",
    "hundredpercentstackedcolumnchart", "linechart", "areachart", "piechart",
    "donutchart", "combochart", "scatterchart", "funnel", "waterfallchart",
    "ribbonchart", "treemap", "map", "filledmap", "shapemap", "azuremap",
    "gauge", "multirowcard", "lineclusteredcolumncombochart",
    "clusteredcolumncombochart", "linestackedcolumncombochart",
    "lineandstackedcolumnchart", "lineandclusteredcolumnchart",
    "stackedareachart", "hundredpercentstackedareachart", "dotplot",
    "decompositiontreevisual", "keyinfluencers", "keydriversvisual", "qna",
    "esrivisual",
}
TABLE_TYPES = {"tableex", "pivottable", "matrix", "table"}
SLICER_TYPES = {"slicer", "advancedslicer"}
CARD_TYPES = {"kpi", "card", "cardvisual"}
TEXT_TYPES = {"textbox", "shape", "basicshape", "actionbutton", "button",
              "pagenavigator", "image", "picture", "text"}
FILTER_TYPES = {"filter", "filtercard"}

VISUAL_CSS = """
.pbi-diagram { overflow:auto; background:#fff; border:1px solid var(--border);
  border-radius:10px; padding:12px; margin:10px 0 8px; }
.pbi-diagram svg { display:block; max-width:none; }
.pbi-diagram a { text-decoration:none; }
.pbi-diagram-link .pbi-link-line { transition:stroke .15s; }
.pbi-diagram-link:hover .pbi-link-line { stroke:#0078d4; stroke-width:2.6; }
.pbi-rel-field:hover .pbi-field-bg { fill:#bfdbfe; }
.mockup-legend { display:flex; flex-wrap:wrap; gap:12px; font-size:12px;
  color:var(--muted); margin:6px 0 12px; }
.legend-chip { display:inline-flex; align-items:center; gap:6px; }
.legend-swatch { display:inline-block; width:14px; height:14px; border-radius:3px;
  border:1px solid var(--border); }
.mockup-note { color:var(--muted); font-size:12px; margin:4px 0 14px; }
.mockup-wrap { background:#fff; border:1px solid var(--border); border-radius:10px;
  padding:10px; margin:10px 0 12px; overflow:auto; }
.mockup { position:relative; width:100%; margin:0 auto; background:#fbfcfe;
  border:1px solid #d7dee8; border-radius:6px; overflow:hidden; container-type:inline-size; }
.mockup-box { position:absolute; box-sizing:border-box; border:1px solid #9dc3e6;
  border-radius:4px; padding:clamp(1px,0.6cqw,5px); overflow:hidden;
  font-size:clamp(6px,0.95cqw,11px); line-height:1.2; color:#1f2a37; }
.mockup-box-head { font-size:clamp(5px,0.8cqw,9px); color:#475569; display:flex;
  gap:4px; align-items:center; white-space:nowrap; overflow:hidden; }
.mockup-num { display:inline-block; min-width:1.4em; text-align:center;
  background:#0b1220; color:#67e8f9; border-radius:3px; font-weight:600; }
.mockup-box-title { font-weight:600; white-space:nowrap; overflow:hidden;
  text-overflow:ellipsis; }
.mockup-box-fields { color:#334155; overflow:hidden; }
.mockup-box-fields div { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mockup-page-title { display:flex; align-items:center; gap:8px; }
"""


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _cut(text: str, limit: int) -> str:
    value = str(text or "")
    if limit < 3 or len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


# --------------------------------------------------------------------------- #
#  Схема модели (ER)
# --------------------------------------------------------------------------- #

def _table_fields(doc: PbitDocument) -> Dict[str, List[Tuple[str, List[int]]]]:
    """Поля таблиц, участвующие в связях: имя → [(поле, [номера связей])]."""
    order: Dict[str, List[str]] = {}
    indexes: Dict[str, Dict[str, List[int]]] = {}
    originals: Dict[str, str] = {}
    for number, rel in enumerate(doc.relationships):
        pairs = (
            (rel.get("from_table"), rel.get("from_column")),
            (rel.get("to_table"), rel.get("to_column")),
        )
        for table_name, column in pairs:
            t_name = str(table_name or "").strip()
            c_name = str(column or "").strip()
            if not t_name or not c_name:
                continue
            key = t_name.casefold()
            originals.setdefault(key, t_name)
            order.setdefault(key, [])
            indexes.setdefault(key, {})
            c_key = c_name.casefold()
            if c_name not in order[key]:
                order[key].append(c_name)
            indexes[key].setdefault(c_key, [])
            if number not in indexes[key][c_key]:
                indexes[key][c_key].append(number)
    result: Dict[str, List[Tuple[str, List[int]]]] = {}
    for key, names in order.items():
        result[key] = [(name, indexes[key][name.casefold()]) for name in names]
    return result


def _build_nodes(doc: PbitDocument) -> List[Dict[str, Any]]:
    fields = _table_fields(doc)
    positions: Dict[str, Dict[str, Any]] = {}
    for node in (doc.diagram or {}).get("nodes") or []:
        name = str(node.get("table") or "").strip()
        if name:
            positions[name.casefold()] = node
    names: List[str] = []
    seen = set()
    for table in doc.tables:
        name = str(table.get("name") or "").strip()
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            names.append(name)
    for key, rels in fields.items():
        if key not in seen:
            seen.add(key)
            names.append(next((str(n["table"]) for n in positions.values()
                               if str(n["table"]).casefold() == key), key))
    nodes: List[Dict[str, Any]] = []
    missing: List[str] = []
    for name in names:
        key = name.casefold()
        pos = positions.get(key)
        rows = fields.get(key, [])
        width = max(_num((pos or {}).get("width")), MIN_WIDTH)
        height = max(HEADER_H + len(rows) * ROW_H + BOTTOM_PAD, MIN_NODE_HEIGHT,
                     _num((pos or {}).get("height")))
        if pos is None:
            missing.append(name)
            continue
        nodes.append({
            "table": name, "x": _num(pos.get("x")), "y": _num(pos.get("y")),
            "width": width, "height": height, "z": int(_num(pos.get("z"))),
            "rows": rows,
        })
    # Таблицы без координат в DiagramLayout — сеткой под существующими.
    if missing:
        base_y = max((n["y"] + n["height"] for n in nodes), default=0.0) + 30.0
        x = 0.0
        row_height = 0.0
        for name in missing:
            key = name.casefold()
            rows = fields.get(key, [])
            width = MIN_WIDTH + 60.0
            height = max(HEADER_H + len(rows) * ROW_H + BOTTOM_PAD, MIN_NODE_HEIGHT)
            if x and x + width > 6 * (MIN_WIDTH + 80.0):
                x = 0.0
                base_y += row_height + 30.0
                row_height = 0.0
            nodes.append({"table": name, "x": x, "y": base_y, "width": width,
                          "height": height, "z": 0, "rows": rows})
            x += width + 40.0
            row_height = max(row_height, height)
    if not nodes:
        return []
    min_x = min(n["x"] for n in nodes)
    min_y = min(n["y"] for n in nodes)
    for node in nodes:
        node["x"] -= min_x
        node["y"] -= min_y
        node["row_y"] = {
            name.casefold(): node["y"] + HEADER_H + index * ROW_H + ROW_H / 2
            for index, (name, _numbers) in enumerate(node["rows"])
        }
    return nodes


def _card(value: Any, default: str) -> str:
    side = str(value or "").strip().casefold() or default
    return "1" if side.startswith("one") else "*"


def _direction(rel: Dict[str, Any]) -> int:
    cross = str(rel.get("cross_filter") or "").strip().casefold()
    if cross in {"bothdirections", "both"}:
        return 0
    from_side = str(rel.get("cardinality") or "many").strip().casefold()
    to_side = str(rel.get("to_cardinality") or "one").strip().casefold()
    if from_side.startswith("one") and not to_side.startswith("one"):
        return 1
    if to_side.startswith("one") and not from_side.startswith("one"):
        return -1
    return 1


def _connector(source: Dict[str, Any], target: Dict[str, Any],
               from_column: str, to_column: str) -> List[Tuple[float, float]]:
    y1 = source["row_y"].get(from_column.casefold(), source["y"] + HEADER_H / 2)
    y2 = target["row_y"].get(to_column.casefold(), target["y"] + HEADER_H / 2)
    if target["x"] >= source["x"] + source["width"]:
        x1, x2 = source["x"] + source["width"], target["x"]
        mid = (x1 + x2) / 2
        return [(x1, y1), (mid, y1), (mid, y2), (x2, y2)]
    if target["x"] + target["width"] <= source["x"]:
        x1, x2 = source["x"], target["x"] + target["width"]
        mid = (x1 + x2) / 2
        return [(x1, y1), (mid, y1), (mid, y2), (x2, y2)]
    top, bottom = (source["y"] + source["height"], target["y"]) if target["y"] >= source["y"] else (source["y"], target["y"] + target["height"])
    x1 = source["x"] + source["width"] / 2
    x2 = target["x"] + target["width"] / 2
    mid = (top + bottom) / 2
    return [(x1, top), (x1, mid), (x2, mid), (x2, bottom)]


def _path(points: Sequence[Tuple[float, float]]) -> str:
    head, *tail = points
    return f"M {head[0]:.1f} {head[1]:.1f} " + " ".join(f"L {x:.1f} {y:.1f}" for x, y in tail)


def _midpoint(points: Sequence[Tuple[float, float]]) -> Tuple[float, float, float, float]:
    lengths = [(abs(x2 - x1) + abs(y2 - y1)) for (x1, y1), (x2, y2) in zip(points, points[1:])]
    total = sum(lengths) or 1.0
    want = total / 2
    for (x1, y1), (x2, y2), length in zip(points, points[1:], lengths):
        if want <= length or length == lengths[-1]:
            ratio = 0.0 if not length else min(want / length, 1.0)
            return x1 + (x2 - x1) * ratio, y1 + (y2 - y1) * ratio, x2 - x1, y2 - y1
        want -= length
    x, y = points[-1]
    return x, y, 0.0, 0.0


def _arrow(points: Sequence[Tuple[float, float]], reverse: bool = False) -> str:
    x, y, dx, dy = _midpoint(points)
    if reverse:
        dx, dy = -dx, -dy
    length = (dx * dx + dy * dy) ** 0.5
    if not length:
        return ""
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    size = 5.0
    tip = (x + ux * size, y + uy * size)
    left = (x - ux * size * 0.6 + px * size * 0.8, y - uy * size * 0.6 + py * size * 0.8)
    right = (x - ux * size * 0.6 - px * size * 0.8, y - uy * size * 0.6 - py * size * 0.8)
    return (f'<path d="M {tip[0]:.1f} {tip[1]:.1f} L {left[0]:.1f} {left[1]:.1f} '
            f'L {right[0]:.1f} {right[1]:.1f} Z" fill="{ARROW}" pointer-events="none"/>')


def render_model_diagram(doc: PbitDocument) -> str:
    """SVG-схема модели: таблицы из DiagramLayout и связи."""
    if not doc.tables and not doc.relationships:
        return '<p class="muted">(схема модели недоступна: нет таблиц и связей)</p>'
    nodes = _build_nodes(doc)
    if not nodes:
        return '<p class="muted">(схема модели недоступна)</p>'
    by_table = {node["table"].casefold(): node for node in nodes}
    width = max(node["x"] + node["width"] for node in nodes)
    height = max(node["y"] + node["height"] for node in nodes)
    facts = {
        str(t.get("name") or "").casefold()
        for t in doc.tables
        if t.get("column_count", 0) and not t.get("measure_count", 0)
    }
    table_ids = {str(t.get("name") or "").casefold(): str(t.get("id") or "")
                 for t in doc.tables}

    links: List[str] = []
    labels: List[str] = []
    for number, rel in enumerate(doc.relationships):
        source = by_table.get(str(rel.get("from_table") or "").casefold())
        target = by_table.get(str(rel.get("to_table") or "").casefold())
        if source is None or target is None:
            continue
        from_column = str(rel.get("from_column") or "")
        to_column = str(rel.get("to_column") or "")
        if not from_column or not to_column:
            continue
        points = _connector(source, target, from_column, to_column)
        active = bool(rel.get("active", True))
        color = LINE if active else INACTIVE_LINE
        dash = "" if active else ' stroke-dasharray="6 4"'
        direction = _direction(rel)
        from_ref = f"{rel.get('from_table')}[{from_column}]"
        to_ref = f"{rel.get('to_table')}[{to_column}]"
        if direction > 0:
            flow = f"{from_ref} → {to_ref}"
        elif direction < 0:
            flow = f"{to_ref} → {from_ref}"
        else:
            flow = f"{from_ref} ↔ {to_ref}"
        from_card = _card(rel.get("cardinality"), "many")
        to_card = _card(rel.get("to_cardinality"), "one")
        tip = (f"{flow} · кардинальность: {from_card} : {to_card} · "
               + ("активна" if active else "неактивна")
               + (f" · фильтрация: {rel.get('cross_filter')}" if rel.get("cross_filter") else ""))
        d = _path(points)
        part = [f'<g class="pbi-diagram-link" data-rel="r{number}">',
                f"<title>{_esc(tip)}</title>",
                f'<path d="{d}" fill="none" stroke="transparent" stroke-width="12" pointer-events="stroke"/>',
                f'<path class="pbi-link-line" d="{d}" fill="none" stroke="{color}" stroke-width="1.8"{dash}/>']
        if direction in (0, 1):
            part.append(_arrow(points))
        if direction in (0, -1):
            part.append(_arrow(points, reverse=True))
        part.append("</g>")
        links.append("".join(part))
        start, end = points[0], points[-1]
        goes_right = target["x"] >= source["x"]
        labels.append(
            f'<text x="{start[0] + (6 if goes_right else -6):.0f}" y="{start[1] - 5:.0f}" '
            f'text-anchor="{"start" if goes_right else "end"}" font-size="10" '
            f'font-weight="600" font-family="Segoe UI, Arial" fill="#5b6472" '
            f'pointer-events="none">{from_card}</text>')
        labels.append(
            f'<text x="{end[0] + (-6 if goes_right else 6):.0f}" y="{end[1] - 5:.0f}" '
            f'text-anchor="{"end" if goes_right else "start"}" font-size="10" '
            f'font-weight="600" font-family="Segoe UI, Arial" fill="#5b6472" '
            f'pointer-events="none">{to_card}</text>')

    blocks: List[str] = []
    for node in sorted(nodes, key=lambda n: (n["z"], n["y"], n["x"], n["table"])):
        x, y, w = node["x"], node["y"], node["width"]
        fill = FACT_FILL if node["table"].casefold() in facts else DIM_FILL
        href = f'#table-{table_ids.get(node["table"].casefold(), "")}' if table_ids.get(node["table"].casefold()) else ""
        open_tag = f'<a href="{_esc(href)}">' if href else "<g>"
        close_tag = "</a>" if href else "</g>"
        parts: List[str] = [open_tag, "<g>"]
        parts.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" '
                     f'height="{node["height"]:.0f}" rx="4" fill="{fill}" '
                     f'stroke="{BORDER}" stroke-width="1.2"/>')
        parts.append(f'<rect x="{x + 8:.0f}" y="{y + 8:.0f}" width="13" height="13" '
                     'rx="2" fill="#eef2f7" stroke="#a9b6c9" stroke-width="1"/>')
        title_limit = max(int((w - 34) / 6.6), 6)
        parts.append(
            f'<text x="{x + 26:.0f}" y="{y + 19:.0f}" font-size="12" font-weight="600" '
            f'font-family="Segoe UI, Arial" fill="#1f2a37">'
            f'{_esc(_cut(node["table"], title_limit))}</text>')
        parts.append(f'<line x1="{x:.0f}" y1="{y + HEADER_H:.0f}" '
                     f'x2="{x + w:.0f}" y2="{y + HEADER_H:.0f}" '
                     'stroke="#dfe3e8" stroke-width="1"/>')
        field_limit = max(int((w - 34) / 6.4), 6)
        for index, (name, numbers) in enumerate(node["rows"]):
            top = y + HEADER_H + index * ROW_H
            rel_attr = " ".join(f"r{n}" for n in numbers)
            parts.append(f'<g class="pbi-rel-field" data-rel="{rel_attr}">')
            parts.append(f'<rect class="pbi-field-bg" x="{x + 1:.0f}" y="{top:.0f}" '
                         f'width="{w - 2:.0f}" height="{ROW_H:.0f}" rx="2" fill="{REL_FIELD_FILL}"/>')
            parts.append(f'<rect x="{x + 2:.0f}" y="{top + 2:.0f}" width="3" '
                         f'height="{ROW_H - 4:.0f}" rx="1.5" fill="{REL_FIELD_ACCENT}"/>')
            parts.append(f'<rect x="{x + 9:.0f}" y="{top + 5:.0f}" width="8" height="8" '
                         'rx="1.5" fill="#dbeafe" stroke="#0078d4" stroke-width="1"/>')
            parts.append(
                f'<text x="{x + 23:.0f}" y="{top + ROW_H / 2 + 4:.0f}" font-size="11" '
                f'font-family="Segoe UI, Arial" font-weight="600" fill="{REL_FIELD_TEXT}">'
                f'{_esc(_cut(name, field_limit))}</text>')
            parts.append("</g>")
        if not node["rows"]:
            parts.append(f'<text x="{x + 10:.0f}" y="{y + HEADER_H + 14:.0f}" font-size="10" '
                         'font-family="Segoe UI, Arial" fill="#8a94a3">нет связей</text>')
        parts.append("</g>")
        parts.append(close_tag)
        blocks.append("".join(parts))

    diagram_name = str((doc.diagram or {}).get("name") or "")
    out: List[str] = [
        f'<div class="pbi-diagram"><svg viewBox="0 0 {width + 20:.0f} {height + 20:.0f}" '
        f'width="{width + 20:.0f}" height="{height + 20:.0f}" '
        'xmlns="http://www.w3.org/2000/svg">',
        "".join(links),
        "".join(blocks),
        '<g>' + "".join(labels) + "</g>",
        "</svg></div>",
        '<div class="mockup-legend">'
        f'<span class="legend-chip"><span class="legend-swatch" style="background:{FACT_FILL}"></span>Таблица фактов</span>'
        f'<span class="legend-chip"><span class="legend-swatch" style="background:{DIM_FILL}"></span>Таблица измерений</span>'
        f'<span class="legend-chip"><span class="legend-swatch" style="background:{REL_FIELD_FILL};border-color:{REL_FIELD_ACCENT}"></span>Поле связи</span>'
        '</div>',
        '<p class="mockup-note">Таблицы расположены как в окне «Модель» Power BI'
        + (f' (диаграмма «{_esc(diagram_name)}»)' if diagram_name else "")
        + '. В блоках — поля связей. У линии: «1» и «*» — кардинальность, '
        'стрелка — направление фильтра, штриховая линия — неактивная связь. '
        'Щелчок по таблице ведёт к её столбцам.</p>',
    ]
    return "".join(out)


def render_diagram_markdown(doc: PbitDocument) -> str:
    """Схема модели в Markdown: блоки таблиц и их поля связей."""
    nodes = _build_nodes(doc)
    if not nodes:
        return "_(схема модели недоступна)_\n"
    lines: List[str] = []
    diagram_name = str((doc.diagram or {}).get("name") or "")
    if diagram_name:
        lines.append(f"Диаграмма модели: **{diagram_name}**\n")
    rows = []
    for node in sorted(nodes, key=lambda n: (n["y"], n["x"], n["table"])):
        fields = ", ".join(name for name, _nums in node["rows"]) or "—"
        rows.append([node["table"], f"{node['x']:.0f}, {node['y']:.0f}", fields])
    lines.append("| Таблица | Позиция (x, y) | Поля связей |")
    lines.append("| --- | --- | --- |")
    for row in rows:
        lines.append("| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |")
    lines.append("")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
#  Макеты листов
# --------------------------------------------------------------------------- #

def visual_family(visual_type: str) -> str:
    key = (visual_type or "").strip().casefold()
    if key in TABLE_TYPES:
        return "table"
    if key in SLICER_TYPES:
        return "slicer"
    if key in TEXT_TYPES:
        return "image" if key in {"image", "picture"} else "text"
    if key in FILTER_TYPES:
        return "filter"
    if key in CARD_TYPES:
        return "kpi"
    if key in CHART_TYPES:
        return "chart"
    return "other"


def _page_visuals(doc: PbitDocument, page: Dict[str, Any]) -> List[Dict[str, Any]]:
    visuals = [v for v in doc.visuals if v.get("page_id") == page.get("id")]
    if not visuals:
        visuals = [v for v in doc.visuals if v.get("page") == page.get("name")]
    return visuals


def _field_caption(field: Dict[str, Any]) -> str:
    table = str(field.get("table") or "").strip()
    name = str(field.get("name") or field.get("display") or field.get("query_ref") or "").strip()
    if table and name:
        text = f"{table}[{name}]"
    else:
        text = name or str(field.get("query_ref") or "")
    role = str(field.get("role") or "").strip()
    return f"{role}: {text}" if role else text


def _boxes(page: Dict[str, Any], visuals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    page_w = _num(page.get("width")) or 1280.0
    page_h = _num(page.get("height")) or 720.0
    ordered = sorted(visuals, key=lambda v: (_num(v.get("z")), _num(v.get("y")),
                                             _num(v.get("x")), str(v.get("id") or "")))
    boxes: List[Dict[str, Any]] = []
    for number, visual in enumerate(ordered, 1):
        x = max(0.0, _num(visual.get("x")))
        y = max(0.0, _num(visual.get("y")))
        w = max(_num(visual.get("width")), page_w * 0.02)
        h = max(_num(visual.get("height")), page_h * 0.025)
        left = max(0.0, min(x / page_w * 100.0, 98.5))
        top = max(0.0, min(y / page_h * 100.0, 98.5))
        width = max(1.0, min(w / page_w * 100.0, 100.0 - left))
        height = max(1.0, min(h / page_h * 100.0, 100.0 - top))
        boxes.append({
            "number": number,
            "visual": visual,
            "left": left, "top": top, "width": width, "height": height,
            "family": visual_family(str(visual.get("type") or "")),
        })
    return boxes


def _page_meta(doc: PbitDocument, page: Dict[str, Any]) -> Dict[str, Any]:
    visuals = _page_visuals(doc, page)
    return {
        "width": _num(page.get("width")) or 1280.0,
        "height": _num(page.get("height")) or 720.0,
        "boxes": _boxes(page, visuals),
        "visuals": visuals,
    }


def render_page_mockups_html(doc: PbitDocument) -> str:
    """Макеты и структура всех листов отчёта для HTML."""
    if not doc.pages:
        return '<p class="muted">(страницы отчёта не найдены)</p>'
    out: List[str] = []
    out.append('<div class="mockup-legend">'
               + "".join(
                   f'<span class="legend-chip"><span class="legend-swatch" '
                   f'style="background:{fill};border-color:{border}"></span>{_esc(label)}</span>'
                   for _key, (fill, border, label) in FAMILY_STYLES.items())
               + '</div>')
    for page in doc.pages:
        meta = _page_meta(doc, page)
        page_w, page_h, boxes = meta["width"], meta["height"], meta["boxes"]
        hidden = ' <span class="badge hidden">скрыта</span>' if page.get("hidden") else ""
        out.append(
            f'<h3 id="mockup-{_esc(page.get("id", ""))}" class="mockup-page-title">'
            f'Макет листа: {_esc(page.get("name", ""))}{hidden}'
            f'<span class="muted" style="font-weight:400;font-size:12px">'
            f' · {page_w:.0f} × {page_h:.0f} px · визуалов: {len(meta["visuals"])}</span></h3>')
        if not boxes:
            out.append('<p class="muted">(на листе нет визуалов)</p>')
            continue
        out.append('<div class="mockup-wrap">')
        out.append(f'<div class="mockup" style="aspect-ratio:{page_w:.0f} / {page_h:.0f}">')
        for box in boxes:
            visual = box["visual"]
            fill, border, _label = FAMILY_STYLES.get(box["family"], FAMILY_STYLES["other"])
            vtype = str(visual.get("type") or "Визуал")
            title = str(visual.get("title") or "").strip()
            fields = visual.get("fields") or []
            captions = [_field_caption(f) for f in fields]
            shown = captions[:6]
            if len(captions) > 6:
                shown.append(f"+ ещё {len(captions) - 6}")
            fields_html = "".join(f"<div>{_esc(text)}</div>" for text in shown)
            if visual.get("text"):
                fields_html += f"<div>{_esc(_cut(str(visual['text']), 80))}</div>"
            tip = f'{vtype}: {title or "без названия"} · x={_num(visual.get("x")):.0f}, ' \
                  f'y={_num(visual.get("y")):.0f}, {_num(visual.get("width")):.0f} × {_num(visual.get("height")):.0f}' \
                  + (" · скрыт" if visual.get("hidden") else "")
            out.append(
                f'<div class="mockup-box" style="left:{box["left"]:.2f}%;top:{box["top"]:.2f}%;'
                f'width:{box["width"]:.2f}%;height:{box["height"]:.2f}%;'
                f'background:{fill};border-color:{border};z-index:{box["number"]}" '
                f'title="{_esc(tip)}">'
                f'<div class="mockup-box-head"><span class="mockup-num">{box["number"]}</span>'
                f'{_esc(_cut(vtype, 26))}</div>'
                + (f'<div class="mockup-box-title">{_esc(title)}</div>' if title else "")
                + (f'<div class="mockup-box-fields">{fields_html}</div>' if fields_html else "")
                + '</div>')
        out.append('</div></div>')
        rows = []
        for box in boxes:
            visual = box["visual"]
            fields_text = "; ".join(_field_caption(f) for f in (visual.get("fields") or [])) or "—"
            rows.append([
                str(box["number"]),
                _esc(visual.get("type") or ""),
                _esc(visual.get("title") or "—"),
                f'x={_num(visual.get("x")):.0f}, y={_num(visual.get("y")):.0f}, '
                f'{_num(visual.get("width")):.0f} × {_num(visual.get("height")):.0f}',
                str(int(_num(visual.get("z")))),
                _esc(fields_text),
            ])
        head = "".join(f"<th>{h}</th>" for h in
                       ["№", "Тип", "Заголовок", "Расположение", "Слой", "Поля"])
        body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
        out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
    return "".join(out)


def _md_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def render_page_mockups_markdown(doc: PbitDocument) -> str:
    """Макеты листов в Markdown: таблица визуалов с позицией и полями."""
    if not doc.pages:
        return "_(страницы отчёта не найдены)_\n"
    out: List[str] = []
    for page in doc.pages:
        meta = _page_meta(doc, page)
        boxes = meta["boxes"]
        hidden = " (скрыта)" if page.get("hidden") else ""
        out.append(f"### Макет листа: {page.get('name', '')}{hidden}\n")
        out.append(f"Размер: {meta['width']:.0f} × {meta['height']:.0f} px, "
                   f"визуалов: {len(meta['visuals'])}\n")
        if not boxes:
            out.append("_(на листе нет визуалов)_\n")
            continue
        out.append("| № | Тип | Заголовок | x | y | Ширина | Высота | Слой | Поля |")
        out.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for box in boxes:
            visual = box["visual"]
            fields_text = "; ".join(_field_caption(f) for f in (visual.get("fields") or [])) or "—"
            cells = [
                str(box["number"]),
                visual.get("type") or "",
                visual.get("title") or "—",
                f'{_num(visual.get("x")):.0f}',
                f'{_num(visual.get("y")):.0f}',
                f'{_num(visual.get("width")):.0f}',
                f'{_num(visual.get("height")):.0f}',
                str(int(_num(visual.get("z")))),
                fields_text,
            ]
            out.append("| " + " | ".join(_md_cell(c) for c in cells) + " |")
        out.append("")
    return "\n".join(out) + "\n"


__all__ = [
    "VISUAL_CSS",
    "render_model_diagram",
    "render_diagram_markdown",
    "render_page_mockups_html",
    "render_page_mockups_markdown",
    "visual_family",
]
