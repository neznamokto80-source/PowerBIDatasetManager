"""Аудит качества модели: что сделано рискованно или неполно.

Документация показывает «что дополнить»; аудит отвечает на вопрос «что
сделано рискованно»: меры без формата, скрытые поля в визуалах,
двунаправленные связи, дубли DAX, отсутствие таблицы дат, RLS без покрытия,
«сиротские» связи.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List

from .schema import AnalysisResult

CRITICAL = "Критично"
WARNING = "Предупреждение"
ADVICE = "Совет"

LEVEL_ORDER = {CRITICAL: 0, WARNING: 1, ADVICE: 2}

_DATE_TABLE = re.compile(r"(date|дата|calendar|календар)", re.IGNORECASE)


@dataclass
class Finding:
    """Замечание аудита."""

    level: str
    area: str
    message: str
    object: str = ""
    href: str = ""

    def row(self) -> List[str]:
        return [self.level, self.area, self.message, self.object]


def _norm_dax(expression: str) -> str:
    """Выражение без пробелов и регистра — для поиска дублей."""
    return "".join((expression or "").split()).casefold()


def _hidden_index(result: AnalysisResult) -> Dict[str, bool]:
    hidden: Dict[str, bool] = {}
    for table in result.model.tables:
        for column in table.columns:
            hidden[f"{table.name}[{column.name}]".casefold()] = column.is_hidden
        for measure in table.measures:
            hidden[measure.name.casefold()] = measure.is_hidden
    return hidden


def audit_model(result: AnalysisResult) -> List[Finding]:
    """Полный аудит модели."""
    model = result.model
    findings: List[Finding] = []

    # 1. Меры без формата.
    for table in model.tables:
        for measure in table.measures:
            if (measure.format_string or "").strip():
                continue
            findings.append(Finding(
                ADVICE, "Оформление", "Мера без строки формата",
                measure.name, f"#row-{measure.measure_id}"))

    # 2. Скрытые поля, выведенные в визуалы.
    hidden = _hidden_index(result)
    reported: set = set()
    for page in result.report.pages:
        for visual in page.visuals:
            for item in visual.fields:
                name = (item.field or "").strip()
                if not name:
                    continue
                key = (f"{item.table}[{name}]".casefold() if item.table
                       else name.casefold())
                # Меры хранятся по имени, столбцы — как «Таблица[Столбец]».
                if not hidden.get(key) and not hidden.get(name.casefold()):
                    continue
                object_label = (f"{item.table}[{name}]" if item.table
                                else name)
                if object_label in reported:
                    continue
                reported.add(object_label)
                findings.append(Finding(
                    WARNING, "Визуалы",
                    f"Скрытое поле выведено в визуал «{visual.title or visual.visual_type}» "
                    f"на листе «{page.name}»",
                    object_label))

    # 3. Двунаправленные связи.
    for relation in model.relationships:
        if "both" in (relation.cross_filter or "").casefold():
            findings.append(Finding(
                WARNING, "Связи", "Двунаправленная связь фильтра",
                f"{relation.from_ref} → {relation.to_ref}"))

    # 4. Вычисляемые столбцы в значениях визуалов.
    calculated = {(column.table.casefold(), column.name.casefold())
                  for table in model.tables for column in table.columns
                  if column.is_calculated}

    def _is_calculated(item) -> bool:
        if (item.table.casefold(), (item.field or "").casefold()) in calculated:
            return True
        return ((item.table.casefold(), (item.display_name or "").casefold())
                in calculated)

    value_roles = {"values", "y", "y2", "x", "size", "tooltips"}
    for page in result.report.pages:
        for visual in page.visuals:
            for item in visual.fields:
                if (item.role or "").casefold() not in value_roles:
                    continue
                if not _is_calculated(item):
                    continue
                findings.append(Finding(
                    ADVICE, "Модель",
                    "Вычисляемый столбец используется в значениях — "
                    "лучше мера",
                    f"{item.table}[{item.field}]"))

    # 5. Дубли мер по одинаковому DAX.
    by_dax: Dict[str, List[str]] = defaultdict(list)
    for measure in model.all_measures:
        key = _norm_dax(measure.expression)
        if key:
            by_dax[key].append(measure.name)
    for names in by_dax.values():
        if len(names) < 2:
            continue
        findings.append(Finding(
            WARNING, "Модель", "Одинаковый DAX у нескольких мер",
            ", ".join(sorted(names))))

    # 6. Таблица дат.
    has_date_table = any(
        _DATE_TABLE.search(table.name or "")
        and any(column.data_type == "dateTime" for column in table.columns)
        for table in model.tables)
    if model.tables and not has_date_table:
        findings.append(Finding(
            WARNING, "Модель", "Нет отдельной таблицы дат", ""))

    # 7. RLS без покрытия.
    if model.roles:
        covered = {permission.table.casefold()
                   for role in model.roles
                   for permission in role.table_permissions
                   if (permission.filter or "").strip()}
        uncovered = [table.name for table in model.tables
                     if table.name.casefold() not in covered]
        if uncovered:
            findings.append(Finding(
                WARNING, "Безопасность",
                "RLS задан не для всех таблиц: " + ", ".join(uncovered[:10])))

    # 8. «Сиротские» связи: таблицы вне связей.
    linked = {relation.from_table.casefold()
              for relation in model.relationships}
    linked |= {relation.to_table.casefold()
               for relation in model.relationships}
    # Служебные автотаблицы дат скрыты в модели: их отсутствие в связях
    # не замечание к отчёту.
    orphans = [table.name for table in model.tables
               if not table.is_hidden and table.name.casefold() not in linked]
    if orphans:
        findings.append(Finding(
            ADVICE, "Связи", "Таблицы без связей: " + ", ".join(orphans[:10])))

    findings.sort(key=lambda item: (LEVEL_ORDER.get(item.level, 9),
                                    item.area.casefold(),
                                    item.object.casefold()))
    return findings
