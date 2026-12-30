"""Граф зависимостей документации: источники, таблицы, столбцы, меры, визуалы.

Граф строится по уже разобранной модели и отчёту, поэтому одинаково работает
для ``.pbit`` и ``.pbix`` (у последнего просто нет визуалов).
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .schema import AnalysisResult, ColumnDoc, MeasureDoc, ModelDoc

TYPE_SOURCE = "Источник"
TYPE_TABLE = "Таблица"
TYPE_COLUMN = "Столбец"
TYPE_MEASURE = "Мера"
TYPE_VISUAL = "Визуал"
TYPE_RELATION = "Связь"

# Словарь связей совпадает с принятым в документации: объект влияет на
# зависимый от него ("Зависит от") либо попадает в визуал ("Используется в").
RELATION_SUPPLY = "Подача данных"
RELATION_CONTAINS = "Содержит"
RELATION_USES = "Зависит от"
RELATION_SHOWS = "Используется в"
RELATION_LINK = "Связь"
RELATION_DERIVES = "Зависит от"
# Контекст рёбер, которые приходят из DAX вычисляемой таблицы.
CALCULATED_CONTEXT = "Вычисляемая таблица"

def name_key(name: str) -> str:
    """Ключ имени Power BI: без обрамляющих кавычек и ведущего «!».

    В модели встречаются имена вида ``'!7.0 Чистая прибыль'``, а в queryRef —
    ``!7.0 Чистая прибыль``; для сравнения они должны совпадать.
    """
    text = (name or "").strip()
    if len(text) >= 2 and text.startswith("'") and text.endswith("'"):
        text = text[1:-1].strip()
    if text.startswith("!"):
        text = text[1:].strip()
    return text.casefold()


_COLUMN_QUOTED = re.compile(r"'([^']+)'\s*\[([^\]]+)\]")
_COLUMN_BARE = re.compile(r"(?<![\w\]\['])([A-Za-zА-Яа-я_][\w.]*)\s*\[([^\]]+)\]")
_MEASURE_REF = re.compile(r"\[([^\]]+)\]")
_TABLE_QUOTED = re.compile(r"'([^']+)'")
_TABLE_BARE = re.compile(r"(?<![\w\].])([A-Za-zА-Яа-я_][\w]*)\s*(?=[\[(])")


@dataclass
class LineageNode:
    """Узел графа."""

    node_id: str
    node_type: str
    name: str


@dataclass
class LineageEdge:
    """Ребро графа: источник → приёмник."""

    source_id: str
    source_type: str
    source_name: str
    target_id: str
    target_type: str
    target_name: str
    relation: str
    context: str = ""

    def row(self) -> Tuple[str, ...]:
        return (self.source_type, self.source_id, self.source_name,
                self.target_type, self.target_id, self.target_name,
                self.relation, self.context or "—")


@dataclass
class LineageGraph:
    """Направленный граф зависимостей документации."""

    nodes: Dict[str, LineageNode] = field(default_factory=dict)
    edges: List[LineageEdge] = field(default_factory=list)

    def add_node(self, node_id: str, node_type: str, name: str) -> str:
        if node_id and node_id not in self.nodes:
            self.nodes[node_id] = LineageNode(node_id, node_type, name)
        return node_id

    def add_edge(self, source_id: str, target_id: str, relation: str,
                 context: str = "") -> None:
        source = self.nodes.get(source_id)
        target = self.nodes.get(target_id)
        if source is None or target is None or source_id == target_id:
            return
        if any(edge.source_id == source_id and edge.target_id == target_id
               and edge.relation == relation and edge.context == context
               for edge in self.edges):
            return
        self.edges.append(LineageEdge(
            source_id=source.node_id,
            source_type=source.node_type,
            source_name=source.name,
            target_id=target.node_id,
            target_type=target.node_type,
            target_name=target.name,
            relation=relation,
            context=context,
        ))

    # ------------------------------------------------------------------ #
    #  Обход графа
    # ------------------------------------------------------------------ #

    def _neighbours(self, node_id: str, forward: bool) -> List[LineageEdge]:
        if forward:
            return [edge for edge in self.edges if edge.source_id == node_id]
        return [edge for edge in self.edges if edge.target_id == node_id]

    def _walk(self, node_id: str, forward: bool) -> List[LineageEdge]:
        visited: Set[str] = {node_id}
        collected: List[LineageEdge] = []
        queue = deque([node_id])
        while queue:
            current = queue.popleft()
            for edge in self._neighbours(current, forward):
                if edge.relation in (RELATION_CONTAINS, RELATION_SUPPLY) and current != node_id:
                    continue
                collected.append(edge)
                neighbour = edge.target_id if forward else edge.source_id
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        return collected

    def upstream(self, node_id: str) -> List[LineageEdge]:
        """Что влияет на объект."""
        return self._walk(node_id, forward=False)

    def downstream(self, node_id: str) -> List[LineageEdge]:
        """На что влияет объект."""
        return self._walk(node_id, forward=True)

    def rows(self, focus: Optional[str] = None,
             direction: str = "both") -> List[Tuple[str, ...]]:
        """Строки для листа «Линейдж» (без фокуса — все рёбра)."""
        if not focus:
            return [edge.row() for edge in self.edges]
        if direction == "up":
            edges = self.upstream(focus)
        elif direction == "down":
            edges = self.downstream(focus)
        else:
            edges = self.upstream(focus) + self.downstream(focus)
        return [self._focus_row(focus, edge) for edge in edges]

    def _focus_row(self, focus: str, edge: LineageEdge) -> Tuple[str, ...]:
        node = self.nodes.get(focus)
        node_type = node.node_type if node else ""
        node_name = node.name if node else focus
        return (focus, node_type, node_name) + edge.row()

    def focus_options(self) -> List[Tuple[str, str, str]]:
        """Пункты для «Фокус для lineage»: (id, тип, имя)."""
        order = {TYPE_TABLE: 0, TYPE_COLUMN: 1, TYPE_MEASURE: 2, TYPE_VISUAL: 3}
        items = [(node.node_id, node.node_type, node.name)
                 for node in self.nodes.values()
                 if node.node_type in order]
        items.sort(key=lambda item: (order.get(item[1], 9), item[2].casefold()))
        return items

    def describe(self, node_id: str) -> str:
        node = self.nodes.get(node_id)
        if node is None:
            return ""
        return f"{node.node_type} | {node.node_id} | {node.name}"

    def find_id(self, text: str) -> Optional[str]:
        """ID узла по ID или по имени (для фокуса lineage)."""
        text = (text or "").strip()
        if not text:
            return None
        if text in self.nodes:
            return text
        lowered = text.casefold()
        for node in self.nodes.values():
            if node.name.casefold() == lowered:
                return node.node_id
        return None


def dax_references(expression: str, model: ModelDoc,
                   owner_measure: str = "") -> Tuple[List[str], List[str], List[str]]:
    """Ссылки DAX: (меры, "таблица[столбец]", таблицы)."""
    text = expression or ""
    # Power BI нечувствителен к регистру в именах: '_ПланСчетов'[Код] и столбец
    # «код» — один и тот же объект, поэтому сравнение — по casefold.
    measure_names = {name_key(measure.name) for measure in model.all_measures}
    table_names = {table.name.casefold() for table in model.tables}

    columns: List[str] = []
    tables: List[str] = []
    consumed: List[Tuple[int, int]] = []

    for match in _COLUMN_QUOTED.finditer(text):
        table, column = match.group(1), match.group(2)
        reference = f"{table}[{column}]"
        if reference not in columns:
            columns.append(reference)
        # Таблица из ссылки 'Т'[К] — тоже зависимость.
        if table.casefold() in table_names and table not in tables:
            tables.append(table)
        consumed.append(match.span())

    for match in _COLUMN_BARE.finditer(text):
        if any(start <= match.start() < end for start, end in consumed):
            continue
        table, column = match.group(1), match.group(2)
        if table.casefold() not in table_names:
            continue
        reference = f"{table}[{column}]"
        if reference not in columns:
            columns.append(reference)
        if table not in tables:
            tables.append(table)
        consumed.append(match.span())

    remaining = list(text)
    for start, end in consumed:
        for index in range(start, min(end, len(remaining))):
            remaining[index] = " "

    # Столбцы по имени: нужно для ссылок вида ``[Сумма]``, где таблица не указана.
    column_by_name: Dict[str, List[ColumnDoc]] = {}
    for column in model.all_columns:
        column_by_name.setdefault(column.name.casefold(), []).append(column)

    measures: List[str] = []
    for match in _MEASURE_REF.finditer("".join(remaining)):
        name = match.group(1)
        if (name_key(name) in measure_names
                and name_key(name) != name_key(owner_measure)
                and name not in measures):
            measures.append(name)
            continue
        # Не мера — столбец с таким именем, если он однозначен: одноимённые
        # столбцы нескольких таблиц без квалификатора не дают надёжной связи.
        candidates = column_by_name.get(name.casefold(), [])
        if len(candidates) != 1:
            continue
        candidate = candidates[0]
        reference = f"{candidate.table}[{candidate.name}]"
        if reference not in columns:
            columns.append(reference)

    for name in _TABLE_QUOTED.findall(text):
        if name.casefold() in table_names and name not in tables:
            tables.append(name)
    for name in _TABLE_BARE.findall("".join(remaining)):
        if name.casefold() in table_names and name not in tables:
            tables.append(name)
    return measures, columns, tables


def _column_index(model: ModelDoc) -> Dict[str, ColumnDoc]:
    return {f"{column.table}[{column.name}]".casefold(): column
            for column in model.all_columns}


def _measure_index(model: ModelDoc) -> Dict[str, MeasureDoc]:
    return {name_key(measure.name): measure for measure in model.all_measures}


def _table_index(model: ModelDoc) -> Dict[str, Any]:
    return {table.name.casefold(): table for table in model.tables}


def build_lineage(result: AnalysisResult) -> LineageGraph:
    """Построить граф зависимостей по результату анализа."""
    graph = LineageGraph()
    model = result.model
    columns = _column_index(model)
    measures = _measure_index(model)
    tables = _table_index(model)

    # Узлы и структурные рёбра — отдельным проходом: ссылки в DAX могут
    # указывать на таблицы, объявленные в модели позже.
    for table in model.tables:
        table_node = graph.add_node(table.table_id, TYPE_TABLE, table.name)
        for index, partition in enumerate(table.partitions, start=1):
            source_id = graph.add_node(
                f"SRC:{table.table_id}:{index}", TYPE_SOURCE,
                partition.source_type or "Источник")
            graph.add_edge(source_id, table_node, RELATION_SUPPLY)

        for column in table.columns:
            column_node = graph.add_node(column.column_id, TYPE_COLUMN, column.name)
            graph.add_edge(table_node, column_node, RELATION_CONTAINS)

        for measure in table.measures:
            measure_node = graph.add_node(measure.measure_id, TYPE_MEASURE, measure.name)
            graph.add_edge(table_node, measure_node, RELATION_CONTAINS)

    # Зависимости по DAX: вычисляемые таблицы, вычисляемые столбцы и меры.
    for table in model.tables:
        for partition in table.partitions:
            if partition.source_type != "calculated":
                continue
            if not partition.expression.strip():
                continue
            ref_measures, ref_columns, ref_tables = dax_references(
                partition.expression, model)
            for reference in ref_columns:
                source = columns.get(reference.casefold())
                if source is not None and source.table != table.name:
                    graph.add_edge(source.column_id, table.table_id,
                                   RELATION_DERIVES, CALCULATED_CONTEXT)
            for name in ref_measures:
                source = measures.get(name_key(name))
                if source is not None:
                    graph.add_edge(source.measure_id, table.table_id,
                                   RELATION_DERIVES, CALCULATED_CONTEXT)
            for name in ref_tables:
                source = tables.get(name.casefold())
                if source is not None and source.table_id != table.table_id:
                    graph.add_edge(source.table_id, table.table_id,
                                   RELATION_DERIVES, CALCULATED_CONTEXT)

        for column in table.columns:
            if not column.expression:
                continue
            ref_measures, ref_columns, ref_tables = dax_references(
                column.expression, model)
            for reference in ref_columns:
                source = columns.get(reference.casefold())
                if source is not None and source.column_id != column.column_id:
                    graph.add_edge(source.column_id, column.column_id, RELATION_DERIVES)
            for name in ref_measures:
                source = measures.get(name_key(name))
                if source is not None:
                    graph.add_edge(source.measure_id, column.column_id, RELATION_DERIVES)
            for name in ref_tables:
                source = tables.get(name.casefold())
                if source is not None and source.table_id != table.table_id:
                    graph.add_edge(source.table_id, column.column_id, RELATION_DERIVES)

        for measure in table.measures:
            ref_measures, ref_columns, ref_tables = dax_references(
                measure.expression, model, owner_measure=measure.name)
            for reference in ref_columns:
                source = columns.get(reference.casefold())
                if source is not None:
                    graph.add_edge(source.column_id, measure.measure_id, RELATION_USES)
            for name in ref_measures:
                source = measures.get(name_key(name))
                if source is not None:
                    graph.add_edge(source.measure_id, measure.measure_id,
                                   RELATION_USES)
            for name in ref_tables:
                source = tables.get(name.casefold())
                if source is not None:
                    graph.add_edge(source.table_id, measure.measure_id,
                                   RELATION_USES)

    for relation in model.relationships:
        source = columns.get(relation.from_ref.casefold())
        target = columns.get(relation.to_ref.casefold())
        if source is not None and target is not None:
            graph.add_edge(source.column_id, target.column_id, RELATION_LINK,
                           relation.state)

    for page in result.report.pages:
        for visual in page.visuals:
            visual_id = graph.add_node(
                f"VIS:{page.name}:{visual.visual_id}", TYPE_VISUAL,
                visual.title or visual.visual_type)
            for item in visual.fields:
                target_id = ""
                if item.table and item.field:
                    reference = f"{item.table}[{item.field}]"
                    column = columns.get(reference.casefold())
                    if column is not None:
                        target_id = column.column_id
                # Имена мер в модели и в Layout различаются кавычками и
                # ведущим «!» («!1.0 доход»): сравнивать нужно через name_key,
                # иначе меры попадают в «Неиспользуемые».
                field_key = name_key(item.field)
                if not target_id and field_key in measures:
                    target_id = measures[field_key].measure_id
                if not target_id:
                    column = _single_column_by_name(model, item.field)
                    if column is not None:
                        target_id = column.column_id
                if target_id:
                    graph.add_edge(target_id, visual_id, RELATION_SHOWS,
                                   f"{page.name} · {item.role}")

            # Поле-параметр роли: в визуале стоит конкретная мера, а сама
            # таблица-параметр (``Параметр[Параметр]``) в проекции не видна.
            # Без этого ребра параметр попадал в «Неиспользуемые объекты»,
            # хотя именно он подменяет поле в визуале.
            for item in visual.fields:
                for reference in _parameter_refs(item.parameter):
                    column = columns.get(reference.casefold())
                    if column is None:
                        continue
                    graph.add_edge(column.column_id, visual_id, RELATION_SHOWS,
                                   f"{page.name} · поле-параметр {item.role}")

            # Фильтры визуала — тоже использование поля: без них меры и
            # столбцы из срезов/фильтров считались неиспользуемыми.
            for visual_filter in visual.filters:
                target_id = _filter_target(visual_filter, columns)
                if target_id:
                    graph.add_edge(target_id, visual_id, RELATION_USES,
                                   f"{page.name} · фильтр визуала")

        for page_filter in page.filters:
            target_id = _filter_target(page_filter, columns)
            page_node = graph.add_node(f"page:{page.page_id or page.name}",
                                       TYPE_TABLE, page.name)
            if target_id:
                graph.add_edge(target_id, page_node, RELATION_USES,
                               f"{page.name} · фильтр листа")

    _add_conditional_edges(result, graph, columns, measures)
    _add_sort_edges(model, graph, columns)
    _add_security_edges(model, graph, columns, measures, tables)
    _add_parameter_edges(model, graph)
    return graph


def _parameter_refs(parameter: str) -> List[str]:
    """Ссылки поля-параметра: ``Параметр[Параметр], Параметр[Другое]``."""
    result: List[str] = []
    for part in str(parameter or "").split(","):
        reference = part.strip()
        if reference.endswith("]") and "[" in reference:
            result.append(reference)
    return result


def _single_column_by_name(model: ModelDoc, name: str) -> Optional[ColumnDoc]:
    """Столбец по имени, если оно однозначно во всей модели."""
    key = name_key(name)
    if not key:
        return None
    found = [column for column in model.all_columns
             if name_key(column.name) == key]
    return found[0] if len(found) == 1 else None


def _filter_target(visual_filter: Any, columns: Dict[str, ColumnDoc]) -> str:
    """ID столбца, на который ссылается фильтр."""
    prop = getattr(visual_filter, "property_name", "")
    entity = getattr(visual_filter, "entity", "")
    if not prop:
        return ""
    if entity:
        column = columns.get(f"{entity}[{prop}]".casefold())
        if column is not None:
            return column.column_id
    found = [column for reference, column in columns.items()
             if reference.endswith(f"[{prop}]".casefold())]
    return found[0].column_id if len(found) == 1 else ""


def _add_conditional_edges(result: AnalysisResult, graph: LineageGraph,
                           columns: Dict[str, ColumnDoc],
                           measures: Dict[str, MeasureDoc]) -> None:
    """Условное форматирование — скрытое использование поля."""
    for item in result.report.conditional_formats:
        visual_id = f"VIS:{item.page}:{item.visual_id}"
        if visual_id not in graph.nodes:
            continue
        references = [item.field]
        references += re.findall(r"\[([^\]]+)\]", item.rule or "")
        for name in references:
            target_id = ""
            key = name_key(name)
            if key in measures:
                target_id = measures[key].measure_id
            else:
                column = columns.get(key)
                if column is None:
                    found = [value for reference, value in columns.items()
                             if reference.endswith(f"[{key}]")]
                    column = found[0] if len(found) == 1 else None
                if column is not None:
                    target_id = column.column_id
            if target_id:
                graph.add_edge(target_id, visual_id, RELATION_USES,
                               f"{item.page} · условное форматирование")


def _add_sort_edges(model: ModelDoc, graph: LineageGraph,
                    columns: Dict[str, ColumnDoc]) -> None:
    """Столбец сортировки другого столбца — зависимость модели."""
    for table in model.tables:
        for column in table.columns:
            if not column.sort_by.strip():
                continue
            source = columns.get(f"{column.table}[{column.sort_by}]".casefold())
            if source is not None and source.column_id != column.column_id:
                graph.add_edge(source.column_id, column.column_id,
                               RELATION_USES, "Сортировка по столбцу")


def _add_security_edges(model: ModelDoc, graph: LineageGraph,
                        columns: Dict[str, ColumnDoc],
                        measures: Dict[str, MeasureDoc],
                        tables: Dict[str, Any]) -> None:
    """RLS: поля из правил безопасности тоже используются."""
    for role in model.roles:
        for permission in role.table_permissions:
            table = tables.get(permission.table.casefold())
            if table is None or not (permission.filter or "").strip():
                continue
            ref_measures, ref_columns, ref_tables = dax_references(
                permission.filter, model)
            for reference in ref_columns:
                source = columns.get(reference.casefold())
                if source is not None:
                    graph.add_edge(source.column_id, table.table_id,
                                   RELATION_USES, f"RLS · {role.name}")
            for name in ref_measures:
                source = measures.get(name_key(name))
                if source is not None:
                    graph.add_edge(source.measure_id, table.table_id,
                                   RELATION_USES, f"RLS · {role.name}")
            for name in ref_tables:
                source = tables.get(name.casefold())
                if source is not None:
                    graph.add_edge(source.table_id, table.table_id,
                                   RELATION_USES, f"RLS · {role.name}")


def _add_parameter_edges(model: ModelDoc, graph: LineageGraph) -> None:
    """Параметры M, на которые ссылаются запросы таблиц."""
    parameters = model.parameters
    if not parameters:
        return
    for expression in model.power_queries:
        text = expression.expression or ""
        if not text.strip():
            continue
        used = [item for item in parameters
                if re.search(rf"(?<![\w.]){re.escape(item.name)}(?![\w])",
                             text, re.IGNORECASE)]
        if not used:
            continue
        targets = [table for table in model.tables
                   if any(part.expression.strip() == text.strip()
                          for part in table.partitions)]
        for parameter in used:
            source_id = graph.add_node(f"SRC:param:{parameter.name}",
                                       TYPE_SOURCE, parameter.name)
            for table in targets:
                graph.add_edge(source_id, table.table_id, RELATION_USES,
                               "Параметр M")


def lineage_section_rows(graph: LineageGraph, focus: Optional[str] = None,
                         direction: str = "both") -> List[Tuple[str, ...]]:
    """Строки раздела «Линейдж» с учётом фокуса."""
    return graph.rows(focus, direction)
