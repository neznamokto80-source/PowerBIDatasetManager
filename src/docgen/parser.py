#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Разбор шаблона Power BI (.pbit): модель DataModelSchema и макет отчёта Layout.

Модуль самостоятельный: использует только стандартную библиотеку Python.
Внешние проекты и PyQt не нужны.
"""

from __future__ import annotations

import codecs
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


class PbitParseError(Exception):
    """Ошибка чтения или разбора файла .pbit."""


@dataclass
class PbitDocument:
    """Результат разбора .pbit."""

    source_path: str
    file_kind: str = "pbit"
    generated_at: str = ""
    compatibility_level: Any = None
    model_name: str = ""
    culture: str = ""
    tables: List[Dict[str, Any]] = field(default_factory=list)
    columns: List[Dict[str, Any]] = field(default_factory=list)
    measures: List[Dict[str, Any]] = field(default_factory=list)
    relationships: List[Dict[str, Any]] = field(default_factory=list)
    data_sources: List[Dict[str, Any]] = field(default_factory=list)
    queries: List[Dict[str, Any]] = field(default_factory=list)
    pages: List[Dict[str, Any]] = field(default_factory=list)
    visuals: List[Dict[str, Any]] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)
    lineages: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    roles: List[Dict[str, Any]] = field(default_factory=list)
    calculation_groups: List[Dict[str, Any]] = field(default_factory=list)
    bookmarks: List[str] = field(default_factory=list)
    report_filter_count: int = 0
    diagram: Dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        import os
        return os.path.splitext(os.path.basename(self.source_path))[0]

    def measure_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        low = (name or '').casefold()
        for m in self.measures:
            if m.get('name', '').casefold() == low:
                return m
        return None

    def find_measures(self, query: str) -> List[Dict[str, Any]]:
        """Ищет меры/столбцы/таблицы по имени или ID (для фокуса lineage)."""
        q = (query or '').strip()
        if not q:
            return []
        low = q.casefold()
        found = []
        for m in self.measures:
            if low in (m.get('id', '').casefold(), m.get('name', '').casefold()):
                found.append({'kind': 'measure', **m})
        for c in self.columns:
            if low in (c.get('id', '').casefold(), c.get('name', '').casefold(),
                       f"{c.get('table', '')}[{c.get('name', '')}]".casefold()):
                found.append({'kind': 'column', **c})
        for t in self.tables:
            if low in (t.get('id', '').casefold(), t.get('name', '').casefold()):
                found.append({'kind': 'table', **t})
        return found


# --------------------------------------------------------------------------- #
#  Чтение архива и JSON
# --------------------------------------------------------------------------- #

def _decode_json_bytes(raw: bytes) -> Any:
    """Декодирует JSON из байтов (UTF-16LE/BE с BOM и без, UTF-8)."""
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        text = raw.decode('utf-16')
    elif raw.startswith(codecs.BOM_UTF8):
        text = raw.decode('utf-8-sig')
    else:
        head = raw[:400]
        if head.count(b'\x00') > max(8, len(head) // 8):
            odd_zero = head[1::2].count(0)
            even_zero = head[::2].count(0)
            encoding = 'utf-16-le' if odd_zero >= even_zero else 'utf-16-be'
            text = raw.decode(encoding, errors='replace')
        else:
            try:
                text = raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                text = raw.decode('utf-16', errors='replace')
    text = text.replace('\x00', '').strip()
    if not text:
        raise PbitParseError("Пустой JSON внутри шаблона")
    return json.loads(text)


def _read_member_json(zf: zipfile.ZipFile, basename: str):
    """Читает JSON-часть архива по имени файла (в корне или во вложенной папке).
    
    Ищет файл по basename (например, 'DataModelSchema' или 'Layout').
    Поддерживает файлы с расширением .json (например, 'DataModelSchema.json').
    """
    target = basename.lower()
    target_json = (basename + '.json').lower()
    matches = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        path = info.filename.replace('\\', '/')
        name_lower = path.rsplit('/', 1)[-1].lower()
        if name_lower == target or name_lower == target_json:
            depth = path.count('/')
            matches.append((depth, path, info))
    if not matches:
        return None, None
    matches.sort(key=lambda item: (item[0], item[1]))
    _depth, path, info = matches[0]
    return _decode_json_bytes(zf.read(info)), path


def _member_names(zf: zipfile.ZipFile) -> set:
    names = set()
    for info in zf.infolist():
        if not info.is_dir():
            path = info.filename.replace('\\', '/')
            names.add(path.rsplit('/', 1)[-1].lower())
    return names


# --------------------------------------------------------------------------- #
#  Вспомогательные функции
# --------------------------------------------------------------------------- #

def _text(value: Any) -> str:
    """Строка из значения TMSL: строка или список строк."""
    if value is None:
        return ''
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif item is not None:
                parts.append(str(item))
        return ''.join(parts)
    if isinstance(value, str):
        return value
    return str(value)


def _is_system_table(name: str) -> bool:
    return (not name) or name.startswith(('DateTableTemplate', 'LocalDateTable'))


def _strip_dax(expr: str) -> str:
    """Убирает строки и комментарии DAX, чтобы искать ссылки на объекты."""
    if not expr:
        return ''
    text = re.sub(r'/\*.*?\*/', ' ', expr, flags=re.S)
    text = re.sub(r'//[^\n]*', ' ', text)
    text = re.sub(r'"(?:[^"]|"")*"', '""', text)
    return text


_TABLE_COL_RE = re.compile(
    r"(?:'((?:[^']|'')+)'\s*|([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*)\s*)?\[([^\]]+)\]"
)


def _normalize_name(name: str) -> str:
    return str(name or '').strip()


# --------------------------------------------------------------------------- #
#  Извлечение модели
# --------------------------------------------------------------------------- #

def _parse_model(root: Any, doc: PbitDocument) -> None:
    if not isinstance(root, dict):
        raise PbitParseError("DataModelSchema не является JSON-объектом")
    doc.compatibility_level = root.get('compatibilityLevel', root.get('compatibility_level'))
    model = root.get('model')
    if not isinstance(model, dict):
        database = root.get('database')
        if isinstance(database, dict) and isinstance(database.get('model'), dict):
            model = database.get('model')
        else:
            raise PbitParseError("В DataModelSchema нет раздела model")
    doc.model_name = str(model.get('name') or '')
    doc.culture = str(model.get('culture') or '')

    tables_raw = model.get('tables') or []
    table_no = 0
    column_no = 0
    measure_no = 0
    table_meta: List[Dict[str, Any]] = []

    for raw_table in tables_raw:
        if not isinstance(raw_table, dict):
            continue
        t_name = _normalize_name(raw_table.get('name'))
        if _is_system_table(t_name):
            continue
        table_no += 1
        t_id = f"S{table_no}"
        t_hidden = bool(raw_table.get('isHidden', False))
        table_meta.append({'name': t_name, 'hidden': t_hidden, 'columns': set()})

        hierarchies = []
        for raw_h in raw_table.get('hierarchies') or []:
            if not isinstance(raw_h, dict):
                continue
            h_name = _normalize_name(raw_h.get('name'))
            if not h_name:
                continue
            levels = []
            for raw_lvl in raw_h.get('levels') or []:
                if isinstance(raw_lvl, dict):
                    lvl_name = _normalize_name(raw_lvl.get('name'))
                    if lvl_name:
                        levels.append(lvl_name)
            hierarchies.append({'name': h_name, 'levels': levels})

        partitions = []
        for part in raw_table.get('partitions') or []:
            if not isinstance(part, dict):
                continue
            source = part.get('source') if isinstance(part.get('source'), dict) else {}
            partitions.append({
                'name': part.get('name') or '',
                'mode': part.get('mode') or '',
                'source_type': source.get('type') or '',
                'expression': _text(source.get('expression')),
            })
        storage_mode = partitions[0]['mode'] if partitions else ''
        if not storage_mode:
            storage_mode = str(raw_table.get('mode') or '')

        annotations: Dict[str, str] = {}
        for ann in raw_table.get('annotations') or []:
            if isinstance(ann, dict) and ann.get('name'):
                annotations[str(ann['name'])] = str(ann.get('value') or '')
        for prop in raw_table.get('extendedProperties') or []:
            if isinstance(prop, dict) and prop.get('name'):
                annotations.setdefault(str(prop['name']), str(prop.get('value') or ''))
        is_field_parameter = (
            annotations.get('PBI_ResultType') == 'FieldParameter'
            or 'ParameterMetadata' in annotations
        )

        calc_group = raw_table.get('calculationGroup')
        calc_items = []
        if isinstance(calc_group, dict):
            for item in calc_group.get('calculationItems') or []:
                if not isinstance(item, dict):
                    continue
                fmt_def = item.get('formatStringDefinition')
                fmt_expr = ''
                if isinstance(fmt_def, dict):
                    fmt_expr = _text(fmt_def.get('expression'))
                elif isinstance(fmt_def, str):
                    fmt_expr = fmt_def
                calc_items.append({
                    'name': _normalize_name(item.get('name')),
                    'expression': _text(item.get('expression')),
                    'ordinal': item.get('ordinal'),
                    'description': item.get('description') or '',
                    'format': fmt_expr,
                })
            doc.calculation_groups.append({
                'table': t_name,
                'precedence': calc_group.get('precedence'),
                'description': raw_table.get('description') or '',
                'items': calc_items,
            })

        table_entry = {
            'id': t_id,
            'name': t_name,
            'description': raw_table.get('description') or '',
            'hidden': t_hidden,
            'column_count': 0,
            'measure_count': 0,
            'hierarchy_count': len(hierarchies),
            'hierarchies': hierarchies,
            'partitions': partitions,
            'partition_count': len(partitions),
            'storage_mode': storage_mode,
            'is_field_parameter': is_field_parameter,
            'has_calculation_group': isinstance(calc_group, dict),
        }
        doc.tables.append(table_entry)

        for raw_col in raw_table.get('columns') or []:
            if not isinstance(raw_col, dict):
                continue
            c_name = _normalize_name(raw_col.get('name'))
            if not c_name:
                continue
            column_no += 1
            c_id = f"A{column_no}"
            table_meta[-1]['columns'].add(c_name.casefold())
            col_type = str(raw_col.get('type') or 'data')
            data_type = str(raw_col.get('dataType') or '')
            type_labels = {
                'int64': 'Целое число',
                'double': 'Десятичное число',
                'string': 'Строка',
                'dateTime': 'Дата/время',
                'boolean': 'Логическое',
                'currency': 'Денежный',
                'binary': 'Двоичный',
            }
            if col_type == 'calculated':
                value_type = 'Вычисляемый столбец'
            elif col_type == 'calculatedTableColumn':
                value_type = 'Столбец вычисляемой таблицы'
            elif col_type == 'rowNumber':
                value_type = 'Номер строки'
            else:
                value_type = type_labels.get(data_type, data_type or col_type)
            expr = _text(raw_col.get('expression'))
            doc.columns.append({
                'id': c_id,
                'table': t_name,
                'table_id': t_id,
                'name': c_name,
                'data_type': data_type,
                'type': col_type,
                'value_type': value_type,
                'description': raw_col.get('description') or '',
                'hidden': bool(raw_col.get('isHidden', False)),
                'format': raw_col.get('formatString') or '',
                'display_folder': raw_col.get('displayFolder') or '',
                'source_column': raw_col.get('sourceColumn') or '',
                'sort_by': raw_col.get('sortByColumn') or '',
                'data_category': raw_col.get('dataCategory') or '',
                'expression': expr,
                'dependencies': [],
            })
            table_entry['column_count'] += 1

        for raw_measure in raw_table.get('measures') or []:
            if not isinstance(raw_measure, dict):
                continue
            m_name = _normalize_name(raw_measure.get('name'))
            if not m_name:
                continue
            measure_no += 1
            expr = _text(raw_measure.get('expression'))
            fmt = raw_measure.get('formatString') or ''
            if not fmt:
                fsd = raw_measure.get('formatStringDefinition')
                if isinstance(fsd, dict):
                    fmt = _text(fsd.get('expression'))
            if not fmt:
                for ann in raw_measure.get('annotations') or []:
                    if isinstance(ann, dict) and ann.get('name') == 'Format':
                        fmt = str(ann.get('value') or '')
                        break
            doc.measures.append({
                'id': f"M{measure_no}",
                'table': t_name,
                'table_id': t_id,
                'name': m_name,
                'description': raw_measure.get('description') or '',
                'hidden': bool(raw_measure.get('isHidden', False)),
                'dax': expr,
                'format': fmt,
                'display_folder': raw_measure.get('displayFolder') or '',
                'dependencies': [],
            })
            table_entry['measure_count'] += 1

    # Связи
    for idx, raw_rel in enumerate(model.get('relationships') or [], 1):
        if not isinstance(raw_rel, dict):
            continue
        doc.relationships.append({
            'id': f"R{idx}",
            'name': raw_rel.get('name') or f"Связь {idx}",
            'from_table': raw_rel.get('fromTable') or '',
            'from_column': raw_rel.get('fromColumn') or '',
            'to_table': raw_rel.get('toTable') or '',
            'to_column': raw_rel.get('toColumn') or '',
            'active': bool(raw_rel.get('isActive', True)),
            'cardinality': str(raw_rel.get('fromCardinality') or ''),
            'to_cardinality': str(raw_rel.get('toCardinality') or ''),
            'cross_filter': str(raw_rel.get('crossFilteringBehavior') or ''),
        })

    # Источники данных и M-запросы модели
    for raw_ds in model.get('dataSources') or []:
        if not isinstance(raw_ds, dict):
            continue
        doc.data_sources.append({
            'name': raw_ds.get('name') or '',
            'type': raw_ds.get('type') or raw_ds.get('provider') or '',
            'connection': raw_ds.get('connectionString') or '',
            'description': raw_ds.get('description') or '',
        })
    for raw_expr in model.get('expressions') or []:
        if not isinstance(raw_expr, dict):
            continue
        doc.queries.append({
            'table': '',
            'partition': '',
            'name': raw_expr.get('name') or '',
            'kind': str(raw_expr.get('kind') or 'm'),
            'mode': '',
            'expression': _text(raw_expr.get('expression')),
            'description': raw_expr.get('description') or '',
        })
    for raw_table in tables_raw:
        if not isinstance(raw_table, dict):
            continue
        t_name = _normalize_name(raw_table.get('name'))
        if _is_system_table(t_name):
            continue
        for part in raw_table.get('partitions') or []:
            if not isinstance(part, dict):
                continue
            source = part.get('source')
            if not isinstance(source, dict):
                continue
            expr = _text(source.get('expression'))
            kind = str(source.get('type') or '')
            if not expr:
                continue
            doc.queries.append({
                'table': t_name,
                'partition': part.get('name') or '',
                'name': part.get('name') or '',
                'kind': kind,
                'mode': part.get('mode') or '',
                'expression': expr,
                'description': '',
            })

    # Роли и безопасность (RLS)
    for raw_role in model.get('roles') or []:
        if not isinstance(raw_role, dict):
            continue
        permissions = []
        for tp in raw_role.get('tablePermissions') or []:
            if not isinstance(tp, dict):
                continue
            permissions.append({
                'table': tp.get('name') or tp.get('table') or '',
                'filter': _text(tp.get('filterExpression')),
                'metadata_permission': tp.get('metadataPermission') or '',
            })
        doc.roles.append({
            'name': raw_role.get('name') or '',
            'description': raw_role.get('description') or '',
            'model_permission': raw_role.get('modelPermission') or '',
            'permissions': permissions,
        })

    _build_lineage(doc)


def _build_lineage(doc: PbitDocument) -> None:
    """Считает зависимости мер, столбцов и использования в визуалах."""
    measure_names = {m['name'].casefold(): m['name'] for m in doc.measures}
    tables = {t['name'].casefold(): t['name'] for t in doc.tables}
    columns_by_table: Dict[str, set] = {}
    for c in doc.columns:
        columns_by_table.setdefault(c['table'].casefold(), set()).add(c['name'].casefold())
    all_columns: Dict[str, List[str]] = {}
    for c in doc.columns:
        all_columns.setdefault(c['name'].casefold(), []).append(c['table'])

    def resolve_refs(expr: str, current_table: str, exclude_measure: str = ''):
        refs = []
        seen = set()
        for match in _TABLE_COL_RE.finditer(_strip_dax(expr or '')):
            table_raw = match.group(1) or match.group(2) or ''
            name = match.group(3) or ''
            table_raw = table_raw.replace("''", "'").strip()
            name = name.strip()
            if not name:
                continue
            kind = 'column'
            table_name = ''
            if table_raw:
                table_lookup = table_raw.casefold()
                table_name = tables.get(table_lookup, table_raw)
            elif name.casefold() in measure_names:
                kind = 'measure'
            elif name.casefold() in columns_by_table.get(current_table.casefold(), set()):
                table_name = current_table
            elif name.casefold() in all_columns and len(all_columns[name.casefold()]) == 1:
                table_name = all_columns[name.casefold()][0]
            elif name.casefold() in measure_names:
                kind = 'measure'
            else:
                # Неизвестная ссылка без таблицы: считаем мерой/полем.
                kind = 'measure' if not table_raw else 'column'
            if kind == 'measure':
                if name.casefold() in measure_names:
                    name = measure_names[name.casefold()]
                if exclude_measure and name.casefold() == exclude_measure.casefold():
                    continue
                label = name
                key = ('measure', label.casefold())
            else:
                label = f"{table_name}[{name}]" if table_name else f"[{name}]"
                key = ('column', label.casefold())
            if key in seen:
                continue
            seen.add(key)
            refs.append({'kind': kind, 'table': table_name, 'name': name, 'label': label})
        return refs

    # Зависимости мер
    measure_edges = []
    column_to_measures: Dict[str, List[str]] = {}
    for measure in doc.measures:
        refs = resolve_refs(measure.get('dax', ''), measure.get('table', ''),
                            exclude_measure=measure.get('name', ''))
        measure['dependencies'] = refs
        for ref in refs:
            if ref['kind'] == 'measure':
                target = doc.measure_by_name(ref['name'])
                if target:
                    measure_edges.append({
                        'from': target['name'],
                        'to': measure['name'],
                        'from_id': target.get('id', ''),
                        'to_id': measure.get('id', ''),
                    })
            else:
                column_to_measures.setdefault(ref['label'], []).append(measure['name'])

    # Зависимости вычисляемых столбцов
    for col in doc.columns:
        if not col.get('expression'):
            continue
        col['dependencies'] = resolve_refs(col['expression'], col.get('table', ''))

    # Использование в визуалах (заполняется после разбора Layout)
    doc.lineages = {
        'measure_edges': measure_edges,
        'column_to_measures': column_to_measures,
        'column_refs': [],
        'visual_usage': {},
    }


# --------------------------------------------------------------------------- #
#  Извлечение отчёта (Layout)
# --------------------------------------------------------------------------- #

def _extract_prototype_refs(single_visual: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Карта queryRef -> {kind, table, name} из prototypeQuery визуала."""
    refs: Dict[str, Dict[str, Any]] = {}
    if not isinstance(single_visual, dict):
        return refs
    pq = single_visual.get('prototypeQuery')
    if isinstance(pq, str):
        try:
            pq = json.loads(pq)
        except Exception:
            pq = {}
    if not isinstance(pq, dict):
        return refs
    aliases: Dict[str, str] = {}
    for item in pq.get('From') or []:
        if isinstance(item, dict) and item.get('Name'):
            aliases[item['Name']] = item.get('Entity') or item.get('Name')
    for sel in pq.get('Select') or []:
        if not isinstance(sel, dict):
            continue
        qref = sel.get('Name') or ''
        if not qref:
            continue
        if isinstance(sel.get('Column'), dict):
            col = sel['Column']
            src = ((col.get('Expression') or {}).get('SourceRef') or {})
            table = aliases.get(src.get('Source'), '') or src.get('Entity', '')
            refs[qref] = {'kind': 'column', 'table': table, 'name': col.get('Property') or ''}
        elif isinstance(sel.get('Measure'), dict):
            measure = sel['Measure']
            src = ((measure.get('Expression') or {}).get('SourceRef') or {})
            table = aliases.get(src.get('Source'), '') or src.get('Entity', '')
            refs[qref] = {'kind': 'measure', 'table': table,
                          'name': measure.get('Property') or ''}
        elif isinstance(sel.get('Aggregation'), dict):
            agg = sel['Aggregation']
            col = ((agg.get('Expression') or {}).get('Column') or {})
            if isinstance(col, dict):
                src = ((col.get('Expression') or {}).get('SourceRef') or {})
                table = aliases.get(src.get('Source'), '') or src.get('Entity', '')
                refs[qref] = {'kind': 'column', 'table': table,
                              'name': col.get('Property') or ''}
    return refs


