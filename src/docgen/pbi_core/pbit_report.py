"""Разбор слоя отчёта ``.pbit`` — часть ``Report/Layout``.

Layout содержит листы (``sections``), визуальные контейнеры с координатами и
конфигурацией (JSON-строка) и фильтры (тоже JSON-строка). Из конфигурации
достаются тип визуала, заголовок, роли полей и правила условного форматирования.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Tuple

from .schema import (
    BookmarkDoc,
    ConditionalFormatDoc,
    PageDoc,
    ReportDoc,
    VisualDoc,
    VisualFieldDoc,
    VisualFilterDoc,
    stable_id,
)

# Порядок символов сравнения в AST фильтров Power BI (приближение: точный
# enum не документирован, для документации важен сам смысл правила).
COMPARISON_SYMBOLS = {0: "=", 1: ">", 2: ">=", 3: "<", 4: "<=", 5: "<>"}

PROPERTY_LABELS = {
    "backColor": "Значение (фон)",
    "fontColor": "Значение (шрифт)",
    "fill": "Значение (фон)",
    "color": "Значение (цвет)",
    "icon": "Значение (значок)",
    "dataBars": "Значение (гистограмма)",
}

# Подписи объектов оформления (``objects``/``vcObjects``). Поле внутри них —
# тоже использование поля модели: текст и заливка фигуры задаются мерами.
OBJECT_ROLES = {
    "text": "Текст",
    "fill": "Заливка",
    "outline": "Контур",
    "shape": "Фигура",
    "rotation": "Поворот",
    "image": "Изображение",
    "values": "Значения",
    "dataLabels": "Подписи данных",
    "cardTitle": "Заголовок карточки",
    "dataPoint": "Точка данных",
    "title": "Заголовок",
    "subTitle": "Подзаголовок",
    # ``general`` раньше давал роль «Текст» (тело текстового поля) — подпись
    # сохранена, чтобы документ не менял названия ролей.
    "general": "Текст",
}

# Ветки оформления, которые разбираются отдельно и полей визуала не дают:
# фильтры срезов и условное форматирование.
FORMAT_SKIP_KEYS = ("filter", "selfFilter", "Where", "From",
                    "Conditional", "selector")


def _json_obj(value: Any) -> Dict[str, Any]:
    """JSON-строка (или уже объект) в словарь."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _json_any(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return None
    return None


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _string(value: Any) -> str:
    return "" if value is None else str(value)


def _unquote(text: Any) -> str:
    """Снять кавычки JSON-литерала (``"Заголовок"`` → ``Заголовок``)."""
    value = _string(text).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _split_query_ref(query_ref: str) -> Tuple[str, str, str]:
    """``measure: 'Таблица'.Мера`` → (тип, таблица, поле).

    В Layout меры помечаются ведущим ``!`` (``Продажи.!Итог``), а имена могут
    содержать точки; окончательное разрешение делает анализатор по списку
    таблиц модели.
    """
    text = _string(query_ref).strip()
    kind = "field"
    lowered = text.lower()
    if lowered.startswith("measure:"):
        kind = "measure"
        text = text[len("measure:"):].strip()
    elif lowered.startswith("column:"):
        kind = "column"
        text = text[len("column:"):].strip()
    if "." in text:
        table, field = text.rsplit(".", 1)
    else:
        table, field = "", text
    table = _unquote(table.strip())
    field = _unquote(field.strip())
    if field.startswith("!"):
        kind = "measure"
        field = field[1:]
    return kind, table, field


def visual_title(config: Dict[str, Any]) -> str:
    """Заголовок визуала из ``vcObjects.title``."""
    containers = []
    single = config.get("singleVisual")
    if isinstance(single, dict):
        containers.append(single)
    containers.append(config)

    for container in containers:
        objects = container.get("vcObjects")
        if not isinstance(objects, dict):
            continue
        titles = objects.get("title")
        if not isinstance(titles, list):
            continue
        for item in titles:
            if not isinstance(item, dict):
                continue
            properties = item.get("properties")
            if not isinstance(properties, dict):
                continue
            text = properties.get("text")
            expr = text.get("expr") if isinstance(text, dict) else None
            value = _title_text(expr)
            if value:
                return value
    return ""


def _title_text(node: Any) -> str:
    """Текст заголовка: литерал или выражение динамического заголовка.

    Динамический заголовок Power BI хранит выражением: например, для листа
    с подписью «[Название]» в Layout лежит ``Measure.Property = "Название"``,
    а для столбца — ``Column`` с таблицей. Готовой строки в файле нет,
    поэтому подписью становится читаемая ссылка «[Название]» или
    «параметр[Параметр]» — иначе визуал выглядит безымянным.
    """
    if not isinstance(node, dict):
        return ""
    literal = node.get("Literal")
    if isinstance(literal, dict):
        return _unquote(literal.get("Value"))
    for key in ("Measure", "Column"):
        item = node.get(key)
        if not isinstance(item, dict) or not item.get("Property"):
            continue
        name = _string(item.get("Property"))
        source = _json_obj(item.get("Expression")).get("SourceRef") or {}
        entity = _string(source.get("Entity"))
        if key == "Column" and entity and entity != "Measure":
            return f"{entity}[{name}]"
        return f"[{name}]"
    for value in node.values():
        found = _title_text(value)
        if found:
            return found
    return ""


def _semantic_select(query: Any) -> List[Dict[str, Any]]:
    """``Select`` из JSON-строки ``query`` контейнера визуала."""
    data = _json_obj(query)
    commands = data.get("Commands")
    if isinstance(commands, list):
        for command in commands:
            if not isinstance(command, dict):
                continue
            shape = command.get("SemanticQueryDataShapeCommand")
            if not isinstance(shape, dict):
                continue
            inner = shape.get("Query")
            if not isinstance(inner, dict):
                continue
            select = inner.get("Select")
            if isinstance(select, list):
                return [item for item in select if isinstance(item, dict)]
    return []


def _query_metadata(single: Dict[str, Any], query: Any = None) -> Dict[str, str]:
    """Точные имена полей из ``queryMetadata``: queryRef → имя в модели.

    В Layout ``queryRef`` бывает искажён: у меры «700.1 точка безубыточности»
    он записан как ``! Меры SQL.100.1 точка безубыточности``, и разбор по
    точке даёт несуществующее «1 точка безубыточности». Настоящее имя лежит
    в ``queryMetadata.Select[].Measure.Property`` (или ``Column.Property``).
    """
    result: Dict[str, str] = {}
    items: List[Dict[str, Any]] = []
    metadata = single.get("queryMetadata")
    if isinstance(metadata, dict) and isinstance(metadata.get("Select"), list):
        items = [item for item in metadata["Select"] if isinstance(item, dict)]
    if not items:
        # В части файлов рядом с проекциями лежит ``prototypeQuery`` без
        # обёртки ``Commands``: в нём Name/Property — единственный источник
        # настоящего имени поля (например, меры с точкой в названии).
        for holder in (single.get("prototypeQuery"), query):
            data = _json_obj(holder)
            select = data.get("Select")
            if isinstance(select, list) and select:
                items = [item for item in select if isinstance(item, dict)]
                break
    if not items:
        items = _semantic_select(query)
    for item in items:
        name = _string(item.get("Name"))
        if not name:
            continue
        real = ""
        for kind in ("Measure", "Column"):
            holder = item.get(kind)
            if isinstance(holder, dict):
                real = _string(holder.get("Property")) or real
                if real:
                    break
        if not real:
            real = _string(item.get("Restatement"))
        if real:
            result[name.casefold()] = real
    return result


AGGREGATION_NAMES = {0: "Sum", 1: "Average", 2: "Count", 3: "Min",
                     4: "Max", 5: "CountNonNull", 6: "Median",
                     7: "StandardDeviation", 8: "Variance"}


def _semantic_query(query: Any) -> Dict[str, Any]:
    """Внутренний ``Query`` команды ``SemanticQueryDataShapeCommand``."""
    data = _json_obj(query)
    commands = data.get("Commands")
    if isinstance(commands, list):
        for command in commands:
            if not isinstance(command, dict):
                continue
            shape = command.get("SemanticQueryDataShapeCommand")
            if isinstance(shape, dict) and isinstance(shape.get("Query"), dict):
                return shape["Query"]
    return data if isinstance(data.get("From"), list) else {}


def _query_aliases(query: Any) -> Dict[str, str]:
    """Алиасы ``From`` запроса: ``"c"`` → ``"calendar"``."""
    inner = _semantic_query(query)
    aliases: Dict[str, str] = {}
    for item in inner.get("From") or []:
        if not isinstance(item, dict):
            continue
        name = _string(item.get("Name"))
        entity = _string(item.get("Entity"))
        if name and entity:
            aliases[name] = entity
    return aliases


def _source_entity(node: Any, aliases: Dict[str, str]) -> str:
    """Имя таблицы из первого ``SourceRef`` внутри узла AST."""
    if isinstance(node, dict):
        source = node.get("SourceRef")
        if isinstance(source, dict):
            entity = _string(source.get("Entity"))
            if entity:
                return entity
            alias = _string(source.get("Source"))
            if alias:
                return aliases.get(alias, "")
        for value in node.values():
            found = _source_entity(value, aliases)
            if found:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _source_entity(item, aliases)
            if found:
                return found
    return ""


