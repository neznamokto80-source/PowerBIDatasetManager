"""Адаптер ``.pbix`` → :class:`ModelDoc` на основе ``pbixray``.

PBIX — это архив с семантической моделью, слоя отчёта в нём нет: страницы,
визуалы и макет недоступны. Поэтому адаптер наполняет только модель, а
отчёт помечается как отсутствующий.

``pbixray`` меняет наборы колонок между версиями, поэтому все обращения к
таблицам идут через ``_field`` с несколькими вариантами имени.
"""
from __future__ import annotations

from typing import Any, Dict, List

from .schema import (
    ColumnDoc,
    ExpressionDoc,
    MeasureDoc,
    ModelDoc,
    RelationshipDoc,
    RoleDoc,
    StorageStatDoc,
    TableDoc,
    TablePermissionDoc,
    as_multiline,
)


class PbixReadError(Exception):
    """Не удалось прочитать модель .pbix."""


def _field(row: Dict[str, Any], *names: str, default: Any = "") -> Any:
    """Первое непустое поле строки из списка вариантов имени."""
    for name in names:
        if name in row:
            value = row[name]
            if value is None:
                continue
            if isinstance(value, float) and value != value:  # NaN
                continue
            return value
    return default


def _records(frame: Any) -> List[Dict[str, Any]]:
    """DataFrame (или None) в список словарей."""
    if frame is None:
        return []
    try:
        if getattr(frame, "empty", False):
            return []
        return list(frame.to_dict("records"))
    except (AttributeError, TypeError, ValueError):
        return []


def _text(value: Any) -> str:
    return as_multiline(value)


