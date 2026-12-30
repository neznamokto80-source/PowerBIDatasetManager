#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Самостоятельный конвертер PBIX в .pbit: модель + Layout, без сторонних EXE.

Стратегия (вариант 1):
  - PBIX — ZIP, внутри:
    * Report/Layout.json (XML-описание) — парсим (UTF-8 + такты UTF-16)
    * DataModelSchema.json (есть в PBIX) — парсим (UTF-16 / UTF-8)
  - Без XPress9: не читаем бинарный DataModel (требует распаковку XPress9/A), не нужен для построения документации.
  - Класс PBITConverter — чисто Python, без зависимостей.
  - Ядро: при наличии Layout.json и DataModelSchema.json, создаёт новое ZIP-архив:
    * DataModelSchema.json (готовый из PBIX)
    * Report/Layout.json (готовый из PBIX)
  - Популярный пакет использует zipfile.
  - Парсер UTF-16/UTF-8.

Версия 1.2.0+
"""

from __future__ import annotations

import codecs
import io
import json
import os
import re
import struct
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, Optional, Tuple


class PbitParseError(Exception):
    """Ошибка при чтении .pbit."""


class PbixToPbitError(PbitParseError):
    """Ошибка конвертации PBIX в .pbit."""


@dataclass
class PbitDocument:
    source_path: str
    file_kind: str = "pbit"  # pbit | pbix | unknown
    generated_at: str = ""
    compatibility_level: Optional[Any] = None
    model_name: str = ""
    data_model_present: bool = True
    tables: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    measures: list = field(default_factory=list)
    relationships: list = field(default_factory=list)
    data_sources: list = field(default_factory=list)
    queries: list = field(default_factory=list)
    pages: list = field(default_factory=list)
    visuals: list = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)
    lineages: Dict[str, Any] = field(default_factory=dict)
    warnings: list = field(default_factory=list)


def _decode_json_bytes(raw: bytes) -> Any:
    """Декодирует JSON из байтов (UTF-16LE/BE с BOM и без, UTF-8)."""
    if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
        text = raw.decode('utf-16')
    elif raw.startswith(b'\xef\xbb\xbf'):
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


def _normalize_name(name: str) -> str:
    return str(name or '').strip()


def _is_system_table(name: str) -> bool:
    return not name or name.startswith(('DateTableTemplate', 'LocalDateTable'))


def _text(value: Any) -> str:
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


def _strip_dax(expr: str) -> str:
    if not expr:
        return ''
    text = re.sub(r'/\*.*?\*/', ' ', expr, flags=re.S)
    text = re.sub(r'//[^\n]*', ' ', text)
    text = re.sub(r'"(?:[^"]|"")*"', '""', text)
    return text


_TABLE_COL_RE = re.compile(
    r"(?:'((?:[^']|'')+)'\s*|([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*)\s*)?\[([^\]]+)\]"
)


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

    tables_raw = model.get('tables') or []
    table_no = 0
    column_no = 0
    measure_no = 0
    table_meta: list = []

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
        table_entry = {
            'id': t_id,
            'name': t_name,
            'description': raw_table.get('description') or '',
            'hidden': t_hidden,
            'column_count': 0,
            'measure_count': 0,
            'hierarchy_count': len(raw_table.get('hierarchies') or []),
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


def _build_lineage(doc: PbitDocument) -> None:
    """Считает зависимости мер, столбцов и использования в визуалах."""
    measure_names = {m['name'].casefold(): m['name'] for m in doc.measures}
    tables = {t['name'].casefold(): t['name'] for t in doc.tables}
    columns_by_table: Dict[str, set] = {}
    for c in doc.columns:
        columns_by_table.setdefault(c['table'].casefold(), set()).add(c['name'].casefold())
    all_columns: Dict[str, list] = {}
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
    column_to_measures: Dict[str, list] = {}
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


def _parse_layout(layout: Any, doc: PbitDocument) -> None:
    if not isinstance(layout, dict):
        doc.warnings.append("Layout не является JSON-объектом")
        return
    measure_lookup = {m['name'].casefold(): m for m in doc.measures}
    column_lookup = {}
    for c in doc.columns:
        column_lookup.setdefault(c['name'].casefold(), []).append(c)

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
        hidden = bool(section.get('visibility') == 1 or section.get('displayOption') == 1)
        containers = section.get('visualContainers') or []
        doc.pages.append({
            'index': page_idx,
            'name': page_name,
            'id': page_id,
            'hidden': hidden,
            'width': width,
            'height': height,
            'visual_count': len(containers),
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
            })

    # Использование мер и столбцов в визуалах
    usage: Dict[str, list] = {}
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


def parse_pbit(path: str) -> PbitDocument:
    """Читает файл .pbit и возвращает PbitDocument."""
    doc = PbitDocument(source_path=path, generated_at=datetime.now().strftime('%d.%m.%Y %H:%M:%S'))
    try:
        zf = zipfile.ZipFile(path, 'r')
    except FileNotFoundError as exc:
        raise PbixToPbitError(f"Файл не найден: {path}") from exc
    except zipfile.BadZipFile as exc:
        raise PbixToPbitError(
            "Файл повреждён или не является шаблоном Power BI (.pbit)"
        ) from exc
    with zf:
        members = _member_names(zf)
        model_data, model_member = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                raise PbixToPbitError(
                    "Файл .pbix содержит модель с данными в двоичном формате. "
                    "Сначала преобразуйте его в шаблон .pbit "
                    "(кнопка «Скачать шаблон .pbit» через pbi-tools)."
                )
            raise PbixToPbitError(
                "В архиве не найден DataModelSchema — это не шаблон .pbit"
            )
        layout_data, layout_member = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("В шаблоне не найден Layout (макет отчёта)")

    _parse_model(model_data, doc)
    if layout_data is not None:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def convert_pbix_to_pbit(path: str, out_path: str) -> str:
    """Конвертирует PBIX в .pbit чистым Python.

    Вариант 1: читает ZIP PBIX, извлекает DataModelSchema.json и Layout.json,
    создаёт новый ZIP-архив .pbit.

    Если в PBIX только бинарный DataModel (нет JSON DataModelSchema),
    конвертация невозможна без pbi-tools (распаковка XPress9/A).
    """
    try:
        pbix_content = open(path, 'rb').read()
    except FileNotFoundError as exc:
        raise PbixToPbitError(f"Файл не найден: {path}") from exc
    if not pbix_content:
        raise PbixToPbitError("Файл пуст")
    return _build_simple_pbit(pbix_content, out_path)


def _parse_layout_simple(obj: Any) -> list:
    """Разбирает Layout и возвращает список страниц/визуалов (без мер и источников)."""
    if not isinstance(obj, dict):
        raise PbitParseError("Layout не является JSON-объектом")
    sections = obj.get('sections') or []
    pages = []
    for page_idx, section in enumerate(sections, 1):
        if not isinstance(section, dict):
            continue
        p_name = str(section.get('displayName') or section.get('name') or f"Страница {page_idx}")
        p_id = str(section.get('name') or f"page{page_idx}")
        containers = section.get('visualContainers') or []
        pages.append({
            'index': page_idx,
            'name': p_name,
            'id': p_id,
            'width': section.get('width'),
            'height': section.get('height'),
            'visual_count': len(containers),
            'visuals': [
                {
                    'id': str(vc.get('config', {}).get('name', f"x{vc.get('x',0)}y{vc.get('y',0)}")),
                    'type': str((vc.get('config', {}) or {}).get('singleVisual', {}).get('visualType', 'unknown')),
                    'title': '',
                    'x': vc.get('x', 0),
                    'y': vc.get('y', 0),
                }
                for vc in containers if isinstance(vc, dict)
            ],
        })
    return pages


def _parse_model_simple(obj: Any) -> Tuple[list, list, list, list, list]:
    """Разбирает DataModelSchema и возвращает кортеж: таблицы, столбцы, меры, связи, источники."""
    if not isinstance(obj, dict):
        raise PbitParseError("DataModelSchema не является JSON-объектом")
    model = obj.get('model')
    if not isinstance(model, dict):
        database = obj.get('database')
        if isinstance(database, dict) and isinstance(database.get('model'), dict):
            model = database.get('model')
        else:
            raise PbitParseError("В DataModelSchema нет раздела model")

    tables = []
    columns = []
    measures = []
    relationships = []
    data_sources = []

    tables_raw = model.get('tables') or []
    for raw_table in tables_raw:
        if not isinstance(raw_table, dict):
            continue
        t_name = _normalize_name(raw_table.get('name'))
        if _is_system_table(t_name):
            continue
        tables.append({
            'id': 'T' + str(len(tables) + 1),
            'name': t_name,
            'description': str(raw_table.get('description') or ''),
            'hidden': bool(raw_table.get('isHidden', False)),
            'column_count': 0,
            'measure_count': 0,
        })
        for raw_col in raw_table.get('columns') or []:
            if not isinstance(raw_col, dict):
                continue
            c_name = _normalize_name(raw_col.get('name'))
            if not c_name:
                continue
            columns.append({
                'id': 'C' + str(len(columns) + 1),
                'table': t_name,
                'name': c_name,
                'data_type': str(raw_col.get('dataType') or ''),
                'value_type': str(raw_col.get('type') or 'data'),
                'description': str(raw_col.get('description') or ''),
                'hidden': bool(raw_col.get('isHidden', False)),
                'format': str(raw_col.get('formatString') or ''),
                'display_folder': str(raw_col.get('displayFolder') or ''),
                'source_column': str(raw_col.get('sourceColumn') or ''),
                'sort_by': str(raw_col.get('sortByColumn') or ''),
                'data_category': str(raw_col.get('dataCategory') or ''),
                'expression': _text(raw_col.get('expression')),
                'dependencies': [],
            })
            tables[-1]['column_count'] += 1

        for raw_measure in raw_table.get('measures') or []:
            if not isinstance(raw_measure, dict):
                continue
            m_name = _normalize_name(raw_measure.get('name'))
            if not m_name:
                continue
            measures.append({
                'id': 'M' + str(len(measures) + 1),
                'table': t_name,
                'name': m_name,
                'description': str(raw_measure.get('description') or ''),
                'hidden': bool(raw_measure.get('isHidden', False)),
                'dax': _text(raw_measure.get('expression')),
                'format': str(raw_measure.get('formatString') or ''),
                'display_folder': str(raw_measure.get('displayFolder') or ''),
                'dependencies': [],
            })
            tables[-1]['measure_count'] += 1

    for idx, raw_rel in enumerate(model.get('relationships') or [], 1):
        if not isinstance(raw_rel, dict):
            continue
        relationships.append({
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

    for raw_ds in model.get('dataSources') or []:
        if not isinstance(raw_ds, dict):
            continue
        data_sources.append({
            'name': raw_ds.get('name') or '',
            'type': raw_ds.get('type') or raw_ds.get('provider') or '',
            'connection': raw_ds.get('connectionString') or '',
            'description': raw_ds.get('description') or '',
        })

    return tables, columns, measures, relationships, data_sources


def _build_pbix_document(pbix_content: bytes, doc: PbitDocument) -> PbitDocument:
    """Читает PBIX и заполняет PbitDocument моделью и Layout."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names(zf)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _build_simple_document(pbix_content: bytes, doc: PbitDocument) -> PbitDocument:
    """Строит минимальный PbitDocument без распаковки DataModel и без Layout."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names(zf)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model_simple(model_data, doc)
    if layout_data:
        doc.pages = _parse_layout_simple(layout_data)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _read_report_content(path: str) -> bytes:
    """Читает содержимое отчёта PBIRS (файл .pbix или .rdl)."""
    with open(path, 'rb') as f:
        return f.read()


def convert_pbix_to_pbit(path: str, out_path: str) -> str:
    """Конвертирует PBIX в .pbit чистым Python.

    Вариант 1: читает ZIP PBIX, извлекает DataModelSchema.json и Layout.json,
    создаёт новый ZIP-архив .pbit.

    Если в PBIX только бинарный DataModel (нет JSON DataModelSchema),
    конвертация невозможна без pbi-tools (распаковка XPress9/A).
    """
    try:
        pbix_content = open(path, 'rb').read()
    except FileNotFoundError as exc:
        raise PbixToPbitError(f"Файл не найден: {path}") from exc
    if not pbix_content:
        raise PbixToPbitError("Файл пуст")
    return _build_simple_pbit(pbix_content, out_path)


def _read_pbix_archive(content: bytes) -> Tuple[Optional[Any], Optional[Any]]:
    """Извлекает из PBIX JSON-модель и Layout (если есть)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc
    with zf:
        members = _member_names(zf)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _member_names_simple(zf: zipfile.ZipFile) -> set:
    names = set()
    for info in zf.infolist():
        if not info.is_dir():
            path = info.filename.replace('\\', '/')
            names.add(path.rsplit('/', 1)[-1].lower())
    return names


