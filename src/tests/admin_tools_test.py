"""3.6.0: the Settings pages' endpoints run the platform helpers as processes (features/admin_tools).
Run here against this repo's own scripts, with a temporary /app."""
import json
import os
import shutil
import tempfile
import unittest

from features import admin_tools

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


class AdminToolsTest(unittest.TestCase):
    def setUp(self):
        self.app = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.app, True)
        os.symlink(os.path.join(REPO, 'scripts'), os.path.join(self.app, 'scripts'))
        os.makedirs(os.path.join(self.app, 'conf'))
        os.makedirs(os.path.join(self.app, 'data'))
        for name in ('capabilities.json', 'secrets_defaults.json'):
            shutil.copy(os.path.join(REPO, 'conf', name), os.path.join(self.app, 'conf', name))
        old = os.environ.get('SCRIPT_SERVER_APP_ROOT')
        os.environ['SCRIPT_SERVER_APP_ROOT'] = self.app
        self.addCleanup(lambda: os.environ.__setitem__('SCRIPT_SERVER_APP_ROOT', old) if old
                        else os.environ.pop('SCRIPT_SERVER_APP_ROOT', None))

    def secrets_file(self):
        with open(os.path.join(self.app, 'data', 'secrets.json')) as f:
            return json.load(f)

    def test_set_list_delete_secret(self):
        admin_tools.set_secret({'product': 'sonarr', 'key': 'API_KEY', 'value': 's3cret-value',
                                'description': 'for tests'})
        self.assertEqual('s3cret-value', self.secrets_file()['sonarr']['API_KEY']['value'])

        page = admin_tools.secrets_page()
        self.assertNotIn('s3cret-value', json.dumps(page))  # never a value
        sonarr = next(p for p in page['products'] if p['product'] == 'sonarr')
        self.assertEqual([{'key': 'API_KEY', 'set': True, 'length': 12, 'description': 'for tests'}],
                         [{k: v for k, v in key.items() if k != 'updated_at'} for key in sonarr['keys']])
        # The curated defaults are listed as needing a value, with their test
        pushover = next(p for p in page['products'] if p['product'] == 'pushover')
        self.assertTrue(pushover['testable'])
        self.assertEqual(2, pushover['missing'])

        self.assertEqual({'removed': True}, admin_tools.delete_secret('sonarr', 'API_KEY'))
        self.assertNotIn('sonarr', self.secrets_file())

    def test_bad_secret_refused(self):
        for body in ({'product': 'x', 'key': 'K', 'value': ''}, {'product': 'a|b', 'key': 'K', 'value': 'v'},
                     {'product': '', 'key': 'K', 'value': 'v'}):
            with self.assertRaises(admin_tools.AdminToolError) as raised:
                admin_tools.set_secret(body)
            self.assertEqual(422, raised.exception.status)

    def test_test_without_a_value(self):
        result = admin_tools.test_secret('prowl')
        self.assertEqual(['TOKEN'], result['missing'])
        self.assertNotIn('ok', result)

    def test_packages(self):
        packages = admin_tools.packages_page()['packages']
        jq = next(p for p in packages if p['name'] == 'jq')
        self.assertTrue(jq['optional'])
        self.assertEqual('jq | JSON processor for shell scripts | apt', jq['value'])
        self.assertTrue(any(not p['optional'] and p['installed'] for p in packages))

    def test_gitea_without_url(self):
        data = admin_tools.gitea_page(None)
        self.assertEqual('url', data['error']['kind'])

    def test_default_token_must_be_stored(self):
        with self.assertRaises(admin_tools.AdminToolError) as raised:
            admin_tools.set_default_gitea_token('NOPE')
        self.assertEqual(422, raised.exception.status)

    def test_missing_helper(self):
        with self.assertRaises(admin_tools.AdminToolError) as raised:
            admin_tools.run_helper('shared/no_such_helper.py')
        self.assertEqual(500, raised.exception.status)


if __name__ == '__main__':
    unittest.main()
