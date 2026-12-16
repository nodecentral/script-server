"""The Script Server category (3.4.0): its Overview's tiles and page, the runner layout SCRIPTING.md
asks every category for, and the banners. Everything runs against a temporary /app."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'shared'))
sys.path.insert(0, os.path.join(REPO, 'scripts'))

import script_server_status as status  # noqa: E402
import secrets_store  # noqa: E402

RUNNERS = os.path.join(REPO, 'conf', 'runners')
CATEGORY = 'Script Server'


def load_runner(name):
    with open(os.path.join(RUNNERS, name), encoding='utf-8') as f:
        return json.load(f)


def category_runners():
    result = {}
    for name in sorted(os.listdir(RUNNERS)):
        if name.endswith('.json'):
            config = load_runner(name)
            if config.get('category') == CATEGORY:
                result[name] = config
    return result


class FakeApp(unittest.TestCase):
    """A temporary /app with this repo's runners, and the secrets store pointed into it."""

    def setUp(self):
        self.app = tempfile.mkdtemp()
        for folder in ('conf/runners', 'conf/schedules', 'data', 'logs/processes'):
            os.makedirs(os.path.join(self.app, folder))
        for name in os.listdir(RUNNERS):
            shutil.copy(os.path.join(RUNNERS, name), os.path.join(self.app, 'conf', 'runners', name))
        os.symlink(os.path.join(REPO, 'scripts'), os.path.join(self.app, 'scripts'))
        self._saved = (status.APP, secrets_store.STORE_PATH, secrets_store.DISCOVERED_PATH,
                       secrets_store.KNOWN_INTEGRATIONS_PATH)
        status.APP = self.app
        secrets_store.STORE_PATH = os.path.join(self.app, 'data', 'secrets.json')
        secrets_store.DISCOVERED_PATH = os.path.join(self.app, 'data', 'secrets_discovered.json')
        secrets_store.KNOWN_INTEGRATIONS_PATH = os.path.join(REPO, 'conf', 'secrets_defaults.json')

    def tearDown(self):
        (status.APP, secrets_store.STORE_PATH, secrets_store.DISCOVERED_PATH,
         secrets_store.KNOWN_INTEGRATIONS_PATH) = self._saved
        shutil.rmtree(self.app)

    def write(self, rel, content):
        path = os.path.join(self.app, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return path

    def steps(self, tile):
        return {step.title: step for step in tile.steps}


class SecretsAndNotifications(FakeApp):
    def test_a_secret_a_script_asked_for_is_a_next_step_with_a_link(self):
        secrets_store.register_placeholder('sonarr', 'API_KEY', 'used by Media Scan', 'media_scan.py')
        tile = status.secrets_tile()
        step = next(s for s in tile.steps if 'asked for' in s.title)
        self.assertEqual(status.NEXT, step.state)
        self.assertIn('sonarr | API_KEY', step.detail)
        self.assertEqual('/admin.html#/settings/Secrets%20Manager', step.link)

    def test_set_secrets_are_counted_never_shown(self):
        secrets_store.set_secret('gitea', 'TOKEN', 'very-secret-value')
        tile = status.secrets_tile()
        self.assertEqual(status.DONE, tile.state)
        self.assertNotIn('very-secret-value', json.dumps([s.as_dict() for s in tile.steps]))

    def test_checking_notifications_registers_nothing(self):
        self.assertEqual(status.NEXT, status.notifications_tile().state)
        self.assertFalse(os.path.exists(secrets_store.DISCOVERED_PATH))
        secrets_store.set_secret('prowl', 'TOKEN', 'x')
        self.assertEqual('Prowl set up', status.notifications_tile().steps[0].title)


class Storage(FakeApp):
    def test_no_backup_then_old_then_recent(self):
        self.assertIn('No backup yet', self.steps(status.storage_tile()))
        path = self.write('data/backups/script-server-backup_20260101_000000.tar.gz', 'x')
        old = time.time() - 40 * 86400
        os.utime(path, (old, old))
        step = next(s for s in status.storage_tile().steps if s.title.startswith('Last backup'))
        self.assertEqual(status.NEXT, step.state)
        os.utime(path, None)
        step = next(s for s in status.storage_tile().steps if s.title.startswith('Last backup'))
        self.assertEqual(status.DONE, step.state)

    def test_a_missing_folder_needs_attention(self):
        shutil.rmtree(os.path.join(self.app, 'logs'))
        tile = status.storage_tile()
        self.assertEqual(status.ATTENTION, tile.steps[0].state)
        self.assertIn('logs is missing', tile.steps[0].detail)


class Scripts(FakeApp):
    def test_every_shipped_runner_has_its_files(self):
        broken = [e for e in status.runner_file_check() if not e['ok']]
        self.assertEqual([], broken)

    def test_a_missing_banner_script_is_found(self):
        self.write('conf/runners/broken.json', {'name': 'Broken', 'script_path': 'motd.py',
                                                 'working_directory': '/app/scripts',
                                                 'preload_script': {'script': 'python3 /nowhere/x.py'}})
        tile = status.scripts_tile()
        self.assertEqual(status.ATTENTION, tile.steps[0].state)
        self.assertIn('Broken', tile.steps[0].detail)

    def test_inline_banner_commands_are_not_files(self):
        self.assertIsNone(status._script_file("echo 'run confirm_gate.lua'"))
        self.assertEqual(os.path.join(self.app, 'scripts', 'x.py'),
                         status._script_file('python3 -u /app/scripts/x.py --preload'))

    def test_lua_check_summary_drives_its_step(self):
        self.assertIn('Lua scripts not checked yet', self.steps(status.scripts_tile()))
        self.write('data/script_server/lua_version_check.json',
                   {'checked_at': datetime.now(timezone.utc).isoformat(), 'total': 4, 'ok': 3, 'check': 0, 'fix': 1})
        step = status.scripts_tile().steps[-1]
        self.assertEqual(status.ATTENTION, step.state)
        self.assertIn('1 Lua file to fix', step.title)


class Settings(FakeApp):
    def test_admin_access_and_orphaned_schedule(self):
        self.assertEqual(status.NEXT, status.settings_tile().steps[0].state)
        self.write('conf/conf.json', {'access': {'admin_users': ['*']}})
        self.write('conf/schedules/1_gone.json', {'script_name': 'Gone away', 'enabled': True})
        tile = status.settings_tile()
        self.assertEqual(status.DONE, tile.steps[0].state)
        self.assertEqual(status.ATTENTION, tile.steps[1].state)
        self.assertIn('Gone away', tile.steps[1].detail)


class RunHistory(FakeApp):
    def test_counts_runs_and_failures_from_log_headers(self):
        now = datetime.now(timezone.utc)
        for i, code in enumerate(['0', '1', '0']):
            start = int((now - timedelta(hours=i)).timestamp() * 1000)
            self.write(f'logs/processes/hello_{i}.log',
                       f'id:{i}\nscript:Hello World\nstart_time:{start}\nexit_code:{code}\n'
                       f'{status.OUTPUT_STARTED_MARKER}\noutput\n')
        runs = status.run_history(now)
        self.assertEqual(3, runs['Hello World'][0])
        self.assertEqual(1, runs['Hello World'][1])


class OverviewPage(FakeApp):
    def run_script(self, *args):
        env = dict(os.environ, SCRIPT_SERVER_APP_ROOT=self.app)
        started = time.time()
        result = subprocess.run([sys.executable, *args], capture_output=True, text=True, env=env, timeout=30)
        return result, time.time() - started

    def test_overview_draws_three_tabs_quickly(self):
        result, seconds = self.run_script(os.path.join(REPO, 'scripts', 'script_server_overview.py'))
        self.assertEqual(0, result.returncode, result.stderr)
        for text in ('Next actions', 'What the data tells us', 'data-tab="help"', 'target="_top"'):
            self.assertIn(text, result.stdout)
        self.assertLess(seconds, 5, 'the Overview is its own banner, so it must stay quick')

    def test_motd_and_backup_banner_run(self):
        for script in ('motd.py', os.path.join('preload', 'backup.py')):
            result, _ = self.run_script(os.path.join(REPO, 'scripts', script))
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertTrue(result.stdout.strip())


class CategoryLayout(unittest.TestCase):
    """What SCRIPTING.md asks of every category, checked on this repo's own."""

    def setUp(self):
        self.runners = category_runners()

    def test_overview_is_alone_in_its_group_with_a_guide_and_itself_as_banner(self):
        overview = [c for c in self.runners.values() if c.get('group') == 'Overview']
        self.assertEqual(['Script Server Overview'], [c['name'] for c in overview])
        config = overview[0]
        self.assertEqual('html_iframe', config['output_format'])
        self.assertTrue(os.path.isfile(os.path.join(REPO, 'scripts', config['help'])))
        self.assertIn(config['script_path'], config['preload_script']['script'])
        self.assertFalse(config.get('parameters'))

    def test_guide_pictures_exist(self):
        with open(os.path.join(REPO, 'scripts', 'help', 'script_server_overview.md'), encoding='utf-8') as f:
            guide = f.read()
        for picture in ('script_server_overview/flow.png',):
            self.assertIn(picture, guide)
            self.assertTrue(os.path.isfile(os.path.join(REPO, 'scripts', 'help', picture)))

    def test_tools_groups_match_the_tiles(self):
        tile_groups = {t.group for t in status.collect() if t.group}
        used = {c['group'] for c in self.runners.values() if c.get('group', '').startswith('Tools')}
        self.assertEqual(tile_groups, used)

    def test_help_tab_lists_every_runner_in_its_group(self):
        import script_server_overview
        listed = {(group, name) for group, _, names in script_server_overview.GROUPS for name in names}
        actual = {(c['group'], c['name']) for c in self.runners.values()}
        self.assertEqual(actual, listed)

    def test_read_only_tools_without_fields_are_their_own_banner(self):
        for name in ('secrets_viewer.json', 'secret_ingredients_check.json', 'view_capabilities.json', 'motd.json'):
            config = self.runners[name]
            self.assertIn(config['script_path'], config['preload_script']['script'], name)
        for name, config in self.runners.items():
            if config.get('group', '').startswith('Tools'):
                self.assertIn('preload_script', config, f'{name}: every key script has a banner')


class ShippedVersions(unittest.TestCase):
    def test_file_is_up_to_date(self):
        shallow = subprocess.run(['git', '-C', REPO, 'rev-parse', '--is-shallow-repository'],
                                 capture_output=True, text=True)
        if shallow.returncode or shallow.stdout.strip() != 'false':
            self.skipTest('needs a full git clone')
        result = subprocess.run([sys.executable, os.path.join(REPO, 'tools', 'update_shipped_versions.py'),
                                 '--check'], capture_output=True, text=True)
        self.assertEqual(0, result.returncode, result.stderr)


if __name__ == '__main__':
    unittest.main()
