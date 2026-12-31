#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Запуск долгих задач в фоновом потоке без блокировки окна.

Результат и ошибка передаются в главный поток через сигналы Qt.
"""

import logging

from PyQt5.QtCore import QThread, Qt, pyqtSignal

logger = logging.getLogger(__name__)


class BackgroundWorker(QThread):
    """Поток для одной функции: результат или текст ошибки."""

    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Ошибка фоновой задачи")
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


def run_in_background(parent, fn, on_success=None, on_error=None):
    """Запускает fn() в отдельном потоке.

    on_success(result) и on_error(text) вызываются в главном потоке.
    Поток удаляется после завершения. Ссылка хранится в parent._background_workers.
    """
    worker = BackgroundWorker(fn, parent)
    if on_success is not None:
        worker.succeeded.connect(on_success, Qt.QueuedConnection)
    if on_error is not None:
        worker.failed.connect(on_error, Qt.QueuedConnection)

    workers = getattr(parent, '_background_workers', None)
    if workers is None:
        workers = []
        setattr(parent, '_background_workers', workers)
    workers.append(worker)

    def _cleanup():
        if worker in workers:
            workers.remove(worker)

    worker.finished.connect(_cleanup, Qt.QueuedConnection)
    worker.finished.connect(worker.deleteLater)
    worker.start()
    return worker