def _extract_visual_title(config: Dict[str, Any], single_visual: Dict[str, Any]) -> str:
    containers = []
    for source in (single_visual.get('vcObjects'), single_visual.get('objects'),
                   config.get('vcObjects')):
        if isinstance(source, dict) and source.get('title'):
            containers.append(source.get('title'))
    for container in containers:
        if isinstance(container, list) and container:
            props = (container[0] or {}).get('properties') or {}
        elif isinstance(container, dict):
            props = container.get('properties') or {}
        else:
            continue
        text_obj = props.get('text') or {}
        if isinstance(text_obj, dict):
            expr = text_obj.get('expr') or {}
            if isinstance(expr, dict):
                literal = expr.get('Literal') or {}
                value = literal.get('Value') if isinstance(literal, dict) else ''
                if value:
                    return str(value).strip().strip("'")
    return ''


def _parse_diagram(raw: Any) -> Dict[str, Any]:
    """Разбирает DiagramLayout: координаты таблиц в окне «Модель»."""
    if not isinstance(raw, dict):
        return {}
    diagrams = raw.get('diagrams')
    diagram: Dict[str, Any] = {}
    if isinstance(diagrams, list):
        for item in diagrams:
            if isinstance(item, dict):
                diagram = item
                break
    elif isinstance(raw.get('nodes'), list):
        diagram = raw
    nodes = []
    for node in diagram.get('nodes') or []:
        if not isinstance(node, dict):
            continue
        location = node.get('location') if isinstance(node.get('location'), dict) else {}
        size = node.get('size') if isinstance(node.get('size'), dict) else {}
        table = str(node.get('nodeIndex') or node.get('name') or '').strip()
        if not table:
            continue
        def _f(value: Any) -> float:
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0
        nodes.append({
            'table': table,
            'x': _f(location.get('x')),
            'y': _f(location.get('y')),
            'width': _f(size.get('width')),
            'height': _f(size.get('height')),
            'z': int(_f(node.get('zIndex'))),
        })
    return {
        'name': str(diagram.get('name') or ''),
        'nodes': nodes,
    }


