#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Диспетчер уведомлений: собирает сводку и отправляет в Telegram и/или Email.
"""

import html as html_lib
import logging
from datetime import datetime
from typing import Dict, Optional, Tuple

from src.core.settings_manager import SettingsManager
from src.utils.stats_calculator import calc_refresh_state, format_duration
from src.utils.telegram_client import TelegramClient
from src.utils.mailer import EmailSender

logger = logging.getLogger(__name__)


def build_daily_summary(app, html_mode: bool = False) -> str:
    """Строит текст сводки за текущие сутки по текущим данным приложения."""
    mode = getattr(app, 'current_mode', 'service') or 'service'
    if mode == 'server':
        items = getattr(app, 'pbirs_reports', []) or []
        stats = calc_refresh_state(items, 'server')
        title_kind = 'PBIRS'
    else:
        items = getattr(app, 'datasets', []) or []
        stats = calc_refresh_state(items, 'service')
        title_kind = 'Power BI Service'

    today = datetime.now().strftime('%d.%m.%Y')
    errors = stats.get('errors', [])
    avg = format_duration(stats.get('avg_duration_sec'))

    def esc(text):
        return html_lib.escape(str(text)) if html_mode else str(text)

    if html_mode:
        bold = lambda s: f"<b>{esc(s)}</b>"
    else:
        bold = lambda s: esc(s)

    lines = [
        f"{bold('Сводка Power BI Monitor')} — {esc(title_kind)}, {esc(today)}",
        f"{bold('Всего:')} {stats['total']}",
        f"{bold('Обновилось сегодня:')} {stats['refreshed']}",
        f"{bold('Не обновилось:')} {stats['not_refreshed']}",
        f"{bold('Нет расписания:')} {stats['no_schedule']}",
        f"{bold('Сегодня успешно:')} {stats['today_ok']}",
        f"{bold('Сегодня с ошибками:')} {stats['today_failed']}",
        f"{bold('Средняя длительность:')} {esc(avg)}",
    ]
    if errors:
        lines.append(bold('Ошибки:'))
        for name in errors[:30]:
            lines.append(f"• {esc(name)}")
        if len(errors) > 30:
            lines.append(f"… и ещё {len(errors) - 30}")
    else:
        lines.append('Ошибок последнего обновления нет.')

    return '\n'.join(lines)


def _target_channels(notify_section: Dict) -> list:
    channel = notify_section.get('channel', 'telegram')
    if channel == 'both':
        return ['telegram', 'email']
    if channel == 'email':
        return ['email']
    return ['telegram']


def send_telegram(token: str, chat_id: str, text: str, parse_mode: str = 'HTML',
                  timeout: int = 15) -> Tuple[bool, str]:
    try:
        client = TelegramClient(token, timeout=timeout)
        client.send_message(chat_id, text, parse_mode=parse_mode)
        return True, 'отправлено'
    except Exception as e:
        logger.error("Ошибка отправки в Telegram: %s", e)
        return False, str(e)


def send_email(config: Dict, subject: str, body_text: str, body_html: Optional[str] = None) -> Tuple[bool, str]:
    try:
        EmailSender(config).send(subject, body_text, body_html)
        return True, 'отправлено'
    except Exception as e:
        logger.error("Ошибка отправки Email: %s", e)
        return False, str(e)


def send_summary(app, channels=None) -> Dict[str, Tuple[bool, str]]:
    """Отправляет сводку в настроенные каналы. Возвращает результат по каналам."""
    settings = SettingsManager()
    tg = settings.section('telegram')
    em = settings.section('email')
    notify = settings.section('notify')
    target = channels or _target_channels(notify)
    results = {}

    plain = build_daily_summary(app, html_mode=False)
    html_text = build_daily_summary(app, html_mode=True)
    subject = f"{em.get('subject_prefix', '[Power BI Monitor]')} Сводка за {datetime.now().strftime('%d.%m.%Y')}"

    log = getattr(app, 'log_message', None)

    for ch in target:
        if ch == 'telegram':
            if not tg.get('enabled'):
                results['telegram'] = (False, 'рассылка в Telegram отключена')
                continue
            if not tg.get('bot_token') or not tg.get('chat_id'):
                results['telegram'] = (False, 'не заданы токен бота или Chat ID')
                continue
            ok, msg = send_telegram(
                tg.get('bot_token', ''), tg.get('chat_id', ''), html_text,
                tg.get('parse_mode', 'HTML')
            )
            results['telegram'] = (ok, msg)
        elif ch == 'email':
            if not em.get('enabled'):
                results['email'] = (False, 'рассылка на Email отключена')
                continue
            if not em.get('smtp_host') or not em.get('to'):
                results['email'] = (False, 'не заданы SMTP-сервер или получатель')
                continue
            ok, msg = send_email(em, subject, plain, html_text.replace('\n', '<br>'))
            results['email'] = (ok, msg)

        if log:
            ok, msg = results.get(ch, (False, ''))
            mark = '✓' if ok else '✗'
            log(f"{mark} Рассылка ({ch}): {msg}")

    return results
