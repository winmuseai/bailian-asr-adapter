#!/usr/bin/env python3
# bailian-asr-adapter.py  (muse)  v1.0.1
# ONE single file, ONE backend model. Accepts OpenAI-style POST /v1/audio/transcriptions
# (what OpenWhispr sends), forwards the audio to Alibaba Bailian (DashScope) ASR through
# the native API, returns {"text": ...}. Also serves GET /v1/models listing APP_MODEL, so
# app-side model verification passes.
#
# Two model names, on purpose:
#   APP_MODEL     - the only name OpenWhispr ever sees: 'qwen3-asr-flash'. OpenWhispr
#                   settings never change; it always talks to http://127.0.0.1:8765/v1
#                   asking for APP_MODEL.
#   BACKEND_MODEL - the model actually called behind the adapter:
#                   'qwen-audio-3.1-asr-flash' (DashScope native protocol, billed per token).
#
# API key (never written in this file), first hit wins:
#   1. environment variable DASHSCOPE_API_KEY
#   2. bailian_api_key.txt next to this script (UTF-8, a BOM is tolerated; the file
#      must hold exactly the key: one line of printable ASCII, nothing else)
# With neither in place, the script prints a clear error and exits at startup.
#
# Deployment: this file lives in the same folder as muse-bailian-asr.bat (the Startup
# launcher), together with bailian_api_key.txt in that same folder. In OpenWhispr:
# Speech-to-Text -> Cloud Providers -> Custom
#   Endpoint URL: http://127.0.0.1:8765/v1
#   Model:        qwen3-asr-flash
#   API Key:      leave empty (the key lives outside this code, see above)
# Pure Python standard library, no pip installs. Python 3.9+.

import base64, io, json, os, sys, time, urllib.request, urllib.error, wave
from email.parser import BytesParser
from email.policy import default as EMAIL_POLICY
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ================= CONFIG =================
HOST, PORT = '127.0.0.1', 8765
APP_MODEL = 'qwen3-asr-flash'              # the only name OpenWhispr ever sees (GET /v1/models)
BACKEND_MODEL = 'qwen-audio-3.1-asr-flash'  # the model actually called behind the adapter
MAX_BODY_BYTES = 20 * 1024 * 1024          # hard cap on one transcription upload

KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bailian_api_key.txt')

def load_api_key():
    key = os.environ.get('DASHSCOPE_API_KEY', '').strip()
    if key:
        return key
    try:
        with open(KEY_FILE, 'r', encoding='utf-8-sig') as f:
            raw = f.read()
    except FileNotFoundError:
        return ''
    except (OSError, UnicodeDecodeError) as e:
        print(f'ERROR: could not read API key file {KEY_FILE}: '
              f'{type(e).__name__}: {e}', file=sys.stderr, flush=True)
        return ''
    key = raw.strip()
    if not key:
        return ''
    if not all(33 <= ord(c) <= 126 for c in key):
        print('ERROR: bailian_api_key.txt must contain exactly one line of printable '
              'ASCII (the API key, with no spaces and no extra lines).',
              file=sys.stderr, flush=True)
        return ''
    return key

API_KEY = load_api_key()

MIME = {'.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.m4a': 'audio/mp4', '.mp4': 'audio/mp4',
        '.flac': 'audio/flac', '.ogg': 'audio/ogg', '.webm': 'audio/webm', '.aac': 'audio/aac'}

def _audio_format(filename):
    # The one place that decides the audio format: the filename extension,
    # with 'wave' normalized to 'wav' and anything unknown defaulting to 'wav'.
    ext = os.path.splitext(filename or '')[1].lower().lstrip('.')
    if ext == 'wave':
        ext = 'wav'
    return ext or 'wav'

def audio_data_uri(audio_bytes, filename):
    mime = MIME.get('.' + _audio_format(filename), 'audio/wav')
    return f"data:{mime};base64,{base64.b64encode(audio_bytes).decode()}"

# ================= DRIVER: qwen-audio-3.1-asr-flash, DashScope native =================
# Sync call: POST /api/v1/services/aigc/multimodal-generation/generation
# Body: {"model": ..., "input": {"messages": [...]}, "parameters": {"format": ..., "sample_rate": ...}}
# Transcript is at resp["output"]["text"]. NOTE: the native sync API documents no polishing
# on/off parameter, so this driver returns the model's text as-is.
NATIVE_BASE = 'https://dashscope.aliyuncs.com/api/v1'

class UpstreamResponseError(Exception):
    """The Bailian response carried no transcript in any known shape."""

def _native_format_and_rate(audio_bytes, filename):
    fmt = _audio_format(filename)
    rate = '16000'
    if fmt == 'wav':
        try:
            with wave.open(io.BytesIO(audio_bytes)) as w:
                rate = str(w.getframerate())
        except Exception:
            rate = '16000'
    return fmt, rate

def _extract_transcript(resp):
    out = resp.get('output') or {}
    if isinstance(out.get('text'), str):
        return out['text']
    content = None
    choices = out.get('choices')
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        message = choices[0].get('message')
        if isinstance(message, dict):
            content = message.get('content')
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ''.join(part.get('text') or '' for part in content
                       if isinstance(part, dict))
    raise UpstreamResponseError(
        f'unexpected Bailian response shape: {json.dumps(out)[:200]}')