def _read_member_json_simple(zf: zipfile.ZipFile, basename: str):
    target = basename.lower()
    matches = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        path = info.filename.replace('\\', '/')
        if path.rsplit('/', 1)[-1].lower() == target:
            depth = path.count('/')
            matches.append((depth, path, info))
    if not matches:
        return None, None
    matches.sort(key=lambda item: (item[0], item[1]))
    _depth, path, info = matches[0]
    return _decode_json_bytes(zf.read(info)), path


def _read_layout_only(zf: zipfile.ZipFile):
    """Читает Layout и возвращает список страниц/визуалов (без модельных данных)."""
    members = _member_names_simple(zf)
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        raise PbitParseError("В отчёте не найден Layout (макет отчёта)")
    pages = _parse_layout_simple(layout_data)
    return pages


def _read_model_only(zf: zipfile.ZipFile):
    """Читает DataModelSchema и возвращает кортеж (таблицы, столбцы, меры, связи, источники)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    if model_data:
        tables, columns, measures, relationships, data_sources = _parse_model_simple(model_data)
    else:
        tables, columns, measures, relationships, data_sources = [], [], [], [], []

    return tables, columns, measures, relationships, data_sources


def _read_report_data(zf: zipfile.ZipFile):
    """Читает файл отчёта и возвращает (модель, layout, member_names)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _build_pbit_from_pbix(pbix_content: bytes, out_path: str) -> str:
    """Создаёт .pbit-архив из PBIX бинарных данных.

    Использует чистый Python:
    - распаковать ZIP PBIX
    - прочитать DataModelSchema (если есть, иначе ошибка)
    - прочитать Layout (если есть)
    - собрать новый ZIP с:
      * DataModelSchema.json
      * Report/Layout.json
    - сохранить в out_path
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names(zf)
        model_data, model_member = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                raise PbitParseError(
                    "PBIX содержит бинарную модель DataModel. "
                    "Конвертация без pbi-tools (XPress9) невозможна."
                )
            raise PbitParseError("В архиве не найден DataModelSchema — это не .pbix")

        layout_data, layout_member = _read_member_json(zf, 'Layout')
        if layout_data is None:
            raise PbitParseError("В отчёте не найден Layout (макет отчёта)")

    # Кодируем JSON в UTF-16LE с BOM
    import codecs
    model_bytes = codecs.BOM_UTF16_LE + json.dumps(model_data, ensure_ascii=False).encode('utf-16-le')
    layout_bytes = codecs.BOM_UTF16_LE + json.dumps(layout_data, ensure_ascii=False).encode('utf-16-le')

    # Записываем ZIP
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as out_zf:
        out_zf.writestr('DataModelSchema.json', model_bytes)
        out_zf.writestr('Layout.json', layout_bytes)

    return out_path


def _safe_filename(name: str) -> str:
    """Убирает запрещённые символы из имени файла."""
    name = str(name or 'report').strip() or 'report'
    for ch in '<>:\"/\\|?*':
        name = name.replace(ch, '_')
    return name.rstrip(' .') or 'report'


def _pbixray_records(frame: Any) -> list:
    """DataFrame (или None) в список словарей."""
    if frame is None:
        return []
    try:
        if getattr(frame, 'empty', False):
            return []
        return list(frame.to_dict('records'))
    except (AttributeError, TypeError, ValueError):
        return []


def _pandas_to_tmsl_type(value: Any) -> str:
    """Тип pandas из pbixray в тип TMSL."""
    text = str(value or '').lower()
    if text.startswith(('int', 'uint')):
        return 'int64'
    if text.startswith(('float', 'double')):
        return 'double'
    if text.startswith('datetime'):
        return 'dateTime'
    if text.startswith('bool'):
        return 'boolean'
    if 'decimal' in text or 'currency' in text:
        return 'currency'
    return 'string'


def _model_schema_from_pbixray(pbix_path: str) -> Optional[dict]:
    """Собирает DataModelSchema из бинарного DataModel через pbixray.

    Возвращает словарь DataModelSchema или None, если pbixray недоступен
    или не смог прочитать модель.
    """
    try:
        from pbixray import PBIXRay
    except ImportError:
        return None
    try:
        reader = PBIXRay(pbix_path)
    except Exception:
        return None
    try:
        schema = _pbixray_records(getattr(reader, 'schema', None))
        measures = _pbixray_records(getattr(reader, 'dax_measures', None))
        dax_columns = _pbixray_records(getattr(reader, 'dax_columns', None))
        dax_tables = _pbixray_records(getattr(reader, 'dax_tables', None))
        relationships = _pbixray_records(getattr(reader, 'relationships', None))
        queries = _pbixray_records(getattr(reader, 'power_query', None))
        try:
            rls = _pbixray_records(getattr(reader, 'rls', None))
        except Exception:
            rls = []
    finally:
        try:
            reader.close()
        except Exception:
            pass

    tables: Dict[str, Dict[str, Any]] = {}
    order: list = []

    def table(name: str) -> Dict[str, Any]:
        if name not in tables:
            tables[name] = {'name': name, 'columns': [], 'measures': [], 'partitions': []}
            order.append(name)
        return tables[name]

    dax_col_map = {
        (str(r.get('TableName') or ''), str(r.get('ColumnName') or r.get('Name') or '')): r
        for r in dax_columns
    }
    for row in schema:
        t_name = str(row.get('TableName') or '').strip()
        c_name = str(row.get('ColumnName') or '').strip()
        if not t_name or not c_name:
            continue
        entry = table(t_name)
        dcol = dax_col_map.get((t_name, c_name))
        col: Dict[str, Any] = {
            'name': c_name,
            'dataType': _pandas_to_tmsl_type(row.get('PandasDataType') or row.get('DataType')),
        }
        if dcol is not None:
            col['type'] = 'calculated'
            expr = dcol.get('Expression')
            if expr:
                col['expression'] = [str(expr)]
        entry['columns'].append(col)

    for row in dax_columns:
        t_name = str(row.get('TableName') or '').strip()
        c_name = str(row.get('ColumnName') or row.get('Name') or '').strip()
        if not t_name or not c_name:
            continue
        entry = table(t_name)
        if not any(c['name'] == c_name for c in entry['columns']):
            entry['columns'].append({
                'name': c_name,
                'dataType': 'string',
                'type': 'calculated',
                'expression': [str(row.get('Expression') or '')],
            })

    for row in measures:
        t_name = str(row.get('TableName') or '').strip() or 'Меры'
        m_name = str(row.get('Name') or '').strip()
        if not m_name:
            continue
        measure: Dict[str, Any] = {
            'name': m_name,
            'expression': [str(row.get('Expression') or '')],
        }
        if row.get('Description'):
            measure['description'] = str(row.get('Description'))
        if row.get('DisplayFolder'):
            measure['displayFolder'] = str(row.get('DisplayFolder'))
        table(t_name)['measures'].append(measure)

    for row in queries:
        t_name = str(row.get('TableName') or '').strip()
        expr = row.get('Expression')
        if t_name and expr:
            table(t_name)['partitions'].append({
                'name': t_name,
                'mode': 'import',
                'source': {'type': 'm', 'expression': [str(expr)]},
            })

    for row in dax_tables:
        t_name = str(row.get('TableName') or '').strip()
        expr = row.get('Expression')
        if t_name and expr:
            table(t_name)['partitions'].append({
                'name': 'Calculated',
                'mode': 'import',
                'source': {'type': 'calculated', 'expression': [str(expr)]},
            })

    model: Dict[str, Any] = {
        'name': 'Model',
        'tables': [tables[name] for name in order],
        'relationships': [],
        'roles': [],
    }
    for idx, row in enumerate(relationships, 1):
        card = str(row.get('Cardinality') or '')
        from_card, to_card = ('', '')
        if ':' in card:
            from_card, to_card = card.split(':', 1)
        model['relationships'].append({
            'name': f"Связь {idx}",
            'fromTable': str(row.get('FromTableName') or ''),
            'fromColumn': str(row.get('FromColumnName') or ''),
            'toTable': str(row.get('ToTableName') or ''),
            'toColumn': str(row.get('ToColumnName') or ''),
            'isActive': bool(row.get('IsActive', True)),
            'fromCardinality': from_card,
            'toCardinality': to_card,
            'crossFilteringBehavior': str(row.get('CrossFilteringBehavior') or ''),
        })

    roles: Dict[str, Dict[str, Any]] = {}
    for row in rls:
        role_name = str(row.get('RoleName') or '').strip()
        if not role_name:
            continue
        role = roles.setdefault(role_name, {
            'name': role_name,
            'description': str(row.get('RoleDescription') or ''),
            'modelPermission': 'read',
            'tablePermissions': [],
        })
        t_name = str(row.get('TableName') or '').strip()
        if t_name:
            role['tablePermissions'].append({
                'name': t_name,
                'filterExpression': [str(row.get('FilterExpression') or '')],
                'metadataPermission': str(row.get('MetadataPermission') or ''),
            })
    model['roles'] = list(roles.values())

    return {'compatibilityLevel': 1550, 'model': model}


def _build_simple_pbit(pbix_content: bytes, out_path: str) -> str:
    """Создаёт мини-.pbit с моделью и Layout (без данных).

    Читает ZIP PBIX, берёт JSON-модель DataModelSchema и Layout и собирает
    новый ZIP .pbit без внешних EXE. Если модель в PBIX бинарная (DataModel),
    DataModelSchema восстанавливается через pbixray.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbixToPbitError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names(zf)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                import tempfile
                tmp_pbix = tempfile.NamedTemporaryFile(suffix='.pbix', delete=False)
                try:
                    tmp_pbix.write(pbix_content)
                    tmp_pbix.close()
                    model_data = _model_schema_from_pbixray(tmp_pbix.name)
                finally:
                    try:
                        os.unlink(tmp_pbix.name)
                    except OSError:
                        pass
                if model_data is None:
                    raise PbixToPbitError(
                        "PBIX содержит бинарную модель DataModel. "
                        "Для конвертации в .pbit установите пакет pbixray "
                        "(pip install pbixray)."
                    )
            else:
                raise PbixToPbitError("В архиве не найден DataModelSchema — это не .pbix")

        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            raise PbixToPbitError("В отчёте не найден Layout (макет отчёта)")

        # Копируем служебные части отчёта как есть: Layout, DiagramLayout,
        # темы, метаданные. Бинарную модель и старую схему не переносим.
        parts: list = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace('\\', '/')
            base = name.rsplit('/', 1)[-1].lower()
            if base in ('datamodel', 'datamodelschema', 'datamodelschema.json'):
                continue
            parts.append((name, zf.read(info)))

    # Модель пишем в каноническую часть пакета .pbit: DataModelSchema (UTF-16LE с BOM).
    model_json_text = json.dumps(model_data, ensure_ascii=False)
    model_bytes = codecs.BOM_UTF16_LE + model_json_text.encode('utf-16-le')

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as out_zf:
        out_zf.writestr('DataModelSchema', model_bytes)
        for name, raw in parts:
            out_zf.writestr(name, raw)

    return out_path