def _parse_layout(layout: Any, doc: PbitDocument) -> None:
    if not isinstance(layout, dict):
        doc.warnings.append("Layout не является JSON-объектом")
        return
    measure_lookup = {m['name'].casefold(): m for m in doc.measures}
    column_lookup = {}
    for c in doc.columns:
        column_lookup.setdefault(c['name'].casefold(), []).append(c)

    raw_report_filters = layout.get('filters')
    if isinstance(raw_report_filters, str):
        try:
            raw_report_filters = json.loads(raw_report_filters)
        except Exception:
            raw_report_filters = None
    doc.report_filter_count = (
        len(raw_report_filters) if isinstance(raw_report_filters, list) else 0
    )
    raw_bookmarks = layout.get('bookmarks')
    if isinstance(raw_bookmarks, str):
        try:
            raw_bookmarks = json.loads(raw_bookmarks)
        except Exception:
            raw_bookmarks = None
    if isinstance(raw_bookmarks, dict):
        raw_bookmarks = raw_bookmarks.get('bookmarks') or raw_bookmarks.get('items') or []
    doc.bookmarks = []
    for item in raw_bookmarks or []:
        if isinstance(item, str):
            doc.bookmarks.append(item)
        elif isinstance(item, dict):
            b_name = item.get('displayName') or item.get('name') or item.get('title')
            if b_name:
                doc.bookmarks.append(str(b_name))

    def split_query_ref(qref: str):
        qref = str(qref or '').strip()
        if qref.startswith('[') and qref.endswith(']'):
            return 'measure', '', qref[1:-1]
        if '.' in qref:
            table, name = qref.rsplit('.', 1)
            return 'column', table, name
        if qref.casefold() in measure_lookup:
            return 'measure', '', qref
        cols = column_lookup.get(qref.casefold()) or []
        if len(cols) == 1:
            return 'column', cols[0]['table'], cols[0]['name']
        return 'field', '', qref

    sections = layout.get('sections') or []
    for page_idx, section in enumerate(sections, 1):
        if not isinstance(section, dict):
            continue
        page_name = str(section.get('displayName') or section.get('name') or f"Страница {page_idx}")
        page_id = str(section.get('name') or f"page{page_idx}")
        width = section.get('width')
        height = section.get('height')
        hidden = bool(section.get('visibility') == 1)
        containers = section.get('visualContainers') or []
        page_filters = section.get('filters')
        if isinstance(page_filters, str):
            try:
                page_filters = json.loads(page_filters)
            except Exception:
                page_filters = None
        page_filter_count = len(page_filters) if isinstance(page_filters, list) else 0
        doc.pages.append({
            'index': page_idx,
            'name': page_name,
            'id': page_id,
            'hidden': hidden,
            'width': width,
            'height': height,
            'visual_count': len(containers),
            'filter_count': page_filter_count,
        })
        for vc_idx, vc in enumerate(containers, 1):
            if not isinstance(vc, dict):
                continue
            config = vc.get('config')
            if isinstance(config, str):
                try:
                    config = json.loads(config)
                except Exception:
                    doc.warnings.append(
                        f"Страница «{page_name}»: пропущен визуал с нечитаемым config"
                    )
                    config = {}
            if not isinstance(config, dict):
                config = {}
            single = config.get('singleVisual') or {}
            if not isinstance(single, dict):
                single = {}
            visual_type = str(single.get('visualType') or config.get('visualType') or 'unknown')
            visual_id = str(config.get('name') or '')
            if not visual_id:
                visual_id = f"x{vc.get('x', 0)}y{vc.get('y', 0)}"
            if not config.get('name') and not config.get('singleVisual'):
                visual_type = str(config.get('visualType') or visual_type)
            title = _extract_visual_title(config, single)
            proto_refs = _extract_prototype_refs(single)
            projections = single.get('projections') or {}
            fields = []
            if isinstance(projections, dict):
                for role, items in projections.items():
                    if not isinstance(items, list):
                        continue
                    for item_idx, item in enumerate(items, 1):
                        if not isinstance(item, dict):
                            continue
                        qref = item.get('queryRef') or ''
                        ref = proto_refs.get(qref)
                        if ref:
                            kind = ref['kind']
                            table = ref['table']
                            name = ref['name']
                        else:
                            kind, table, name = split_query_ref(qref)
                        if kind == 'measure':
                            m = measure_lookup.get(name.casefold())
                            if m:
                                table = table or m.get('table', '')
                                name = m['name']
                        elif kind == 'column':
                            cols = column_lookup.get(name.casefold()) or []
                            if not table and len(cols) == 1:
                                table = cols[0]['table']
                            if table and not name:
                                name = qref
                        display = item.get('displayName') or ''
                        if not display and qref:
                            display = name or qref
                        fields.append({
                            'role': str(role),
                            'order': item_idx,
                            'query_ref': qref,
                            'kind': kind,
                            'table': table,
                            'name': name,
                            'display': display,
                            'active': bool(item.get('active', True)),
                        })
            # для текстовых полей textbox: ищем литеральный текст
            text_content = ''
            if visual_type == 'textbox':
                objects = single.get('objects') or {}
                general = objects.get('general') if isinstance(objects, dict) else None
                if isinstance(general, list) and general:
                    props = (general[0] or {}).get('properties') or {}
                    text_obj = props.get('text') or {}
                    if isinstance(text_obj, dict):
                        val = (text_obj.get('expr') or {}).get('Literal', {}).get('Value', '')
                        if val:
                            try:
                                text_content = json.loads(str(val).strip("'"))
                            except Exception:
                                text_content = str(val).strip("'")
            # фильтры визуала (количество)
            filter_count = 0
            filters_obj = config.get('filters')
            if isinstance(filters_obj, str):
                try:
                    filters_obj = json.loads(filters_obj)
                except Exception:
                    filters_obj = None
            if isinstance(filters_obj, list):
                filter_count = len(filters_obj)
            elif isinstance(single.get('filters'), dict):
                filter_count = len(single.get('filters') or {})

            doc.visuals.append({
                'page': page_name,
                'page_id': page_id,
                'id': visual_id,
                'type': visual_type,
                'title': title,
                'x': vc.get('x', 0),
                'y': vc.get('y', 0),
                'width': vc.get('width', 0),
                'height': vc.get('height', 0),
                'z': vc.get('z', 0),
                'fields': fields,
                'filter_count': filter_count,
                'text': text_content,
                'hidden': bool(vc.get('isHidden') or single.get('isHidden')
                               or config.get('isHidden')),
            })

    # Использование мер и столбцов в визуалах
    usage: Dict[str, List[Dict[str, Any]]] = {}
    for visual in doc.visuals:
        for field in visual.get('fields') or []:
            kind = field.get('kind')
            name = field.get('name') or ''
            table = field.get('table') or ''
            if kind == 'measure':
                m = measure_lookup.get(name.casefold())
                key = f"measure:{m['id'] if m else name}"
            elif kind == 'column':
                key = f"column:{table}[{name}]"
            else:
                key = f"field:{name}"
            usage.setdefault(key, []).append({
                'page': visual.get('page', ''),
                'visual_id': visual.get('id', ''),
                'visual_type': visual.get('type', ''),
                'role': field.get('role', ''),
                'title': visual.get('title', ''),
            })
    doc.lineages['visual_usage'] = usage

    # Фокусные ссылки столбцов: визуалы + меры
    doc.lineages['column_refs'] = [
        {'column': ref_key, 'measures': measures, 'visuals': usage.get(
            'column:' + ref_key.replace(' ', ''), [])}
        for ref_key, measures in (doc.lineages.get('column_to_measures') or {}).items()
    ]


