"""Тесты защиты секретов и шифрования настроек."""

import unittest

from src.core.settings_manager import protect_secrets, unprotect_secrets
from src.utils.secrets import PREFIX, protect, unprotect


class SecretsTest(unittest.TestCase):
    def test_empty_values_are_not_changed(self):
        self.assertEqual(protect(''), '')
        self.assertEqual(unprotect(''), '')

    def test_plain_value_stays_plain(self):
        self.assertEqual(unprotect('plain-value'), 'plain-value')

    def test_double_protect_keeps_single_prefix(self):
        once = protect('token-value')
        self.assertEqual(protect(once), once)

    def test_roundtrip(self):
        value = '123456:ABC-DEF_secret'
        encrypted = protect(value)
        if encrypted.startswith(PREFIX):
            self.assertNotIn(value, encrypted)
            self.assertEqual(unprotect(encrypted), value)
        else:
            self.assertEqual(encrypted, value)

    def test_settings_secret_helpers(self):
        data = {
            'telegram': {'bot_token': 'abc:secret', 'chat_id': '1'},
            'email': {'password': 'p@ss'},
        }
        protected = protect_secrets(data)
        self.assertEqual(data['telegram']['bot_token'], 'abc:secret')
        self.assertEqual(data['telegram']['chat_id'], '1')
        restored = unprotect_secrets(protected)
        self.assertEqual(restored['telegram']['bot_token'], 'abc:secret')
        self.assertEqual(restored['email']['password'], 'p@ss')


if __name__ == '__main__':
    unittest.main()
