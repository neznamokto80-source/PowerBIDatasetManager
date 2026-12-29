#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Конвертация PBIX в шаблон PBIT через pbi-tools (вариант 2).

PBIX содержит данные модели. PBIT — только метаданные (модель + отчёт).
pbi-tools извлекает проект из PBIX и собирает из него PBIT без данных.

Требования:
  - Windows и установленный Power BI Desktop (нужен для extract);
  - pbi-tools.exe (Desktop Edition): в настройках приложения или в PATH.

Команды:
  pbi-tools extract <file.pbix> -extractFolder <folder>
  pbi-tools compile <folder>\\pbix -format PBIT -outPath <file.pbit> -overwrite
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

from src.core.settings_manager import SettingsManager


class PbixToPbitError(Exception):
    """Ошибка конвертации PBIX в PBIT."""


def find_pbi_tools_path(settings_manager=None) -> str | None:
    """Находит pbi-tools.exe: путь из настроек, затем PATH."""
    candidates = []
    try:
        manager = settings_manager or SettingsManager()
        configured = (manager.all().get('pbi_tools_path') or '').strip()
        if configured:
            if os.path.isdir(configured):
                for name in ('pbi-tools.exe', 'pbi-tools.core.exe', 'pbi-tools'):
                    candidates.append(os.path.join(configured, name))
            else:
                candidates.append(configured)
    except Exception:
        pass
    for name in ('pbi-tools.exe', 'pbi-tools', 'pbi-tools.core.exe'):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _run(command, timeout=600):
    """Запускает pbi-tools и возвращает (код, stdout, stderr)."""
    creationflags = 0
    if sys.platform == 'win32':
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            creationflags=creationflags,
        )
    except FileNotFoundError as exc:
        raise PbixToPbitError(f"Не найден pbi-tools: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise PbixToPbitError(
            f"pbi-tools не завершил работу за {timeout} с"
        ) from exc
    except OSError as exc:
        raise PbixToPbitError(f"Не удалось запустить pbi-tools: {exc}") from exc
    return completed.returncode, completed.stdout or '', completed.stderr or ''


def _tail(text: str, limit: int = 400) -> str:
    text = (text or '').strip()
    return text[-limit:] if len(text) > limit else text


def _find_compile_folder(extract_root: str) -> str:
    """Находит папку PbixProj для compile внутри папки extract."""
    pbix_sub = os.path.join(extract_root, 'pbix')
    if os.path.isdir(pbix_sub):
        return pbix_sub
    if (os.path.isfile(os.path.join(extract_root, '.pbixproj.json'))
            or os.path.isdir(os.path.join(extract_root, 'Model'))
            or os.path.isdir(os.path.join(extract_root, 'Report'))):
        return extract_root
    try:
        for entry in os.listdir(extract_root):
            child = os.path.join(extract_root, entry)
            if not os.path.isdir(child):
                continue
            if entry == 'pbix':
                return child
            if (os.path.isfile(os.path.join(child, '.pbixproj.json'))
                    or os.path.isdir(os.path.join(child, 'Model'))):
                return child
    except OSError:
        pass
    return extract_root


def convert_pbix_to_pbit(pbix_path: str, pbit_path: str | None = None,
                         pbi_tools_path: str | None = None,
                         timeout: int = 600) -> str:
    """
    Конвертирует .pbix в .pbit через pbi-tools.

    Возвращает путь к созданному .pbit. При ошибке бросает PbixToPbitError.
    """
    if not pbix_path or not os.path.isfile(pbix_path):
        raise PbixToPbitError(f"Файл PBIX не найден: {pbix_path}")
    if not pbix_path.lower().endswith('.pbix'):
        raise PbixToPbitError("Исходный файл должен иметь расширение .pbix")
    if not pbit_path:
        pbit_path = os.path.splitext(pbix_path)[0] + '.pbit'
    elif not pbit_path.lower().endswith('.pbit'):
        pbit_path += '.pbit'

    exe = pbi_tools_path or find_pbi_tools_path()
    if not exe or not os.path.isfile(exe):
        raise PbixToPbitError(
            "pbi-tools не найден. Установите pbi-tools (Desktop Edition) и "
            "укажите путь к pbi-tools.exe в настройках приложения."
        )

    with tempfile.TemporaryDirectory(prefix='pbit_convert_') as temp_dir:
        extract_root = os.path.join(temp_dir, 'project')
        code, out, err = _run(
            [exe, 'extract', os.path.abspath(pbix_path),
             '-extractFolder', extract_root],
            timeout=timeout,
        )
        if code != 0:
            raise PbixToPbitError(
                "pbi-tools extract завершился с ошибкой "
                f"({code}): {_tail(err or out)}"
            )
        source = _find_compile_folder(extract_root)
        temp_pbit = os.path.join(temp_dir, 'result.pbit')
        code, out, err = _run(
            [exe, 'compile', source, '-format', 'PBIT',
             '-outPath', temp_pbit, '-overwrite'],
            timeout=timeout,
        )
        if code != 0:
            raise PbixToPbitError(
                "pbi-tools compile завершился с ошибкой "
                f"({code}): {_tail(err or out)}"
            )
        if not os.path.isfile(temp_pbit) or os.path.getsize(temp_pbit) == 0:
            raise PbixToPbitError(
                "pbi-tools не создал файл .pbit: "
                f"{_tail(err or out) or 'нет вывода'}"
            )
        target_dir = os.path.dirname(os.path.abspath(pbit_path))
        os.makedirs(target_dir, exist_ok=True)
        shutil.move(temp_pbit, pbit_path)
    return pbit_path


__all__ = [
    "PbixToPbitError",
    "convert_pbix_to_pbit",
    "find_pbi_tools_path",
]