# --------------------------------------------------------------------------- #
#  Публичная точка входа
# --------------------------------------------------------------------------- #

def parse_pbit(path: str) -> PbitDocument:
    """Читает файл .pbit и возвращает PbitDocument."""
    doc = PbitDocument(source_path=path, generated_at=datetime.now().strftime('%d.%m.%Y %H:%M:%S'))
    try:
        zf = zipfile.ZipFile(path, 'r')
    except FileNotFoundError as exc:
        raise PbitParseError(f"Файл не найден: {path}") from exc
    except zipfile.BadZipFile as exc:
        raise PbitParseError(
            "Файл повреждён или не является шаблоном Power BI (.pbit)"
        ) from exc
    with zf:
        members = _member_names(zf)
        model_data, model_member = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                raise PbitParseError(
                    "Файл .pbix содержит модель с данными в двоичном формате. "
                    "Сначала преобразуйте его в шаблон .pbit "
                    "(кнопка «Скачать шаблон .pbit» через pbi-tools)."
                )
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не шаблон .pbit"
            )
        layout_data, layout_member = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("В шаблоне не найден Layout (макет отчёта)")
        diagram_data, _ = _read_member_json(zf, 'DiagramLayout')

    _parse_model(model_data, doc)
    if layout_data is not None:
        _parse_layout(layout_data, doc)
    doc.diagram = _parse_diagram(diagram_data)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
        'roles': len(doc.roles),
        'calculation_groups': len(doc.calculation_groups),
        'bookmarks': len(doc.bookmarks),
    }
    return doc


