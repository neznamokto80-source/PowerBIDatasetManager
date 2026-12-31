#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Наблюдение за обновлением: автообновление на 30 сек, проверка статусов,
неблокирующее окно результата и запись в локальную историю.
"""

import logging
import time

from PyQt5.QtWidgets import QMessageBox

from src.core import constants
from src.ui.widgets.refresh_result_dialog import RefreshResultDialog
from src.utils.refresh_history import RefreshHistory
from src.utils.stats_calculator import is_failed_status

logger = logging.getLogger(__name__)


class RefreshWatchMixin:
    """Методы наблюдения за обновлениями для главного окна."""

    _REFRESH_PENDING_WORDS = constants.PENDING_REFRESH_WORDS

    def _init_refresh_watch(self):
        self._refresh_watch_items = []
        self._refresh_watch_completed = []
        self._refresh_watch_auto_started = False
        self._refresh_watch_started_at = None
        self._refresh_result_dialog = None
        try:
            self._refresh_history = RefreshHistory()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Локальная история недоступна: %s", exc)
            self._refresh_history = None

    @classmethod
    def _is_refresh_pending(cls, status) -> bool:
        """True, если обновление ещё идёт (или статус ещё не обновился)."""
        text = str(status or '').lower()
        return any(word in text for word in cls._REFRESH_PENDING_WORDS)

    def _refresh_status_map(self) -> dict:
        """Возвращает словарь {id: статус} для текущего режима."""
        if self.current_mode == 'server':
            reports = getattr(self, 'pbirs_reports', []) or []
            return {r.get('Id'): r.get('LastStatus', '') for r in reports}
        datasets = getattr(self, 'datasets', []) or []
        return {d.get('id'): d.get('status', '') for d in datasets}

    def start_refresh_watch(self, items):
        """Начинает наблюдение за обновлением отчётов/датасетов текущего режима.

        items: список словарей {'id': ..., 'name': ...}
        """
        known = {w['id'] for w in self._refresh_watch_items}
        added = False
        for it in items or []:
            item_id = it.get('id')
            if not item_id or item_id in known:
                continue
            known.add(item_id)
            self._refresh_watch_items.append({
                'id': item_id,
                'name': it.get('name') or item_id,
            })
            added = True
        if not self._refresh_watch_items:
            return
        if added and self._refresh_watch_started_at is None:
            self._refresh_watch_started_at = time.monotonic()
        self._start_watch_auto_refresh()
        count = len(self._refresh_watch_items)
        if hasattr(self, 'status_bar'):
            self.status_bar.showMessage(f"Наблюдение за обновлением: {count}")

    def _start_watch_auto_refresh(self):
        """Включает автообновление на 30 сек, если оно не идёт и включено в настройках."""
        if not self.auto_refresh_on_refresh_enabled or self.auto_refresh_enabled:
            return
        self.update_timer.start(30000)
        self.auto_refresh_enabled = True
        self._refresh_watch_auto_started = True
        self._set_monitoring_ui(True)

    def _set_monitoring_ui(self, running: bool):
        if hasattr(self, 'start_monitor_btn'):
            self.start_monitor_btn.setEnabled(not running)
        if hasattr(self, 'stop_monitor_btn'):
            self.stop_monitor_btn.setEnabled(running)
        if hasattr(self, '_update_monitor_group_title'):
            self._update_monitor_group_title()

    def check_refresh_watch(self):
        """Проверяет статусы после обновления данных и завершает наблюдение."""
        if not self._refresh_watch_items:
            return
        status_map = self._refresh_status_map()
        remaining = []
        for item in self._refresh_watch_items:
            status = status_map.get(item['id'], '')
            if self._is_refresh_pending(status):
                remaining.append(item)
            else:
                self._refresh_watch_completed.append(
                    (item['name'], status or 'Завершено')
                )
        self._refresh_watch_items = remaining
        if not remaining:
            self._finish_refresh_watch()

    def cancel_refresh_watch(self):
        """Сбрасывает наблюдение без показа окна результата."""
        self._refresh_watch_items = []
        self._refresh_watch_completed = []
        self._refresh_watch_started_at = None
        self._refresh_watch_auto_started = False

    def _finish_refresh_watch(self):
        """Показывает результат, пишет историю и отключает автообновление наблюдения."""
        results = self._refresh_watch_completed
        duration = None
        if self._refresh_watch_started_at is not None:
            duration = max(0.0, time.monotonic() - self._refresh_watch_started_at)
        mode = 'server' if getattr(self, 'current_mode', '') == 'server' else 'service'
        auto_started = self._refresh_watch_auto_started
        self.cancel_refresh_watch()

        for name, status in results:
            try:
                if self._refresh_history is not None:
                    self._refresh_history.add(mode, name, status, duration_sec=duration)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Не удалось записать историю обновления: %s", exc)

        if results:
            failed = sum(1 for _n, st in results if is_failed_status(st))
            summary = f"Обновление завершено: {len(results)}"
            if failed:
                summary += f", с ошибками: {failed}"
            if hasattr(self, 'log_message'):
                self.log_message(summary)
            if hasattr(self, 'show_toast'):
                self.show_toast(summary, "error" if failed else "success")
            if self.refresh_result_popup_enabled:
                self._show_refresh_result(results, duration)

        if auto_started:
            if self.auto_refresh_enabled:
                self.update_timer.stop()
                self.auto_refresh_enabled = False
            self._set_monitoring_ui(False)

    def _show_refresh_result(self, results, duration=None):
        """Открывает неблокирующее окно с результатами обновления."""
        try:
            dialog = RefreshResultDialog(self, results, duration_sec=duration)
            self._refresh_result_dialog = dialog
            dialog.show()
            dialog.raise_()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Не удалось открыть окно результата: %s", exc)
            lines = [f"• {name}: {status}" for name, status in results]
            QMessageBox.information(
                self, "Обновление завершено", "Результаты обновления:\n" + "\n".join(lines)
            )

    def export_refresh_history(self):
        """Экспортирует локальную историю результатов обновлений в CSV."""
        from PyQt5.QtWidgets import QFileDialog
        if self._refresh_history is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт истории обновлений", "refresh_history.csv",
            "CSV (*.csv);;Все файлы (*)"
        )
        if not path:
            return
        try:
            count = self._refresh_history.export_csv(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Экспорт истории",
                                f"Не удалось сохранить файл:\n{exc}")
            return
        if hasattr(self, 'show_toast'):
            self.show_toast(f"История экспортирована: {count} записей", "success")
