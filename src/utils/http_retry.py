#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HTTP-запросы с повторами: сетевые ошибки, коды 429 и 5xx.

Пауза растёт в геометрической прогрессии. Заголовок Retry-After учитывается.
"""

import logging
import time

import requests

logger = logging.getLogger(__name__)

RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
MAX_DELAY_SEC = 30.0


def _delay(attempt: int, backoff: float, response=None) -> float:
    if response is not None:
        retry_after = response.headers.get('Retry-After')
        if retry_after:
            try:
                return min(float(retry_after), MAX_DELAY_SEC)
            except (TypeError, ValueError):
                pass
    return min(backoff * (2 ** attempt), MAX_DELAY_SEC)


def request_with_retry(session, method: str, url: str, *, retries: int = 3,
                       backoff: float = 0.5, timeout=30, **kwargs):
    """Выполняет запрос через session.request с повторами.

    Возвращает последний ответ. Исключение requests поднимается после
    последней попытки.
    """
    response = None
    for attempt in range(retries + 1):
        try:
            response = session.request(method, url, timeout=timeout, **kwargs)
        except requests.exceptions.RequestException:
            if attempt >= retries:
                raise
            delay = _delay(attempt, backoff)
            logger.warning("Сеть недоступна (%s %s), повтор через %.1f с (%d/%d)",
                           method, url, delay, attempt + 1, retries)
            time.sleep(delay)
            continue
        if response.status_code not in RETRY_STATUS_CODES or attempt >= retries:
            return response
        delay = _delay(attempt, backoff, response)
        logger.warning("HTTP %s (%s %s), повтор через %.1f с (%d/%d)",
                       response.status_code, method, url, delay, attempt + 1, retries)
        time.sleep(delay)
    return response
