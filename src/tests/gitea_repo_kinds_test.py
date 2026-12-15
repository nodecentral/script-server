"""gitea_client.script_server_repos (3.5.1): is each repo a Script Server repo (runners/ folder),
checked through Gitea's contents API and cached; and the Import from Gitea banner hiding the
others."""
import datetime
import importlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'shared'))


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self.ok = 200 <= status < 300
        self._body = body

    def json(self):
        return self._body


def when(day):
    return datetime.datetime(2026, 12, day, tzinfo=datetime.timezone.utc)


def repo(name, day=1, branch='main'):
    return {'full_name': name, 'updated_at': when(day), 'default_branch': branch}


class ScriptServerReposTest(unittest.TestCase):
    def setUp(self):
        self.app = tempfile.mkdtemp()
        os.environ['SCRIPT_SERVER_APP_ROOT'] = self.app
        self.addCleanup(os.environ.pop, 'SCRIPT_SERVER_APP_ROOT', None)
        import gitea_client
        self.client = importlib.reload(gitea_client)
        self.answers = {'me/ss_music': FakeResponse(200, [{'name': 'music.json'}]),
                        'me/notes': FakeResponse(404, {'message': 'not found'}),
                        'me/odd': FakeResponse(200, {'type': 'file'}),
                        'me/down': FakeResponse(500, {})}
        self.calls = []

        def fake_get(url, headers=None, timeout=None):
            self.calls.append(url)
            name = url.split('/api/v1/repos/')[1].split('/contents')[0]
            return self.answers[name]

        patcher = mock.patch.object(self.client.requests, 'get', side_effect=fake_get)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, *repos):
        return self.client.script_server_repos('http://gitea:3000/', 'tok', list(repos))

    def test_answers(self):
        kinds = self.check(repo('me/ss_music'), repo('me/notes'), repo('me/odd'), repo('me/down'))
        self.assertEqual({'me/ss_music': True, 'me/notes': False, 'me/odd': False, 'me/down': None},
                         kinds)
        self.assertTrue(any('/contents/runners?ref=main' in c for c in self.calls))

    def test_cached_until_the_repo_changes(self):
        self.check(repo('me/ss_music'), repo('me/notes'), repo('me/down'))
        self.calls.clear()
        self.check(repo('me/ss_music'), repo('me/notes'), repo('me/down'))
        # Only the failed check is asked again
        self.assertEqual(1, len(self.calls))
        self.assertIn('me/down', self.calls[0])
        self.calls.clear()
        self.check(repo('me/ss_music', day=2), repo('me/notes', branch='dev'))
        self.assertEqual(2, len(self.calls))
        with open(os.path.join(self.app, 'data', 'script_server', 'gitea_repo_kinds.json')) as f:
            cache = json.load(f)
        self.assertEqual('dev', cache['http://gitea:3000|me/notes']['branch'])

    def test_dropdown_lists_only_script_server_repos(self):
        import io
        from contextlib import redirect_stdout
        repos = [repo('me/ss_music'), repo('me/notes'), repo('me/down')]
        out = io.StringIO()
        with mock.patch.object(self.client, 'resolve_gitea_url', return_value='http://gitea:3000'), \
                mock.patch.object(self.client, 'resolve_gitea_token', return_value=('tok', 'x')), \
                mock.patch.object(self.client, 'list_user_repo_details', return_value=repos), \
                redirect_stdout(out):
            self.client._cmd_dropdown_repos(['auto'])
        self.assertEqual(['me/down', 'me/ss_music'], out.getvalue().split())


class BannerHidesOtherReposTest(unittest.TestCase):
    def setUp(self):
        self.app = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.app, 'data'))
        with open(os.path.join(self.app, 'data', 'gitea_import_state.json'), 'w') as f:
            json.dump({'http://gitea:3000|me|ss_old': {'imported_at': '2026-12-05T00:00:00+00:00'}}, f)
        os.environ['SCRIPT_SERVER_APP_ROOT'] = self.app
        self.addCleanup(os.environ.pop, 'SCRIPT_SERVER_APP_ROOT', None)
        import importlib.util
        import gitea_client
        importlib.reload(gitea_client)
        spec = importlib.util.spec_from_file_location(
            'preload_import_from_gitea', os.path.join(REPO, 'scripts', 'preload', 'import_from_gitea.py'))
        self.preload = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.preload)

    def test_table(self):
        repos = [repo('me/ss_music'), repo('me/notes'), repo('me/ss_old'), repo('me/down')]
        kinds = {'me/ss_music': True, 'me/notes': False, 'me/ss_old': False, 'me/down': None}
        page = self.preload.repos_table('http://gitea:3000', repos, kinds)
        table = page.split('<details')[0]
        self.assertIn('3 Script Server repo(s)', table)
        self.assertIn('me/ss_music', table)
        self.assertIn('me/ss_old', table)  # installed: never hidden
        self.assertIn('me/down', table)  # check failed: never hidden
        self.assertNotIn('me/notes', table)
        self.assertIn('1 other repo(s) hidden', page)
        self.assertIn('1 up to date', page)
        self.assertIn('2 not imported', page)


if __name__ == '__main__':
    unittest.main()
