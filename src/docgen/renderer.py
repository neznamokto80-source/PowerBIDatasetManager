#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генерация документации из PbitDocument: Markdown и автономный HTML.

Модуль не зависит от PyQt и внешних библиотек.
"""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List

from .parser import PbitDocument
from .visuals import (
    VISUAL_CSS,
    render_diagram_markdown,
    render_model_diagram,
    render_page_mockups_html,
    render_page_mockups_markdown,
)

_TYPE_LABELS = {
    'column': 'Столбец',
    'measure': 'Мера',
    'field': 'Поле',
}


def _md_cell(value: Any) -> str:
    text = '' if value is None else str(value)
    text = text.replace('\\', '\\\\').replace('|', '\\|')
    text = text.replace('\r\n', '\n').replace('\n', '<br>')
    return text


def _md_table(headers: List[str], rows: List[List[Any]]) -> str:
    if not rows:
        return '_(нет данных)_\n'
    lines = ['| ' + ' | '.join(_md_cell(h) for h in headers) + ' |',
             '| ' + ' | '.join('---' for _ in headers) + ' |']
    for row in rows:
        cells = [_md_cell(cell) for cell in row]
        cells += [''] * (len(headers) - len(cells))
        lines.append('| ' + ' | '.join(cells[:len(headers)]) + ' |')
    return '\n'.join(lines) + '\n'


def _dax_block(dax: str) -> str:
    text = (dax or '').strip()
    if not text:
        return '_(формула не задана)_\n'
    return '```dax\n' + text.replace('```', "'''") + '\n```\n'


def _measure_deps(measure: Dict[str, Any]) -> List[str]:
    deps = measure.get('dependencies') or []
    return [d.get('label', '') for d in deps if d.get('label')]


def _column_deps(column: Dict[str, Any]) -> List[str]:
    deps = column.get('dependencies') or []
    return [d.get('label', '') for d in deps if d.get('label')]


def _focus_subset(doc: PbitDocument, focus: str) -> Dict[str, Any]:
    """Находит объект фокуса и его связи (меры, столбцы, визуалы)."""
    q = (focus or '').strip()
    if not q:
        return {}
    low = q.casefold()
    result: Dict[str, Any] = {'query': q, 'kind': '', 'name': q,
                              'downstream': [], 'upstream': [], 'visuals': []}
    for m in doc.measures:
        if low in (m.get('id', '').casefold(), m.get('name', '').casefold()):
            result.update(kind='measure', name=m['name'], description=m.get('description', ''),
                          dax=m.get('dax', ''), table=m.get('table', ''))
            result['upstream'] = _measure_deps(m)
            result['downstream'] = [
                e['to'] for e in doc.lineages.get('measure_edges', [])
                if e.get('from', '').casefold() == m['name'].casefold()
            ]
            key = f"measure:{m.get('id', m['name'])}"
            result['visuals'] = doc.lineages.get('visual_usage', {}).get(key, [])
            return result
    for c in doc.columns:
        if low in (c.get('id', '').casefold(), c.get('name', '').casefold(),
                   f"{c.get('table', '')}[{c.get('name', '')}]".casefold()):
            result.update(kind='column', name=c['name'], table=c.get('table', ''),
                          description=c.get('description', ''))
            label = f"{c.get('table', '')}[{c.get('name', '')}]"
            result['downstream'] = list(
                (doc.lineages.get('column_to_measures') or {}).get(label, [])
            )
            key = f"column:{label}"
            result['visuals'] = doc.lineages.get('visual_usage', {}).get(key, [])
            for m in doc.measures:
                if label in _measure_deps(m):
                    result['upstream'].append(m['name'])
            return result
    for t in doc.tables:
        if low in (t.get('id', '').casefold(), t.get('name', '').casefold()):
            result.update(kind='table', name=t['name'])
            result['downstream'] = [m['name'] for m in doc.measures
                                    if m.get('table') == t['name']]
            result['visuals'] = [v for v in doc.visuals if v.get('page') == t['name']]
            return result
    result['kind'] = 'not_found'
    return result


def render_markdown(doc: PbitDocument, focus: str = '') -> str:
    """Собирает документацию в Markdown."""
    out: List[str] = []
    out.append(f"# Документация Power BI: {doc.name}\n")
    out.append(f"- **Исходный файл:** `{doc.source_path}`")
    out.append(f"- **Дата формирования:** {doc.generated_at}")
    out.append(f"- **Версия модели:** {doc.compatibility_level if doc.compatibility_level is not None else '—'}")
    if doc.model_name:
        out.append(f"- **Имя модели:** {doc.model_name}")
    if doc.culture:
        out.append(f"- **Культура:** {doc.culture}")
    out.append('')

    out.append('## Сводка\n')
    stats = doc.stats or {}
    out.append(_md_table(['Параметр', 'Значение'], [
        ['Таблицы', stats.get('tables', 0)],
        ['Столбцы', stats.get('columns', 0)],
        ['Меры', stats.get('measures', 0)],
        ['Связи', stats.get('relationships', 0)],
        ['Источники данных', stats.get('data_sources', 0)],
        ['Запросы и скрипты', stats.get('queries', 0)],
        ['Страницы отчёта', stats.get('pages', 0)],
        ['Визуалы', stats.get('visuals', 0)],
        ['Роли (RLS)', stats.get('roles', 0)],
        ['Группы вычислений', stats.get('calculation_groups', 0)],
        ['Закладки', stats.get('bookmarks', 0)],
        ['Фильтров отчёта', doc.report_filter_count],
    ]))
    if doc.warnings:
        out.append('### Предупреждения\n')
        for warning in doc.warnings:
            out.append(f"- {warning}")
        out.append('')

    # Таблицы модели
    out.append('## Таблицы и столбцы\n')
    for table in doc.tables:
        flags = ' (скрыта)' if table.get('hidden') else ''
        out.append(f"### {table['id']} — {table['name']}{flags}\n")
        if table.get('description'):
            out.append(f"{table['description']}\n")
        detail = (f"Столбцов: {table.get('column_count', 0)}, "
                  f"мер: {table.get('measure_count', 0)}, "
                  f"иерархий: {table.get('hierarchy_count', 0)}")
        if table.get('storage_mode'):
            detail += f", режим хранения: {table['storage_mode']}"
        if table.get('partition_count'):
            detail += f", партиций: {table['partition_count']}"
        out.append(detail + '.\n')
        if table.get('is_field_parameter'):
            out.append('_Параметр полей (field parameter)._\n')
        if table.get('has_calculation_group'):
            out.append('_Таблица группы вычислений._\n')
        for hierarchy in table.get('hierarchies') or []:
            levels = ' → '.join(hierarchy.get('levels') or [])
            out.append(f"- Иерархия **{hierarchy.get('name', '')}**: "
                       f"{levels or '—'}")
        if table.get('hierarchies'):
            out.append('')
        cols = [c for c in doc.columns if c.get('table') == table['name']]
        rows = []
        for col in cols:
            rows.append([
                col.get('id', ''), col.get('name', ''), col.get('value_type', ''),
                col.get('format', '') or '—',
                'да' if col.get('hidden') else '',
                col.get('description', '') or '—',
            ])
        out.append(_md_table(['ID', 'Столбец', 'Тип', 'Формат', 'Скрыт', 'Описание'], rows))
        calc_cols = [c for c in cols if c.get('expression')]
        if calc_cols:
            out.append('Вычисляемые столбцы:\n')
            for col in calc_cols:
                out.append(f"**{col['name']}**\n")
                out.append(_dax_block(col.get('expression', '')))
                deps = _column_deps(col)
                if deps:
                    out.append('Зависимости: ' + ', '.join(deps) + '\n')
    if not doc.tables:
        out.append('_(таблицы не найдены)_\n')

    # Группы вычислений
    if doc.calculation_groups:
        out.append('## Группы вычислений\n')
        for group in doc.calculation_groups:
            out.append(f"### {group.get('table', '')}\n")
            meta = []
            if group.get('precedence') is not None:
                meta.append(f"Приоритет: {group.get('precedence')}")
            if group.get('description'):
                meta.append(str(group.get('description')))
            if meta:
                out.append('; '.join(meta) + '\n')
            items = group.get('items') or []
            if items:
                out.append(_md_table(
                    ['Элемент', 'Порядок', 'Формат', 'Описание'],
                    [[i.get('name', ''),
                      i.get('ordinal') if i.get('ordinal') is not None else '—',
                      i.get('format', '') or '—', i.get('description', '') or '—']
                     for i in items],
                ))
                for item in items:
                    out.append(f"#### {item.get('name', '')}\n")
                    if item.get('description'):
                        out.append(f"{item['description']}\n")
                    out.append(_dax_block(item.get('expression', '')))
            else:
                out.append('_(элементов нет)_\n')

    # Параметры полей
    field_params = [t for t in doc.tables if t.get('is_field_parameter')]
    if field_params:
        out.append('## Параметры полей\n')
        rows = []
        for table in field_params:
            expr = next((q.get('expression', '') for q in doc.queries
                         if q.get('table') == table.get('name') and q.get('expression')), '')
            rows.append([table.get('name', ''), table.get('description', '') or '—',
                         expr or '—'])
        out.append(_md_table(['Таблица', 'Описание', 'Выражение'], rows))

    # Меры
    out.append('## Меры\n')
    if doc.measures:
        out.append(_md_table(
            ['ID', 'Мера', 'Таблица', 'Формат', 'Папка', 'Зависимости'],
            [[m.get('id', ''), m.get('name', ''), m.get('table', ''),
              m.get('format', '') or '—', m.get('display_folder', '') or '—',
              ', '.join(_measure_deps(m)) or '—']
             for m in doc.measures],
        ))
        for measure in doc.measures:
            out.append(f"### {measure.get('id', '')} — {measure['name']}\n")
            meta = [f"Таблица: {measure.get('table', '—')}"]
            if measure.get('display_folder'):
                meta.append(f"Папка: {measure['display_folder']}")
            if measure.get('format'):
                meta.append(f"Формат: {measure['format']}")
            if measure.get('hidden'):
                meta.append('Скрыта')
            out.append('; '.join(meta) + '\n')
            if measure.get('description'):
                out.append(f"{measure['description']}\n")
            out.append(_dax_block(measure.get('dax', '')))
            deps = _measure_deps(measure)
            if deps:
                out.append('Зависимости: ' + ', '.join(deps) + '\n')
    else:
        out.append('_(меры не найдены)_\n')

    # Связи
    out.append('## Связи между таблицами\n')
    out.append(_md_table(
        ['Связь', 'Откуда', 'Куда', 'Активна', 'Кардинальность', 'Фильтрация'],
        [[r.get('name', ''), f"{r.get('from_table', '')}[{r.get('from_column', '')}]",
          f"{r.get('to_table', '')}[{r.get('to_column', '')}]",
          'да' if r.get('active') else 'нет',
          (r.get('cardinality', '') or '—') + (' → ' + r['to_cardinality'] if r.get('to_cardinality') else ''),
          r.get('cross_filter', '') or '—']
         for r in doc.relationships],
    ))

    # Схема модели
    out.append('## Схема модели\n')
    out.append(render_diagram_markdown(doc))

    # Источники данных
    out.append('## Источники данных\n')
    rows = []
    for ds in doc.data_sources:
        rows.append([ds.get('name', ''), ds.get('type', ''), ds.get('connection', ''),
                     ds.get('description', '')])
    if rows:
        out.append(_md_table(['Имя', 'Тип', 'Строка подключения', 'Описание'], rows))
    else:
        out.append('_(источники в модели не описаны)_\n')

    out.append('### Запросы и скрипты\n')
    if doc.queries:
        out.append(_md_table(
            ['Таблица', 'Имя', 'Тип', 'Режим', 'Описание'],
            [[q.get('table', '') or '—', q.get('name', '') or '—', q.get('kind', '') or '—',
              q.get('mode', '') or '—', q.get('description', '') or '—']
             for q in doc.queries],
        ))
        for query in doc.queries:
            title = query.get('name', '') or query.get('table', '') or 'Запрос'
            table_part = f" ({query['table']})" if query.get('table') and query.get('name') != query.get('table') else ''
            out.append(f"#### {title}{table_part}\n")
            expr = (query.get('expression') or '').strip()
            out.append('```m\n' + expr.replace('```', "'''") + '\n```\n')
    else:
        out.append('_(запросы не найдены)_\n')

    # Макеты листов
    out.append('## Макеты листов\n')
    out.append(render_page_mockups_markdown(doc))

    # Отчёт: страницы и визуалы
    out.append('## Отчёт: страницы и визуалы\n')
    if doc.pages:
        out.append(_md_table(
            ['№', 'Страница', 'ID', 'Видимость', 'Визуалов', 'Фильтров', 'Размеры'],
            [[p.get('index', ''), p.get('name', ''), p.get('id', ''),
              'Скрыт' if p.get('hidden') else 'Видим', p.get('visual_count', 0),
              p.get('filter_count', 0),
              (f"{p.get('width')} × {p.get('height')}"
               if p.get('width') is not None and p.get('height') is not None else '—')]
             for p in doc.pages],
        ))
        for page in doc.pages:
            out.append(f"### Страница: {page['name']}\n")
            visuals = [v for v in doc.visuals if v.get('page_id') == page.get('id')]
            if not visuals:
                out.append('_(визуалов нет)_\n')
                continue
            for visual in visuals:
                title = visual.get('title') or visual.get('type', '')
                out.append(f"#### {visual.get('type', '')}: {title}\n")
                out.append(f"- **ID:** `VIS_ID :{visual.get('id', '')}`")
                if visual.get('title'):
                    out.append(f"- **Заголовок:** {visual['title']}")
                if visual.get('title'):
                    pass
                out.append(f"- **Позиция:** x={visual.get('x')}, y={visual.get('y')}, "
                           f"{visual.get('width')} × {visual.get('height')}")
                if visual.get('filter_count'):
                    out.append(f"- **Фильтров:** {visual['filter_count']}")
                if visual.get('text'):
                    out.append(f"- **Текст:** {visual['text']}")
                fields = visual.get('fields') or []
                if fields:
                    out.append('\n' + _md_table(
                        ['Роль', 'Тип', 'Таблица', 'Поле', 'QueryRef'],
                        [[f.get('role', ''), _TYPE_LABELS.get(f.get('kind', ''), f.get('kind', '')),
                          f.get('table', '') or '—', f.get('name', '') or '—',
                          f.get('query_ref', '') or '—']
                         for f in fields],
                    ))
                else:
                    out.append('')
    else:
        out.append('_(страницы отчёта не найдены)_\n')

    # Закладки
    if doc.bookmarks:
        out.append('## Закладки\n')
        for name in doc.bookmarks:
            out.append(f"- {name}")
        out.append('')

    # Роли и безопасность
    if doc.roles:
        out.append('## Роли и безопасность (RLS)\n')
        for role in doc.roles:
            out.append(f"### {role.get('name', '')}\n")
            meta = []
            if role.get('model_permission'):
                meta.append(f"Разрешение модели: {role['model_permission']}")
            if role.get('description'):
                meta.append(str(role['description']))
            if meta:
                out.append('; '.join(meta) + '\n')
            permissions = role.get('permissions') or []
            if permissions:
                out.append(_md_table(
                    ['Таблица', 'Фильтр (DAX)', 'Доступ к метаданным'],
                    [[p.get('table', '') or '—', p.get('filter', '') or '—',
                      p.get('metadata_permission', '') or '—'] for p in permissions],
                ))
            else:
                out.append('_(ограничений по таблицам нет)_\n')

    # Lineage
    out.append('## Lineage (зависимости)\n')
    edges = doc.lineages.get('measure_edges') or []
    out.append('### Связи «мера → мера»\n')
    out.append(_md_table(
        ['Откуда (влияет)', 'Куда (зависит)'],
        [[e.get('from', ''), e.get('to', '')] for e in edges],
    ))
    out.append('### Столбцы → меры\n')
    rows = []
    for col_label, measures in (doc.lineages.get('column_to_measures') or {}).items():
        rows.append([col_label, ', '.join(measures)])
    out.append(_md_table(['Столбец', 'Меры'], rows))
    out.append('### Использование мер в визуалах\n')
    usage = doc.lineages.get('visual_usage') or {}
    usage_rows = []
    for m in doc.measures:
        key = f"measure:{m.get('id', '')}"
        items = usage.get(key, [])
        if items:
            pages = ', '.join(sorted({f"{i['page']} / {i['visual_type']} ({i['role']})"
                                      for i in items}))
            usage_rows.append([m['name'], len(items), pages])
    out.append(_md_table(['Мера', 'Использований', 'Где'], usage_rows))

    focus_info = _focus_subset(doc, focus)
    if focus_info:
        out.append(f"## Фокус lineage: {focus_info.get('query', '')}\n")
        if focus_info.get('kind') == 'not_found':
            out.append('Объект с таким именем или ID не найден.\n')
        else:
            out.append(_md_table(['Параметр', 'Значение'], [
                ['Тип', focus_info.get('kind', '')],
                ['Имя', focus_info.get('name', '')],
                ['Таблица', focus_info.get('table', '') or '—'],
                ['Описание', focus_info.get('description', '') or '—'],
            ]))
            if focus_info.get('dax'):
                out.append(_dax_block(focus_info['dax']))
            out.append('**Зависит от (upstream):** '
                       + (', '.join(focus_info.get('upstream') or []) or '—') + '\n')
            out.append('**Используется в (downstream):** '
                       + (', '.join(focus_info.get('downstream') or []) or '—') + '\n')
            visuals = focus_info.get('visuals') or []
            if visuals:
                out.append('**Визуалы:**\n')
                out.append(_md_table(
                    ['Страница', 'Визуал', 'Тип', 'Роль'],
                    [[v.get('page', ''), v.get('title') or v.get('visual_id', ''),
                      v.get('visual_type', ''), v.get('role', '')] for v in visuals],
                ))
    return '\n'.join(out).strip() + '\n'


# --------------------------------------------------------------------------- #
#  HTML
# --------------------------------------------------------------------------- #

_HTML_CSS = """
:root { --bg:#F5F7FA; --surface:#FFFFFF; --surface2:#EDF2F7; --text:#172033;
  --muted:#64748B; --accent:#0891B2; --border:#CBD2DC; --ok:#059669; --warn:#D97706; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text);
  font-family:"Segoe UI", "DejaVu Sans", Arial, sans-serif; font-size:14px; line-height:1.5; }
