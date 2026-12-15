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
        self.answers = {'me/ss_music': FakeResponse(200, [{'name': 'music.json', 'type': 'file'},
                                                          {'name': 'music_overview.json', 'type': 'file'},
                                                          {'name': 'icons', 'type': 'dir'}]),
                        'me/notes': FakeResponse(404, {'message': 'not found'}),
                        'me/odd': FakeResponse(200, {'type': 'file'}),
                        'me/down': FakeResponse(500, {})}
        self.calls = []

        self.runners = {'music.json': {'name': 'Tag Music', 'category': 'Music'},
                        'music_overview.json': {'name': 'Music Overview', 'group': 'Overview',
                                                'category': 'Music', 'summary': 'Where the library stands.'}}

        def fake_get(url, headers=None, timeout=None):
            self.calls.append(url)
            rest = url.split('/api/v1/repos/')[1]
            if '/raw/runners/' in rest:
                return FakeResponse(200, self.runners[rest.split('/raw/runners/')[1].split('?')[0]])
            return self.answers[rest.split('/contents')[0]]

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

    def test_repo_info_reads_category_and_overview(self):
        info = self.client.repo_infos('http://gitea:3000', 'tok', [repo('me/ss_music')])['me/ss_music']
        self.assertEqual({'runners': True, 'category': 'Music', 'categories': ['Music'], 'runner_count': 2,
                          'summary': 'Where the library stands.'}, info)

    def test_cached_until_the_repo_changes(self):
        self.check(repo('me/ss_music'), repo('me/notes'), repo('me/down'))
        self.calls.clear()
        self.check(repo('me/ss_music'), repo('me/notes'), repo('me/down'))
        # Only the failed check is asked again
        self.assertEqual(1, len(self.calls), self.calls)
        self.assertIn('me/down', self.calls[0])
        self.calls.clear()
        self.check(repo('me/ss_music', day=2), repo('me/notes', branch='dev'))
        self.assertEqual(4, len(self.calls))  # ss_music: listing + 2 runners; notes: listing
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


class DefaultTokenTest(unittest.TestCase):
    def setUp(self):
        self.app = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.app, 'data'))
        os.environ['SCRIPT_SERVER_APP_ROOT'] = self.app
        self.addCleanup(os.environ.pop, 'SCRIPT_SERVER_APP_ROOT', None)
        import secrets_store
        import gitea_client
        self.store = importlib.reload(secrets_store)
        self.client = importlib.reload(gitea_client)
        self.store.set_secret('gitea', 'URL', 'http://gitea:3000')
        self.store.set_secret('gitea', 'TOKEN', 'tok-value-1')
        self.store.set_secret('gitea', 'MUSIC', 'tok-value-2')

    def test_newest_until_one_is_chosen(self):
        self.assertIn(self.client.default_gitea_token()[0], ('TOKEN', 'MUSIC'))
        self.client.set_default_token('TOKEN')
        self.assertEqual('TOKEN', self.client.default_gitea_token()[0])
        token, source = self.client.resolve_gitea_token('', self.store.AUTO_SENTINEL)
        self.assertEqual('tok-value-1', token)
        self.assertIn('the default of 2 tokens', source)

    def test_default_token_dropdown_line(self):
        import io
        from contextlib import redirect_stdout
        self.client.set_default_token('MUSIC')
        out = io.StringIO()
        with redirect_stdout(out):
            self.client._cmd_default_token([])
        self.assertTrue(out.getvalue().startswith('MUSIC | last set '))

    def test_unknown_or_reserved_key_refused(self):
        for key in ('NOPE', 'URL'):
            with self.assertRaises(self.client.GiteaApiError):
                self.client.set_default_token(key)

    def test_a_removed_default_falls_back(self):
        self.client.set_default_token('MUSIC')
        self.store.delete_secret('gitea', 'MUSIC')
        self.assertEqual('TOKEN', self.client.default_gitea_token()[0])

    def test_page_data(self):
        repos = [repo('me/ss_music', day=5), repo('me/ss_photo'), repo('me/notes')]
        infos = {'me/ss_music': {'runners': True, 'category': 'Music', 'runner_count': 3},
                 'me/ss_photo': None, 'me/notes': {'runners': False}}
        with open(os.path.join(self.app, 'data', 'gitea_import_state.json'), 'w') as f:
            json.dump({'http://gitea:3000|me|ss_music': {'imported_at': '2026-12-02T00:00:00+00:00',
                                                         'branch': 'main', 'scripts': ['a'], 'runners': ['b']}}, f)
        with mock.patch.object(self.client, 'get_authenticated_user', return_value='me'), \
                mock.patch.object(self.client, 'list_user_repo_details', return_value=repos), \
                mock.patch.object(self.client, 'repo_infos', return_value=infos):
            data = self.client.page_data()
        self.assertIsNone(data['error'])
        self.assertEqual('me', data['user'])
        self.assertEqual({'TOKEN', 'MUSIC'}, {t['key'] for t in data['tokens']})
        self.assertNotIn('tok-value', json.dumps(data))  # never a token value
        self.assertEqual(['me/notes'], data['other'])
        cards = {c['full_name']: c for c in data['repos']}
        self.assertEqual('newer', cards['me/ss_music']['status'])
        self.assertEqual(2, cards['me/ss_music']['installed']['files'])
        self.assertTrue(cards['me/ss_photo']['check_failed'])
        self.assertEqual('new', cards['me/ss_photo']['status'])

    def test_page_data_says_what_is_missing(self):
        self.store.delete_secret('gitea', 'URL')
        self.assertEqual('url', self.client.page_data()['error']['kind'])
        self.store.set_secret('gitea', 'URL', 'http://gitea:3000')
        for key in ('TOKEN', 'MUSIC'):
            self.store.delete_secret('gitea', key)
        error = self.client.page_data()['error']
        self.assertEqual(('token', 'gitea | TOKEN'), (error['kind'], error['entry']))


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
