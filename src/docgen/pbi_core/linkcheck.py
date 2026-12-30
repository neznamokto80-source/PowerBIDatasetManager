"""Самопроверка ссылок и якорей выгруженного документа.

Битые переходы в документации находились только на реальных файлах: пустой
``id`` визуала в ``Report/Layout`` и служебный ``field_id = "field"``. Здесь
проверяется весь класс дефектов сразу — пустой id, дубликат id и ссылка без
цели, — чтобы экспортёр сообщал о них, а не отдавал молча документ с
неработающими переходами.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, List, Sequence

# Сколько битых ссылок перечислять: остальные — одной строкой «и ещё N».
MAX_REPORTED = 10

HTML_ID = re.compile(r'\bid="([^"]*)"')
HTML_HREF = re.compile(r'\bhref="#([^"]*)"')


def _unique(items: Iterable[str]) -> List[str]:
    seen: List[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def check_targets(ids: Sequence[str], hrefs: Sequence[str]) -> List[str]:
    """Проблемы набора якорей и ссылок на них (``hrefs`` — без «#»)."""
    problems: List[str] = []
    counts = Counter(ids)
    if counts.get(""):
        problems.append("Пустой id объекта: ссылка на него ведёт в никуда.")
    for anchor, count in counts.items():
        if anchor and count > 1:
            problems.append(
                f"Дубликат id «{anchor}»: встречается {count} раза — "
                "переход откроет только первый.")
    known = set(ids)
    missing = [href for href in _unique(hrefs) if href not in known]
    for href in missing[:MAX_REPORTED]:
        problems.append(f"Битая ссылка: #{href}")
    if len(missing) > MAX_REPORTED:
        problems.append(f"…и ещё {len(missing) - MAX_REPORTED} битых ссылок.")
    return problems


def check_html(html: str) -> List[str]:
    """Проблемы ссылок в готовом HTML-фрагменте."""
    return check_targets(HTML_ID.findall(html), HTML_HREF.findall(html))
