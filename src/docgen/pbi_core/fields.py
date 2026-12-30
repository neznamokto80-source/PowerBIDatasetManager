"""Подписи полей визуалов: уровни иерархий, агрегации, поле-параметры.

Одно место для документа и структуры листа, чтобы Excel и HTML показывали
поле одинаково.
"""
from __future__ import annotations

from typing import Any, List


# Значки вида поля вместо слов «· столбец»: одинаково читаются в Excel,
# HTML и GUI и не растягивают ячейку.
FIELD_KIND_ICONS = {
    "столбец": "▦",
    "мера": "Σ",
    "уровень": "↳",
    "агрегат": "ƒ",
    "поле": "•",
}

# Легенда значков: она стоит в структуре листа, чтобы ▦ и Σ читались
# без обращения к справке.
FIELD_KIND_LEGEND = "▦ — столбец · Σ — мера · ↳ — уровень · ƒ — агрегат · • — поле"


def field_kind(item: Any) -> str:
    """Вид поля: мера, столбец, уровень иерархии или агрегат."""
    if getattr(item, "is_level", False):
        return "уровень"
    if getattr(item, "aggregation", ""):
        return "агрегат"
    field_id = str(getattr(item, "field_id", "") or "")
    if field_id.startswith("M-"):
        return "мера"
    if field_id.startswith("C-"):
        return "столбец"
    return "поле"


def field_text(item: Any) -> str:
    """Поле так, как оно записано в модели.

    Уровень иерархии читается как ``calendar[Иерархия дат → Год]``, неявная
    агрегация — как ``Sum(Продажи[Прибыль])``, обычное поле — как
    ``Таблица[Поле]``. Рядом в скобках — подпись из ``columnProperties``,
    если она отличается от имени поля.
    """
    name = str(getattr(item, "field", "") or getattr(item, "display_name", "")
               or "").strip()
    table = str(getattr(item, "table", "") or "").strip()
    hierarchy = str(getattr(item, "hierarchy", "") or "").strip()
    level = str(getattr(item, "level", "") or "").strip()
    aggregation = str(getattr(item, "aggregation", "") or "").strip()
    if hierarchy and level:
        ref = f"{table}[{hierarchy} → {level}]" if table else \
            f"{hierarchy} → {level}"
    elif aggregation and name:
        ref = f"{aggregation}({table}[{name}])" if table else \
            f"{aggregation}({name})"
    else:
        ref = f"{table}[{name}]" if table and name else name
    display = str(getattr(item, "display_name", "") or "").strip()
    shown = f"{hierarchy} → {level}" if hierarchy and level else name
    if ref and display and display != shown:
        ref = f"{ref} («{display}»)"
    return ref


def field_cell(item: Any) -> str:
    """Текст ячейки структуры: поле и его вид.

    Если роль занимает поле-параметр, параметр стоит первым: без него в
    строке оставалась только мера, случайно выбранная в параметре, и по
    структуре нельзя было понять, что поле подменяется.
    """
    text = field_text(item)
    kind = field_kind(item)
    icon = FIELD_KIND_ICONS.get(kind, "")
    parameter = str(getattr(item, "parameter", "") or "").strip()
    if parameter and text:
        return f"{parameter} → {text} {icon}".rstrip()
    return f"{text} {icon}".rstrip() if text else kind


def visual_extras(visual: Any) -> List[str]:
    """Пометки визуала: поле-параметры, раскрытие уровней, выбор среза."""
    parts: List[str] = []
    parameters = getattr(visual, "field_parameters", None) or {}
    # Параметр роли уже стоит в строке её поля — второй раз не повторяем.
    shown = {(getattr(item, "role", "") or "").casefold()
             for item in getattr(visual, "fields", None) or []
             if getattr(item, "parameter", "")}
    parameters = {role: reference for role, reference in parameters.items()
                  if (role or "").casefold() not in shown}
    if parameters:
        parts.append("Поле-параметр: " + "; ".join(
            f"{role} → {reference}"
            for role, reference in parameters.items()))
    expanded = getattr(visual, "expanded_levels", None) or []
    if expanded:
        parts.append("Уровни: " + "; ".join(expanded))
    active = getattr(visual, "active_items", None) or []
    mode = str(getattr(visual, "selection_mode", "") or "")
    if active:
        parts.append("Выбрано в роли: " + "; ".join(active))
    if mode:
        parts.append(f"Режим выбора: {mode}")
    return parts
