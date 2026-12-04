import base64
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(PROJECT_ROOT, 'src', 'bailian-asr-adapter.py')
REAL_URLOPEN = urllib.request.urlopen  # saved before any test patches urlopen


def load_module():
    spec = importlib.util.spec_from_file_location('bailian_asr_adapter', SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_wav(seconds=0.1, rate=16000):
    frames = b'\x00\x00' * int(rate * seconds)
    return (b'RIFF' + struct.pack('<I', 36 + len(frames)) + b'WAVEfmt ' +
            struct.pack('<IHHIIHH', 16, 1, 1, rate, rate * 2, 2, 16) +
            b'data' + struct.pack('<I', len(frames)) + frames)


class FakeResponse:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode('utf-8')

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class KeyLoadingTests(unittest.TestCase):
    def _write_env_file(self, content, binary=False):
        mode = 'wb' if binary else 'w'
        with tempfile.NamedTemporaryFile(mode, suffix='.env', delete=False) as f:
            f.write(content)
            path = f.name
        self.addCleanup(os.unlink, path)
        return path

    def test_key_from_env_file(self):
        mod = load_module()
        path = self._write_env_file('DASHSCOPE_API_KEY=test-key-from-env-file\n')
        with mock.patch.object(mod, 'ENV_FILE', path), \
             mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(mod.load_api_key(), 'test-key-from-env-file')

    def test_variable_missing_from_env_file(self):
        mod = load_module()
        path = self._write_env_file(
            'OTHER_KEY=someone-else\n# DASHSCOPE_API_KEY=commented-out\n')
        with mock.patch.object(mod, 'ENV_FILE', path), \
             mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(mod.load_api_key(), '')

    def test_env_file_absent(self):
        mod = load_module()
        with mock.patch.object(mod, 'ENV_FILE', '/nonexistent/.env'), \
             mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(mod.load_api_key(), '')

    def test_env_var_is_ignored(self):
        mod = load_module()
        path = self._write_env_file('DASHSCOPE_API_KEY=test-key-from-env-file\n')
        with mock.patch.object(mod, 'ENV_FILE', path), \
             mock.patch.dict(os.environ, {'DASHSCOPE_API_KEY': 'env-key'}, clear=True):
            self.assertEqual(mod.load_api_key(), 'test-key-from-env-file')

    def test_env_var_alone_is_not_enough(self):
        mod = load_module()
        with mock.patch.object(mod, 'ENV_FILE', '/nonexistent/.env'), \
             mock.patch.dict(os.environ, {'DASHSCOPE_API_KEY': 'env-key'}, clear=True):
            self.assertEqual(mod.load_api_key(), '')

    def test_comments_blank_lines_and_quotes_tolerated(self):
        mod = load_module()
        path = self._write_env_file(
            b'\xef\xbb\xbf# a comment after a BOM\n'
            b'\n'
            b'   \n'
            b'UNRELATED = something\n'
            b'  DASHSCOPE_API_KEY = "quoted-key"  \n', binary=True)
        with mock.patch.object(mod, 'ENV_FILE', path), \
             mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(mod.load_api_key(), 'quoted-key')

    def test_startup_without_key_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            copy = os.path.join(td, 'bailian-asr-adapter.py')
            with open(SRC, 'rb') as src, open(copy, 'wb') as dst:
                dst.write(src.read())
            env = {k: v for k, v in os.environ.items() if k != 'DASHSCOPE_API_KEY'}
            proc = subprocess.run([sys.executable, copy], capture_output=True,
                                  text=True, env=env, timeout=30)
            self.assertEqual(proc.returncode, 1)
            self.assertIn('DASHSCOPE_API_KEY', proc.stderr)
            self.assertIn('.env', proc.stderr)


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.mod.API_KEY = 'test-key-from-file'

    def test_payload_model_and_auth_header(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured['url'] = req.full_url
            captured['auth'] = req.headers.get('Authorization')
            captured['payload'] = json.loads(req.data.decode('utf-8'))
            return FakeResponse({'output': {'text': '你好世界'}})

        with mock.patch.object(self.mod.urllib.request, 'urlopen', fake_urlopen):
            text = self.mod.transcribe_native(make_wav(), 'a.wav', self.mod.BACKEND_MODEL)
        self.assertEqual(text, '你好世界')
        self.assertEqual(captured['payload']['model'], 'qwen-audio-3.1-asr-flash')
        self.assertEqual(captured['auth'], 'Bearer test-key-from-file')
        self.assertIn('/services/aigc/multimodal-generation/generation', captured['url'])
        content = captured['payload']['input']['messages'][0]['content']
        self.assertTrue(content[0]['input_audio']['data'].startswith('data:audio/wav;base64,'))


class ShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()
        cls.mod.API_KEY = 'test-key-from-file'
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), cls.mod.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_models_endpoint_lists_app_model(self):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}/v1/models') as r:
            data = json.loads(r.read().decode('utf-8'))
        self.assertEqual(data['data'][0]['id'], 'qwen3-asr-flash')

    def test_transcription_roundtrip(self):
        def fake_urlopen(req, timeout=None):
            return FakeResponse({'output': {'text': '轉寫結果'}})

        boundary = '----testboundary'
        wav = make_wav()
        body = (f'--{boundary}\r\n'
                'Content-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                'Content-Type: audio/wav\r\n\r\n').encode('utf-8') + wav + \
               f'\r\n--{boundary}--\r\n'.encode('utf-8')
        req = urllib.request.Request(
            f'http://127.0.0.1:{self.port}/v1/audio/transcriptions', data=body,
            headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
            method='POST')
        with mock.patch.object(self.mod.urllib.request, 'urlopen', fake_urlopen):
            with REAL_URLOPEN(req) as r:
                data = json.loads(r.read().decode('utf-8'))
        self.assertEqual(data['text'], '轉寫結果')



class ExtraShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()
        cls.mod.API_KEY = 'test-key-from-file'
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), cls.mod.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post_transcription(self, body, boundary='----testboundary'):
        req = urllib.request.Request(
            f'http://127.0.0.1:{self.port}/v1/audio/transcriptions', data=body,
            headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
            method='POST')
        return REAL_URLOPEN(req)

    def test_empty_transcription_returns_empty_text(self):
        def fake_urlopen(req, timeout=None):
            return FakeResponse({'output': {'text': ''}})

        boundary = '----testboundary'
        body = (f'--{boundary}\r\n'
                'Content-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                'Content-Type: audio/wav\r\n\r\n').encode('utf-8') + make_wav() + \
               f'\r\n--{boundary}--\r\n'.encode('utf-8')
        with mock.patch.object(self.mod.urllib.request, 'urlopen', fake_urlopen):
            with self.post_transcription(body) as r:
                data = json.loads(r.read().decode('utf-8'))
        self.assertEqual(data['text'], '')

    def test_audio_tail_dashes_preserved(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            payload = json.loads(req.data.decode('utf-8'))
            data = payload['input']['messages'][0]['content'][0]['input_audio']['data']
            captured['audio'] = base64.b64decode(data.split(',', 1)[1])
            return FakeResponse({'output': {'text': 'ok'}})

        boundary = '----testboundary'
        audio = make_wav() + b'--'
        body = (f'--{boundary}\r\n'
                'Content-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                'Content-Type: audio/wav\r\n\r\n').encode('utf-8') + audio + \
               f'\r\n--{boundary}--\r\n'.encode('utf-8')
        with mock.patch.object(self.mod.urllib.request, 'urlopen', fake_urlopen):
            with self.post_transcription(body) as r:
                data = json.loads(r.read().decode('utf-8'))
        self.assertEqual(data['text'], 'ok')
        self.assertEqual(captured['audio'], audio)

    def test_lowercase_part_headers(self):
        def fake_urlopen(req, timeout=None):
            return FakeResponse({'output': {'text': '小寫標頭'}})

        boundary = '----testboundary'
        body = (f'--{boundary}\r\n'
                'content-disposition: form-data; name="file"; filename="a.wav"\r\n'
                'content-type: audio/wav\r\n\r\n').encode('utf-8') + make_wav() + \
               f'\r\n--{boundary}--\r\n'.encode('utf-8')
        with mock.patch.object(self.mod.urllib.request, 'urlopen', fake_urlopen):
            with self.post_transcription(body) as r:
                data = json.loads(r.read().decode('utf-8'))
        self.assertEqual(data['text'], '小寫標頭')

    def test_models_endpoint_with_query_string(self):
        with urllib.request.urlopen(
                f'http://127.0.0.1:{self.port}/v1/models?verbose=1') as r:
            self.assertEqual(r.status, 200)
            data = json.loads(r.read().decode('utf-8'))
        self.assertEqual(data['data'][0]['id'], 'qwen3-asr-flash')

    def test_empty_file_field_rejected(self):
        boundary = '----testboundary'
        body = (f'--{boundary}\r\n'
                'Content-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                'Content-Type: audio/wav\r\n\r\n').encode('utf-8') + \
               f'\r\n--{boundary}--\r\n'.encode('utf-8')
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post_transcription(body)
        self.assertEqual(ctx.exception.code, 400)


if __name__ == '__main__':
    unittest.main()
