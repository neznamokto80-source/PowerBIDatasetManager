"""Риски публикации: секреты, токены, локальные пути и PII.

Документация выгружается целиком, включая выражения M и DAX. Один
``Web.Contents("...?token=...")`` или путь ``C:\\Users\\...`` в опубликованном
HTML — реальная утечка, поэтому значения проверяются до выгрузки.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from .schema import AnalysisResult

HIGH = "Высокий"
MEDIUM = "Средний"
LOW = "Низкий"

LEVEL_ORDER = {HIGH: 0, MEDIUM: 1, LOW: 2}

_URL_TOKEN = re.compile(
    r"[?&](?:token|api_?key|apikey|access_token|id_token|sig|signature|"
    r"password|pwd|secret)=[^&\"'\s]+", re.IGNORECASE)
_CONNECTION = re.compile(
    r"\b(?:Server|Data Source|Initial Catalog|User ID|Uid|Password|Pwd|"
    r"AccountKey|SharedAccessSignature|Database)\s*=", re.IGNORECASE)
_SECRET_VALUE = re.compile(
    r"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*"
    r"[\"'][^\"']{3,}[\"']")
_ACCESS_KEY = re.compile(
    r"\b(?:ghp|gho|ghs|github_pat|xox[abprs]|AKIA|ASIA)[A-Za-z0-9_\-]{8,}")
_LOCAL_PATH = re.compile(
    r"\b[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/][^\"'\s]+",
    re.IGNORECASE)
_UNC_PATH = re.compile(r"\\\\[A-Za-z0-9_.\-]+\\[A-Za-z0-9_$.\-]+")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[A-Za-z]{2,}\b")
_SERVER = re.compile(r"\b(?:srv|server|sql|db|bi)[-_][A-Za-z0-9_-]{2,}\b",
                     re.IGNORECASE)

RULES = (
    (HIGH, "Токен в URL", _URL_TOKEN),
    (HIGH, "Строка подключения", _CONNECTION),
    (HIGH, "Секрет в запросе", _SECRET_VALUE),
    (HIGH, "Ключ доступа", _ACCESS_KEY),
    (MEDIUM, "Локальный путь", _LOCAL_PATH),
    (MEDIUM, "Сетевой путь", _UNC_PATH),
    (MEDIUM, "Адрес электронной почты", _EMAIL),
    (LOW, "Имя сервера", _SERVER),
)


@dataclass
class Risk:
    """Найденный риск публикации."""

    level: str
    rule: str
    object: str
    fragment: str
    href: str = ""
    # Комментарий пользователя, добавленный в окне «Риски» перед выгрузкой.
    description: str = ""

    def row(self) -> List[str]:
        return [self.level, self.rule, self.object, self.fragment,
                self.description]


def scan_text(text: str) -> List[tuple]:
    """Найденные правила и фрагменты в одном тексте."""
    found: List[tuple] = []
    value = text or ""
    if not value.strip():
        return found
    for level, rule, pattern in RULES:
        for match in pattern.finditer(value):
            fragment = match.group(0).strip()
            if not fragment:
                continue
            if len(fragment) > 120:
                fragment = fragment[:117] + "…"
            found.append((level, rule, fragment))
    return found


def _expressions_of(result: AnalysisResult):
    """Все тексты модели с подписями объектов и ссылками."""
    model = result.model
    for table in model.tables:
        prefix = table.table_id
        for partition in table.partitions:
            if partition.expression.strip():
                yield (f"Источник · {table.name}", partition.expression,
                       f"#row-src-{prefix}")
        if (table.description or "").strip():
            yield (f"Описание таблицы · {table.name}", table.description,
                   f"#row-src-{prefix}")
        for column in table.columns:
            if (column.expression or "").strip():
                yield (f"Столбец · {table.name}[{column.name}]",
                       column.expression, f"#row-{column.column_id}")
            if (column.description or "").strip():
                yield (f"Столбец · {table.name}[{column.name}]",
                       column.description, f"#row-{column.column_id}")
        for measure in table.measures:
            if (measure.expression or "").strip():
                yield (f"Мера · {measure.name}", measure.expression,
                       f"#row-{measure.measure_id}")
            if (measure.description or "").strip():
                yield (f"Мера · {measure.name}", measure.description,
                       f"#row-{measure.measure_id}")
    for expression in model.expressions:
        yield (f"Запрос M · {expression.name}", expression.expression, "")
    for role in model.roles:
        for permission in role.table_permissions:
            yield (f"RLS · {role.name} · {permission.table}", permission.filter, "")


def find_risks(result: AnalysisResult) -> List[Risk]:
    """Все риски публикации по текущему разбору."""
    risks: List[Risk] = []
    seen: set = set()
    for label, text, href in _expressions_of(result):
        for level, rule, fragment in scan_text(text):
            key = (level, rule, label, fragment)
            if key in seen:
                continue
            seen.add(key)
            risks.append(Risk(level, rule, label, fragment, href))
    risks.sort(key=lambda item: (LEVEL_ORDER.get(item.level, 9),
                                 item.object.casefold()))
    return risks


def risks_for(result: AnalysisResult) -> List[Risk]:
    """Риски для выгрузки: отредактированные в GUI или найденные заново."""
    override = getattr(result, "risks", None)
    if override is not None:
        return list(override)
    return find_risks(result)


def has_high_risks(result: Optional[AnalysisResult]) -> bool:
    """Есть ли риски высокого уровня (для предупреждения перед выгрузкой)."""
    if result is None:
        return False
    return any(item.level == HIGH for item in find_risks(result))