def _select_details(query: Any) -> Dict[str, Dict[str, str]]:
    """Разбор ``Select`` запроса: queryRef → таблица, поле, уровень, агрегат.

    Именно из ``Select`` видно, что поле — уровень иерархии
    (``calendar.Date.…Год`` → ``calendar``, «Иерархия дат», «Год»), а не
    столбец таблицы с длинным GUID-именем.
    """
    inner = _semantic_query(query)
    select = inner.get("Select")
    if not isinstance(select, list):
        return {}
    aliases = _query_aliases(inner)
    details: Dict[str, Dict[str, str]] = {}
    for item in select:
        if not isinstance(item, dict):
            continue
        name = _string(item.get("Name"))
        if not name:
            continue
        info = {"kind": "", "table": "", "field": "", "hierarchy": "",
                "level": "", "aggregation": ""}
        column = item.get("Column")
        if isinstance(column, dict):
            info["kind"] = "column"
            info["table"] = _source_entity(column, aliases)
            info["field"] = _string(column.get("Property"))
        measure = item.get("Measure")
        if isinstance(measure, dict):
            info["kind"] = "measure"
            info["table"] = _source_entity(measure, aliases)
            info["field"] = _string(measure.get("Property"))
        aggregation = item.get("Aggregation")
        if isinstance(aggregation, dict):
            info["kind"] = "aggregation"
            inner_expr = aggregation.get("Expression")
            column = (inner_expr.get("Column")
                      if isinstance(inner_expr, dict) else None)
            if isinstance(column, dict):
                info["table"] = _source_entity(column, aliases)
                info["field"] = _string(column.get("Property"))
            function = aggregation.get("Function")
            info["aggregation"] = AGGREGATION_NAMES.get(
                int(function) if isinstance(function, (int, float)) else -1,
                "Агрегат")
        level = item.get("HierarchyLevel")
        if isinstance(level, dict):
            info["kind"] = "level"
            info["level"] = _string(level.get("Level"))
            expression = level.get("Expression")
            hierarchy = (expression.get("Hierarchy")
                         if isinstance(expression, dict) else None)
            if isinstance(hierarchy, dict):
                info["hierarchy"] = _string(hierarchy.get("Hierarchy"))
                info["table"] = _source_entity(hierarchy, aliases)
            if info["table"].casefold() == "measure":
                info["table"] = ""
        details[name.casefold()] = info
    return details


def _parse_display_names(single: Dict[str, Any]) -> Dict[str, str]:
    """Подписи полей в визуале: ``columnProperties[].displayName``."""
    result: Dict[str, str] = {}
    properties = single.get("columnProperties")
    if isinstance(properties, dict):
        for reference, value in properties.items():
            if not isinstance(value, dict):
                continue
            name = _string(value.get("displayName"))
            if name:
                result[_string(reference).casefold()] = name
    return result


def _parse_field_parameters(single: Dict[str, Any]) -> Dict[str, str]:
    """Поле-параметры роли: какая именно роль подменяется параметром.

    В визуале с полем-параметром в проекции стоит конкретное поле, а
    ``queryFieldParametersByRole`` показывает, что на самом деле роль
    занимает параметр («Y → Параметр[Параметр]»).
    """
    result: Dict[str, str] = {}
    raw = single.get("queryFieldParametersByRole")
    if not isinstance(raw, dict):
        return result
    for role, items in raw.items():
        references: List[str] = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            expr = item.get("expr")
            holder = expr.get("Column") if isinstance(expr, dict) else None
            if not isinstance(holder, dict):
                holder = expr.get("Measure") if isinstance(expr, dict) else None
            if not isinstance(holder, dict):
                continue
            table = _source_entity(holder, {})
            field = _string(holder.get("Property"))
            if field:
                references.append(f"{table}[{field}]" if table else field)
        if references:
            result[_string(role)] = ", ".join(references)
    return result


def _attach_parameters(fields: List[VisualFieldDoc],
                       parameters: Dict[str, str]) -> None:
    """Пометить поля ролей, которые занимает поле-параметр.

    В проекции стоит конкретное поле (мера, выбранная в параметре), а
    ``queryFieldParametersByRole`` показывает сам параметр. Без пометки в
    структуре была видна только мера, и роль выглядела обычной.
    """
    if not parameters:
        return
    by_role = {(role or "").casefold(): reference
               for role, reference in parameters.items()}
    for item in fields:
        reference = by_role.get((item.role or "").casefold())
        if reference and not item.parameter:
            item.parameter = reference


def _parse_expansion(single: Dict[str, Any]) -> List[str]:
    """Раскрытые и свёрнутые уровни матрицы (``expansionStates``)."""
    result: List[str] = []
    states = single.get("expansionStates")
    if not isinstance(states, list):
        return result
    for state in states:
        if not isinstance(state, dict):
            continue
        roles = ", ".join(_string(role) for role in state.get("roles") or [])
        for level in state.get("levels") or []:
            if not isinstance(level, dict):
                continue
            references = [_string(item)
                          for item in level.get("queryRefs") or [] if item]
            name = ", ".join(references)
            if not name:
                continue
            state_text = "свёрнут" if level.get("isCollapsed") else "раскрыт"
            result.append(f"{name} ({state_text})" +
                          (f" · {roles}" if roles else ""))
    return result


def _parse_fields(config: Dict[str, Any], query: Any = None) -> List[VisualFieldDoc]:
    single = config.get("singleVisual")
    if not isinstance(single, dict):
        return []
    projections = single.get("projections")
    if not isinstance(projections, dict):
        return []

    metadata = _query_metadata(single, query)
    details = _select_details(query)
    display = _parse_display_names(single)
    fields: List[VisualFieldDoc] = []
    for role, items in projections.items():
        if not isinstance(items, list):
            continue
        for order, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            query_ref = _string(item.get("queryRef"))
            kind, table, field = _split_query_ref(query_ref)
            real = metadata.get(query_ref.casefold())
            info = details.get(query_ref.casefold(), {})
            hierarchy = info.get("hierarchy", "")
            level = info.get("level", "")
            aggregation = info.get("aggregation", "")
            if info:
                table = info.get("table") or table
                field = info.get("field") or field
                if level:
                    field = level
                if aggregation:
                    field = info.get("field") or field
                if not (level or aggregation) and field:
                    # Точное имя важнее искажённого queryRef.
                    query_ref = field
            elif real:
                # Точное имя важнее эвристики: по нему analyzer найдёт меру
                # или столбец без разбора неоднозначных точек.
                field = real
                query_ref = real
            display_name = (display.get(query_ref.casefold())
                            or display.get(query_ref.casefold() + ".")
                            or real
                            or (f"{hierarchy} → {level}" if level else "")
                            or field or query_ref)
            fields.append(VisualFieldDoc(
                role=_string(role),
                order=order,
                query_ref=query_ref,
                display_name=display_name,
                table=table,
                field=field,
                field_id=kind,
                hierarchy=hierarchy,
                level=level,
                aggregation=aggregation,
            ))
    return fields


def _expr_fields(node: Any, role: str, out: List[VisualFieldDoc],
                 depth: int = 0, skip: Tuple[str, ...] = ()) -> None:
    """Ссылки на меры и столбцы внутри выражения оформления.

    Динамический заголовок, подзаголовок, текст и подписи фигуры — тоже
    использование поля: без этих ссылок меры вида «! Update» или мера в
    тексте фигуры (``objects.text``) попадали в «Неиспользуемые».

    ``skip`` — ветки, которые разбираются отдельно (фильтры и условное
    форматирование).
    """
    if depth > 10:
        return
    if isinstance(node, dict):
        for key, kind in (("Measure", "measure"), ("Column", "column")):
            holder = node.get(key)
            if not isinstance(holder, dict) or not holder.get("Property"):
                continue
            entity = ""
            expression = holder.get("Expression")
            if isinstance(expression, dict):
                source = expression.get("SourceRef")
                if isinstance(source, dict):
                    entity = (_string(source.get("Entity"))
                              or _string(source.get("Source")))
            if entity.casefold() == "measure":
                entity = ""
            name = _string(holder.get("Property"))
            out.append(VisualFieldDoc(
                role=role,
                order=0,
                query_ref=name,
                display_name=name,
                table=entity,
                field=name,
                field_id=kind,
            ))
        for key, value in node.items():
            if key in skip:
                continue
            _expr_fields(value, role, out, depth + 1, skip)
    elif isinstance(node, list):
        for item in node:
            _expr_fields(item, role, out, depth + 1, skip)


def _dynamic_fields(config: Dict[str, Any]) -> List[VisualFieldDoc]:
    """Поля из оформления визуала: заголовки, текст, заливка и подписи.

    Обходятся все объекты ``vcObjects`` и ``objects``: только так находятся
    меры, задающие текст и заливку фигуры (``objects.text``,
    ``objects.fill``) — без этого они попадали в «Неиспользуемые».
    """
    found: List[VisualFieldDoc] = []
    containers: List[Dict[str, Any]] = []
    single = config.get("singleVisual")
    if isinstance(single, dict):
        containers.append(single)
    containers.append(config)

    for container in containers:
        for block_name in ("vcObjects", "objects"):
            block = container.get(block_name)
            if not isinstance(block, dict):
                continue
            for object_name, items in block.items():
                name = _string(object_name)
                # Неизвестный объект сохраняет своё имя как роль.
                role = OBJECT_ROLES.get(name) or name
                _expr_fields(items, role, found, skip=FORMAT_SKIP_KEYS)
    return found


