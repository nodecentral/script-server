"""3.5.0's Service Health and Find Duplicates, run against a temporary /app (SCRIPT_SERVER_APP_ROOT)."""
import http.server
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SCRIPTS = os.path.join(REPO, 'scripts')


def run(script, *args, env=None):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, env=env, timeout=60)


class FindDuplicatesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, SCRIPT_SERVER_APP_ROOT=os.path.join(self.tmp, 'app'))
        self.lib = os.path.join(self.tmp, 'lib')
        content = os.urandom(100000)
        for rel in ('a/p.jpg', 'b/deeper/p.jpg', 'b/q.jpg'):
            self.write(rel, content)
        self.write('b/other.jpg', os.urandom(100000))
        self.write('same-size-1', b'x' * 70000)  # same size and head, different tail
        self.write('same-size-2', b'x' * 69999 + b'y')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, rel, data):
        path = os.path.join(self.lib, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)

    def files(self):
        return sorted(os.path.relpath(os.path.join(r, n), self.lib) for r, _, ns in os.walk(self.lib) for n in ns)

    def dupes(self, *args):
        return run('find_duplicates.py', '--folder', self.lib, '--min-size-mb', '0.01', *args, env=self.env)

    def test_report_finds_only_identical_files(self):
        result = self.dupes()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('1 set of identical files', result.stdout)
        self.assertIn('KEEP\x1b[0m a/p.jpg', result.stdout)
        self.assertNotIn('same-size', result.stdout)
        self.assertNotIn('other.jpg', result.stdout)

    def test_move_previews_until_confirmed_then_undo_puts_back(self):
        before = self.files()
        self.assertIn('PREVIEW', self.dupes('--action', 'move').stdout)
        self.assertEqual(before, self.files())

        result = self.dupes('--action', 'move', '--confirm', 'true')
        self.assertEqual(0, result.returncode, result.stdout)
        after = self.files()
        self.assertNotIn('b/q.jpg', after)
        self.assertIn('a/p.jpg', after)
        self.assertEqual(2, len([f for f in after if f.startswith('.duplicates_quarantine')]))
        self.assertIn('Last move: 2 files', run('find_duplicates.py', '--banner', env=self.env).stdout)

        self.assertEqual(0, run('find_duplicates.py', '--action', 'undo', env=self.env).returncode)
        self.assertEqual(before, self.files())
        self.assertIn('Nothing to undo', run('find_duplicates.py', '--action', 'undo', env=self.env).stdout)

    def test_keep_oldest(self):
        os.utime(os.path.join(self.lib, 'b/deeper/p.jpg'), (1000, 1000))
        self.assertIn('KEEP\x1b[0m b/deeper/p.jpg', self.dupes('--keep', 'oldest').stdout)

    def test_empty_folder_is_a_warning_not_no_duplicates(self):
        empty = os.path.join(self.tmp, 'empty')
        os.makedirs(empty)
        result = run('find_duplicates.py', '--folder', empty, env=self.env)
        self.assertEqual(1, result.returncode)
        self.assertIn('Is the share mounted', result.stdout)


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        code = 503 if self.path.startswith('/broken') else 401
        self.send_response(code)
        self.end_headers()

    def log_message(self, *args):
        pass


class ServiceHealthTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.app = os.path.join(self.tmp, 'app')
        os.makedirs(os.path.join(self.app, 'data'))
        self.env = dict(os.environ, SCRIPT_SERVER_APP_ROOT=self.app)
        self.server = http.server.HTTPServer(('127.0.0.1', 0), _Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        with open(os.path.join(self.app, 'data', 'secrets.json'), 'w') as f:
            json.dump({'demo': {'URL': {'value': self.base + '/'}, 'API_KEY': {'value': 'x'}}}, f)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp)

    def state(self):
        with open(os.path.join(self.app, 'data', 'script_server', 'service_health.json')) as f:
            return json.load(f)

    def test_checks_stored_and_typed_urls_and_reports_changes(self):
        result = run('service_health.py', '--public-ip', 'no', '--urls', self.base + '/broken', env=self.env)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('HTTP 401', result.stdout)  # a login wall still answers
        self.assertIn('DOWN 127.0.0.1', result.stdout)
        self.assertEqual([True, False], [s['ok'] for s in self.state()['services']])

        again = run('service_health.py', '--public-ip', 'no', '--urls', self.base + '/broken', env=self.env)
        self.assertIn('Nothing changed', again.stdout)

    def test_banner_saves_nothing(self):
        result = run('service_health.py', '--preload', env=self.env)
        self.assertIn('Not run yet', result.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.app, 'data', 'script_server')))

    def test_changes_and_certificate_steps(self):
        sys.path.insert(0, SCRIPTS)
        health = importlib.import_module('service_health')
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        up = {'name': 'a', 'url': 'u', 'ok': True, 'error': '', 'cert_days': 20}
        lines, state = health.changes({}, [dict(up)], '1.2.3.4', now)
        self.assertEqual([], lines)
        lines, state = health.changes(state, [dict(up, cert_days=13)], '1.2.3.4', now)
        self.assertEqual(1, len(lines))
        self.assertIn('expires in 13 days', lines[0])
        lines, state = health.changes(state, [dict(up, cert_days=12)], '1.2.3.4', now)
        self.assertEqual([], lines)  # once per step, not every hour
        lines, state = health.changes(state, [dict(up, ok=False, error='refused', cert_days=12)], '5.6.7.8',
                                      now + timedelta(hours=1))
        self.assertTrue(any(l.startswith('DOWN a') for l in lines))
        self.assertTrue(any('changed from 1.2.3.4 to 5.6.7.8' in l for l in lines))
        self.assertEqual('1.2.3.4', state['previous_ip'])
        lines, _ = health.changes(state, [dict(up, cert_days=12)], '5.6.7.8', now)
        self.assertEqual(['BACK UP a (u)'], lines)

    def test_overview_tile(self):
        sys.path.insert(0, os.path.join(SCRIPTS, 'shared'))
        os.environ['SCRIPT_SERVER_APP_ROOT'] = self.app
        try:
            import script_server_status
            status = importlib.reload(script_server_status)
            self.assertEqual('Services not checked yet', status.services_tile().steps[0].title)
            run('service_health.py', '--public-ip', 'no', '--urls', self.base + '/broken', env=self.env)
            tile = status.services_tile()
            self.assertEqual(status.ATTENTION, tile.state)
            self.assertIn('1 service not answering', tile.steps[0].title)
        finally:
            del os.environ['SCRIPT_SERVER_APP_ROOT']
            importlib.reload(script_server_status)


if __name__ == '__main__':
    unittest.main()