.layout { display:flex; min-height:100vh; }
nav { width:250px; flex:0 0 250px; background:#FFFFFF; border-right:1px solid var(--border);
  padding:18px 14px; position:sticky; top:0; max-height:100vh; overflow:auto; }
nav h2 { font-size:15px; margin:0 0 10px; color:var(--accent); }
nav a { display:block; padding:5px 8px; color:var(--text); text-decoration:none;
  border-radius:6px; font-size:13px; }
nav a:hover { background:var(--surface2); color:var(--accent); }
main { flex:1; padding:24px 32px 48px; max-width:1500px; }
h1 { margin:0 0 6px; font-size:26px; }
h2 { font-size:20px; margin:30px 0 12px; padding-bottom:6px;
  border-bottom:2px solid var(--accent); color:var(--text); }
h3 { font-size:16px; margin:20px 0 8px; color:var(--accent); }
h4 { font-size:14px; margin:14px 0 6px; }
.lead { color:var(--muted); margin:0 0 16px; }
.meta { color:var(--muted); font-size:13px; margin:0 0 18px; }
.meta code { background:var(--surface2); padding:1px 5px; border-radius:4px; }
.cards { display:flex; flex-wrap:wrap; gap:10px; margin:12px 0 18px; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:10px;
  padding:12px 16px; min-width:130px; }