def _merge_fields(fields: List[VisualFieldDoc],
                  extra: Iterable[VisualFieldDoc]) -> List[VisualFieldDoc]:
    """Добавить динамические поля, не повторяя уже выведенные строки."""
    seen = {(item.role.casefold(), item.table.casefold(), item.field.casefold())
            for item in fields}
    for item in extra:
        key = (item.role.casefold(), item.table.casefold(), item.field.casefold())
        if key in seen:
            continue
        seen.add(key)
        fields.append(item)
    return fields


def _find_column_refs(node: Any, out: List[Tuple[str, str]],
                      aliases: Dict[str, str] = None) -> None:
    """Собрать ссылки ``(сущность, свойство)`` из AST фильтра.

    В ``query.Where`` таблица указана алиасом (``"c"``), поэтому им переводится
    в имя по ``From`` запроса (``"calendar"``).
    """
    if isinstance(node, dict):
        column = node.get("Column")
        if isinstance(column, dict) and column.get("Property"):
            entity = ""
            expression = column.get("Expression")
            if isinstance(expression, dict):
                source = expression.get("SourceRef")
                if isinstance(source, dict):
                    entity = _string(source.get("Entity"))
                    if not entity and aliases:
                        entity = aliases.get(_string(source.get("Source")), "")
            out.append((entity, _string(column.get("Property"))))
        for value in node.values():
            _find_column_refs(value, out, aliases)
    elif isinstance(node, list):
        for item in node:
            _find_column_refs(item, out, aliases)


def _find_literals(node: Any, out: List[str]) -> None:
    """Собрать значения литералов фильтра."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"Value", "Values", "Literal"}:
                if isinstance(value, (int, float)):
                    out.append(str(value))
                elif isinstance(value, str):
                    out.append(_unquote(value))
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, (int, float)):
                            out.append(str(item))
                        elif isinstance(item, str):
                            out.append(_unquote(item))
            _find_literals(value, out)
    elif isinstance(node, list):
        for item in node:
            _find_literals(item, out)


def _has_key(node: Any, name: str) -> bool:
    if isinstance(node, dict):
        return name in node or any(_has_key(value, name) for value in node.values())
    if isinstance(node, list):
        return any(_has_key(item, name) for item in node)
    return False


def _summarize_filter(data: Any, entity: str, prop: str) -> str:
    """Короткое правило фильтра: ``use_in_dds IN (1)``."""
    if not prop:
        return ""
    values: List[str] = []
    _find_literals(data, values)
    unique: List[str] = []
    for item in values:
        if item not in unique:
            unique.append(item)
    if _has_key(data, "In") or len(unique) > 1:
        joined = ", ".join(unique) if unique else "…"
        return f"{prop} IN ({joined})"
    if unique:
        return f"{prop} = {unique[0]}"
    return prop


def _filter_items(raw: Any) -> List[Dict[str, Any]]:
    """Элементы списка фильтров: ``filters`` хранится JSON-строкой."""
    data = _json_any(raw)
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def _filter_where(item: Dict[str, Any]) -> Any:
    """Условие фильтра (``Where``) или ``None`` для «все значения».

    У среза без выбора в ``filters`` лежит только ссылка на поле
    (``expression``/``type``), без ``filter.Where``: такой срез ничего не
    ограничивает и фильтром не считается.
    """
    payload = item.get("filter")
    if isinstance(payload, str):
        payload = _json_obj(payload)
    if not isinstance(payload, dict) or not payload:
        return None
    where = payload.get("Where")
    if where is None:
        where = payload.get("where")
    if where is not None and not _has_key(where, "Condition") and not _has_key(where, "Expression"):
        # Пустой Where/шаблон без условий ничего не ограничивает.
        return None
    return where if where is not None else payload.get("Condition")


def _parse_filters(raw: Any, scope: str = "") -> List[VisualFilterDoc]:
    """Действующие фильтры с областью видимости.

    Фильтр без условия (срез в состоянии «все значения») пропускается:
    иначе в документе появлялись строки вида «Фильтр · Date · 4000»,
    где 4000 — слой визуала, а не значение фильтра.
    """
    found: List[VisualFilterDoc] = []
    for item in _filter_items(raw):
        where = _filter_where(item)
        if where is None:
            continue
        refs: List[Tuple[str, str]] = []
        _find_column_refs(item.get("expression"), refs)
        expression = _json_obj(item.get("expression"))
        _find_column_refs(expression, refs)
        if not refs:
            # Некоторые версии Layout не дублируют ссылку в ``expression``:
            # поле есть только в AST условия.
            _find_column_refs(where, refs)
        if not refs:
            continue
        condition = _ast_text(where).strip()
        if not condition:
            continue
        values: List[str] = []
        _find_literals(where, values)
        unique: List[str] = []
        for value in values:
            value_text = _literal_text(value)
            if value_text not in unique:
                unique.append(value_text)
        for entity, prop in refs:
            if any(found_item.property_name == prop
                   and found_item.entity == entity for found_item in found):
                continue
            found.append(VisualFilterDoc(
                entity=entity,
                property_name=prop,
                expression=_summarize_filter(where, entity, prop),
                raw=_string(raw),
                scope=scope,
                condition=condition,
                values=unique,
            ))
    return found


def _filters_from_where(where: Any, aliases: Dict[str, str],
                        scope: str = "Визуал") -> List[VisualFilterDoc]:
    """Фильтры из семантического запроса (``Query.Where``).

    В большинстве файлов выбор среза хранится не в ``filters`` контейнера,
    а в запросе визуала: без этого раздел «Фильтры» показывал ноль, хотя
    срезы ограничивают данные.
    """
    found: List[VisualFilterDoc] = []
    conditions = where if isinstance(where, list) else ([where] if where else [])
    for condition in conditions:
        refs: List[Tuple[str, str]] = []
        _find_column_refs(condition, refs, aliases)
        if not refs:
            continue
        text = _ast_text(condition).strip()
        if not text:
            continue
        values: List[str] = []
        _find_literals(condition, values)
        unique: List[str] = []
        for value in values:
            value_text = _literal_text(value)
            if value_text not in unique:
                unique.append(value_text)
        for entity, prop in refs:
            if any(item.property_name == prop and item.entity == entity
                   for item in found):
                continue
            found.append(VisualFilterDoc(
                entity=entity,
                property_name=prop,
                expression=_summarize_filter(condition, entity, prop),
                scope=scope,
                condition=text,
                values=unique,
            ))
    return found


def _query_filters(raw_query: Any, scope: str = "Визуал"
                   ) -> List[VisualFilterDoc]:
    """Фильтры из ``query.Where`` визуального контейнера."""
    inner = _semantic_query(raw_query)
    if not inner:
        return []
    return _filters_from_where(inner.get("Where"), _query_aliases(inner), scope)


def _transform_filters(container: Dict[str, Any], scope: str = "Визуал"
                       ) -> List[VisualFilterDoc]:
    """Фильтры из ``dataTransforms`` (выбор среза, диапазон дат)."""
    transforms = _json_obj(container.get("dataTransforms"))
    objects = transforms.get("objects")
    if isinstance(objects, str):
        objects = _json_obj(objects)
    if not isinstance(objects, dict):
        return []
    found: List[VisualFilterDoc] = []
    for group in objects.values():
        for entry in group if isinstance(group, list) else []:
            if not isinstance(entry, dict):
                continue
            properties = entry.get("properties")
            if not isinstance(properties, dict):
                continue
            payload = properties.get("filter")
            if isinstance(payload, dict):
                payload = payload.get("filter")
            query = _json_obj(payload)
            if not query:
                continue
            aliases = {_string(item.get("Name")): _string(item.get("Entity"))
                       for item in query.get("From") or []
                       if isinstance(item, dict)}
            found.extend(_filters_from_where(query.get("Where"), aliases,
                                             scope))
    return found


def _slicer_object_filters(single: Dict[str, Any]) -> List[VisualFilterDoc]:
    """Фильтр среза, записанный в его оформлении (``objects.general``).

    У скрытого срезa-ползунка нет выбора в ``dataTransforms``: условие лежит
    в ``objects.general[].properties.filter.filter.Where``. Без разбора этого
    места фильтр скрытого срезa приписывался листу.
    """
    found: List[VisualFilterDoc] = []
    for block_name in ("objects", "vcObjects"):
        block = single.get(block_name)
        if not isinstance(block, dict):
            continue
        for entry in block.get("general") or []:
            properties = (entry.get("properties")
                          if isinstance(entry, dict) else None)
            if not isinstance(properties, dict):
                continue
            payload = properties.get("filter")
            if isinstance(payload, dict):
                payload = payload.get("filter")
            query = _json_obj(payload)
            if not query:
                continue
            aliases = {_string(item.get("Name")): _string(item.get("Entity"))
                       for item in query.get("From") or []
                       if isinstance(item, dict)}
            found.extend(_filters_from_where(query.get("Where"), aliases,
                                             "Визуал"))
    return found


def _transform_selection(container: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Режим среза и его активные элементы из ``dataTransforms``.

    ``projectionActiveItems`` показывает, какая роль реально выбрана
    в срезе (одно значение или диапазон), а ``mode`` — способ выбора.
    """
    transforms = _json_obj(container.get("dataTransforms"))
    mode = ""
    objects = transforms.get("objects")
    if isinstance(objects, str):
        objects = _json_obj(objects)
    if isinstance(objects, dict):
        for group in objects.values():
            for entry in group if isinstance(group, list) else []:
                properties = (entry.get("properties")
                              if isinstance(entry, dict) else None)
                if not isinstance(properties, dict):
                    continue
                expr = properties.get("mode")
                holder = expr.get("expr") if isinstance(expr, dict) else None
                literal = (holder.get("Literal")
                           if isinstance(holder, dict) else None)
                if isinstance(literal, dict) and literal.get("Value"):
                    mode = _literal_text(literal.get("Value"))
    active: List[str] = []
    items = transforms.get("projectionActiveItems")
    if isinstance(items, dict):
        for role, entries in items.items():
            for entry in entries if isinstance(entries, list) else []:
                if not isinstance(entry, dict):
                    continue
                reference = _string(entry.get("queryRef"))
                if reference:
                    active.append(f"{_string(role)}: {reference}")
    return mode, active