_TYPE_LABELS = {
    'int64': 'Целое число',
    'double': 'Десятичное число',
    'string': 'Строка',
    'dateTime': 'Дата/время',
    'boolean': 'Логическое',
    'currency': 'Денежный',
    'binary': 'Двоичный',
}


def _frame_records(frame: Any) -> List[Dict[str, Any]]:
    """DataFrame (или None) в список словарей."""
    if frame is None:
        return []
    try:
        if getattr(frame, 'empty', False):
            return []
        return list(frame.to_dict('records'))
    except (AttributeError, TypeError, ValueError):
        return []


def _parse_model_with_pbixray(path: str, doc: PbitDocument) -> bool:
    """Читает бинарный DataModel через необязательный пакет pbixray.

    Возвращает True, если модель прочитана. Если пакета нет или чтение
    не удалось — добавляет предупреждение и возвращает False.
    """
    try:
        from pbixray import PBIXRay
    except ImportError:
        doc.warnings.append(
            "Бинарный DataModel присутствует, JSON DataModelSchema отсутствует. "
            "Документация строится по Layout без модели: установите pbixray "
            "(pip install pbixray) для чтения модели."
        )
        return False
    try:
        reader = PBIXRay(path)
    except Exception as exc:
        doc.warnings.append(f"Не удалось открыть модель PBIX через pbixray: {exc}")
        return False
    try:
        schema_rows = _frame_records(getattr(reader, 'schema', None))
        measures_rows = _frame_records(getattr(reader, 'dax_measures', None))
        dax_columns_rows = _frame_records(getattr(reader, 'dax_columns', None))
        dax_tables_rows = _frame_records(getattr(reader, 'dax_tables', None))
        rel_rows = _frame_records(getattr(reader, 'relationships', None))
        query_rows = _frame_records(getattr(reader, 'power_query', None))
        try:
            rls_rows = _frame_records(getattr(reader, 'rls', None))
        except Exception:
            rls_rows = []
    finally:
        try:
            reader.close()
        except Exception:
            pass

    dax_columns: Dict[tuple, str] = {}
    for row in dax_columns_rows:
        table = _normalize_name(row.get('TableName'))
        col = _normalize_name(row.get('Name') or row.get('ColumnName'))
        if table and col:
            dax_columns[(table.casefold(), col.casefold())] = _text(row.get('Expression'))

    tables_by_name: Dict[str, Dict[str, Any]] = {}

    def ensure_table(name: str) -> Dict[str, Any]:
        key = name.casefold()
        entry = tables_by_name.get(key)
        if entry is None:
            entry = {
                'id': f"S{len(doc.tables) + 1}",
                'name': name,
                'description': '',
                'hidden': False,
                'column_count': 0,
                'measure_count': 0,
                'hierarchy_count': 0,
            }
            doc.tables.append(entry)
            tables_by_name[key] = entry
        return entry

    column_no = 0
    for row in schema_rows:
        t_name = _normalize_name(row.get('TableName'))
        c_name = _normalize_name(row.get('ColumnName'))
        if not t_name or not c_name or _is_system_table(t_name):
            continue
        table_entry = ensure_table(t_name)
        data_type = str(row.get('PandasDataType') or row.get('DataType') or '')
        expr = dax_columns.get((t_name.casefold(), c_name.casefold()), '')
        column_no += 1
        doc.columns.append({
            'id': f"A{column_no}",
            'table': table_entry['name'],
            'table_id': table_entry['id'],
            'name': c_name,
            'data_type': data_type,
            'type': 'calculated' if expr else 'data',
            'value_type': ('Вычисляемый столбец' if expr
                           else _TYPE_LABELS.get(data_type, data_type or 'data')),
            'description': '',
            'hidden': False,
            'format': '',
            'display_folder': '',
            'source_column': '',
            'sort_by': '',
            'data_category': '',
            'expression': expr,
            'dependencies': [],
        })
        table_entry['column_count'] += 1

    measure_no = 0
    for row in measures_rows:
        m_name = _normalize_name(row.get('Name'))
        if not m_name:
            continue
        t_name = _normalize_name(row.get('TableName')) or 'Меры'
        table_entry = ensure_table(t_name)
        measure_no += 1
        doc.measures.append({
            'id': f"M{measure_no}",
            'table': table_entry['name'],
            'table_id': table_entry['id'],
            'name': m_name,
            'description': row.get('Description') or '',
            'hidden': False,
            'dax': _text(row.get('Expression')),
            'format': str(row.get('FormatString') or ''),
            'display_folder': str(row.get('DisplayFolder') or ''),
            'dependencies': [],
        })
        table_entry['measure_count'] += 1

    for row in query_rows:
        t_name = _normalize_name(row.get('TableName'))
        expr = _text(row.get('Expression'))
        if not t_name or not expr:
            continue
        doc.queries.append({
            'table': t_name,
            'partition': '',
            'name': t_name,
            'kind': 'm',
            'mode': '',
            'expression': expr,
            'description': '',
        })
    for row in dax_tables_rows:
        t_name = _normalize_name(row.get('TableName'))
        expr = _text(row.get('Expression'))
        if not t_name or not expr:
            continue
        ensure_table(t_name)
        doc.queries.append({
            'table': t_name,
            'partition': '',
            'name': t_name,
            'kind': 'calculated',
            'mode': '',
            'expression': expr,
            'description': '',
        })

    for idx, row in enumerate(rel_rows, 1):
        doc.relationships.append({
            'id': f"R{idx}",
            'name': f"Связь {idx}",
            'from_table': str(row.get('FromTableName') or ''),
            'from_column': str(row.get('FromColumnName') or ''),
            'to_table': str(row.get('ToTableName') or ''),
            'to_column': str(row.get('ToColumnName') or ''),
            'active': bool(row.get('IsActive', True)),
            'cardinality': str(row.get('Cardinality') or ''),
            'to_cardinality': '',
            'cross_filter': str(row.get('CrossFilteringBehavior') or ''),
        })

    roles_by_name: Dict[str, Dict[str, Any]] = {}
    for row in rls_rows:
        role_name = str(row.get('RoleName') or '')
        if not role_name:
            continue
        role = roles_by_name.setdefault(role_name, {
            'name': role_name,
            'description': row.get('RoleDescription') or '',
            'model_permission': '',
            'permissions': [],
        })
        table_name = str(row.get('TableName') or '')
        if table_name:
            role['permissions'].append({
                'table': table_name,
                'filter': _text(row.get('FilterExpression')),
                'metadata_permission': str(row.get('MetadataPermission') or ''),
            })
    doc.roles = list(roles_by_name.values())

    _build_lineage(doc)
    return True


