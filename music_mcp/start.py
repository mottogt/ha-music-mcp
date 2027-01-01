"""Launch the upstream server and announce its internal endpoint to Supervisor."""
import http.client
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import time
from urllib.parse import urlsplit


class SupervisorSocket(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(8)
        self.sock.connect(os.environ['SUPERVISOR_SOCKET'])


def supervisor(path, payload=None):
    headers = {'Content-Type': 'application/json'}
    if os.getenv('SUPERVISOR_SOCKET'):
        conn = SupervisorSocket('supervisor', timeout=8)
    else:
        conn = http.client.HTTPConnection('supervisor', timeout=8)
        headers['Authorization'] = 'Bearer ' + os.environ['SUPERVISOR_TOKEN']
    try:
        body = json.dumps(payload) if payload is not None else None
        conn.request('POST' if body else 'GET', path, body, headers)
        res = conn.getresponse()
        if not 200 <= res.status < 300:
            raise RuntimeError(f'Supervisor {path}: HTTP {res.status}')
        return json.loads(res.read() or b'{}').get('data')
    finally:
        conn.close()


def main():
    os.umask(0o077)
    opts = json.loads(Path('/data/options.json').read_text())
    url = opts['ma_server_url'].strip().rstrip('/')
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        raise SystemExit('Set a valid Music Assistant HTTP(S) server URL.')
    if not opts['ma_token'].strip() or not opts['default_player_name'].strip():
        raise SystemExit('Set ma_token and default_player_name before starting.')
    key = (opts.get('mcp_bearer_token') or '').strip()
    if not key:
        file = Path('/data/internal_token')
        if not file.exists():
            file.write_text(secrets.token_urlsafe(48))
        key = file.read_text().strip()
    if len(key) < 32 or not key.isascii() or not key.isprintable() or ' ' in key or key == opts['ma_token'].strip():
        raise SystemExit('Use a separate random MCP token of at least 32 printable ASCII characters without spaces.')
    env = dict(PATH='/app/.venv/bin:/usr/local/bin:/usr/bin:/bin', HOME='/tmp', PYTHONDONTWRITEBYTECODE='1', MA_SERVER_URL=url, MA_TOKEN=opts['ma_token'].strip(), DEFAULT_PLAYER_NAME=opts['default_player_name'].strip(), SOURCE_PRIORITY=opts['source_priority'], MCP_HOST='0.0.0.0', MCP_PORT='8005', MCP_TRANSPORT='streamable-http', MCP_BEARER_TOKEN=key)
    proc = subprocess.Popen(['/app/.venv/bin/music-assistant-mcp'], env=env, user=65534, group=65534, extra_groups=[])
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: proc.terminate())
    for attempt in range(30):
        if proc.poll() is not None:
            return proc.returncode
        try:
            with socket.create_connection(('127.0.0.1', 8005), timeout=2):
                pass
            host = supervisor('/addons/self/info')['hostname']
            supervisor('/discovery', {'service':'mcp','config':{'url':f'http://{host}:8005/mcp','token':key}})
            print('MCP discovery sent. Confirm in Settings > Devices & services.')
            break
        except Exception as exc:
            if attempt in (4, 14, 29):
                print('Discovery not ready:', str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
            time.sleep(2)
    else:
        print('Discovery failed. Check Supervisor and restart the app.')
    return proc.wait()


if __name__ == '__main__':
    raise SystemExit(main())
