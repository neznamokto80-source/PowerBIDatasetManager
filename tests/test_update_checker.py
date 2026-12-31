"""Тесты проверки версий."""

import unittest

from src.utils.update_checker import is_newer, parse_version


class VersionTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_version('v1.2.3'), (1, 2, 3))
        self.assertEqual(parse_version('1.3'), (1, 3))
        self.assertEqual(parse_version(''), (0,))

    def test_is_newer(self):
        self.assertTrue(is_newer('v1.3.0', '1.2.2'))
        self.assertFalse(is_newer('v1.2.2', '1.2.2'))
        self.assertFalse(is_newer('v1.2.1', '1.2.2'))
        self.assertTrue(is_newer('v1.10.0', '1.9.9'))


if __name__ == '__main__':
    unittest.main()