def transcribe_native(audio_bytes, filename, model):
    fmt, rate = _native_format_and_rate(audio_bytes, filename)
    payload = {'model': model,
               'input': {'messages': [{'role': 'user', 'content': [
                   {'type': 'input_audio', 'input_audio': {'data': audio_data_uri(audio_bytes, filename)}}]}]},
               'parameters': {'format': fmt, 'sample_rate': rate}}
    req = urllib.request.Request(NATIVE_BASE + '/services/aigc/multimodal-generation/generation',
                                 data=json.dumps(payload).encode(),
                                 headers={'Authorization': f'Bearer {API_KEY}',
                                          'Content-Type': 'application/json',
                                          'X-DashScope-SSE': 'disable'}, method='POST')
    with urllib.request.urlopen(req, timeout=180) as r:
        resp = json.loads(r.read().decode('utf-8'))
    return _extract_transcript(resp)

# ================= SHELL (app-facing) =================
def parse_multipart(body, content_type):
    # Parsed with the stdlib email machinery: feed it the request's Content-Type
    # as a header block plus the raw body. Header and parameter names come out
    # case-insensitive, and part payloads are byte-exact (no hand-rolled boundary
    # trimming, so audio whose tail bytes happen to be b'--' survives intact).
    if not content_type:
        return {}
    header_block = (f'Content-Type: {content_type}\r\n'
                    'MIME-Version: 1.0\r\n\r\n').encode('utf-8', 'replace')
    try:
        msg = BytesParser(policy=EMAIL_POLICY).parsebytes(header_block + body)
    except Exception:
        return {}
    fields = {}
    if not msg.is_multipart():
        return fields
    for part in msg.iter_parts():
        name = part.get_param('name', header='content-disposition')
        if not name:
            continue
        payload = part.get_payload(decode=True)
        fields[name] = (part.get_filename(), payload if payload is not None else b'')
    return fields

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _fail(self, code, message):
        print(f'[error] {code}: {str(message)[:200]}', file=sys.stderr, flush=True)
        self._json(code, {'error': {'message': message}})

    def _route(self):
        return self.path.split('?', 1)[0].rstrip('/')

    def _host_allowed(self):
        # Only this machine's own loopback names for this very server may talk to
        # the adapter; anything else (a rebound DNS name, a LAN hostname) is
        # refused, so a stray web page cannot spend the Bailian quota.
        port = self.server.server_address[1]
        return self.headers.get('Host') in (f'127.0.0.1:{port}', f'localhost:{port}')

    def do_GET(self):
        if not self._host_allowed():
            self._fail(403, 'forbidden host')
            return
        if self._route().endswith('/models'):
            self._json(200, {'object': 'list', 'data': [
                {'id': APP_MODEL, 'object': 'model', 'owned_by': 'alibaba-bailian'}]})
        else:
            self._fail(404, 'not found')

    def do_POST(self):
        if not self._host_allowed():
            self._fail(403, 'forbidden host')
            return
        if not self._route().endswith('/audio/transcriptions'):
            self._fail(404, 'not found')
            return
        if not API_KEY:
            self._fail(500, 'no Bailian API key: set DASHSCOPE_API_KEY or put bailian_api_key.txt next to this script')
            return
        raw_length = self.headers.get('Content-Length')
        if raw_length is None:
            self._fail(411, 'Content-Length header required')
            return
        try:
            length = int(raw_length)
        except ValueError:
            self._fail(400, 'invalid Content-Length')
            return
        if length < 0:
            self._fail(400, 'invalid Content-Length')
            return
        if length > MAX_BODY_BYTES:
            self._fail(413, 'upload too large (limit 20 MB)')
            return
        t0 = time.time()
        try:
            body = self.rfile.read(length)
            if len(body) != length:
                self._fail(400, 'request body shorter than Content-Length')
                return
            fields = parse_multipart(body, self.headers.get('Content-Type', ''))
            if 'file' not in fields:
                self._fail(400, 'missing file field')
                return
            filename, audio = fields['file']
            if not audio:
                self._fail(400, 'empty file')
                return
            text = transcribe_native(audio, filename, BACKEND_MODEL)
        except urllib.error.HTTPError as e:
            with e:
                detail = e.read().decode('utf-8', 'replace')[:300]
            self._fail(502, f'bailian upstream {e.code}: {detail}')
            return
        except TimeoutError:
            self._fail(504, 'bailian upstream timed out')
            return
        except urllib.error.URLError as e:
            self._fail(502, f'bailian upstream unreachable: {e.reason}')
            return
        except UpstreamResponseError as e:
            self._fail(502, str(e))
            return
        except Exception as e:
            self._fail(500, f'{type(e).__name__}: {e}')
            return
        print(f'[asr] {BACKEND_MODEL} {len(audio) / 1024:.0f} KB -> {time.time() - t0:.2f}s: {text[:60]}', flush=True)
        try:
            self._json(200, {'text': text})
        except (BrokenPipeError, ConnectionResetError):
            print('[error] client disconnected while sending the response',
                  file=sys.stderr, flush=True)

if __name__ == '__main__':
    if not API_KEY:
        print('ERROR: no Bailian API key found. Set the DASHSCOPE_API_KEY environment '
              'variable, or save the key into bailian_api_key.txt next to this script.',
              file=sys.stderr, flush=True)
        sys.exit(1)
    print(f'bailian-asr-adapter listening on http://{HOST}:{PORT}/v1, backend model {BACKEND_MODEL}', flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
