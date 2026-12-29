#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Минимальный клиент Telegram Bot API (через requests).
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

TELEGRAM_MAX_LEN = 4096


class TelegramError(Exception):
    pass


class TelegramClient:
    def __init__(self, token: str, timeout: int = 15):
        self.token = (token or '').strip()
        self.timeout = timeout

    def _url(self, method: str) -> str:
        return f"{API_BASE}/bot{self.token}/{method}"

    def _call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        if not self.token:
            raise TelegramError("Токен бота не задан")
        try:
            response = requests.get(self._url(method), params=params or {}, timeout=self.timeout)
        except requests.RequestException as e:
            raise TelegramError(f"Ошибка сети Telegram: {e}") from e
        try:
            data = response.json()
        except Exception:
            raise TelegramError(
                f"Некорректный ответ Telegram (HTTP {response.status_code})"
            )
        if not data.get('ok'):
            description = data.get('description', 'неизвестная ошибка')
            raise TelegramError(f"Telegram: {description}")
        return data.get('result')

    def get_me(self) -> Dict[str, Any]:
        return self._call('getMe')

    def get_updates(self, offset: Optional[int] = None) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {'timeout': 0}
        if offset is not None:
            params['offset'] = offset
        result = self._call('getUpdates', params)
        return result or []

    def send_message(self, chat_id: str, text: str, parse_mode: str = 'HTML') -> Dict[str, Any]:
        if not chat_id:
            raise TelegramError("Не задан Chat ID")
        parts = split_message(text)
        last = None
        for part in parts:
            params = {'chat_id': chat_id, 'text': part}
            if parse_mode:
                params['parse_mode'] = parse_mode
            last = self._call('sendMessage', params)
        return last or {}

    def find_chat_id(self) -> Optional[str]:
        """Возвращает chat_id последнего сообщения боту (getUpdates)."""
        updates = self.get_updates()
        chat_id = None
        for update in updates:
            message = update.get('message') or update.get('edited_message') or {}
            chat = message.get('chat') or {}
            if chat.get('id') is not None:
                chat_id = str(chat.get('id'))
        return chat_id

    def find_chat(self) -> Optional[Tuple[str, str]]:
        """Возвращает (chat_id, title) последнего чата."""
        updates = self.get_updates()
        found = None
        for update in updates:
            message = update.get('message') or update.get('edited_message') or {}
            chat = message.get('chat') or {}
            if chat.get('id') is not None:
                title = chat.get('title') or chat.get('username') or chat.get('first_name') or ''
                found = (str(chat.get('id')), title)
        return found


def split_message(text: str, limit: int = TELEGRAM_MAX_LEN) -> List[str]:
    """Разбивает длинный текст на части не длиннее limit символов."""
    text = text or ''
    if len(text) <= limit:
        return [text]
    parts = []
    while len(text) > limit:
        cut = text.rfind('\n', 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].lstrip('\n')
    if text:
        parts.append(text)
    return parts
