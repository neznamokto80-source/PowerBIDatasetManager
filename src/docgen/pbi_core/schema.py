"""Единый контракт результата анализа Power BI.

Извлекатели (``pbit_model``, ``pbit_report``, ``pbix_reader``) наполняют эти
структуры, а экспортёры (Excel, HTML, GUI) читают только их. Поэтому форматы
выгрузки не зависят от того, откуда пришли данные — из ``.pbit`` или ``.pbix``.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

FILE_KIND_PBIT = "PBIT"
FILE_KIND_PBIX = "PBIX"

# Пустая ячейка документации: единый вид для Excel и HTML.
EMPTY = "—"

DATA_TYPE_LABELS = {
    "int64": "Целое число",
    "int32": "Целое число",
    "double": "Десятичное число",
    "decimal": "Десятичное число",
    "string": "Текст",
    "dateTime": "Дата/время",
    "boolean": "Логическое",
    "currency": "Валюта",
    "binary": "Двоичные данные",
    "variant": "Вариант",
}

COLUMN_TYPE_LABELS = {
    "calculated": "Вычисляемый столбец",
    "calculatedTableColumn": "Столбец вычисляемой таблицы",
    "rowNumber": "Номер строки",
    "data": "Данные",
}


def data_type_label(data_type: Any) -> str:
    """Человеческая подпись типа данных модели."""
    return DATA_TYPE_LABELS.get(str(data_type or ""), str(data_type or EMPTY))


def value_type_label(data_type: Any, column_type: Any) -> str:
    """«Тип значения»: вычисляемость важнее физического типа.

    Для обычных столбцов (``type == "data"``) показывается тип данных: так
    документация отвечает на вопрос «что за значение», а не «откуда взялось».
    """
    key = str(column_type or "")
    if key in {"calculated", "calculatedTableColumn", "rowNumber"}:
        return COLUMN_TYPE_LABELS[key]
    return data_type_label(data_type)


def text_or_dash(value: Any) -> str:
    """Текст ячейки без пустых значений — с прочерком, как в эталоне."""
    text = "" if value is None else str(value)
    return text if text.strip() else EMPTY


def as_multiline(value: Any) -> str:
    """Выражение модели: список строк DAX/M склеивается переводами строк."""
    if isinstance(value, (list, tuple)):
        return "\n".join(str(item) for item in value)
    return "" if value is None else str(value)


DEFAULT_PALETTE = [
    "#118dff", "#12239e", "#e66c37", "#6b007b", "#e044a7", "#744ec2",
    "#d9b300", "#d64550",
]


def theme_color(token: str, palette: Sequence[str] = ()) -> str:
    """Цвет темы ``ColorId[:Percent]`` → hex.

    В Layout фон и рамка часто заданы не литералом, а ссылкой на палитру
    темы (``ThemeDataColor: {ColorId: 0, Percent: -0.2}``). Без разрешения
    такой ссылки реалистичный макет теряет все цвета отчёта.
    """
    text = str(token or "").strip()
    if not text:
        return ""
    if text.startswith("#"):
        return text
    parts = text.split(":")
    try:
        index = int(parts[0])
        percent = float(parts[1]) if len(parts) > 1 else 0.0
    except (TypeError, ValueError):
        return ""
    colors = list(palette) or DEFAULT_PALETTE
    base = colors[index % len(colors)]
    return _shade(base, percent)


def _shade(color: str, percent: float) -> str:
    """Осветлить (``percent > 0``) или затемнить (``< 0``) hex-цвет."""
    value = color.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(char * 2 for char in value)
    if len(value) != 6:
        return color
    try:
        red, green, blue = (int(value[index:index + 2], 16)
                            for index in (0, 2, 4))
    except ValueError:
        return color
    target = 255 if percent > 0 else 0
    share = min(abs(percent), 1.0)
    mixed = [round(channel + (target - channel) * share)
             for channel in (red, green, blue)]
    return "#{:02x}{:02x}{:02x}".format(*mixed)


@dataclass
class PartitionDoc:
    """Раздел таблицы (источник данных)."""

    name: str = ""
    source_type: str = ""
    expression: str = ""
    mode: str = ""
    state: str = ""
    # Политика добавочного обновления (incremental refresh), если задана.
    refresh_policy: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ColumnDoc:
    """Столбец таблицы."""

    name: str
    table: str = ""
    description: str = ""
    data_type: str = ""
    column_type: str = ""
    format_string: str = ""
    sort_by: str = ""
    summarize_by: str = ""
    display_folder: str = ""
    is_key: bool = False
    expression: str = ""
    is_hidden: bool = False
    column_id: str = ""
    table_id: str = ""
    # Стабильный идентификатор из файла: не меняется при переименовании.
    lineage_tag: str = ""
    source_column: str = ""
    # Аннотации Layout: тип даты, признак ручного итога и т. п.
    annotations: Dict[str, str] = field(default_factory=dict)

    @property
    def qualified(self) -> str:
        return f"{self.table}[{self.name}]"

    @property
    def is_calculated(self) -> bool:
        return bool(self.expression.strip())

    @property
    def value_type(self) -> str:
        return value_type_label(self.data_type, self.column_type)


@dataclass
class MeasureDoc:
    """Мера модели: DAX-выражение и оформление."""

    name: str
    table: str = ""
    expression: str = ""
    format_string: str = ""
    display_folder: str = ""
    description: str = ""
    is_hidden: bool = False
    kpi_status: str = ""
    kpi_target: str = ""
    kpi_trend: str = ""
    detail_rows: str = ""
    measure_id: str = ""
    table_id: str = ""
    lineage_tag: str = ""

    @property
    def dax(self) -> str:
        """DAX в виде «Имя = выражение», как в окне Power BI."""
        expression = self.expression.strip()
        if not expression:
            return self.name
        return f"{self.name} =\n{expression}"


@dataclass
class TableDoc:
    """Таблица модели."""

    name: str
    description: str = ""
    is_hidden: bool = False
    is_calculated: bool = False
    columns: List[ColumnDoc] = field(default_factory=list)
    measures: List[MeasureDoc] = field(default_factory=list)
    partitions: List[PartitionDoc] = field(default_factory=list)
    table_id: str = ""
    lineage_tag: str = ""
    # Шаг навигации Power Query (``PBI_NavigationStepName``).
    navigation_step: str = ""

    @property
    def source_type(self) -> str:
        for partition in self.partitions:
            if partition.source_type:
                return partition.source_type
        return ""

    @property
    def source_expression(self) -> str:
        for partition in self.partitions:
            if partition.expression:
                return partition.expression
        return ""


@dataclass
class RelationshipDoc:
    """Связь между таблицами модели."""

    name: str = ""
    from_table: str = ""
    from_column: str = ""
    to_table: str = ""
    to_column: str = ""
    is_active: bool = True
    cross_filter: str = ""
    from_cardinality: str = ""
    to_cardinality: str = ""

    @property
    def from_ref(self) -> str:
        return f"{self.from_table}[{self.from_column}]"

    @property
    def to_ref(self) -> str:
        return f"{self.to_table}[{self.to_column}]"

    @property
    def state(self) -> str:
        return "Активна" if self.is_active else "Не активна"

    @property
    def type_label(self) -> str:
        """Тип связи в записи Power BI: ``1:1``, ``1:*``, ``*:1``, ``*:*``.

        Power BI для связи «*:1» не пишет кардинальности в файл: они
        действуют по умолчанию, а явно сохраняются только отличные от
        ``many``/``one``. Поэтому отсутствующая сторона читается как сторона
        по умолчанию, иначе у обычной связи звезды тип всегда был бы «Не
        указан». Запись ``*:1`` короче текста «многие к 1» и совпадает
        с обозначениями на схеме модели.
        """
        left = str(self.from_cardinality or "").strip().casefold() or "many"
        right = str(self.to_cardinality or "").strip().casefold() or "one"
        left_card = "1" if left == "one" else "*"
        right_card = "1" if right == "one" else "*"
        if left_card == "*" and right_card == "*":
            return "*:*"
        return f"{left_card}:{right_card}"

    @property
    def direction_label(self) -> str:
        """Направление фильтра по ``crossFilteringBehavior`` — никогда пусто."""
        value = str(self.cross_filter or "").strip().casefold()
        if value in {"bothdirections", "both"}:
            return "Двунаправленная"
        if value in {"automatic", "auto"}:
            return "Автоматическая"
        if value in {"onedirection", "one"}:
            return "Односторонняя"
        return value.title() if value else "Односторонняя"


@dataclass
class ExpressionDoc:
    """Общее выражение модели: запрос Power Query или M-параметр."""

    name: str
    expression: str = ""
    description: str = ""
    kind: str = "m"
    is_parameter: bool = False
    param_type: str = ""
    default_value: str = ""


@dataclass
class TablePermissionDoc:
    """Правило RLS для таблицы."""

    table: str = ""
    filter: str = ""


@dataclass
class RoleDoc:
    """Роль безопасности модели (RLS/OLS)."""

    name: str
    model_permission: str = ""
    table_permissions: List[TablePermissionDoc] = field(default_factory=list)
    column_permissions: List[str] = field(default_factory=list)


@dataclass
class StorageStatDoc:
    """Статистика хранения столбца (только для PBIX)."""

    table: str = ""
    column: str = ""
    cardinality: int = 0
    data_size: int = 0
    dictionary: int = 0
    hash_index: int = 0


@dataclass
class HierarchyDoc:
    """Иерархия таблицы: уровни в порядке отображения."""

    name: str
    table: str = ""
    levels: List[str] = field(default_factory=list)
    hierarchy_id: str = ""


@dataclass
class DiagramNodeDoc:
    """Таблица на диаграмме модели (``DiagramLayout``)."""

    table: str = ""
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    z: int = 0


@dataclass
class DiagramDoc:
    """Диаграмма модели: расположение таблиц и настройки вида."""

    nodes: List[DiagramNodeDoc] = field(default_factory=list)
    name: str = ""
    selected: str = ""
    zoom: float = 100.0
    tables_locked: bool = False


@dataclass
class ModelDoc:
    """Слой модели данных."""

    name: str = ""
    compatibility_level: Any = ""
    culture: str = ""
    tables: List[TableDoc] = field(default_factory=list)
    relationships: List[RelationshipDoc] = field(default_factory=list)
    expressions: List[ExpressionDoc] = field(default_factory=list)
    roles: List[RoleDoc] = field(default_factory=list)
    hierarchies: List[HierarchyDoc] = field(default_factory=list)
    storage: List[StorageStatDoc] = field(default_factory=list)
    # Порядок таблиц в Power BI (``PBI_QueryOrder``), если он записан.
    query_order: List[str] = field(default_factory=list)
    # Группы вычислений (calculation groups): таблица, приоритет, элементы.
    calculation_groups: List[Dict[str, Any]] = field(default_factory=list)
    # Параметры полей (field parameters): таблица, поля, выражение.
    field_parameters: List[Dict[str, Any]] = field(default_factory=list)
    # Перспективы модели (perspectives): имя и входящие объекты.
    perspectives: List[Dict[str, Any]] = field(default_factory=list)
    # Переводы модели (cultures): культура и переведённые подписи.
    translations: List[Dict[str, Any]] = field(default_factory=list)

    # ------------------------------------------------------------------ #
    #  Поиск объектов
    # ------------------------------------------------------------------ #

    def table(self, name: str) -> Optional[TableDoc]:
        for table in self.tables:
            if table.name == name:
                return table
        return None

    def column(self, table: str, name: str) -> Optional[ColumnDoc]:
        found = self.table(table)
        if found is None:
            return None
        for column in found.columns:
            if column.name == name:
                return column
        return None

    def measure(self, name: str) -> Optional[MeasureDoc]:
        for table in self.tables:
            for measure in table.measures:
                if measure.name == name:
                    return measure
        return None

    @property
    def all_columns(self) -> List[ColumnDoc]:
        return [column for table in self.tables for column in table.columns]

    @property
    def all_measures(self) -> List[MeasureDoc]:
        return [measure for table in self.tables for measure in table.measures]

    @property
    def parameters(self) -> List[ExpressionDoc]:
        return [item for item in self.expressions if item.is_parameter]

    @property
    def power_queries(self) -> List[ExpressionDoc]:
        return [item for item in self.expressions if not item.is_parameter]


@dataclass
class VisualFieldDoc:
    """Поле визуала в конкретной роли."""

    role: str = ""
    order: int = 0
    query_ref: str = ""
    display_name: str = ""
    table: str = ""
    field: str = ""
    table_id: str = ""
    field_id: str = ""
    # Уровень иерархии: имя иерархии и уровень ("Год", "Квартал"…).
    hierarchy: str = ""
    level: str = ""
    # Неявная агрегация из запроса визуала: Sum, Average, Count…
    aggregation: str = ""
    # Поле-параметр роли: что на самом деле занимает место поля.
    parameter: str = ""

    @property
    def is_level(self) -> bool:
        return bool(self.hierarchy and self.level)


@dataclass
class VisualFilterDoc:
    """Действующий фильтр отчёта, листа или визуала.

    ``scope`` — где задан фильтр (``Отчёт``, ``Лист``, ``Визуал``), чтобы
    правило не приписывалось чужому элементу. Фильтры «все значения»
    (срез без выбора) сюда не попадают: они ничего не ограничивают.
    """

    entity: str = ""
    property_name: str = ""
    expression: str = ""
    raw: str = ""
    scope: str = ""
    condition: str = ""
    values: List[str] = field(default_factory=list)

    @property
    def field_ref(self) -> str:
        return ".".join(part for part in (self.entity, self.property_name)
                        if part)


@dataclass
class VisualDoc:
    """Визуальный элемент листа отчёта."""

    visual_id: str = ""
    # Идентификатор контейнера в закладках (``config.name``).
    internal_id: str = ""
    visual_type: str = ""
    title: str = ""
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    z: int = 0
    page: str = ""
    # Контейнер-группа (``singleVisualGroup``) — рамка для вложенных визуалов.
    is_group: bool = False
    group_name: str = ""
    # Группа-владелец: координаты вложенных визуалов локальны внутри неё.
    parent_group_id: str = ""
    hidden: bool = False
    sort_by: str = ""
    sort_desc: bool = False
    fields: List[VisualFieldDoc] = field(default_factory=list)
    filters: List[VisualFilterDoc] = field(default_factory=list)
    # Поле-параметры роли: "Y" → "Параметр[Параметр]".
    field_parameters: Dict[str, str] = field(default_factory=dict)
    # Раскрытые/свёрнутые уровни матрицы из ``expansionStates``.
    expanded_levels: List[str] = field(default_factory=list)
    # Активные элементы среза (``projectionActiveItems``): что выбрано в роли.
    active_items: List[str] = field(default_factory=list)
    # Режим выбора среза: ``Basic``, ``Between`` и т. п.
    selection_mode: str = ""
    # Срез: ориентация (горизонтальная — плитками), диапазон дат и подписи
    # плиток из таблицы-параметра.
    slicer_mode: str = ""
    slicer_orientation: str = ""
    slicer_start: str = ""
    slicer_end: str = ""
    slicer_values: List[str] = field(default_factory=list)
    slicer_items: List[str] = field(default_factory=list)
    # Срез без шапки и ползунка не виден на листе, но его выбор фильтрует
    # данные: так Power BI хранит скрытые фильтры-ползунки.
    hidden_slicer: bool = False
    # Закладки, которые переключают видимость визуала (для бейджа).
    bookmarks: List[str] = field(default_factory=list)
    # Правила условного форматирования визуала — с полем, к которому они
    # применены: в структуре правило стоит у своего поля, а не у первого.
    conditional_formats: List["ConditionalFormatDoc"] = field(
        default_factory=list)
    # --- Оформление из Layout (для реалистичного макета) ---
    background: str = ""
    background_alpha: float = 1.0
    border_color: str = ""
    border_show: bool = True
    border_radius: float = 0.0
    title_color: str = ""
    title_align: str = ""
    title_size: float = 0.0
    show_title: bool = True
    # Размер шрифта текста фигуры/текстового поля.
    text_size: float = 0.0
    # Текст текстового поля/фигуры (``objects.text``/``paragraphs``).
    body_text: str = ""
    body_align: str = ""
    fill_color: str = ""
    outline_color: str = ""
    # Цвета точек данных (``objects.dataPoint``) — палитра диаграммы.
    palette: List[str] = field(default_factory=list)
    # Навигаторы закладок/страниц: имена кнопок и их оформление из Layout.
    navigator_items: List[str] = field(default_factory=list)
    navigator_kind: str = ""
    navigator_group: str = ""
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

    @property
    def placement(self) -> str:
        return (f"x:{self.x:g} y:{self.y:g} "
                f"w:{self.width:g} h:{self.height:g}")

    @property
    def roles(self) -> List[str]:
        seen: List[str] = []
        for item in self.fields:
            if item.role and item.role not in seen:
                seen.append(item.role)
        return seen

    def fields_of(self, role: str) -> List[VisualFieldDoc]:
        return [item for item in self.fields if item.role == role]


@dataclass
class BookmarkDoc:
    """Закладка отчёта (``Layout.config.bookmarks``)."""

    name: str = ""
    display_name: str = ""
    # Лист, на который переключает закладка (``activeSection``).
    page_id: str = ""
    page_name: str = ""
    # Визуалы закладки: внутренние id контейнеров (``config.name``).
    targets: List[str] = field(default_factory=list)
    hidden_visuals: List[str] = field(default_factory=list)
    shown_visuals: List[str] = field(default_factory=list)
    changes_page: bool = False
    filter_count: int = 0
    suppress_data: bool = False
    suppress_display: bool = False
    suppress_active_section: bool = False
    # Группа закладок: имя родителя, признак и дочерние закладки.
    group_name: str = ""
    is_group: bool = False
    children: List["BookmarkDoc"] = field(default_factory=list)

    @property
    def leaf_bookmarks(self) -> List["BookmarkDoc"]:
        """Закладки-состояния: у группы — все потомки, у обычной — она сама."""
        if not self.children:
            return [self]
        result: List["BookmarkDoc"] = []
        for child in self.children:
            result.extend(child.leaf_bookmarks)
        return result


@dataclass
class PageDoc:
    """Лист отчёта."""

    page_id: str = ""
    display_name: str = ""
    internal_name: str = ""
    ordinal: int = 0
    width: float = 0.0
    height: float = 0.0
    hidden: bool = False
    display_option: str = ""
    visuals: List[VisualDoc] = field(default_factory=list)
    # Фильтры уровня листа (``section.filters``).
    filters: List[VisualFilterDoc] = field(default_factory=list)
    # Закладки листа: группы и их дочерние закладки (плоский порядок).
    bookmarks: List[BookmarkDoc] = field(default_factory=list)
    # Фон листа: цвет из Layout и картинка из темы отчёта.
    background: str = ""
    background_alpha: float = 1.0
    background_image: str = ""
    background_image_scaling: str = ""
    background_image_alpha: float = 1.0
    # Палитра темы для диаграмм: dataColors отчёта.
    data_colors: List[str] = field(default_factory=list)
    # Все листы отчёта — для навигатора страниц на макете.
    page_names: List[str] = field(default_factory=list)

    @property
    def bookmark_controls(self) -> List["BookmarkDoc"]:
        """Что показывать переключателем на макете: группы и одиночные закладки.

        Дочерние закладки группы на макете не дублируются: группа сама
        переключает свои состояния.
        """
        return [bookmark for bookmark in self.bookmarks
                if bookmark.is_group or not bookmark.group_name]

    def visual_by_id(self, visual_id: str) -> Optional["VisualDoc"]:
        for visual in self.visuals:
            if visual.visual_id == visual_id:
                return visual
        return None

    def children_of(self, visual_id: str) -> List["VisualDoc"]:
        return [visual for visual in self.visuals
                if visual.parent_group_id == visual_id]

    def absolute_geometry(self, visual: "VisualDoc") -> Tuple[float, float]:
        """Координаты элемента на листе с учётом вложенности в группы.

        В Layout дочерние контейнеры хранят координаты относительно группы,
        поэтому без суммирования карточки «Доход» вставали в левый верхний
        угол листа.
        """
        x, y = visual.x, visual.y
        seen = {visual.visual_id}
        parent = visual.parent_group_id
        while parent and parent not in seen:
            seen.add(parent)
            group = self.visual_by_id(parent)
            if group is None:
                break
            x += group.x
            y += group.y
            parent = group.parent_group_id
        return x, y

    @property
    def name(self) -> str:
        return self.display_name or self.internal_name or self.page_id

    @property
    def size(self) -> str:
        width = f"{self.width:g}" if self.width else "0"
        height = f"{self.height:g}" if self.height else "0"
        return f"{width} x {height}"

    @property
    def visibility(self) -> str:
        return "Нет" if self.hidden else "Да"


@dataclass
class ConditionalFormatDoc:
    """Условное форматирование визуала."""

    page: str = ""
    visual_id: str = ""
    field: str = ""
    element: str = ""
    rule: str = ""
    color: str = ""


@dataclass
class ReportDoc:
    """Слой отчёта (есть только у .pbit)."""

    pages: List[PageDoc] = field(default_factory=list)
    conditional_formats: List[ConditionalFormatDoc] = field(default_factory=list)
    # Фильтры уровня отчёта (``Layout.filters``).
    filters: List[VisualFilterDoc] = field(default_factory=list)
    # Закладки отчёта (``Layout.config.bookmarks``).
    bookmarks: List[BookmarkDoc] = field(default_factory=list)
    # Сохранённые DAX-запросы из пакета: пары (имя файла, текст).
    dax_queries: List[Tuple[str, str]] = field(default_factory=list)
    has_report_layer: bool = True
    absent_reason: str = ""
    # Оформление и настройки отчёта из ``Layout.config``.
    theme: str = ""
    # Пользовательская тема из ``Report/StaticResources/RegisteredResources``.
    custom_theme: str = ""
    layout_version: str = ""
    settings: Dict[str, str] = field(default_factory=dict)
    resources: List[str] = field(default_factory=list)
    # Палитра темы отчёта и встроенные изображения (data URI) — из пакета.
    theme_colors: List[str] = field(default_factory=list)
    data_colors: List[str] = field(default_factory=list)
    # Фон визуалов по умолчанию из ``visualStyles`` темы.
    visual_background: str = ""
    visual_background_alpha: float = 1.0
    images: Dict[str, str] = field(default_factory=dict)

    @property
    def visuals(self) -> List[VisualDoc]:
        return [visual for page in self.pages for visual in page.visuals]

    def page(self, name: str) -> Optional[PageDoc]:
        for page in self.pages:
            if page.name == name or page.page_id == name:
                return page
        return None


@dataclass
class AnalysisResult:
    """Всё, что нужно экспортёрам: модель, отчёт, lineage, предупреждения."""

    source_path: str = ""
    file_kind: str = FILE_KIND_PBIT
    generated_at: str = ""
    model: ModelDoc = field(default_factory=ModelDoc)
    report: ReportDoc = field(default_factory=ReportDoc)
    lineage: Any = None
    warnings: List[str] = field(default_factory=list)
    # Риски публикации после ручной правки в GUI (``None`` — считать заново).
    risks: Any = None
    # Схема модели из ``DiagramLayout`` и паспорт пакета (Metadata/Settings).
    diagram: DiagramDoc = field(default_factory=DiagramDoc)
    package_info: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.generated_at:
            self.generated_at = datetime.now().strftime("%d.%m.%Y %H:%M")

    @property
    def file_name(self) -> str:
        import os

        return os.path.basename(self.source_path)

    @property
    def stem(self) -> str:
        import os

        name = os.path.basename(self.source_path)
        return os.path.splitext(name)[0]

    @property
    def title(self) -> str:
        return f"Документация по отчёту {self.stem or 'Power BI'}"

    def counters(self) -> Dict[str, int]:
        model = self.model
        return {
            "tables": len(model.tables),
            "columns": len(model.all_columns),
            "measures": len(model.all_measures),
            "relationships": len(model.relationships),
            "sources": len(model.expressions),
            "parameters": len(model.parameters),
            "roles": len(model.roles),
            "pages": len(self.report.pages),
            "visuals": len(self.report.visuals),
            "conditional_formats": len(self.report.conditional_formats),
        }

    def statistics_rows(self) -> List[tuple]:
        """Пара «параметр — значение» для раздела «Статистика»."""
        counters = self.counters()
        rows: List[tuple] = [
            ("Файл", self.file_name),
            ("Тип файла", self.file_kind),
            ("Дата формирования", self.generated_at),
            ("Уровень совместимости", text_or_dash(self.model.compatibility_level)),
            ("Культура модели", text_or_dash(self.model.culture)),
            ("Всего таблиц", counters["tables"]),
            ("Всего столбцов", counters["columns"]),
            ("Всего мер", counters["measures"]),
            ("Всего связей", counters["relationships"]),
            ("Источников (M)", counters["sources"]),
            ("Параметров M", counters["parameters"]),
            ("Ролей безопасности", counters["roles"]),
        ]
        hidden_tables = sum(1 for table in self.model.tables if table.is_hidden)
        hidden_columns = sum(1 for table in self.model.tables
                             for column in table.columns if column.is_hidden)
        if hidden_tables:
            rows.append(("Скрытых таблиц", hidden_tables))
        if hidden_columns:
            rows.append(("Скрытых столбцов", hidden_columns))
        for key, value in self.package_info.items():
            rows.append((key, text_or_dash(value)))
        if self.diagram.nodes:
            rows.append(("Таблиц на схеме модели", len(self.diagram.nodes)))
        if self.report.has_report_layer:
            rows.extend([
                ("Всего листов", counters["pages"]),
                ("Всего визуалов", counters["visuals"]),
                ("Правил условного форматирования", counters["conditional_formats"]),
            ])
            if self.report.custom_theme:
                rows.append(("Настраиваемая тема", self.report.custom_theme))
            if self.report.theme:
                rows.append(("Базовая тема" if self.report.custom_theme
                             else "Тема отчёта", self.report.theme))
            if self.report.layout_version:
                rows.append(("Версия Layout", self.report.layout_version))
            if self.report.resources:
                rows.append(("Ресурсы отчёта", ", ".join(self.report.resources)))
        else:
            rows.append(("Слой отчёта", "Недоступен в PBIX: только модель данных"))
        return rows


def iter_columns(tables: Iterable[TableDoc]) -> Iterable[ColumnDoc]:
    """Плоский перебор столбцов по таблицам."""
    for table in tables:
        for column in table.columns:
            yield column


def iter_measures(tables: Iterable[TableDoc]) -> Iterable[MeasureDoc]:
    """Плоский перебор мер по таблицам."""
    for table in tables:
        for measure in table.measures:
            yield measure


def _anchor_slug(value: Any) -> str:
    """Безопасная часть якоря: буквы, цифры, «-» и «_»."""
    text = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_-]+", "-", str(value or "")).strip("-")
    return text or "x"


_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
}


def translit(value: Any) -> str:
    """Латиница из русского текста — для стабильных якорей и имён."""
    out: List[str] = []
    for char in str(value or "").casefold():
        if char in _TRANSLIT:
            out.append(_TRANSLIT[char])
        elif char.isalnum():
            out.append(char)
        else:
            out.append("-")
    slug = re.sub(r"-{2,}", "-", "".join(out)).strip("-")
    return slug or "x"


def section_anchor(name: str) -> str:
    """Стабильный якорь раздела: не зависит от порядка разделов в документе."""
    return f"sec-{translit(name)}"


def page_anchor(page: "PageDoc") -> str:
    """Якорь листа отчёта."""
    return f"page-{_anchor_slug(page.page_id or page.name)}"


_FIELD_ID = re.compile(r"^[TCMV]-[0-9a-f]{8}$")


def stable_id(kind: str, *parts: Any) -> str:
    """Стабильный ID объекта: короткий хеш от его типа и пути.

    Позиционные номера (``s1``, ``A101``, ``M1``) сдвигались при вставке
    объекта, и ссылки между версиями рвались. Хеш от типа и имени/пути
    не зависит от порядка объектов в модели.
    """
    prefix = {"table": "T", "column": "C", "measure": "M", "visual": "V"}
    payload = "|".join([kind] + [str(part or "").strip().casefold()
                                for part in parts])
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:8]
    return f"{prefix.get(kind, kind[:1].upper())}-{digest}"


def visual_anchor(page: "PageDoc", visual: "VisualDoc", index: int = 1) -> str:
    """Якорь визуала: заголовок его группы в разделе «Визуальные элементы».

    В ``Report/Layout`` поле ``id`` контейнера часто пустое, поэтому номер
    визуала на листе входит в якорь — иначе все визуалы листа совпали бы.
    """
    label = _anchor_slug(visual.visual_id or visual.title or visual.visual_type)
    if visual.visual_id:
        return f"{page_anchor(page)}-vis-{label}"
    return f"{page_anchor(page)}-vis-{index}-{label}"


def grid_anchor(page: "PageDoc", visual: "VisualDoc", index: int = 1) -> str:
    """Якорь визуала в структурной сетке листа («Структура»)."""
    return f"grid-{visual_anchor(page, visual, index)}"


# Служебные автотаблицы дат Power BI: их строк в документе нет.
SERVICE_TABLE_PREFIXES = ("localdatetable", "datetabletemplate")


def is_service_table_name(name: str) -> bool:
    """Служебная автотаблица дат: ссылки на её поля не строятся."""
    return (name or "").casefold().startswith(SERVICE_TABLE_PREFIXES)


def mockup_box_id(visual: "VisualDoc") -> str:
    """ID блока визуала на позиционном макете листа.

    Лист входит в id: Power BI повторяет ``visual_id`` при копировании
    страниц, и без префикса в HTML получались одинаковые якоря.
    """
    key = visual.visual_id or visual.title
    if visual.page:
        key = f"{visual.page}-{key}"
    return f"mockup-box-{_anchor_slug(key)}"


def mockup_page_anchor(page: "PageDoc") -> str:
    """Якорь раздела «Макет листа: …» в HTML."""
    return f"mockup-{translit(page.name)}"


def field_anchor(field_id: Any) -> str:
    """Якорь строки столбца/меры по ID поля.

    Из ``Report/Layout`` приходят и служебные значения (``field``), для них
    ссылки нет: иначе в документе появляется битый переход.
    """
    text = str(field_id or "")
    return f"#row-{text}" if _FIELD_ID.match(text) else ""
