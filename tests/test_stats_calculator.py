"""Тесты расчёта статистики обновлений."""

import unittest
from datetime import datetime

from src.utils.stats_calculator import (
    calc_refresh_state,
    calc_today_stats,
    format_duration,
    is_failed_status,
    is_success_status,
)


class StatusWordsTest(unittest.TestCase):
    def test_success_and_failed(self):
        self.assertTrue(is_success_status('Completed'))
        self.assertTrue(is_success_status('успешно'))
        self.assertTrue(is_failed_status('Failed'))
        self.assertTrue(is_failed_status('Ошибка'))
        self.assertFalse(is_failed_status('Completed'))
        self.assertFalse(is_success_status('InProgress'))


class ServiceModeTest(unittest.TestCase):
    def test_counts_today_and_errors(self):
        items = [
            {
                'name': 'A', 'status': 'Completed',
                'last_refresh': {'startTime': '2026-01-10T10:00:00',
                                 'endTime': '2026-01-10T10:05:00'},
                'refresh_schedule': {'enabled': True, 'times': ['10:00']},
            },
            {
                'name': 'B', 'status': 'Failed',
                'last_refresh': {'startTime': '2026-01-10T11:00:00',
                                 'endTime': '2026-01-10T11:00:30'},
                'refresh_schedule': {},
            },
            {'name': 'C', 'status': 'Completed', 'lastRefreshTime': '2026-01-01T09:00:00'},
        ]
        stats = calc_refresh_state(items, 'service', today=datetime(2026, 1, 10).date())
        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['refreshed'], 2)
        self.assertEqual(stats['today_ok'], 1)
        self.assertEqual(stats['today_failed'], 1)
        self.assertEqual(stats['no_schedule'], 2)
        self.assertEqual(stats['errors'], ['B'])
        self.assertAlmostEqual(stats['avg_duration_sec'], 165.0)


class ServerModeTest(unittest.TestCase):
    def test_pbirs_report_stats(self):
        reports = [
            {
                'Name': 'R1', 'LastStatus': 'Completed',
                'LastRunTime': '2026-01-10T08:00:00',
                'RefreshPlansList': [{'Id': 'p1'}],
                'RunsTodayOk': 2, 'RunsTodayFailed': 0,
                'LastDurationSec': 12,
            },
            {
                'Name': 'R2', 'LastStatus': 'Error',
                'LastRunTime': '2026-01-10T09:00:00',
                'RefreshPlansList': [],
            },
        ]
        stats = calc_refresh_state(reports, 'server', today=datetime(2026, 1, 10).date())
        self.assertEqual(stats['total'], 2)
        self.assertEqual(stats['refreshed'], 2)
        self.assertEqual(stats['no_schedule'], 1)
        self.assertEqual(stats['today_ok'], 2)
        self.assertEqual(stats['errors'], ['R2'])
        self.assertEqual(stats['avg_duration_sec'], 12.0)


class HistoryStatsTest(unittest.TestCase):
    def test_today_history(self):
        history = [
            {'status': 'Completed', 'startTime': '2026-01-10T10:00:00',
             'endTime': '2026-01-10T10:02:00', 'refreshType': 'Manual'},
            {'Status': 'Failed', 'StartTime': '2026-01-10T11:00:00',
             'EndTime': '2026-01-10T11:00:10'},
            {'status': 'Completed', 'startTime': '2026-01-09T10:00:00',
             'endTime': '2026-01-09T10:01:00'},
        ]
        stats = calc_today_stats(history, today=datetime(2026, 1, 10).date())
        self.assertEqual(stats['ok_today'], 1)
        self.assertEqual(stats['failed_today'], 1)
        self.assertEqual(len(stats['history_rows']), 3)

    def test_format_duration(self):
        self.assertEqual(format_duration(None), '—')
        self.assertEqual(format_duration(0), '0 с')
        self.assertEqual(format_duration(65), '1 мин 5 с')
        self.assertEqual(format_duration(3600), '1 ч 0 мин')
        self.assertEqual(format_duration(-1), '—')


if __name__ == '__main__':
    unittest.main()
