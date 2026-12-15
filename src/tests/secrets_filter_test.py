"""Secrets Manager 2.1.0's Show filter, test specs (3.5.0) and Secrets Viewer's Test button."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'shared'))
sys.path.insert(0, os.path.join(REPO, 'scripts'))

import secrets_store  # noqa: E402


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.defaults = os.path.join(self.tmp, 'secrets_defaults.json')
        with open(self.defaults, 'w') as f:
            json.dump([{'product': 'pushover', 'key': 'TOKEN', 'description': 'push'}], f)
        saved = (secrets_store.STORE_PATH, secrets_store.DISCOVERED_PATH, secrets_store.KNOWN_INTEGRATIONS_PATH)
        secrets_store.STORE_PATH = os.path.join(self.tmp, 'secrets.json')
        secrets_store.DISCOVERED_PATH = os.path.join(self.tmp, 'discovered.json')
        secrets_store.KNOWN_INTEGRATIONS_PATH = self.defaults

        def restore():
            (secrets_store.STORE_PATH, secrets_store.DISCOVERED_PATH,
             secrets_store.KNOWN_INTEGRATIONS_PATH) = saved
        self.addCleanup(restore)

    def dropdown(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            secrets_store._cmd_dropdown_entries(list(args))
        return out.getvalue().splitlines()


class FilterTest(StoreCase):
    def test_filters(self):
        secrets_store.set_secret('gitea', 'TOKEN', 'abc')
        self.assertEqual(3, len(self.dropdown()))           # sentinel, set, not set (as before)
        self.assertEqual(3, len(self.dropdown('all')))
        self.assertEqual(['gitea', 'TOKEN'], [p.strip() for p in self.dropdown('set')[0].split('|')[:2]])
        self.assertEqual(1, len(self.dropdown('set')))
        self.assertTrue(self.dropdown('not_set')[0].startswith('pushover | TOKEN | ○ not set yet'))
        self.assertEqual([secrets_store.NEW_ENTRY_SENTINEL], self.dropdown('new'))

    def test_empty_lists_say_so(self):
        self.assertTrue(self.dropdown('set')[0].startswith('--'))
        secrets_store.set_secret('pushover', 'TOKEN', 'abc')
        self.assertTrue(self.dropdown('not_set')[0].startswith('--'))

    def test_default_filter(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            secrets_store._cmd_default_filter([])
        self.assertEqual('not_set', out.getvalue().strip())
        secrets_store.set_secret('pushover', 'TOKEN', 'abc')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            secrets_store._cmd_default_filter([])
        self.assertEqual('set', out.getvalue().strip())


class TestSpecTest(StoreCase):
    SPEC = {'url': '{URL}/api/status?key={API_KEY}', 'headers': {'X-Api-Key': '{API_KEY}'}}

    def test_registered_with_the_placeholder(self):
        self.assertIsNone(secrets_store.get_secret('sonarr', 'API_KEY', 'used by Scan', test=self.SPEC))
        self.assertEqual(self.SPEC, secrets_store.test_spec('sonarr'))
        self.assertEqual(['URL', 'API_KEY'], secrets_store.test_spec_keys(self.SPEC))

    def test_recorded_for_a_set_secret_without_making_it_a_placeholder(self):
        secrets_store.set_secret('sonarr', 'API_KEY', 'k')
        secrets_store.get_secret('sonarr', 'API_KEY', 'used by Scan', test=self.SPEC)
        self.assertEqual(self.SPEC, secrets_store.test_spec('sonarr'))
        self.assertEqual([], [p for p in secrets_store.list_known_placeholders() if p[0] == 'sonarr'])

    def test_invalid_spec_ignored(self):
        secrets_store.get_secret('x', 'KEY', test={'url': 'ftp://nope'})
        secrets_store.get_secret('y', 'KEY', test='not a dict')
        self.assertIsNone(secrets_store.test_spec('x'))
        self.assertIsNone(secrets_store.test_spec('y'))

    def test_defaults_file_spec_wins(self):
        with open(self.defaults, 'w') as f:
            json.dump([{'product': 'sonarr', 'key': 'API_KEY', 'test': {'url': 'https://a/{API_KEY}'}}], f)
        secrets_store.get_secret('sonarr', 'API_KEY', test=self.SPEC)
        self.assertEqual('https://a/{API_KEY}', secrets_store.test_spec('sonarr')['url'])

    def test_cli_flags(self):
        with mock.patch.object(sys, 'stderr', io.StringIO()):
            with self.assertRaises(SystemExit):
                secrets_store._cmd_get(['radarr', 'API_KEY', 'used by Films', '--test-url',
                                        '{URL}/api/v3/system/status', '--test-header', 'X-Api-Key: {API_KEY}'])
        self.assertEqual({'url': '{URL}/api/v3/system/status', 'headers': {'X-Api-Key': '{API_KEY}'}},
                         secrets_store.test_spec('radarr'))


class SpecCheckTest(StoreCase):
    def setUp(self):
        super().setUp()
        import secret_test
        self.secret_test = secret_test

    def test_spec_product_is_testable_and_fills_values(self):
        secrets_store.set_secret('sonarr', 'URL', 'http://nas:8989')
        secrets_store.set_secret('sonarr', 'API_KEY', 'a b&c')
        secrets_store.get_secret('sonarr', 'API_KEY', test=TestSpecTest.SPEC)
        checks = self.secret_test.all_checks()
        self.assertEqual(['URL', 'API_KEY'], checks['sonarr'][2])
        self.assertIn('sonarr | Other: sonarr', self.secret_test.choices())

        calls = []

        def fake_http(url, headers=None, data=None, method=None):
            calls.append((url, headers))
            return 200, {'version': '4.0'}

        with mock.patch.object(self.secret_test, 'http_json', fake_http):
            _p, result, missing, _s = self.secret_test.run_check('sonarr', None)
        self.assertEqual([], missing)
        self.assertTrue(result.ok)
        self.assertEqual('http://nas:8989/api/status?key=a%20b%26c', calls[0][0])
        self.assertEqual({'X-Api-Key': 'a b&c'}, calls[0][1])

    def test_rejected_key(self):
        secrets_store.set_secret('sonarr', 'URL', 'http://nas:8989')
        secrets_store.set_secret('sonarr', 'API_KEY', 'wrong-key-value')
        secrets_store.get_secret('sonarr', 'API_KEY', test=TestSpecTest.SPEC)
        with mock.patch.object(self.secret_test, 'http_json', return_value=(401, {'error': 'Unauthorized'})):
            _p, result, _m, _s = self.secret_test.run_check('sonarr', None)
        self.assertFalse(result.ok)
        self.assertIn('rejected', result.headline)

    def test_viewer_shows_test_button_only_when_testable_and_complete(self):
        import secrets_viewer
        secrets_store.set_secret('sonarr', 'URL', 'http://nas:8989')
        secrets_store.get_secret('sonarr', 'API_KEY', test=TestSpecTest.SPEC)
        secrets_store.set_secret('notes', 'TOKEN', 'x')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            secrets_viewer.main()
        page = out.getvalue()
        self.assertIn('To test it, set API_KEY too.', page)
        self.assertNotIn('data-secret="notes', page)
        secrets_store.set_secret('sonarr', 'API_KEY', 'k')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            secrets_viewer.main()
        self.assertIn('data-secret="sonarr | Other: sonarr"', out.getvalue())


class RunnerTest(unittest.TestCase):
    def test_secrets_manager_fields_follow_show(self):
        with open(os.path.join(REPO, 'conf', 'runners', 'secrets_manager.json')) as f:
            params = {p['name']: p for p in json.load(f)['parameters']}
        self.assertEqual(['not_set', 'set', 'all', 'new'], params['show']['values'])
        self.assertIn('${show}', params['entry']['values']['script'])
        self.assertEqual({'show': 'new'}, params['new_product']['visible_if'])
        self.assertEqual({'show': {'not': 'new'}}, params['entry']['visible_if'])

    def test_new_entry_needs_no_pick(self):
        import secrets_manager
        product, key, error = secrets_manager.parse_entry('', 'adobe', 'API_KEY', 'new')
        self.assertEqual(('adobe', 'API_KEY', None), (product, key, error))
        self.assertIsNotNone(secrets_manager.parse_entry('-- nothing set yet | | | ', '', '', 'set')[2])


if __name__ == '__main__':
    unittest.main()
