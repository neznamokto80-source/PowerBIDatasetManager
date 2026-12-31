#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Защита секретов (токен Telegram, пароль почты) средствами Windows DPAPI.

Значение шифруется для текущего пользователя Windows и хранится как строка
с префиксом ``dpapi:``. Вне Windows и при ошибке значение остаётся как есть.
"""

import base64
import ctypes
import logging
import sys
from ctypes import wintypes

logger = logging.getLogger(__name__)

PREFIX = 'dpapi:'
_UI_FORBIDDEN = 0x01


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ('cbData', wintypes.DWORD),
        ('pbData', ctypes.POINTER(ctypes.c_char)),
    ]


def _make_blob(data: bytes):
    buf = ctypes.create_string_buffer(data)
    blob = _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


if sys.platform == 'win32':
    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _blob_ptr = ctypes.POINTER(_DataBlob)
    _crypt32.CryptProtectData.argtypes = [
        _blob_ptr, ctypes.c_wchar_p, _blob_ptr,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, _blob_ptr,
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        _blob_ptr, ctypes.c_void_p, _blob_ptr,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, _blob_ptr,
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
else:
    _crypt32 = None
    _kernel32 = None


def protect(value: str) -> str:
    """Шифрует строку для текущего пользователя Windows."""
    if not value or not isinstance(value, str) or value.startswith(PREFIX):
        return value
    if _crypt32 is None:
        return value
    try:
        blob_in, _keep = _make_blob(value.encode('utf-8'))
        blob_out = _DataBlob()
        ok = _crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None,
            _UI_FORBIDDEN, ctypes.byref(blob_out),
        )
        if not ok:
            return value
        try:
            raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(blob_out.pbData)
        return PREFIX + base64.b64encode(raw).decode('ascii')
    except Exception as exc:  # noqa: BLE001
        logger.warning("Не удалось зашифровать секрет: %s", exc)
        return value


def unprotect(value: str) -> str:
    """Расшифровывает строку, зашифрованную protect()."""
    if not value or not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    if _crypt32 is None:
        return value[len(PREFIX):]
    try:
        raw = base64.b64decode(value[len(PREFIX):].encode('ascii'))
        blob_in, _keep = _make_blob(raw)
        blob_out = _DataBlob()
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None,
            _UI_FORBIDDEN, ctypes.byref(blob_out),
        )
        if not ok:
            logger.warning("Не удалось расшифровать секрет (другой пользователь или ПК).")
            return ''
        try:
            data = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(blob_out.pbData)
        return data.decode('utf-8')
    except Exception as exc:  # noqa: BLE001
        logger.warning("Не удалось расшифровать секрет: %s", exc)
        return ''
