"""Import from Gitea 5.4.0: one repo, update all installed, install all. Local git repos stand
in for Gitea (file:// URLs); the Gitea API calls are mocked."""
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'shared'))
sys.path.insert(0, os.path.join(REPO, 'scripts'))


def git(cwd, *args):
    subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *args], cwd=cwd, check=True,
                   capture_output=True)


class ImportFromGiteaTest(unittest.TestCase):
    def setUp(self):
        self.app = tempfile.mkdtemp()
        for folder in ('scripts', 'conf/runners', 'data'):
            os.makedirs(os.path.join(self.app, folder))
        self.gitea = tempfile.mkdtemp()
        os.environ['SCRIPT_SERVER_APP_ROOT'] = self.app
        self.addCleanup(os.environ.pop, 'SCRIPT_SERVER_APP_ROOT', None)
        import import_from_gitea
        self.module = importlib.reload(import_from_gitea)
        self.url = 'file://' + self.gitea

        self.make_repo('me', 'ss_music', {'scripts/music.py': '# Version: 1.0.0\n',
                                          'runners/music.json': '{"_version": "1.0.0"}'})
        self.make_repo('me', 'ss_photo', {'scripts/photo.py': '# Version: 1.0.0\n',
                                          'runners/photo.json': '{"_version": "1.0.0"}'})
        self.make_repo('me', 'notes', {'README.md': 'no runners here'})

        patches = [
            mock.patch.object(self.module, 'resolve_gitea_url', return_value=self.url),
            mock.patch.object(self.module, 'resolve_gitea_token', return_value=('', 'no token')),
            mock.patch.object(self.module, 'list_gitea_tokens', return_value=[]),
            mock.patch('gitea_client.list_user_repo_details', return_value=[
                {'full_name': f'me/{n}', 'default_branch': 'main', 'updated_at': None}
                for n in ('ss_music', 'ss_photo', 'notes')]),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def make_repo(self, owner, name, files):
        work = tempfile.mkdtemp()
        git(work, 'init', '-q', '-b', 'main')
        self.write_files(work, files)
        git(work, 'add', '-A')
        git(work, 'commit', '-q', '-m', 'first')
        bare = os.path.join(self.gitea, owner, name + '.git')
        os.makedirs(os.path.dirname(bare), exist_ok=True)
        git(self.gitea, 'clone', '-q', '--bare', work, bare)
        return work, bare

    @staticmethod
    def write_files(root, files):
        for path, content in files.items():
            full = os.path.join(root, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w') as f:
                f.write(content)

    def push_change(self, name, files):
        bare = os.path.join(self.gitea, 'me', name + '.git')
        work = tempfile.mkdtemp()
        git(work, 'clone', '-q', bare, '.')
        self.write_files(work, files)
        git(work, 'add', '-A')
        git(work, 'commit', '-q', '-m', 'change')
        git(work, 'push', '-q', 'origin', 'main')

    def run_import(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with mock.patch.object(sys, 'argv', ['import_from_gitea.py', *args]), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                self.module.main()
            except SystemExit as e:
                code = e.code or 0
        return code, out.getvalue(), err.getvalue()

    def installed(self, *parts):
        return os.path.exists(os.path.join(self.app, *parts))

    def state(self):
        with open(os.path.join(self.app, 'data', 'gitea_import_state.json')) as f:
            return json.load(f)

    def test_one_repo(self):
        code, out, _err = self.run_import('--repo', 'me/ss_music', '--apply')
        self.assertEqual(0, code)
        self.assertTrue(self.installed('scripts', 'music.py'))
        self.assertTrue(out.strip().splitlines()[-1].startswith('SUMMARY: me/ss_music @'))

    def test_install_all_skips_repos_without_runners(self):
        code, out, _err = self.run_import('--which', 'all', '--apply')
        self.assertEqual(0, code, out)
        self.assertTrue(self.installed('scripts', 'music.py'))
        self.assertTrue(self.installed('conf', 'runners', 'photo.json'))
        self.assertFalse(self.installed('scripts', 'README.md'))
        self.assertEqual(2, len(self.state()))
        self.assertIn('SUMMARY: 2 repo(s) imported, 1 skipped (no runners/ folder)', out)

    def test_install_all_dry_run_writes_nothing(self):
        code, out, _err = self.run_import('--which', 'all')
        self.assertEqual(0, code)
        self.assertFalse(self.installed('scripts', 'music.py'))
        self.assertFalse(os.path.exists(os.path.join(self.app, 'data', 'gitea_import_state.json')))
        self.assertTrue(out.strip().endswith('(dry run)'))

    def test_update_installed_only_touches_imported_repos(self):
        self.run_import('--repo', 'me/ss_music', '--apply')
        self.push_change('ss_music', {'scripts/music.py': '# Version: 1.1.0\n'})
        code, out, _err = self.run_import('--which', 'installed', '--apply')
        self.assertEqual(0, code, out)
        with open(os.path.join(self.app, 'scripts', 'music.py')) as f:
            self.assertIn('1.1.0', f.read())
        self.assertFalse(self.installed('scripts', 'photo.py'))
        self.assertIn('SUMMARY: 1 repo(s) imported', out)

    def test_update_installed_with_nothing_imported(self):
        code, _out, err = self.run_import('--which', 'installed', '--apply')
        self.assertEqual(1, code)
        self.assertIn('Nothing has been imported', err)

    def test_one_failing_repo_does_not_stop_the_rest(self):
        self.run_import('--repo', 'me/ss_music', '--apply')
        self.run_import('--repo', 'me/ss_photo', '--apply')
        state = self.state()
        key = next(k for k in state if k.endswith('|ss_photo'))
        state[key]['branch'] = 'no-such-branch'
        with open(os.path.join(self.app, 'data', 'gitea_import_state.json'), 'w') as f:
            json.dump(state, f)
        self.push_change('ss_music', {'scripts/music.py': '# Version: 2.0.0\n'})
        code, out, _err = self.run_import('--which', 'installed', '--apply')
        self.assertEqual(1, code)
        self.assertIn('1 failed: me/ss_photo', out)
        with open(os.path.join(self.app, 'scripts', 'music.py')) as f:
            self.assertIn('2.0.0', f.read())

    def test_runner_hides_repo_fields_unless_one(self):
        with open(os.path.join(REPO, 'conf', 'runners', 'import_from_gitea.json')) as f:
            runner = json.load(f)
        params = {p['name']: p for p in runner['parameters']}
        self.assertEqual(['one', 'installed', 'all'], params['which']['values'])
        for name in ('repo', 'manual_repo', 'branch'):
            self.assertEqual({'which': 'one'}, params[name]['visible_if'])


if __name__ == '__main__':
    unittest.main()
