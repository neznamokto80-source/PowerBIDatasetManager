#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Локальная история результатов обновлений (SQLite).

Хранит записи, которые собрало наблюдение за обновлением:
время окончания, режим, имя, статус, длительность наблюдения.
"""

import csv
import logging
import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.utils import app_paths

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS refresh_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finished_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    duration_sec REAL
)
"""


class RefreshHistory:
    """Хранилище результатов обновлений в SQLite."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or app_paths.history_db_path()
        if self.db_path != ':memory:':
            directory = os.path.dirname(self.db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def add(self, mode: str, name: str, status: str,
            duration_sec: Optional[float] = None,
            finished_at: Optional[str] = None) -> None:
        """Добавляет запись о завершённом обновлении."""
        finished_at = finished_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self._conn.execute(
            "INSERT INTO refresh_results "
            "(finished_at, mode, name, status, duration_sec) VALUES (?, ?, ?, ?, ?)",
            (finished_at, mode, str(name), str(status), duration_sec),
        )
        self._conn.commit()

    def recent(self, limit: int = 500) -> List[Dict[str, Any]]:
        """Возвращает последние записи (сначала новые)."""
        cursor = self._conn.execute(
            "SELECT finished_at, mode, name, status, duration_sec "
            "FROM refresh_results ORDER BY id DESC LIMIT ?",
            (int(limit),),
        )
        return [
            {
                'finished_at': row[0],
                'mode': row[1],
                'name': row[2],
                'status': row[3],
                'duration_sec': row[4],
            }
            for row in cursor.fetchall()
        ]

    def count(self) -> int:
        cursor = self._conn.execute("SELECT COUNT(*) FROM refresh_results")
        return int(cursor.fetchone()[0])

    def export_csv(self, path: str) -> int:
        """Сохраняет историю в CSV. Возвращает число записей."""
        rows = self.recent(limit=100000)
        with open(path, 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.writer(handle, delimiter=';')
            writer.writerow(['Завершено', 'Режим', 'Имя', 'Статус', 'Длительность, с'])
            for row in rows:
                duration = row['duration_sec']
                writer.writerow([
                    row['finished_at'], row['mode'], row['name'], row['status'],
                    '' if duration is None else round(float(duration), 1),
                ])
        return len(rows)

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:  # noqa: BLE001
            pass
