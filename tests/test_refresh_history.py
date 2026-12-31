"""Тесты локальной истории обновлений."""

import csv
import os
import tempfile
import unittest

from src.utils.refresh_history import RefreshHistory


class RefreshHistoryTest(unittest.TestCase):
    def setUp(self):
        self.history = RefreshHistory(':memory:')

    def tearDown(self):
        self.history.close()

    def test_add_and_recent(self):
        self.history.add('service', 'Dataset A', 'Completed', duration_sec=12.5,
                         finished_at='2026-01-10 10:00:00')
        self.history.add('server', 'Report B', 'Failed')
        self.assertEqual(self.history.count(), 2)
        rows = self.history.recent()
        self.assertEqual(rows[0]['name'], 'Report B')
        self.assertEqual(rows[0]['status'], 'Failed')
        self.assertEqual(rows[1]['mode'], 'service')
        self.assertEqual(rows[1]['duration_sec'], 12.5)

    def test_export_csv(self):
        self.history.add('service', 'Dataset A', 'Completed', duration_sec=3.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'history.csv')
            count = self.history.export_csv(path)
            self.assertEqual(count, 1)
            with open(path, 'r', encoding='utf-8-sig', newline='') as handle:
                rows = list(csv.reader(handle, delimiter=';'))
        self.assertEqual(rows[0][0], 'Завершено')
        self.assertEqual(rows[1][2], 'Dataset A')
        self.assertEqual(rows[1][4], '3.0')


if __name__ == '__main__':
    unittest.main()