def _merge_filters(*groups: Iterable[VisualFilterDoc]
                   ) -> List[VisualFilterDoc]:
    """Склеить фильтры без повторов (одинаковые поле и условие)."""
    merged: List[VisualFilterDoc] = []
    seen: set = set()
    for group in groups:
        for item in group:
            key = (item.scope, item.entity.casefold(),
                   item.property_name.casefold(), item.condition.casefold())
            if key in seen:
                continue
            seen.add(key)
            merged.append(item)
    return merged


def _collect_conditionals(node: Any, path: Tuple[str, ...],
                          out: List[Tuple[Tuple[str, ...], Dict[str, Any],
                                         str]], metadata: str = "") -> None:
    if isinstance(node, dict):
        # ``selector.metadata`` записи оформления говорит, к какому полю
        # относится правило (``Sum(Продажи.Прибыль)``); он ближе к истине,
        # чем первое поле визуала.
        selector = node.get("selector")
        if isinstance(selector, dict) and selector.get("metadata"):
            metadata = str(selector["metadata"])
        for key, value in node.items():
            if key == "Conditional" and isinstance(value, dict):
                out.append((path, value, metadata))
            else:
                _collect_conditionals(value, path + (str(key),), out,
                                      metadata)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            _collect_conditionals(item, path + (str(index),), out, metadata)


def _literal_text(value: Any) -> str:
    """Текст литерала: строка без кавычек, число как есть.

    Числовые литералы DAX приходят из Layout с суффиксом типа (``0L``,
    ``0D``): в документе они читаются как обычные числа — ``Прибыль < 0``.
    Даты (``datetime'2022-04-30T00:00:00'``) сокращаются до ``30.04.2022``.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = _string(value).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        # Строковый литерал: суффиксы чисел к нему не относятся.
        return _unquote(text)
    lowered = text.lower()
    for prefix in ("datetime'", "datetime\\'"):
        if lowered.startswith(prefix) and text.endswith("'"):
            inner = text[len(prefix):-1].strip()
            return _date_text(inner)
    return _number_text(text)


def _date_text(text: str) -> str:
    """ISO-дата из литерала Power BI: ``2022-04-30T00:00:00`` → ``30.04.2022``."""
    raw = text.split("T", 1)[0].split(" ", 1)[0]
    parts = raw.split("-")
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return text


def _number_text(text: str) -> str:
    """Убрать суффикс типа DAX у числового литерала: ``0L`` → ``0``."""
    if len(text) > 1 and text[-1] in "LDMF":
        try:
            float(text[:-1])
        except ValueError:
            return text
        return text[:-1]
    return text


def _ast_text(node: Any) -> str:
    """Читаемый текст условия из AST Power BI (для раздела УФ)."""
    if isinstance(node, dict):
        column = node.get("Column")
        if isinstance(column, dict) and column.get("Property"):
            return _string(column.get("Property"))
        measure = node.get("Measure")
        if isinstance(measure, dict) and measure.get("Property"):
            return _string(measure.get("Property"))
        literal = node.get("Literal")
        if isinstance(literal, dict):
            return _literal_text(literal.get("Value"))
        comparison = node.get("Comparison")
        if isinstance(comparison, dict):
            left = _ast_text(comparison.get("Left"))
            right = _ast_text(comparison.get("Right"))
            symbol = COMPARISON_SYMBOLS.get(comparison.get("ComparisonKind"), "?")
            return f"{left} {symbol} {right}"
        for key, glue in (("And", " и "), ("Or", " или ")):
            if key in node and isinstance(node[key], dict):
                pair = node[key]
                return (f"{_ast_text(pair.get('Left'))}{glue}"
                        f"{_ast_text(pair.get('Right'))}")
        if "Not" in node and isinstance(node["Not"], dict):
            return f"не {_ast_text(node['Not'].get('Expression'))}"
        for key in ("In", "Contains", "StartsWith", "EndsWith"):
            if key in node and isinstance(node[key], dict):
                payload = node[key]
                expressions = payload.get("Expressions") or []
                values = payload.get("Values") or []
                left = ", ".join(_ast_text(item) for item in expressions)
                right = ", ".join(_ast_text(item) for item in values)
                return f"{left} {key} ({right})"
        for value in node.values():
            text = _ast_text(value)
            if text:
                return text
        return ""
    if isinstance(node, list):
        parts = [_ast_text(item) for item in node]
        return ", ".join(part for part in parts if part)
    return _literal_text(node)


def _condition_cases(conditional: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Пары (правило, цвет) по каждому случаю ``Conditional``.

    В актуальном Layout правило лежит в ``Condition``, а цвет — в ``Value``;
    в старых файлах пара была в ``Value``/``Color``. Поддержаны оба вида.
    """
    cases = conditional.get("Cases")
    if not isinstance(cases, list):
        return []
    result: List[Tuple[str, str]] = []
    for case in cases:
        if not isinstance(case, dict):
            continue
        if "Condition" in case:
            rule = _ast_text(case.get("Condition"))
            color = _ast_text(case.get("Value"))
        else:
            rule = _ast_text(case.get("Value"))
            color = _ast_text(case.get("Color"))
        if rule or color:
            result.append((rule, color))
    return result


SPECIFIC_PROPERTIES = {"backColor", "fontColor", "dataBars", "icon"}


def element_label(path: Iterable[str]) -> str:
    """Подпись элемента оформления по пути ключей.

    Сначала ищутся конкретные свойства (фон/шрифт), потому что у цвета путь
    заканчивается общим ключом ``color``.
    """
    parts = list(path)
    for key in reversed(parts):
        if key in SPECIFIC_PROPERTIES:
            return PROPERTY_LABELS[key]
    for key in reversed(parts):
        if key in PROPERTY_LABELS:
            return PROPERTY_LABELS[key]
    if parts:
        return f"Значение ({parts[-1]})"
    return "Значение"


def _field_doc_ref(item: VisualFieldDoc) -> str:
    """Поле визуала в записи ``Таблица[Поле]``.

    ``queryRef`` в Layout бывает коротким (``Менеджер``): для документа
    нужна полная ссылка, иначе неясно, из какой таблицы поле.
    """
    table = str(item.table or "").strip()
    field = str(item.field or "").strip()
    if table and field:
        return f"{table}[{field}]"
    return str(item.query_ref or field).strip()


def _visual_field_ref(visual: VisualDoc) -> str:
    """Первое поле визуала — только запасной вариант для УФ."""
    return _field_doc_ref(visual.fields[0]) if visual.fields else ""


def _metadata_ref(metadata: str) -> str:
    """Поле из ``selector.metadata``: ``Sum(Продажи.Прибыль)`` →
    ``Продажи[Прибыль]``."""
    text = str(metadata or "").strip()
    if "(" in text and text.endswith(")"):
        text = text[text.index("(") + 1:-1].strip()
    if "." not in text:
        return ""
    table, field = text.rsplit(".", 1)
    table, field = table.strip(), field.strip()
    if not table or not field:
        return ""
    return f"{table}[{field}]"