def _parse_layout_only(zf: zipfile.ZipFile):
    """Разбирает только Layout и возвращает список страниц/визуалов."""
    members = _member_names_simple(zf)
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        raise PbitParseError("В отчёте не найден Layout (макет отчёта)")
    pages = _parse_layout_simple(layout_data)
    return pages


def _parse_model_only(zf: zipfile.ZipFile):
    """Разбирает только DataModelSchema и возвращает кортеж (таблицы, столбцы, меры, связи, источники)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    if model_data:
        tables, columns, measures, relationships, data_sources = _parse_model_simple(model_data)
    else:
        tables, columns, measures, relationships, data_sources = [], [], [], [], []

    return tables, columns, measures, relationships, data_sources


def _read_report_data(zf: zipfile.ZipFile):
    """Читает файл отчёта и возвращает (модель, layout, member_names)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _build_simple_document(pbix_content: bytes, doc: PbitDocument) -> PbitDocument:
    """Строит минимальный PbitDocument без распаковки DataModel и Layout."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names_simple(zf)
        model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json_simple(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model_simple(model_data, doc)
    if layout_data:
        doc.pages = _parse_layout_simple(layout_data)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _read_pbix_archive(content: bytes) -> Tuple[Optional[Any], Optional[Any]]:
    """Извлекает из PBIX JSON-модель и Layout (если есть)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc
    with zf:
        members = _member_names(zf)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _member_names_simple(zf: zipfile.ZipFile) -> set:
    names = set()
    for info in zf.infolist():
        if not info.is_dir():
            path = info.filename.replace('\\', '/')
            names.add(path.rsplit('/', 1)[-1].lower())
    return names


