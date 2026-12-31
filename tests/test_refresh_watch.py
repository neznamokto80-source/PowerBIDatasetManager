"""Тесты наблюдения за обновлением (offscreen Qt)."""

import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication  # noqa: E402

from src.ui.main_window import PowerBIMonitorUI  # noqa: E402
from src.utils.refresh_history import RefreshHistory  # noqa: E402


class RefreshWatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = PowerBIMonitorUI()
        self.window.save_column_widths = lambda: None
        self.window._refresh_history = RefreshHistory(':memory:')
        self.window.current_mode = 'service'
        self.window.refresh_result_popup_enabled = True
        self.window.auto_refresh_on_refresh_enabled = True

    def tearDown(self):
        if self.window._refresh_result_dialog is not None:
            self.window._refresh_result_dialog.close()
        self.window._refresh_watch_items = []
        self.window.update_timer.stop()
        self.window.auto_refresh_enabled = False
        self.window.close()

    def test_pending_words(self):
        self.assertTrue(self.window._is_refresh_pending('InProgress'))
        self.assertTrue(self.window._is_refresh_pending('in progress'))
        self.assertTrue(self.window._is_refresh_pending('Unknown'))
        self.assertTrue(self.window._is_refresh_pending('Refreshing'))
        self.assertFalse(self.window._is_refresh_pending('Completed'))
        self.assertFalse(self.window._is_refresh_pending('Failed'))

    def test_start_deduplicates_and_starts_timer(self):
        self.window.start_refresh_watch([
            {'id': 'a', 'name': 'A'},
            {'id': 'a', 'name': 'A'},
            {'id': 'b'},
            {'name': 'no id'},
        ])
        self.assertEqual([i['id'] for i in self.window._refresh_watch_items], ['a', 'b'])
        self.assertEqual(self.window._refresh_watch_items[1]['name'], 'b')
        self.assertTrue(self.window.auto_refresh_enabled)
        self.assertTrue(self.window.update_timer.isActive())
        self.assertEqual(self.window.update_timer.interval(), 30000)

    def test_completion_stops_timer_and_records_history(self):
        self.window.datasets = [
            {'id': 'a', 'status': 'InProgress'},
            {'id': 'b', 'status': 'Completed'},
        ]
        self.window.start_refresh_watch([{'id': 'a', 'name': 'A'}, {'id': 'b', 'name': 'B'}])
        self.window.check_refresh_watch()
        self.assertEqual([i['id'] for i in self.window._refresh_watch_items], ['a'])
        self.assertEqual(self.window._refresh_watch_completed, [('B', 'Completed')])
        self.assertIsNone(self.window._refresh_result_dialog)

        self.window.datasets[0]['status'] = 'Completed'
        self.window.check_refresh_watch()
        self.assertEqual(self.window._refresh_watch_items, [])
        self.assertEqual(self.window._refresh_watch_completed, [])
        self.assertFalse(self.window.auto_refresh_enabled)
        self.assertFalse(self.window.update_timer.isActive())
        self.assertIsNotNone(self.window._refresh_result_dialog)
        rows = self.window._refresh_history.recent()
        self.assertEqual([r['name'] for r in rows], ['A', 'B'])
        self.assertTrue(all(r['status'] == 'Completed' for r in rows))

    def test_popup_disabled_no_dialog(self):
        self.window.refresh_result_popup_enabled = False
        self.window.datasets = [{'id': 'a', 'status': 'Failed'}]
        self.window.start_refresh_watch([{'id': 'a', 'name': 'A'}])
        self.window.check_refresh_watch()
        self.assertIsNone(self.window._refresh_result_dialog)
        self.assertEqual(self.window._refresh_history.count(), 1)

    def test_auto_refresh_setting_off(self):
        self.window.auto_refresh_on_refresh_enabled = False
        self.window.datasets = [{'id': 'a', 'status': 'InProgress'}]
        self.window.start_refresh_watch([{'id': 'a', 'name': 'A'}])
        self.assertFalse(self.window.auto_refresh_enabled)
        self.assertFalse(self.window.update_timer.isActive())

    def test_mode_switch_cancels_watch(self):
        self.window.datasets = [{'id': 'a', 'status': 'InProgress'}]
        self.window.start_refresh_watch([{'id': 'a', 'name': 'A'}])
        self.window._reset_backend_for_mode_switch('server')
        self.assertEqual(self.window._refresh_watch_items, [])
        self.assertFalse(self.window.auto_refresh_enabled)


if __name__ == '__main__':
    unittest.main()
