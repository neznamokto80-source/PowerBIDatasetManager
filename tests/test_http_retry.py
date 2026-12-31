"""Тесты HTTP-повторов."""

import unittest
from unittest import mock

import requests

from src.utils import http_retry


class FakeResponse:
    def __init__(self, status_code, headers=None):
        self.status_code = status_code
        self.headers = headers or {}


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def request(self, method, url, timeout=None, **kwargs):
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class RetryTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(http_retry.time, 'sleep', return_value=None)
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_retry_on_503_then_success(self):
        session = FakeSession([FakeResponse(503), FakeResponse(200)])
        response = http_retry.request_with_retry(session, 'GET', 'https://example.test', retries=2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(session.calls, 2)
        self.assertEqual(self.sleep.call_count, 1)

    def test_retry_after_header_is_used(self):
        session = FakeSession([FakeResponse(429, {'Retry-After': '7'}), FakeResponse(200)])
        http_retry.request_with_retry(session, 'GET', 'https://example.test', retries=1)
        self.sleep.assert_called_once_with(7.0)

    def test_no_retry_on_404(self):
        session = FakeSession([FakeResponse(404)])
        response = http_retry.request_with_retry(session, 'GET', 'https://example.test', retries=3)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(session.calls, 1)
        self.sleep.assert_not_called()

    def test_network_error_is_raised_after_retries(self):
        session = FakeSession([
            requests.exceptions.ConnectionError('down'),
            requests.exceptions.ConnectionError('down'),
        ])
        with self.assertRaises(requests.exceptions.ConnectionError):
            http_retry.request_with_retry(session, 'GET', 'https://example.test', retries=1)
        self.assertEqual(session.calls, 2)


if __name__ == '__main__':
    unittest.main()