.card .value { font-size:22px; font-weight:600; color:var(--accent); }
.card .label { color:var(--muted); font-size:12px; }
table { border-collapse:collapse; width:100%; margin:8px 0 16px; background:var(--surface);
  border:1px solid var(--border); border-radius:8px; overflow:hidden; font-size:13px; }
th { background:#0B1220; color:#06B6D4; text-align:left; padding:8px 10px; font-weight:600; }
td { padding:7px 10px; border-top:1px solid var(--border); vertical-align:top; }
tr:nth-child(even) td { background:#F8FAFC; }
code { background:var(--surface2); color:#B45309; padding:1px 5px; border-radius:4px;
  font-family:Consolas, "DejaVu Sans Mono", monospace; font-size:12px; }
pre { background:#0B1220; color:#F1F5F9; padding:12px 14px; border-radius:8px;
  overflow:auto; font-family:Consolas, "DejaVu Sans Mono", monospace; font-size:12.5px;
  white-space:pre-wrap; word-break:break-word; }
pre code { background:transparent; color:inherit; padding:0; }
.block { background:var(--surface); border:1px solid var(--border); border-radius:10px;
  padding:14px 16px; margin:10px 0 16px; }
.badge { display:inline-block; padding:2px 8px; border-radius:10px; font-size:12px;
  background:#E0F2FE; color:#0369A1; margin-left:6px; }
.badge.hidden { background:#E2E8F0; color:#475569; }
.badge.warn { background:#FEF3C7; color:#92400E; }
.muted { color:var(--muted); }
ul { margin:6px 0 12px; padding-left:22px; }
a { color:var(--accent); }
@media (max-width:900px) { .layout { display:block; } nav { width:auto; position:static;
  max-height:none; border-right:none; border-bottom:1px solid var(--border); } main { padding:16px; } }
"""


def _esc(value: Any) -> str:
    return html.escape('' if value is None else str(value))


def _html_code(text: str, lang: str = '') -> str:
    if not (text or '').strip():
        return '<p class="muted">(не задано)</p>'
    return f'<pre><code class="{_esc(lang)}">{_esc(text)}</code></pre>'


def _html_table(headers: List[str], rows: List[List[Any]]) -> str:
    if not rows:
        return '<p class="muted">(нет данных)</p>'
    head = ''.join(f'<th>{_esc(h)}</th>' for h in headers)
    body = []
    for row in rows:
        cells = ''.join(f'<td>{cell}</td>' for cell in row)
        body.append(f'<tr>{cells}</tr>')
    return f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _hr(value: Any) -> str:
    """Значение для HTML-ячейки: текст экранируется, переносы — <br>."""
    return _esc(value).replace('\n', '<br>')


def render_html(doc: PbitDocument, focus: str = '') -> str:
    """Собирает автономный HTML-документ (стили встроены)."""
    stats = doc.stats or {}
    cards = [
        ('Таблицы', stats.get('tables', 0)),
        ('Столбцы', stats.get('columns', 0)),
        ('Меры', stats.get('measures', 0)),
        ('Связи', stats.get('relationships', 0)),
        ('Источники', stats.get('data_sources', 0)),
        ('Запросы', stats.get('queries', 0)),
        ('Страницы', stats.get('pages', 0)),
        ('Визуалы', stats.get('visuals', 0)),
        ('Роли (RLS)', stats.get('roles', 0)),
        ('Группы вычислений', stats.get('calculation_groups', 0)),
    ]
    cards_html = ''.join(
        f'<div class="card"><div class="value">{_esc(v)}</div>'
        f'<div class="label">{_esc(k)}</div></div>' for k, v in cards
    )
    parts: List[str] = []
    parts.append(f'<h1>Документация Power BI: {_esc(doc.name)}</h1>')
    parts.append(
        f'<p class="meta">Файл: <code>{_esc(doc.source_path)}</code> · '
        f'Дата: {_esc(doc.generated_at)} · Версия модели: '
        f'{_esc(doc.compatibility_level if doc.compatibility_level is not None else "—")}'
        + (f' · Модель: {_esc(doc.model_name)}' if doc.model_name else '')
        + (f' · Культура: {_esc(doc.culture)}' if doc.culture else '')
        + (f' · Фильтров отчёта: {doc.report_filter_count}' if doc.report_filter_count else '')
        + '</p>'
    )
    parts.append(f'<div class="cards">{cards_html}</div>')
    if doc.warnings:
        parts.append('<div class="block"><b>Предупреждения:</b><ul>'
                     + ''.join(f'<li>{_esc(w)}</li>' for w in doc.warnings)
                     + '</ul></div>')

    # Таблицы и столбцы
    parts.append('<h2 id="tables">Таблицы и столбцы</h2>')
    if doc.tables:
        for table in doc.tables:
            badge = '<span class="badge hidden">скрыта</span>' if table.get('hidden') else ''
            parts.append(
                f'<h3 id="table-{_esc(table.get("id", ""))}">'
                f'{_esc(table.get("id", ""))} — {_esc(table.get("name", ""))}{badge}</h3>'
            )
            if table.get('description'):
                parts.append(f'<p>{_esc(table["description"])}</p>')
            info = (f'Столбцов: {table.get("column_count", 0)} · '
                    f'мер: {table.get("measure_count", 0)} · '
                    f'иерархий: {table.get("hierarchy_count", 0)}')
            if table.get('storage_mode'):
                info += f' · режим: {table["storage_mode"]}'
            if table.get('partition_count'):
                info += f' · партиций: {table["partition_count"]}'
            parts.append(f'<p class="muted">{_esc(info)}</p>')
            if table.get('is_field_parameter'):
                parts.append('<p><span class="badge">параметр полей</span></p>')
            if table.get('has_calculation_group'):
                parts.append('<p><span class="badge">группа вычислений</span></p>')
            for hierarchy in table.get('hierarchies') or []:
                levels = ' → '.join(hierarchy.get('levels') or [])
                parts.append(f'<p class="muted">Иерархия <b>{_esc(hierarchy.get("name", ""))}</b>: '
                             f'{_esc(levels or "—")}</p>')
            cols = [c for c in doc.columns if c.get('table') == table.get('name')]
            rows = []
            for col in cols:
                hidden = '<span class="badge hidden">скрыт</span>' if col.get('hidden') else ''
                rows.append([
                    f'<code>{_esc(col.get("id", ""))}</code>',
                    _hr(col.get('name', '')) + hidden,
                    _hr(col.get('value_type', '')),
                    _hr(col.get('format', '') or '—'),
                    _hr(col.get('description', '') or '—'),
                ])
            parts.append(_html_table(['ID', 'Столбец', 'Тип', 'Формат', 'Описание'], rows))
            calc_cols = [c for c in cols if c.get('expression')]
            for col in calc_cols:
                parts.append('<div class="block">'
                             f'<b>{_esc(col["name"])}</b>'
                             + _html_code(col.get('expression', ''), 'dax')
                             + ('<p class="muted">Зависимости: '
                                + _esc(', '.join(_column_deps(col))) + '</p>'
                                if _column_deps(col) else '')
                             + '</div>')
    else:
        parts.append('<p class="muted">(таблицы не найдены)</p>')

    # Группы вычислений
    if doc.calculation_groups:
        parts.append('<h2 id="calcgroups">Группы вычислений</h2>')
        for group in doc.calculation_groups:
            parts.append(f'<h3>{_esc(group.get("table", ""))}</h3>')
            meta = []
            if group.get('precedence') is not None:
                meta.append(f"Приоритет: {group.get('precedence')}")
            if group.get('description'):
                meta.append(str(group.get('description')))
            if meta:
                parts.append(f'<p class="muted">{_esc(" · ".join(meta))}</p>')
            items = group.get('items') or []
            if items:
                rows = [[_hr(i.get('name', '')),
                         _hr(i.get('ordinal') if i.get('ordinal') is not None else '—'),
                         _hr(i.get('format', '') or '—'),
                         _hr(i.get('description', '') or '—')] for i in items]
                parts.append(_html_table(['Элемент', 'Порядок', 'Формат', 'Описание'], rows))
                for item in items:
                    parts.append('<div class="block">'
                                 f'<b>{_esc(item.get("name", ""))}</b>'
                                 + (f'<p>{_esc(item.get("description"))}</p>'
                                    if item.get('description') else '')
                                 + _html_code(item.get('expression', ''), 'dax')
                                 + '</div>')
            else:
                parts.append('<p class="muted">(элементов нет)</p>')

    # Параметры полей
    field_params = [t for t in doc.tables if t.get('is_field_parameter')]
    if field_params:
        parts.append('<h2 id="fieldparams">Параметры полей</h2>')
        rows = []
        for table in field_params:
            expr = next((q.get('expression', '') for q in doc.queries
                         if q.get('table') == table.get('name') and q.get('expression')), '')
            rows.append([_hr(table.get('name', '')),
                         _hr(table.get('description', '') or '—'),
                         _html_code(expr, 'm') if expr else '—'])
        parts.append(_html_table(['Таблица', 'Описание', 'Выражение'], rows))

    # Меры
    parts.append('<h2 id="measures">Меры</h2>')
    if doc.measures:
        rows = []
        for m in doc.measures:
            hidden = '<span class="badge hidden">скрыта</span>' if m.get('hidden') else ''
            rows.append([
                f'<code>{_esc(m.get("id", ""))}</code>',
                f'<b>{_esc(m.get("name", ""))}</b>{hidden}',
                _hr(m.get('table', '')),
                _hr(m.get('format', '') or '—'),
                _hr(', '.join(_measure_deps(m)) or '—'),
            ])
        parts.append(_html_table(['ID', 'Мера', 'Таблица', 'Формат', 'Зависимости'], rows))
        for measure in doc.measures:
            meta = [f"Таблица: {measure.get('table', '—')}"]
            if measure.get('display_folder'):
                meta.append(f"Папка: {measure['display_folder']}")
            if measure.get('format'):
                meta.append(f"Формат: {measure['format']}")
            parts.append(
                f'<div class="block" id="measure-{_esc(measure.get("id", ""))}">'
                f'<h4>{_esc(measure.get("id", ""))} — {_esc(measure.get("name", ""))}</h4>'
                f'<p class="muted">{_esc(" · ".join(meta))}</p>'
                + (f'<p>{_esc(measure.get("description"))}</p>' if measure.get('description') else '')
                + _html_code(measure.get('dax', ''), 'dax')
                + ('<p class="muted">Зависимости: '
                   + _esc(', '.join(_measure_deps(measure))) + '</p>'
                   if _measure_deps(measure) else '')
                + '</div>'
            )
    else:
        parts.append('<p class="muted">(меры не найдены)</p>')

    # Связи
    parts.append('<h2 id="relationships">Связи между таблицами</h2>')
    rows = [[
        _hr(r.get('name', '')),
        _hr(f"{r.get('from_table', '')}[{r.get('from_column', '')}]"),
        _hr(f"{r.get('to_table', '')}[{r.get('to_column', '')}]"),
        'да' if r.get('active') else 'нет',
        _hr((r.get('cardinality', '') or '—') + (' → ' + r['to_cardinality'] if r.get('to_cardinality') else '')),
        _hr(r.get('cross_filter', '') or '—'),
    ] for r in doc.relationships]
    parts.append(_html_table(['Связь', 'Откуда', 'Куда', 'Активна', 'Кардинальность', 'Фильтрация'], rows))

    # Схема модели (ER)
    parts.append('<h2 id="diagram">Схема модели</h2>')
    parts.append(render_model_diagram(doc))

    # Источники
    parts.append('<h2 id="sources">Источники данных</h2>')
    rows = [[_hr(ds.get('name', '')), _hr(ds.get('type', '')),
             _hr(ds.get('connection', '') or '—'), _hr(ds.get('description', '') or '—')]
            for ds in doc.data_sources]
    parts.append(_html_table(['Имя', 'Тип', 'Строка подключения', 'Описание'], rows))
    parts.append('<h3 id="queries">Запросы и скрипты</h3>')
    rows = [[_hr(q.get('table', '') or '—'), _hr(q.get('name', '') or '—'),
             _hr(q.get('kind', '') or '—'), _hr(q.get('mode', '') or '—')]
            for q in doc.queries]
    parts.append(_html_table(['Таблица', 'Имя', 'Тип', 'Режим'], rows))
    for query in doc.queries:
        title = query.get('name', '') or query.get('table', '') or 'Запрос'
        table_part = f" ({query['table']})" if query.get('table') and query.get('name') != query.get('table') else ''
        parts.append(f'<div class="block"><b>{_esc(title)}{_esc(table_part)}</b>'
                     + _html_code(query.get('expression', ''), 'm') + '</div>')

    # Макеты листов
    parts.append('<h2 id="mockups">Макеты листов</h2>')
    parts.append(render_page_mockups_html(doc))

    # Отчёт
    parts.append('<h2 id="report">Отчёт: страницы и визуалы</h2>')
    rows = [[p.get('index', ''), _hr(p.get('name', '')), f'<code>{_esc(p.get("id", ""))}</code>',
             'Скрыт' if p.get('hidden') else 'Видим', p.get('visual_count', 0),
             p.get('filter_count', 0),
             f"{p.get('width')} × {p.get('height')}" if p.get('width') is not None and p.get('height') is not None else '—']
            for p in doc.pages]
    parts.append(_html_table(['№', 'Страница', 'ID', 'Видимость', 'Визуалов', 'Фильтров', 'Размеры'], rows))
    for page in doc.pages:
        parts.append(f'<h3>{_esc(page.get("name", ""))}</h3>')
        visuals = [v for v in doc.visuals if v.get('page_id') == page.get('id')]
        if not visuals:
            parts.append('<p class="muted">(визуалов нет)</p>')
            continue
        for visual in visuals:
            title = visual.get('title') or visual.get('type', '')
            parts.append(
                f'<div class="block"><b>{_esc(visual.get("type", ""))}: {_esc(title)}</b>'
                f'<p class="muted">ID: <code>VIS_ID :{_esc(visual.get("id", ""))}</code> · '
                f'x={_esc(visual.get("x"))}, y={_esc(visual.get("y"))} · '
                f'{_esc(visual.get("width"))} × {_esc(visual.get("height"))}'
                + (f' · фильтров: {visual.get("filter_count")}' if visual.get('filter_count') else '')
                + '</p>'
                + (f'<p>{_esc(visual.get("text"))}</p>' if visual.get('text') else '')
            )
            fields = visual.get('fields') or []
            if fields:
                rows = [[_hr(f.get('role', '')),
                         _hr(_TYPE_LABELS.get(f.get('kind', ''), f.get('kind', ''))),
                         _hr(f.get('table', '') or '—'), _hr(f.get('name', '') or '—'),
                         f'<code>{_esc(f.get("query_ref", "") or "—")}</code>']
                        for f in fields]
                parts.append(_html_table(['Роль', 'Тип', 'Таблица', 'Поле', 'QueryRef'], rows))
            parts.append('</div>')

    # Закладки
    if doc.bookmarks:
        parts.append('<h2 id="bookmarks">Закладки</h2>')
        parts.append('<ul>' + ''.join(f'<li>{_esc(b)}</li>' for b in doc.bookmarks) + '</ul>')

    # Роли и безопасность
    if doc.roles:
        parts.append('<h2 id="roles">Роли и безопасность (RLS)</h2>')
        for role in doc.roles:
            parts.append(f'<h3>{_esc(role.get("name", ""))}</h3>')
            meta = []
            if role.get('model_permission'):
                meta.append(f"Разрешение модели: {role['model_permission']}")
            if role.get('description'):
                meta.append(str(role['description']))
            if meta:
                parts.append(f'<p class="muted">{_esc(" · ".join(meta))}</p>')
            permissions = role.get('permissions') or []
            if permissions:
                rows = [[_hr(p.get('table', '') or '—'),
                         _html_code(p.get('filter', ''), 'dax') if p.get('filter') else '—',
                         _hr(p.get('metadata_permission', '') or '—')]
                        for p in permissions]
                parts.append(_html_table(['Таблица', 'Фильтр (DAX)', 'Доступ к метаданным'], rows))
            else:
                parts.append('<p class="muted">(ограничений по таблицам нет)</p>')

    # Lineage
    parts.append('<h2 id="lineage">Lineage (зависимости)</h2>')
    parts.append('<h3>Связи «мера → мера»</h3>')
    parts.append(_html_table(
        ['Откуда (влияет)', 'Куда (зависит)'],
        [[_hr(e.get('from', '')), _hr(e.get('to', ''))]
         for e in (doc.lineages.get('measure_edges') or [])],
    ))
    parts.append('<h3>Столбцы → меры</h3>')
    parts.append(_html_table(
        ['Столбец', 'Меры'],
        [[f'<code>{_esc(col)}</code>', _hr(', '.join(measures))]
         for col, measures in (doc.lineages.get('column_to_measures') or {}).items()],
    ))
    parts.append('<h3>Использование мер в визуалах</h3>')
    usage = doc.lineages.get('visual_usage') or {}
    rows = []
    for m in doc.measures:
        items = usage.get(f"measure:{m.get('id', '')}", [])
        if items:
            pages = ', '.join(sorted({f"{i['page']} / {i['visual_type']} ({i['role']})"
                                      for i in items}))
            rows.append([_hr(m['name']), len(items), _hr(pages)])
    parts.append(_html_table(['Мера', 'Использований', 'Где'], rows))

    focus_info = _focus_subset(doc, focus)
    if focus_info:
        parts.append(f'<h2 id="focus">Фокус lineage: {_esc(focus_info.get("query", ""))}</h2>')
        if focus_info.get('kind') == 'not_found':
            parts.append('<p class="muted">Объект с таким именем или ID не найден.</p>')
        else:
            parts.append(_html_table(['Параметр', 'Значение'], [
                ['Тип', _esc(focus_info.get('kind', ''))],
                ['Имя', _esc(focus_info.get('name', ''))],
                ['Таблица', _esc(focus_info.get('table', '') or '—')],
                ['Описание', _esc(focus_info.get('description', '') or '—')],
            ]))
            if focus_info.get('dax'):
                parts.append(_html_code(focus_info['dax'], 'dax'))
            parts.append('<p><b>Зависит от (upstream):</b> '
                         + _esc(', '.join(focus_info.get('upstream') or []) or '—') + '</p>')
            parts.append('<p><b>Используется в (downstream):</b> '
                         + _esc(', '.join(focus_info.get('downstream') or []) or '—') + '</p>')
            visuals = focus_info.get('visuals') or []
            if visuals:
                parts.append(_html_table(
                    ['Страница', 'Визуал', 'Тип', 'Роль'],
                    [[_hr(v.get('page', '')), _hr(v.get('title') or v.get('visual_id', '')),
                      _hr(v.get('visual_type', '')), _hr(v.get('role', ''))] for v in visuals],
                ))

    nav = [('tables', 'Таблицы и столбцы')]
    if doc.calculation_groups:
        nav.append(('calcgroups', 'Группы вычислений'))
    if any(t.get('is_field_parameter') for t in doc.tables):
        nav.append(('fieldparams', 'Параметры полей'))
    nav += [('measures', 'Меры'),
            ('relationships', 'Связи'), ('diagram', 'Схема модели'),
            ('sources', 'Источники данных'),
            ('queries', 'Запросы и скрипты'), ('mockups', 'Макеты листов'),
            ('report', 'Отчёт')]
    if doc.bookmarks:
        nav.append(('bookmarks', 'Закладки'))
    if doc.roles:
        nav.append(('roles', 'Роли и безопасность'))
    nav.append(('lineage', 'Lineage'))
    if focus_info:
        nav.append(('focus', 'Фокус lineage'))
    nav_html = ''.join(f'<a href="#{anchor}">{_esc(title)}</a>'
                       for anchor, title in nav)
    body = '\n'.join(parts)
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Документация Power BI: {_esc(doc.name)}</title>
<style>{_HTML_CSS}{VISUAL_CSS}</style>
</head>
<body>
<div class="layout">
<nav>
<h2>Документация</h2>
<a href="#top">{_esc(doc.name)}</a>
{nav_html}
</nav>
<main id="top">
{body}
</main>
</div>
</body>
</html>
"""


__all__ = ["render_html", "render_markdown"]