def _number(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def read_pbix(path: str, on_disk: bool = False) -> ModelDoc:
    """Прочитать модель ``.pbix`` через ``pbixray``."""
    try:
        from pbixray import PBIXRay
    except ImportError as error:  # pragma: no cover - зависит от окружения
        raise PbixReadError(
            "Не установлен пакет pbixray — чтение .pbix невозможно. "
            "Установите его командой: python -m pip install pbixray"
        ) from error

    try:
        reader = PBIXRay(path, on_disk=on_disk)
    except Exception as error:  # pbixray использует собственные исключения
        message = str(error) or error.__class__.__name__
        raise PbixReadError(f"Не удалось открыть модель .pbix: {message}") from error

    model = ModelDoc()
    try:
        model.name = str(getattr(reader, "size", "") and "") or ""
        _fill_metadata(model, reader)
        _fill_tables(model, reader)
        _fill_measures(model, reader)
        _fill_relationships(model, reader)
        _fill_expressions(model, reader)
        _fill_roles(model, reader)
        _fill_storage(model, reader)
    finally:
        try:
            reader.close()
        except Exception:
            pass
    return model


def _fill_metadata(model: ModelDoc, reader: Any) -> None:
    """Совместимость и культура из ``metadata``."""
    for row in _records(getattr(reader, "metadata", None)):
        name = str(_field(row, "Name", "name")).strip()
        value = _field(row, "Value", "value")
        if name.lower() == "compatibilitylevel":
            model.compatibility_level = value
        elif name.lower() == "culture":
            model.culture = str(value)


def _fill_tables(model: ModelDoc, reader: Any) -> None:
    """Таблицы и столбцы из ``schema``/``metadata``."""
    schema = _records(getattr(reader, "schema", None))
    if not schema:
        schema = _records(getattr(reader, "metadata", None))

    by_table: Dict[str, List[Dict[str, Any]]] = {}
    for row in schema:
        table_name = str(_field(row, "TableName", "Table", "table"))
        column_name = str(_field(row, "ColumnName", "Column", "column"))
        if not table_name or not column_name:
            continue
        by_table.setdefault(table_name, []).append(row)

    known: Dict[str, TableDoc] = {}
    for table_name in sorted(by_table):
        table = TableDoc(name=table_name)
        for row in by_table[table_name]:
            column_name = str(_field(row, "ColumnName", "Column", "column"))
            data_type = str(_field(row, "PandasDataType", "DataType", "ExplicitDataType"))
            table.columns.append(ColumnDoc(
                name=column_name,
                table=table_name,
                data_type=data_type,
                column_type="data",
            ))
        model.tables.append(table)
        known[table_name] = table

    # Вычисляемые столбцы (DAX) дополняют столбцы модели.
    for row in _records(getattr(reader, "dax_columns", None)):
        table_name = str(_field(row, "TableName", "Table"))
        column_name = str(_field(row, "Name", "ColumnName", "Column"))
        table = known.get(table_name)
        if table is None or not column_name:
            continue
        column = next((item for item in table.columns if item.name == column_name), None)
        if column is None:
            column = ColumnDoc(name=column_name, table=table_name)
            table.columns.append(column)
        column.expression = _text(_field(row, "Expression"))
        column.column_type = "calculated"
        column.format_string = str(_field(row, "FormatString", "Format"))
        column.description = str(_field(row, "Description"))

    # Вычисляемые таблицы помечаются по наличию DAX-выражения.
    for row in _records(getattr(reader, "dax_tables", None)):
        table_name = str(_field(row, "TableName", "Name", "Table"))
        table = known.get(table_name)
        if table is None:
            table = TableDoc(name=table_name)
            model.tables.append(table)
            known[table_name] = table
        table.is_calculated = True
        table.partitions = []
        table.description = table.description or str(_field(row, "Description"))
        expression = _text(_field(row, "Expression"))
        if expression:
            from .schema import PartitionDoc

            table.partitions.append(PartitionDoc(
                name="DAX", source_type="calculated", expression=expression))


def _fill_measures(model: ModelDoc, reader: Any) -> None:
    """Меры с DAX."""
    for row in _records(getattr(reader, "dax_measures", None)):
        table_name = str(_field(row, "TableName", "Table"))
        name = str(_field(row, "Name", "MeasureName", "Measure"))
        if not name:
            continue
        table = model.table(table_name)
        if table is None:
            table = TableDoc(name=table_name or "Меры")
            model.tables.append(table)
        table.measures.append(MeasureDoc(
            name=name,
            table=table.name,
            expression=_text(_field(row, "Expression")),
            format_string=str(_field(row, "FormatString", "Format")),
            display_folder=str(_field(row, "DisplayFolder", "Display Folder")),
            description=str(_field(row, "Description")),
        ))
    for table in model.tables:
        table.measures.sort(key=lambda item: item.name.casefold())


def _fill_relationships(model: ModelDoc, reader: Any) -> None:
    """Связи модели."""
    for row in _records(getattr(reader, "relationships", None)):
        model.relationships.append(RelationshipDoc(
            name=str(_field(row, "Name", "RelationshipName")),
            from_table=str(_field(row, "FromTableName", "FromTable")),
            from_column=str(_field(row, "FromColumnName", "FromColumn")),
            to_table=str(_field(row, "ToTableName", "ToTable")),
            to_column=str(_field(row, "ToColumnName", "ToColumn")),
            is_active=bool(_field(row, "IsActive", default=True)),
            cross_filter=str(_field(row, "CrossFilteringBehavior")),
        ))


def _fill_expressions(model: ModelDoc, reader: Any) -> None:
    """Power Query (M) и M-параметры."""
    for row in _records(getattr(reader, "power_query", None)):
        name = str(_field(row, "TableName", "Name", "QueryName"))
        expression = _text(_field(row, "Expression", "Query"))
        if not name and not expression:
            continue
        model.expressions.append(ExpressionDoc(
            name=name,
            expression=expression,
            kind="m",
        ))
    for row in _records(getattr(reader, "m_parameters", None)):
        name = str(_field(row, "Name", "ParameterName"))
        if not name:
            continue
        model.expressions.append(ExpressionDoc(
            name=name,
            expression=_text(_field(row, "Expression")),
            kind="m",
            is_parameter=True,
            param_type=str(_field(row, "Type", "DataType")),
            default_value=str(_field(row, "DefaultValue", "Default")),
        ))


def _fill_roles(model: ModelDoc, reader: Any) -> None:
    """RLS и OLS."""
    roles: Dict[str, RoleDoc] = {}
    for row in _records(getattr(reader, "rls", None)):
        role_name = str(_field(row, "RoleName", "Role"))
        if not role_name:
            continue
        role = roles.setdefault(role_name, RoleDoc(name=role_name))
        role.table_permissions.append(TablePermissionDoc(
            table=str(_field(row, "TableName", "Table")),
            filter=_text(_field(row, "FilterExpression", "Expression")),
        ))
    for row in _records(getattr(reader, "ols", None)):
        role_name = str(_field(row, "RoleName", "Role"))
        if not role_name:
            continue
        role = roles.setdefault(role_name, RoleDoc(name=role_name))
        scope = str(_field(row, "Scope"))
        table_name = str(_field(row, "TableName", "Table"))
        column_name = str(_field(row, "ColumnName", "Column"))
        permission = str(_field(row, "Permission"))
        target = f"{table_name}[{column_name}]" if column_name else table_name
        role.column_permissions.append(f"{scope or 'Объект'}: {target} → {permission or 'скрыто'}")
    model.roles = list(roles.values())


def _fill_storage(model: ModelDoc, reader: Any) -> None:
    """Статистика хранения VertiPaq."""
    for row in _records(getattr(reader, "statistics", None)):
        model.storage.append(StorageStatDoc(
            table=str(_field(row, "TableName", "Table")),
            column=str(_field(row, "ColumnName", "Column")),
            cardinality=_number(_field(row, "Cardinality")),
            data_size=_number(_field(row, "DataSize")),
            dictionary=_number(_field(row, "Dictionary")),
            hash_index=_number(_field(row, "HashIndex")),
        ))


def pbix_absent_report_reason() -> str:
    """Текст-объяснение для разделов отчёта в PBIX."""
    return ("PBIX содержит только семантическую модель. Листы, визуальные "
            "элементы и макет доступны лишь в шаблоне .pbit.")