def parse_pbix(path: str) -> PbitDocument:
    """Читает файл .pbix и возвращает PbitDocument.

    Читает ZIP-архив PBIX:
    - Layout.json — структура отчёта;
    - DataModelSchema.json — модель, если она есть как JSON;
    - бинарный DataModel — через pbixray, если пакет установлен.

    Если модель прочитать не удалось, документация строится только по Layout
    (визуалы, страницы, поля), без таблиц и мер.
    """
    doc = PbitDocument(source_path=path, generated_at=datetime.now().strftime('%d.%m.%Y %H:%M:%S'))
    try:
        zf = zipfile.ZipFile(path, 'r')
    except FileNotFoundError as exc:
        raise PbitParseError(f"Файл не найден: {path}") from exc
    except zipfile.BadZipFile as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names(zf)
        doc.file_kind = 'pbix'

        # Извлекаем DataModelSchema.json если есть (не бинарный)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None and 'datamodel' not in members:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )

        # Извлекаем Layout.json
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("В отчёте не найден Layout (макет отчёта)")
        diagram_data, _ = _read_member_json(zf, 'DiagramLayout')

        # Парсим модель если есть
        if model_data is not None:
            _parse_model(model_data, doc)
        elif 'datamodel' in members:
            _parse_model_with_pbixray(path, doc)

        # Парсим Layout если есть
        if layout_data is not None:
            _parse_layout(layout_data, doc)
        doc.diagram = _parse_diagram(diagram_data)

    # Статистика
    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
        'roles': len(doc.roles),
        'calculation_groups': len(doc.calculation_groups),
        'bookmarks': len(doc.bookmarks),
    }
    
    return doc


__all__ = ["PbitDocument", "PbitParseError", "parse_pbit"]
