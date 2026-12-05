import base64
import json
import subprocess
import unittest
from unittest.mock import patch
from urllib.request import Request
from urllib.error import HTTPError
from backend.windows_http import open_groq


class WindowsTransportTests(unittest.TestCase):
    def setUp(self):
        self.req = Request('https://api.groq.com/openai/v1/chat/completions', data=b'{}', headers={'Authorization': 'Bearer secret-test'})

    def reply(self, status, body):
        return subprocess.CompletedProcess([], 0, json.dumps({'status':status, 'body':base64.b64encode(body).decode(), 'request_id':'test'}).encode(), b'')

    def test_utf8_and_secret_stdin(self):
        body = '{"text":"Привет"}'.encode()
        with patch('backend.windows_http.subprocess.run', return_value=self.reply(200,body)) as run:
            with open_groq(self.req) as response:
                self.assertEqual(response.read(),body)
                self.assertEqual(response.status,200)
        self.assertNotIn('secret-test',str(run.call_args.args))
        self.assertEqual(json.loads(run.call_args.kwargs['input'])['authorization'],'Bearer secret-test')

    def test_http_error(self):
        with patch('backend.windows_http.subprocess.run', return_value=self.reply(403,b'error code: 1010')):
            with self.assertRaises(HTTPError) as ctx:
                open_groq(self.req)
        self.assertEqual(ctx.exception.code,403)
        self.assertEqual(ctx.exception.read(),b'error code: 1010')

    def test_timeout(self):
        with patch('backend.windows_http.subprocess.run',side_effect=subprocess.TimeoutExpired('test',9)):
            with self.assertRaises(TimeoutError):
                open_groq(self.req)

    def test_wrong_host(self):
        with patch('backend.windows_http.subprocess.run') as run:
            with self.assertRaises(ValueError):
                open_groq(Request('https://example.com',data=b'{}'))
            run.assert_not_called()
