"""Тесты разбора расписаний и расчёта следующего запуска."""

import json
import unittest
from datetime import datetime, timedelta

from src.utils.next_run_calculator import calculate_next_run, format_next_run_display
from src.utils.schedule_parser import parse_recurrence


class ParseRecurrenceTest(unittest.TestCase):
    def test_minute(self):
        parsed = parse_recurrence({'MinuteRecurrence': {'MinutesInterval': 30}})
        self.assertEqual(parsed['type'], 'Minute')
        self.assertEqual(parsed['minutes_interval'], 30)
        self.assertIn('30', parsed['description'])

    def test_weekly_maps_days(self):
        parsed = parse_recurrence({
            'WeeklyRecurrence': {'WeeksInterval': 2, 'DaysOfWeek': 'Monday,Friday'}
        })
        self.assertEqual(parsed['type'], 'Weekly')
        self.assertEqual(parsed['weeks_interval'], 2)
        self.assertIn('Понедельник', parsed['description'])
        self.assertIn('Пятница', parsed['description'])

    def test_empty_and_unknown(self):
        self.assertEqual(parse_recurrence({})['type'], None)
        self.assertEqual(parse_recurrence({'Other': 1})['type'], 'Unknown')


class CalculateNextRunTest(unittest.TestCase):
    def test_missing_schedule(self):
        self.assertIsNone(calculate_next_run(None, None, None, None))

    def test_daily_interval_in_future(self):
        future = (datetime.now() + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M:%S')
        raw = json.dumps({'DailyRecurrence': {'DaysInterval': 3}})
        next_run = calculate_next_run(future, None, 'Daily', raw)
        self.assertIsNotNone(next_run)
        self.assertGreater(next_run, datetime.now())

    def test_daily_without_raw_uses_one_day(self):
        future = (datetime.now() + timedelta(days=2)).strftime('%Y-%m-%dT%H:%M:%S')
        next_run = calculate_next_run(future, None, 'Daily', None)
        self.assertIsNotNone(next_run)
        delta = (next_run - datetime.now()).total_seconds()
        self.assertAlmostEqual(delta, 86400, delta=5)

    def test_format_display(self):
        self.assertEqual(format_next_run_display(None), 'Не запланировано')
        self.assertEqual(format_next_run_display(datetime.now() - timedelta(minutes=1)),
                         'Просрочено')
        tomorrow = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=30)
        if tomorrow.date() == datetime.now().date():
            tomorrow += timedelta(days=1)
        text = format_next_run_display(tomorrow)
        self.assertTrue(text.startswith('Завтра') or text.startswith('Сегодня'))


if __name__ == '__main__':
    unittest.main()
