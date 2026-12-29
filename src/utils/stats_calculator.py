#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Расчёт статистики обновлений за текущие сутки.
Используется для облака (Power BI Service) и для PBIRS.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional


def _parse_dt(value) -> Optional[datetime]:
    """Пробует разобрать дату/время из строки или вернуть datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace('Z', '+00:00')).replace(tzinfo=None)
    except Exception:
        pass
    for fmt in (
        '%d.%m.%Y, %H:%M', '%d.%m.%Y %H:%M', '%d.%m.%Y %H:%M:%S',
        '%d.%m.%Y в %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M',
        '%d.%m.%Y',
    ):
        try:
            return datetime.strptime(text, fmt)
        except Exception:
            continue
    return None


def _get(mapping: Dict[str, Any], *keys, default=None):
    for key in keys:
        if key in mapping and mapping[key] not in (None, ''):
            return mapping[key]
    return default


def is_success_status(status: str) -> bool:
    s = str(status or '').lower()
    return ('completed' in s or 'success' in s or 'завершен' in s
            or 'успешн' in s or 'ок' == s)


def is_failed_status(status: str) -> bool:
    s = str(status or '').lower()
    return ('failed' in s or 'error' in s or 'ошибк' in s)


def calc_today_stats(history: List[Dict[str, Any]], today=None) -> Dict[str, Any]:
    """Считает статистику по списку записей истории обновлений за текущие сутки."""
    if today is None:
        today = datetime.now().date()

    ok_today = 0
    failed_today = 0
    durations = []
    rows = []

    for item in history or []:
        if not isinstance(item, dict):
            continue
        status = _get(item, 'status', 'Status', default='')
        start_raw = _get(item, 'startTime', 'StartTime', 'startTimeLocal')
        end_raw = _get(item, 'endTime', 'EndTime', 'endTimeLocal')
        start_dt = _parse_dt(start_raw)
        end_dt = _parse_dt(end_raw)

        duration = _get(item, 'durationSeconds', 'DurationSeconds')
        if duration is None and start_dt and end_dt:
            try:
                duration = (end_dt - start_dt).total_seconds()
            except Exception:
                duration = None

        ref_dt = end_dt or start_dt
        is_today = bool(ref_dt and ref_dt.date() == today)

        if is_today:
            if is_success_status(status):
                ok_today += 1
            elif is_failed_status(status):
                failed_today += 1
        if duration is not None:
            try:
                durations.append(float(duration))
            except (TypeError, ValueError):
                pass

        rows.append({
            'name': _get(item, 'name', 'Name', 'Description', default=''),
            'status': status,
            'start': start_dt.strftime('%d.%m.%Y %H:%M') if start_dt else (str(start_raw) if start_raw else '—'),
            'end': end_dt.strftime('%d.%m.%Y %H:%M') if end_dt else (str(end_raw) if end_raw else '—'),
            'duration': duration,
            'refresh_type': _get(item, 'refreshType', 'RefreshType', default=''),
        })

    avg_duration = sum(durations) / len(durations) if durations else None
    last_duration = durations[0] if durations else None

    return {
        'ok_today': ok_today,
        'failed_today': failed_today,
        'avg_duration_sec': avg_duration,
        'last_duration_sec': last_duration,
        'history_rows': rows,
    }


def calc_refresh_state(items: List[Dict[str, Any]], mode: str = 'service', today=None) -> Dict[str, Any]:
    """
    Сводка по датасетам (mode='service') или отчётам PBIRS (mode='server'):
    обновился сегодня / не обновился / нет расписания, ошибки, длительность.
    """
    if today is None:
        today = datetime.now().date()

    refreshed = 0
    no_schedule = 0
    today_ok = 0
    today_failed = 0
    durations = []
    errors = []

    for item in items or []:
        if not isinstance(item, dict):
            continue
        if mode == 'server':
            name = item.get('Name', 'Без имени')
            last_status = item.get('LastStatus', '')
            last_run = _parse_dt(item.get('LastRunTime'))
            has_schedule = bool(item.get('RefreshPlansList'))
            today_ok += int(item.get('RunsTodayOk', 0) or 0)
            today_failed += int(item.get('RunsTodayFailed', 0) or 0)
            dur = item.get('LastDurationSec')
            if dur is not None:
                try:
                    durations.append(float(dur))
                except (TypeError, ValueError):
                    pass
        else:
            name = item.get('name', 'Без имени')
            last_refresh = item.get('last_refresh') if isinstance(item.get('last_refresh'), dict) else {}
            last_status = item.get('status', '') or last_refresh.get('status', '')
            start_dt = _parse_dt(last_refresh.get('startTime'))
            end_dt = _parse_dt(last_refresh.get('endTime'))
            last_run = end_dt or start_dt or _parse_dt(item.get('lastRefreshTime'))
            schedule = item.get('refresh_schedule')
            has_schedule = bool(isinstance(schedule, dict) and schedule)
            if start_dt and end_dt:
                try:
                    durations.append((end_dt - start_dt).total_seconds())
                except Exception:
                    pass
            # Успех/ошибка за сегодня по последнему обновлению
            if last_run and last_run.date() == today:
                if is_failed_status(last_status):
                    today_failed += 1
                elif is_success_status(last_status):
                    today_ok += 1

        if not has_schedule:
            no_schedule += 1
        if last_run and last_run.date() == today:
            refreshed += 1
        if is_failed_status(last_status):
            errors.append(name)

    total = len([i for i in items or [] if isinstance(i, dict)])
    return {
        'total': total,
        'refreshed': refreshed,
        'not_refreshed': max(total - refreshed, 0),
        'no_schedule': no_schedule,
        'today_ok': today_ok,
        'today_failed': today_failed,
        'avg_duration_sec': (sum(durations) / len(durations)) if durations else None,
        'errors': errors,
    }


def format_duration(seconds) -> str:
    """Форматирует длительность в минуты и секунды."""
    if seconds is None:
        return '—'
    try:
        sec = float(seconds)
    except (TypeError, ValueError):
        return '—'
    if sec < 0:
        return '—'
    minutes, rest = divmod(int(round(sec)), 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours} ч {minutes} мин"
    if minutes:
        return f"{minutes} мин {rest} с"
    return f"{rest} с"