def _read_member_json_simple(zf: zipfile.ZipFile, basename: str):
    target = basename.lower()
    matches = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        path = info.filename.replace('\\', '/')
        if path.rsplit('/', 1)[-1].lower() == target:
            depth = path.count('/')
            matches.append((depth, path, info))
    if not matches:
        return None, None
    matches.sort(key=lambda item: (item[0], item[1]))
    _depth, path, info = matches[0]
    return _decode_json_bytes(zf.read(info)), path


def _read_layout_only(zf: zipfile.ZipFile):
    """Читает Layout и возвращает список страниц/визуалов (без модельных данных)."""
    members = _member_names_simple(zf)
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        raise PbitParseError("В отчёте не найден Layout (макет отчёта)")
    pages = _parse_layout_simple(layout_data)
    return pages


def _read_model_only(zf: zipfile.ZipFile):
    """Читает DataModelSchema и возвращает кортеж (таблицы, столбцы, меры, связи, источники)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    if model_data:
        tables, columns, measures, relationships, data_sources = _parse_model_simple(model_data)
    else:
        tables, columns, measures, relationships, data_sources = [], [], [], [], []

    return tables, columns, measures, relationships, data_sources


def _read_report_data(zf: zipfile.ZipFile):
    """Читает файл отчёта и возвращает (модель, layout, member_names)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _build_simple_document(pbix_content: bytes, doc: PbitDocument) -> PbitDocument:
    """Строит минимальный PbitDocument без распаковки DataModel и Layout."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names_simple(zf)
        model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json_simple(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model_simple(model_data, doc)
    if layout_data:
        doc.pages = _parse_layout_simple(layout_data)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _read_pbix_archive(content: bytes) -> Tuple[Optional[Any], Optional[Any]]:
    """Извлекает из PBIX JSON-модель и Layout (если есть)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc
    with zf:
        members = _member_names(zf)
        model_data, _ = _read_member_json(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _member_names_simple(zf: zipfile.ZipFile) -> set:
    names = set()
    for info in zf.infolist():
        if not info.is_dir():
            path = info.filename.replace('\\', '/')
            names.add(path.rsplit('/', 1)[-1].lower())
    return names


def _read_member_json_simple(zf: zipfile.ZipFile, basename: str):
    target = basename.lower()
    matches = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        path = info.filename.replace('\\', '/')
        if path.rsplit('/', 1)[-1].lower() == target:
            depth = path.count('/')
            matches.append((depth, path, info))
    if not matches:
        return None, None
    matches.sort(key=lambda item: (item[0], item[1]))
    _depth, path, info = matches[0]
    return _decode_json_bytes(zf.read(info)), path


def _read_layout_only(zf: zipfile.ZipFile):
    """Читает Layout и возвращает список страниц/визуалов (без модельных данных)."""
    members = _member_names_simple(zf)
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        raise PbitParseError("В отчёте не найден Layout (макет отчёта)")
    pages = _parse_layout_simple(layout_data)
    return pages


def _read_model_only(zf: zipfile.ZipFile):
    """Читает DataModelSchema и возвращает кортеж (таблицы, столбцы, меры, связи, источники)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    if model_data:
        tables, columns, measures, relationships, data_sources = _parse_model_simple(model_data)
    else:
        tables, columns, measures, relationships, data_sources = [], [], [], [], []

    return tables, columns, measures, relationships, data_sources


def _read_report_data(zf: zipfile.ZipFile):
    """Читает файл отчёта и возвращает (модель, layout, member_names)."""
    members = _member_names_simple(zf)
    model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
    if model_data is None:
        if 'datamodel' in members:
            doc.file_kind = 'pbix'
            doc.warnings.append(
                "Бинарный DataModel присутствует; "
                "замена через pbi-tools невозможна без распаковки XPress9."
            )
        else:
            raise PbitParseError(
                "В архиве не найден DataModelSchema — это не .pbix"
            )
    layout_data, _ = _read_member_json_simple(zf, 'Layout')
    if layout_data is None:
        doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model(model_data, doc)
    if layout_data:
        _parse_layout(layout_data, doc)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc


def _build_simple_document(pbix_content: bytes, doc: PbitDocument) -> PbitDocument:
    """Строит минимальный PbitDocument без распаковки DataModel и Layout."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(pbix_content))
    except (FileNotFoundError, zipfile.BadZipFile) as exc:
        raise PbitParseError(
            "Файл повреждён или не является отчётом Power BI (.pbix)"
        ) from exc

    with zf:
        members = _member_names_simple(zf)
        model_data, _ = _read_member_json_simple(zf, 'DataModelSchema')
        if model_data is None:
            if 'datamodel' in members:
                doc.file_kind = 'pbix'
                doc.warnings.append(
                    "Бинарный DataModel присутствует; "
                    "замена через pbi-tools невозможна без распаковки XPress9."
                )
            else:
                raise PbitParseError(
                    "В архиве не найден DataModelSchema — это не .pbix"
                )
        layout_data, _ = _read_member_json_simple(zf, 'Layout')
        if layout_data is None:
            doc.warnings.append("Отчёт не содержит Layout (макет отчёта)")

    if model_data:
        _parse_model_simple(model_data, doc)
    if layout_data:
        doc.pages = _parse_layout_simple(layout_data)

    doc.stats = {
        'tables': len(doc.tables),
        'columns': len(doc.columns),
        'measures': len(doc.measures),
        'relationships': len(doc.relationships),
        'data_sources': len(doc.data_sources),
        'queries': len(doc.queries),
        'pages': len(doc.pages),
        'visuals': len(doc.visuals),
    }
    return doc