def _condition_field_ref(conditional: Dict[str, Any],
                         visual: VisualDoc) -> str:
    """Поле из AST условия правила: ``Measure``/``Column`` → ссылка.

    В условии есть только ``Property`` (``Прибыль``), поэтому имя
    сопоставляется с полями визуала и берётся их ``Таблица[Поле]``.
    """
    names: List[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key in ("Measure", "Column"):
                item = node.get(key)
                if isinstance(item, dict) and item.get("Property"):
                    names.append(str(item["Property"]))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(conditional)
    for name in names:
        for item in visual.fields:
            if str(item.field or "").casefold() != name.casefold():
                continue
            reference = _field_doc_ref(item)
            if reference:
                return reference
    return ""


def _parse_conditional_formats(page: PageDoc, visual: VisualDoc,
                               config: Dict[str, Any]) -> List[ConditionalFormatDoc]:
    found: List[Tuple[Tuple[str, ...], Dict[str, Any], str]] = []
    single = config.get("singleVisual")
    if isinstance(single, dict):
        _collect_conditionals(single.get("vcObjects"), ("vcObjects",), found)
        _collect_conditionals(single.get("objects"), ("objects",), found)
    _collect_conditionals(config.get("vcObjects"), ("vcObjects",), found)
    _collect_conditionals(config.get("objects"), ("objects",), found)

    field_name = _visual_field_ref(visual)
    formats: List[ConditionalFormatDoc] = []
    for path, conditional, metadata in found:
        reference = (_metadata_ref(metadata)
                     or _condition_field_ref(conditional, visual)
                     or field_name)
        for rule, color in _condition_cases(conditional):
            formats.append(ConditionalFormatDoc(
                page=page.name,
                visual_id=visual.visual_id,
                field=reference,
                element=element_label(path),
                rule=rule,
                color=color,
            ))
    return formats


def _split_top(text: str) -> List[str]:
    """Разделить строку по запятым верхнего уровня.

    Кавычки и вложенные вызовы (``NAMEOF('Measure'[Выручка])``) не
    разрезаются: иначе строки таблицы-параметра распались бы на части.
    """
    parts: List[str] = []
    current: List[str] = []
    depth = 0
    quote = ""
    for char in text:
        if quote:
            current.append(char)
            if char == quote:
                quote = ""
            continue
        if char in "'\"":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    tail = "".join(current).strip()
    if tail:
        parts.append(tail)
    return parts


def _parameter_rows(expression: str) -> List[List[str]]:
    """Строки вычисляемой таблицы-параметра: ``{(...), (...)}``."""
    start = expression.find("{")
    end = expression.rfind("}")
    if start < 0 or end <= start:
        return []
    rows: List[List[str]] = []
    for chunk in _split_top(expression[start + 1:end]):
        chunk = chunk.strip()
        if chunk.startswith("(") and chunk.endswith(")"):
            chunk = chunk[1:-1]
        args = _split_top(chunk)
        if args:
            rows.append(args)
    return rows


def _parameter_items(model: Any, table: str, column: str) -> List[str]:
    """Подписи значений параметра для плиток среза.

    Таблица-параметр — вычисляемая таблица из кортежей
    ``("Выручка", NAMEOF('Measure'[Выручка]), 0, "Выручка")``: номер
    элемента берётся из ``source_column`` столбца (``[Value4]`` → 4-й).
    """
    if model is None:
        return []
    table_doc = model.table(table)
    if table_doc is None:
        return []
    expression = (table_doc.source_expression or "").strip()
    if not expression:
        return []
    column_doc = model.column(table, column)
    index = 0
    source = (column_doc.source_column if column_doc else "").strip("[]")
    digits = ""
    for char in reversed(source):
        if not char.isdigit():
            break
        digits = char + digits
    if digits:
        index = max(int(digits) - 1, 0)
    items: List[str] = []
    for row in _parameter_rows(expression):
        if index >= len(row):
            continue
        value = row[index].strip().strip("'\"")
        if value and "NAMEOF" not in value.upper() and value not in items:
            items.append(value)
    return items


def _slicer_style(config: Dict[str, Any]) -> Dict[str, Any]:
    """Режим, ориентация и диапазон дат среза из ``objects``."""
    general = _style_props(config, "general")
    data = _style_props(config, "data")
    orientation = _number_prop(general.get("orientation"), -1)
    style: Dict[str, Any] = {
        "slicer_mode": "",
        "slicer_orientation": ("horizontal" if orientation == 1
                               else "vertical" if orientation == 0 else ""),
        "slicer_start": "",
        "slicer_end": "",
        "slicer_values": [],
        "slicer_items": [],
    }
    mode = data.get("mode")
    if mode:
        style["slicer_mode"] = _literal_text(_expr_value(mode))
    start = data.get("startDate")
    if start:
        style["slicer_start"] = _literal_text(_expr_value(start))
    end = data.get("endDate")
    if end:
        style["slicer_end"] = _literal_text(_expr_value(end))
    return style


def _visual_hidden(config: Dict[str, Any], single: Any) -> bool:
    """Визуал скрыт: ``isHidden`` или ``display.mode = hidden``.

    Power BI хранит невидимые элементы (кнопки навигации и т. п.) в двух
    видах: флагом ``isHidden`` и режимом отображения ``hidden``.
    """
    if _truthy(config.get("isHidden")):
        return True
    if not isinstance(single, dict):
        return False
    if _truthy(single.get("isHidden")):
        return True
    display = single.get("display")
    return (isinstance(display, dict)
            and _string(display.get("mode")).casefold() == "hidden")


def _slicer_hidden(single: Any) -> bool:
    """Срез без шапки и ползунка: на листе его не видно.

    Power BI хранит такой фильтр-ползунок полноценным визуалом, но с
    ``header.show`` и ``slider.show`` в ``false``. Пользователь не видит его
    в отчёте, а условие при этом действует — документ должен это сказать.
    """
    if not isinstance(single, dict):
        return False
    # Диапазон дат с сохранёнными датами виден и без шапки с ползунком:
    # на листе остаются поля начала и конца периода.
    data = _style_props(single, "data")
    if data.get("startDate") or data.get("endDate"):
        return False
    # Скрытая шапка у обычного среза лишь убирает заголовок: плитки выбора
    # остаются видны. Невидим именно ползунок с выключенным ``slider``.
    for block_name in ("objects", "vcObjects"):
        block = single.get(block_name)
        if not isinstance(block, dict):
            continue
        for entry in block.get("slider") or []:
            if not isinstance(entry, dict):
                continue
            properties = entry.get("properties")
            if not isinstance(properties, dict):
                continue
            show = properties.get("show")
            if isinstance(show, bool):
                if not show:
                    return True
                continue
            expr = show.get("expr") if isinstance(show, dict) else None
            literal = (expr.get("Literal")
                       if isinstance(expr, dict) else None)
            if isinstance(literal, dict) and not _truthy(literal.get("Value")):
                return True
    return False


def _page_hidden(config: Dict[str, Any]) -> bool:
    visibility = _string(config.get("visibility"))
    return visibility.lower() in {"hiddeninviewmode", "hidden"}


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return _string(value).strip().lower() in {"true", "1", "yes"}


def _props_of(block: Any, name: str) -> Dict[str, Any]:
    """Свойства объекта оформления (``objects.title[0].properties``)."""
    if not isinstance(block, dict):
        return {}
    items = block.get(name)
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            properties = item.get("properties")
            if isinstance(properties, dict) and properties:
                return properties
        return {}
    if isinstance(items, dict):
        return items
    return {}


def _expr_value(node: Any) -> Any:
    """Литеральное значение свойства оформления."""
    if isinstance(node, dict):
        if "expr" in node:
            return _expr_value(node.get("expr"))
        literal = node.get("Literal")
        if isinstance(literal, dict):
            return literal.get("Value")
    return None


def _number_prop(node: Any, default: float = 0.0) -> float:
    value = _expr_value(node)
    if value is None:
        return default
    text = _string(value).strip().rstrip("DL%")
    try:
        return float(text)
    except ValueError:
        return default


def _bool_prop(node: Any, default: bool = True) -> bool:
    value = _expr_value(node)
    return default if value is None else _truthy(value)


def _color_prop(node: Any) -> Tuple[str, str]:
    """Цвет свойства: ``(hex, токен темы)``.

    Фон в Layout чаще задан ссылкой на цвет темы
    (``ThemeDataColor {ColorId, Percent}``), а не литералом — без второго
    значения реалистичный макет потерял бы цвета отчёта.
    """
    if not isinstance(node, dict):
        return "", ""
    expr = node.get("expr", node)
    if not isinstance(expr, dict):
        return "", ""
    solid = expr.get("solid")
    if isinstance(solid, dict):
        return _color_prop(solid.get("color"))
    literal = expr.get("Literal")
    if isinstance(literal, dict):
        text = _unquote(literal.get("Value"))
        if text.startswith("#") and len(text) in (4, 7, 9):
            return (text[:7] if len(text) == 9 else text), ""
        return "", ""
    theme = expr.get("ThemeDataColor")
    if isinstance(theme, dict) and theme.get("ColorId") is not None:
        return "", f"{int(_number(theme.get('ColorId')))}:{_number(theme.get('Percent'))}"
    return "", ""


def _runs_text(node: Any, depth: int = 0) -> str:
    """Текст абзацев текстового поля (``paragraphs`` → ``textRuns``)."""
    if depth > 8:
        return ""
    if isinstance(node, dict):
        runs = node.get("textRuns")
        if isinstance(runs, list):
            return "".join(_runs_text(item, depth + 1) for item in runs)
        if "value" in node:
            value = node["value"]
            if isinstance(value, dict):
                value = _expr_value(value)
            return _unquote(value) if isinstance(value, str) else ""
        return ""
    if isinstance(node, list):
        return "".join(_runs_text(item, depth + 1) for item in node)
    return ""


def _text_prop(properties: Dict[str, Any]) -> str:
    """Текст из объекта оформления: строка или абзацы."""
    for key in ("text", "Text"):
        value = _expr_value(properties.get(key))
        if isinstance(value, str) and value.strip():
            return _unquote(value)
    for key in ("paragraphs", "paragraph"):
        if key in properties:
            text = _runs_text(properties.get(key))
            if text.strip():
                return text
    return ""


def _text_align(properties: Dict[str, Any]) -> str:
    """Выравнивание текста из абзацев или самого объекта."""
    paragraphs = properties.get("paragraphs")
    if isinstance(paragraphs, list):
        for item in paragraphs:
            if isinstance(item, dict):
                value = item.get("horizontalTextAlignment")
                if isinstance(value, str) and value.strip():
                    return value.strip()
    value = properties.get("horizontalTextAlignment")
    return value.strip() if isinstance(value, str) else ""


def _text_run_size(properties: Dict[str, Any]) -> float:
    """Размер шрифта первого текстового прогона; ``24pt`` → 32px."""
    paragraphs = properties.get("paragraphs")
    runs: List[Any] = []
    if isinstance(paragraphs, list):
        for item in paragraphs:
            if isinstance(item, dict) and isinstance(item.get("textRuns"),
                                                    list):
                runs.extend(item["textRuns"])
    for run in runs:
        if not isinstance(run, dict):
            continue
        text_style = run.get("textStyle")
        if not isinstance(text_style, dict):
            continue
        size = text_style.get("fontSize")
        if isinstance(size, (int, float)):
            return float(size)
        if isinstance(size, str):
            number = "".join(char for char in size
                             if char.isdigit() or char == ".")
            try:
                value = float(number)
            except ValueError:
                continue
            if size.strip().lower().endswith("pt"):
                return value * 4 / 3
            return value
    return 0.0


def _style_containers(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Где искать объекты оформления: ``singleVisual`` и контейнер."""
    containers: List[Dict[str, Any]] = []
    single = config.get("singleVisual")
    if isinstance(single, dict):
        containers.append(single)
    containers.append(config)
    return containers


def _style_props(config: Dict[str, Any], name: str) -> Dict[str, Any]:
    """Свойства объекта оформления из ``vcObjects`` (приоритет) или ``objects``."""
    for container in _style_containers(config):
        for block_name in ("vcObjects", "objects"):
            found = _props_of(container.get(block_name), name)
            if found:
                return found
    return {}


def _selector_props(config: Dict[str, Any], name: str,
                    selector: str) -> Dict[str, Any]:
    """Свойства объекта оформления для состояния ``default``/``selected``."""
    for container in _style_containers(config):
        for block_name in ("vcObjects", "objects"):
            block = container.get(block_name)
            if not isinstance(block, dict):
                continue
            items = block.get(name)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                found = item.get("selector")
                selected = (found.get("id") if isinstance(found, dict)
                            else "")
                properties = item.get("properties")
                if (selected == selector
                        and isinstance(properties, dict)):
                    return properties
    return {}


def _navigator_group(config: Dict[str, Any]) -> Tuple[str, str]:
    """Группа и выбранная закладка навигатора из ``objects.bookmarks``."""
    properties = _style_props(config, "bookmarks")
    group = _unquote(_expr_value(properties.get("bookmarkGroup")) or "")
    selected = _unquote(_expr_value(properties.get("selectedBookmark")) or "")
    return group, selected


def _navigator_style(config: Dict[str, Any]) -> Dict[str, Any]:
    """Оформление кнопок навигатора закладок/страниц.

    У навигатора цвета заданы не в первом элементе ``fill``/``text``, а в
    селекторах ``default`` и ``selected``. Без их разбора кнопки теряли
    фон и цвет текста, хотя в Power BI они настроены.
    """
    style: Dict[str, Any] = {
        "nav_background": "", "nav_background_alpha": 0.1,
        "nav_selected_background": "", "nav_selected_alpha": 0.0,
        "nav_text_color": "", "nav_selected_text_color": "",
        "nav_font_size": 0.0, "nav_outline_color": "",
        "nav_outline_alpha": 1.0, "nav_outline_show": True,
    }
    default_fill = _selector_props(config, "fill", "default")
    if default_fill:
        hex_color, theme = _color_prop(default_fill.get("fillColor"))
        style["nav_background"] = (hex_color
                                   or (f"theme:{theme}" if theme else ""))
        transparency = _number_prop(default_fill.get("transparency"), 90.0)
        style["nav_background_alpha"] = max(0.0, min(1.0, 1 - transparency / 100))
    selected_fill = _selector_props(config, "fill", "selected")
    if selected_fill:
        hex_color, theme = _color_prop(selected_fill.get("fillColor"))
        if hex_color or theme:
            style["nav_selected_background"] = (
                hex_color or f"theme:{theme}")
        transparency = _number_prop(selected_fill.get("transparency"), 100.0)
        style["nav_selected_alpha"] = max(0.0, min(1.0, 1 - transparency / 100))
    default_text = _selector_props(config, "text", "default")
    if default_text:
        style["nav_font_size"] = _number_prop(default_text.get("fontSize"), 0.0)
        hex_color, theme = _color_prop(default_text.get("fontColor"))
        style["nav_text_color"] = (hex_color
                                   or (f"theme:{theme}" if theme else ""))
    selected_text = _selector_props(config, "text", "selected")
    if selected_text:
        hex_color, theme = _color_prop(selected_text.get("fontColor"))
        style["nav_selected_text_color"] = (
            hex_color or (f"theme:{theme}" if theme else ""))
    outline = _selector_props(config, "outline", "default")
    if outline:
        hex_color, theme = _color_prop(outline.get("color"))
        style["nav_outline_color"] = (hex_color
                                      or (f"theme:{theme}" if theme else ""))
        transparency = _number_prop(outline.get("transparency"), 0.0)
        style["nav_outline_alpha"] = max(0.0, min(1.0, 1 - transparency / 100))
        style["nav_outline_show"] = _bool_prop(outline.get("show"), True)
    return style


def _data_colors(config: Dict[str, Any]) -> List[str]:
    """Цвета точек данных из ``objects.dataPoint`` — палитра диаграммы."""
    colors: List[str] = []
    for container in _style_containers(config):
        for block_name in ("objects", "vcObjects"):
            block = container.get(block_name)
            if not isinstance(block, dict):
                continue
            for name in ("dataPoint", "bars", "columns", "values",
                         "dataColors", "series"):
                items = block.get(name)
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    properties = item.get("properties")
                    if not isinstance(properties, dict):
                        continue
                    hex_color, theme = _color_prop(
                        properties.get("fill")
                        or properties.get("backColor")
                        or properties.get("color"))
                    token = hex_color or (f"theme:{theme}" if theme else "")
                    if token and token not in colors:
                        colors.append(token)
    return colors


def _visual_style(config: Dict[str, Any]) -> Dict[str, Any]:
    """Оформление контейнера для макета: фон, рамка, заголовок, текст."""
    style: Dict[str, Any] = {
        "background": "", "background_alpha": 1.0,
        "border_color": "", "border_show": True, "border_radius": 0.0,
        "title_color": "", "title_align": "", "title_size": 0.0,
        "show_title": True, "body_text": "", "text_size": 0.0,
        "body_align": "",
        "fill_color": "",
        "outline_color": "", "palette": [],
        "nav_background": "", "nav_background_alpha": 0.1,
        "nav_selected_background": "", "nav_selected_alpha": 0.0,
        "nav_text_color": "", "nav_selected_text_color": "",
        "nav_font_size": 0.0, "nav_outline_color": "",
        "nav_outline_alpha": 1.0, "nav_outline_show": True,
    }
    background = _style_props(config, "background")
    if background:
        hex_color, theme = _color_prop(background.get("color"))
        style["background"] = hex_color or (f"theme:{theme}" if theme else "")
        transparency = _number_prop(background.get("transparency"), 0.0)
        style["background_alpha"] = max(0.0, min(1.0, 1 - transparency / 100))
        if "show" in background and not _bool_prop(background.get("show")):
            style["background"] = ""
    border = _style_props(config, "border")
    if border:
        hex_color, theme = _color_prop(border.get("color"))
        style["border_color"] = hex_color or (f"theme:{theme}" if theme else "")
        style["border_show"] = _bool_prop(border.get("show"))
        style["border_radius"] = _number_prop(border.get("radius"))
    title = _style_props(config, "title")
    if title:
        hex_color, theme = _color_prop(title.get("fontColor"))
        style["title_color"] = hex_color or (f"theme:{theme}" if theme else "")
        style["title_align"] = _string(_expr_value(title.get("alignment")) or "")
        style["title_size"] = _number_prop(title.get("fontSize"))
        style["show_title"] = _bool_prop(title.get("show"))
    fill = _style_props(config, "fill")
    if fill:
        hex_color, theme = _color_prop(fill.get("color"))
        style["fill_color"] = hex_color or (f"theme:{theme}" if theme else "")
    outline = _style_props(config, "outline")
    if outline:
        hex_color, theme = _color_prop(outline.get("color"))
        style["outline_color"] = hex_color or (f"theme:{theme}" if theme else "")
    text = _style_props(config, "text") or _style_props(config, "general")
    if text:
        style["body_text"] = _text_prop(text)
        style["body_align"] = _text_align(text)
        style["text_size"] = (_number_prop(text.get("fontSize"))
                              or _text_run_size(text))
    style["palette"] = _data_colors(config)
    style.update(_navigator_style(config))
    return style


def _parse_sort(config: Dict[str, Any],
                single: Any) -> Tuple[str, bool]:
    """Сортировка визуала: ``sortDefinition.sort[0]`` → (поле, по убыванию)."""
    definition = config.get("sortDefinition")
    if definition is None and isinstance(single, dict):
        definition = single.get("sortDefinition")
    if isinstance(definition, str):
        definition = _json_obj(definition)
    if not isinstance(definition, dict):
        return "", False
    items = definition.get("sort")
    if not isinstance(items, list) or not items:
        return "", False
    first = items[0]
    if not isinstance(first, dict):
        return "", False
    field = first.get("field") if isinstance(first.get("field"), dict) else first
    name = ""
    for kind in ("Column", "Measure"):
        holder = field.get(kind) if isinstance(field, dict) else None
        if isinstance(holder, dict) and holder.get("Property"):
            name = _string(holder.get("Property"))
            break
    direction = _string(first.get("dir") or first.get("direction")).lower()
    return name, direction in {"descending", "desc", "2"}


def _parse_appearance(layout: Dict[str, Any], report: ReportDoc) -> None:
    """Тема, версия Layout и настройки отчёта из ``Layout.config``."""
    config = _json_obj(layout.get("config"))
    report.layout_version = _string(config.get("version"))
    collection = config.get("themeCollection")
    if isinstance(collection, dict):
        theme = collection.get("baseTheme")
        if isinstance(theme, dict):
            report.theme = _string(theme.get("name"))
    settings = config.get("settings")
    if isinstance(settings, dict):
        for key, value in settings.items():
            if isinstance(value, bool):
                report.settings[_string(key)] = "Да" if value else "Нет"
            else:
                report.settings[_string(key)] = _string(value)
    for package in layout.get("resourcePackages") or []:
        if not isinstance(package, dict):
            continue
        resource = package.get("resourcePackage")
        if not isinstance(resource, dict):
            continue
        for item in resource.get("items") or []:
            if not isinstance(item, dict):
                continue
            name = _string(item.get("name") or item.get("path"))
            if name and name not in report.resources:
                report.resources.append(name)


def _filter_key(item: VisualFilterDoc) -> Tuple[str, str, str]:
    """Ключ фильтра для сравнения: поле и условие без учёта регистра."""
    return (item.entity.casefold(), item.property_name.casefold(),
            item.condition.casefold())


def _promote_page_filters(page: PageDoc) -> None:
    """Фильтр, повторяющийся у двух и более визуалов, — фильтр листа.

    Power BI вставляет выбор срезов в запрос каждого визуала, поэтому без
    такого переноса «Фильтры» дублировали бы один и тот же срез на каждом
    элементе. Уникальные для визуала условия остаются у него.

    Скрытый срез (без шапки и ползунка) — исключение: он сам не виден на
    листе, но его условие действует, поэтому фильтр остаётся у среза с
    пометкой «скрытый срез», а не превращается в фильтр листа.
    """
    if len(page.visuals) < 2:
        return
    hidden_keys = {_filter_key(item)
                   for visual in page.visuals if visual.hidden_slicer
                   for item in visual.filters}
    if hidden_keys:
        # Копии условия в запросах других визуалов — от того же скрытого
        # среза: без чистки фильтр повторился бы у каждого элемента.
        for visual in page.visuals:
            if visual.hidden_slicer:
                continue
            visual.filters = [item for item in visual.filters
                              if _filter_key(item) not in hidden_keys]
    counts: Dict[Tuple[str, str, str], int] = {}
    for visual in page.visuals:
        seen: set = set()
        for item in visual.filters:
            key = _filter_key(item)
            if key in seen or key in hidden_keys:
                continue
            seen.add(key)
            counts[key] = counts.get(key, 0) + 1
    common = {key for key, count in counts.items() if count >= 2}
    if not common:
        return
    for visual in page.visuals:
        kept: List[VisualFilterDoc] = []
        for item in visual.filters:
            key = _filter_key(item)
            if key in common:
                if not any(existing.entity == item.entity
                           and existing.property_name == item.property_name
                           and existing.condition == item.condition
                           for existing in page.filters):
                    page.filters.append(VisualFilterDoc(
                        entity=item.entity,
                        property_name=item.property_name,
                        expression=item.expression,
                        scope="Лист",
                        condition=item.condition,
                        values=list(item.values),
                    ))
                continue
            kept.append(item)
        visual.filters = kept


def _bookmark_filters(node: Any) -> int:
    """Сколько фильтров хранит закладка в узле ``filters``."""
    if not isinstance(node, dict):
        return 0
    by_name = node.get("byName")
    by_expr = node.get("byExpr")
    return ((len(by_name) if isinstance(by_name, dict) else 0)
            + (len(by_expr) if isinstance(by_expr, list) else 0))


def _parse_bookmark_item(
    item: Dict[str, Any],
    report: ReportDoc,
    pages: Dict[str, PageDoc],
    visuals: Dict[str, VisualDoc],
    page_visuals: Dict[str, Dict[str, VisualDoc]],
    parent: Any = None,
    depth: int = 0,
) -> BookmarkDoc:
    """Одна закладка или группа: состояние, дочерние закладки, агрегаты."""
    state = _json_obj(item.get("explorationState"))
    options = _json_obj(item.get("options"))
    page_id = _string(state.get("activeSection"))
    page = pages.get(page_id)
    hidden: List[str] = []
    shown: List[str] = []
    filters = _bookmark_filters(state.get("filters"))
    sections = state.get("sections")
    if isinstance(sections, dict):
        for section_id, section in sections.items():
            if not isinstance(section, dict):
                continue
            filters += _bookmark_filters(section.get("filters"))
            containers = section.get("visualContainers")
            if not isinstance(containers, dict):
                continue
            section_visuals = page_visuals.get(_string(section_id), {})
            for visual_id, entry in containers.items():
                if not isinstance(entry, dict):
                    continue
                single = entry.get("singleVisual")
                mode = ""
                if isinstance(single, dict):
                    display = single.get("display")
                    if isinstance(display, dict):
                        mode = _string(display.get("mode")).casefold()
                visual_id = _string(visual_id)
                if mode == "hidden":
                    hidden.append(visual_id)
                    continue
                # В снимке закладки визуал без ``display`` (или с
                # ``visible``) считается видимым: так Power BI показывает
                # второй визуал пары, не записывая его режим явно.
                if isinstance(single, dict) and mode in {"", "visible"}:
                    visual = section_visuals.get(visual_id)
                    if visual is not None and visual.hidden:
                        shown.append(visual_id)
    raw_targets = options.get("targetVisualNames")
    targets = ([_string(value) for value in raw_targets]
               if isinstance(raw_targets, list) else [])
    children_raw = item.get("children")
    children = [child for child in children_raw
                if isinstance(child, dict)] if isinstance(children_raw, list) else []
    bookmark = BookmarkDoc(
        name=_string(item.get("name")),
        display_name=((_string(item.get("displayName"))
                       or _string(item.get("name"))).strip()),
        page_id=page_id,
        page_name=page.display_name if page is not None else "",
        targets=targets,
        hidden_visuals=hidden,
        shown_visuals=shown,
        changes_page=bool(page_id),
        filter_count=filters,
        suppress_data=_truthy(options.get("suppressData")),
        suppress_display=_truthy(options.get("suppressDisplay")),
        suppress_active_section=_truthy(
            options.get("suppressActiveSection")),
        group_name=(parent.display_name if parent is not None else ""),
        is_group=bool(children),
    )
    report.bookmarks.append(bookmark)
    if page is not None:
        page.bookmarks.append(bookmark)

    # Бейдж на блоке показывает группу, а не отдельное состояние: на
    # макете переключатель один и подписан именем группы.
    badge = (parent.display_name if parent is not None
             else bookmark.display_name)
    for visual_id in hidden + shown:
        visual = visuals.get(visual_id)
        if visual is not None:
            if badge not in visual.bookmarks:
                visual.bookmarks.append(badge)

    for child_raw in children:
        child = _parse_bookmark_item(child_raw, report, pages, visuals,
                                     page_visuals, bookmark, depth + 1)
        bookmark.children.append(child)

    if bookmark.children:
        bookmark.is_group = True
        for child in bookmark.children:
            for source, target in (
                (child.targets, bookmark.targets),
                (child.hidden_visuals, bookmark.hidden_visuals),
                (child.shown_visuals, bookmark.shown_visuals),
            ):
                for value in source:
                    if value not in target:
                        target.append(value)
            bookmark.filter_count += child.filter_count
            bookmark.changes_page = bookmark.changes_page or child.changes_page
            bookmark.suppress_data = (bookmark.suppress_data
                                     or child.suppress_data)
            bookmark.suppress_display = (bookmark.suppress_display
                                        or child.suppress_display)
            bookmark.suppress_active_section = (
                bookmark.suppress_active_section
                or child.suppress_active_section)
        if not bookmark.page_id:
            first = next((child for child in bookmark.children
                          if child.page_id), None)
            if first is not None:
                bookmark.page_id = first.page_id
                bookmark.page_name = first.page_name
        group_page = pages.get(bookmark.page_id)
        if group_page is not None and bookmark not in group_page.bookmarks:
            # Группа должна стоять перед своими дочерними закладками: на
            # макете по ней строится один переключатель.
            position = len(group_page.bookmarks)
            for index, existing in enumerate(group_page.bookmarks):
                if existing.group_name == bookmark.display_name:
                    position = index
                    break
            group_page.bookmarks.insert(position, bookmark)
    return bookmark


def _parse_bookmarks(layout: Dict[str, Any], report: ReportDoc) -> None:
    """Закладки отчёта: группы, их дочерние закладки, видимость и фильтры.

    В legacy-Layout они лежат в ``Layout.config.bookmarks`` вложенным
    списком: у группы есть ``children``, но нет собственного
    ``explorationState``. Поэтому обход рекурсивный, а группа хранит
    объединённые изменения своих состояний.
    """
    config = _json_obj(layout.get("config"))
    raw = config.get("bookmarks")
    if not isinstance(raw, list):
        return
    pages = {page.page_id: page for page in report.pages}
    visuals = {visual.internal_id: visual
               for page in report.pages for visual in page.visuals
               if visual.internal_id}
    page_visuals = {page.page_id: {visual.internal_id: visual
                                   for visual in page.visuals
                                   if visual.internal_id}
                    for page in report.pages}
    for item in raw:
        if isinstance(item, dict):
            _parse_bookmark_item(item, report, pages, visuals, page_visuals)


def _populate_navigators(report: ReportDoc) -> None:
    """Подставить имена закладок/страниц в навигаторы после их разбора."""
    for page in report.pages:
        groups = {bookmark.name: bookmark for bookmark in page.bookmarks
                  if bookmark.is_group}
        leaf_names = [bookmark.display_name for bookmark in page.bookmarks
                      if bookmark.group_name]
        for visual in page.visuals:
            kind = visual.navigator_kind
            if kind == "bookmarknavigator":
                group = groups.get(visual.navigator_group)
                names = ([child.display_name for child in group.children]
                         if group is not None else leaf_names)
                visual.navigator_items = [name for name in names if name]
                selected = next((child.display_name for child in
                                 (group.children if group is not None else [])
                                 if child.name == visual.navigator_selected),
                                "")
                visual.navigator_selected = selected or (
                    group.display_name if group is not None else "")
            elif kind == "pagenavigator":
                visual.navigator_items = list(page.page_names)
                visual.navigator_selected = page.name


def parse_report(layout: Dict[str, Any],
                 model: Any = None) -> ReportDoc:
    """Разобрать ``Report/Layout`` в :class:`ReportDoc`."""
    report = ReportDoc(has_report_layer=True)
    _parse_appearance(layout, report)
    report.filters = _parse_filters(layout.get("filters"), "Отчёт")
    sections = layout.get("sections")
    if not isinstance(sections, list):
        sections = []

    pages: List[PageDoc] = []
    for index, section in enumerate(sections, start=1):
        if not isinstance(section, dict):
            continue
        section_config = _json_obj(section.get("config"))
        page = PageDoc(
            page_id=_string(section.get("name") or section.get("id")),
            display_name=_string(section.get("displayName")),
            internal_name=_string(section.get("name")),
            ordinal=int(_number(section.get("ordinal"), index)),
            width=_number(section.get("width")),
            height=_number(section.get("height")),
            hidden=_page_hidden(section_config),
            display_option=_string(section.get("displayOption")
                                   or section_config.get("displayOption")),
        )
        page_style = _visual_style({"objects": section_config.get("objects")})
        page.background = page_style["background"]
        page.background_alpha = page_style["background_alpha"]
        raw_filters = section.get("filters")
        if raw_filters is None:
            raw_filters = section_config.get("filters")
        page.filters = _parse_filters(raw_filters, "Лист")

        containers = section.get("visualContainers")
        if not isinstance(containers, list):
            containers = []
        for container in containers:
            if not isinstance(container, dict):
                continue
            config = _json_obj(container.get("config"))
            single = config.get("singleVisual")
            group = config.get("singleVisualGroup")
            is_group = isinstance(group, dict)
            group_name = _string(group.get("displayName")) if is_group else ""
            visual_type = ""
            if isinstance(single, dict):
                visual_type = _string(single.get("visualType"))
            if is_group:
                visual_type = "group"
            elif not visual_type:
                visual_type = "unknown"
            title = group_name if is_group else visual_title(config)
            x = _number(container.get("x"))
            y = _number(container.get("y"))
            # ID контейнера — ``config.name``: на него ссылается
            # ``parentGroupName`` дочерних визуалов.
            visual_id = _string(config.get("name")
                                or container.get("id")
                                or container.get("name"))
            if not visual_id:
                # Хеш от пути объекта не зависит от порядка визуалов.
                visual_id = stable_id("visual", page.name, group_name,
                                      visual_type, title, f"{x:g}", f"{y:g}")
            parent_group_id = _string(config.get("parentGroupName"))
            fields: List[VisualFieldDoc] = []
            field_parameters = (_parse_field_parameters(single)
                                if isinstance(single, dict) else {})
            if not is_group:
                fields = _merge_fields(
                    _parse_fields(config, container.get("query")),
                    _dynamic_fields(config),
                )
                _attach_parameters(fields, field_parameters)
            sort_by, sort_desc = _parse_sort(config, single)
            # Оформление есть не только у визуалов, но и у контейнеров-групп:
            # фон/рамку группы тоже переносим на макет.
            style = _visual_style(config)
            visual_filters = _merge_filters(
                _parse_filters(container.get("filters"), "Визуал"),
                _query_filters(container.get("query"), "Визуал"),
                _transform_filters(container, "Визуал"),
                (_slicer_object_filters(single)
                 if visual_type == "slicer" else []),
            )
            navigator_kind = ""
            navigator_group = ""
            navigator_selected = ""
            if visual_type.casefold() in {"bookmarknavigator", "pagenavigator"}:
                navigator_kind = visual_type.casefold()
                navigator_group, navigator_selected = _navigator_group(config)
            slicer_style: Dict[str, Any] = {}
            if visual_type == "slicer":
                slicer_style = _slicer_style(config)
                if not slicer_style["slicer_mode"]:
                    slicer_style["slicer_mode"] = _transform_selection(
                        container)[0]
                field_source = next(
                    (field for field in fields
                     if field.table and field.field), None)
                for item in visual_filters:
                    if field_source is not None and (
                            item.entity.casefold()
                            != field_source.table.casefold()
                            or item.property_name.casefold()
                            != field_source.field.casefold()):
                        continue
                    for value in item.values:
                        if value and value not in slicer_style["slicer_values"]:
                            slicer_style["slicer_values"].append(value)
                if field_source is not None:
                    slicer_style["slicer_items"] = _parameter_items(
                        model, field_source.table, field_source.field)
            visual = VisualDoc(
                visual_id=visual_id,
                internal_id=_string(config.get("name")),
                visual_type=visual_type,
                title=title,
                x=x,
                y=y,
                width=_number(container.get("width")),
                height=_number(container.get("height")),
                z=int(_number(container.get("z"))),
                page=page.name,
                is_group=is_group,
                group_name=group_name,
                parent_group_id=parent_group_id,
                hidden=_visual_hidden(config, single),
                sort_by=sort_by,
                sort_desc=sort_desc,
                fields=fields,
                filters=visual_filters,
                field_parameters=field_parameters,
                expanded_levels=(_parse_expansion(single)
                                 if isinstance(single, dict) else []),
                active_items=_transform_selection(container)[1],
                selection_mode=_transform_selection(container)[0],
                # Срез без шапки и ползунка на листе не виден, но его выбор
                # продолжает фильтровать визуалы — это важно показать.
                hidden_slicer=(visual_type == "slicer"
                               and _slicer_hidden(single)),
                navigator_kind=navigator_kind,
                navigator_group=navigator_group,
                navigator_selected=navigator_selected,
                **slicer_style,
                **style,
            )
            formats = _parse_conditional_formats(page, visual, config)
            visual.conditional_formats = formats
            page.visuals.append(visual)
            report.conditional_formats.extend(formats)

        # Порядок слоёв задаёт сам отчёт: сначала нижние элементы (shape, фон),
        # затем карточки и тексты поверх них.
        page.visuals.sort(key=lambda item: (item.z, round(item.y, 2),
                                           round(item.x, 2), item.visual_id))
        _promote_page_filters(page)
        pages.append(page)

    pages.sort(key=lambda item: (item.ordinal, item.display_name))
    report.pages = pages
    page_names = [page.display_name or page.internal_name or page.page_id
                  for page in pages]
    for page in pages:
        page.page_names = page_names
    _parse_bookmarks(layout, report)
    _populate_navigators(report)
    if not pages:
        report.has_report_layer = False
        report.absent_reason = "В файле нет листов отчёта."
    return report
