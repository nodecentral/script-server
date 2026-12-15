"""Backup 1.4.0 (encryption, checksums) and Restore a Backup, in a temporary /app."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SCRIPTS = os.path.join(REPO, 'scripts')


@unittest.skipUnless(shutil.which('openssl') and shutil.which('tar'), 'needs openssl and tar')
class BackupRestoreTest(unittest.TestCase):
    def setUp(self):
        self.app = tempfile.mkdtemp()
        for folder in ('conf/runners', 'scripts/shared', 'data'):
            os.makedirs(os.path.join(self.app, folder))
        self.write('conf/runners/a.json', '{"name": "A"}')
        self.write('scripts/a.py', 'print("v1")')
        self.write('data/note.txt', 'kept')
        self.env = dict(os.environ, SCRIPT_SERVER_APP_ROOT=self.app)
        for key in [k for k in self.env if k.startswith('PARAM_')]:
            del self.env[key]

    def write(self, relative, content):
        with open(os.path.join(self.app, relative), 'w') as f:
            f.write(content)

    def read(self, relative):
        with open(os.path.join(self.app, relative)) as f:
            return f.read()

    def set_password(self, value):
        with open(os.path.join(self.app, 'data', 'secrets.json'), 'w') as f:
            json.dump({'backup': {'PASSWORD': {'value': value, 'updated_at': 'now'}}}, f)

    def backup(self, *args):
        result = subprocess.run(['bash', os.path.join(SCRIPTS, 'backup.sh'), *args], env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(0, result.returncode, result.stderr + result.stdout)
        return result.stdout, result.stdout.strip().splitlines()[-1]

    def restore(self, *args):
        result = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'restore_backup.py'), *args],
                                env=self.env, capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr

    def test_plain_backup_has_checksum_and_restores(self):
        out, path = self.backup()
        self.assertTrue(path.endswith('.tar.gz'))
        self.assertTrue(os.path.exists(path + '.sha256'))
        self.write('scripts/a.py', 'print("v2")')
        name = os.path.basename(path)
        code, out = self.restore('--backup', name)
        self.assertEqual(0, code, out)
        self.assertIn('checksum matches', out)
        self.assertEqual('print("v2")', self.read('scripts/a.py'))   # check changes nothing
        code, out = self.restore('--backup', name, '--action', 'restore', '--folders', 'scripts')
        self.assertIn('Preview only', out)
        self.assertEqual('print("v2")', self.read('scripts/a.py'))
        code, out = self.restore('--backup', name, '--action', 'restore', '--folders', 'scripts',
                                 '--confirm', 'true')
        self.assertEqual(0, code, out)
        self.assertEqual('print("v1")', self.read('scripts/a.py'))
        self.assertIn('Safety backup', out)
        backups = [n for n in os.listdir(os.path.join(self.app, 'data', 'backups')) if not n.endswith('.sha256')]
        self.assertEqual(2, len(backups))

    def test_encrypted_with_password(self):
        self.set_password('correct horse')
        out, path = self.backup('--include-data')
        self.assertTrue(path.endswith('.tar.gz.enc'))
        with open(path, 'rb') as f:
            self.assertTrue(f.read(8).startswith(b'Salted__'))
        code, out = self.restore('--backup', os.path.basename(path))
        self.assertEqual(0, code, out)
        self.assertIn('It opens with the password', out)
        self.assertIn('data', out)

    def test_wrong_password_is_reported(self):
        self.set_password('correct horse')
        _out, path = self.backup()
        self.set_password('wrong')
        code, out = self.restore('--backup', os.path.basename(path))
        self.assertEqual(1, code)
        self.assertIn('wrong password', out)

    def test_damaged_backup_fails_its_checksum(self):
        _out, path = self.backup()
        with open(path, 'ab') as f:
            f.write(b'x')
        code, out = self.restore('--backup', os.path.basename(path))
        self.assertEqual(1, code)
        self.assertIn('does NOT match', out)

    def test_encrypt_yes_without_password_fails(self):
        result = subprocess.run(['bash', os.path.join(SCRIPTS, 'backup.sh'), '--encrypt', 'yes'],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(1, result.returncode)
        self.assertIn('backup | PASSWORD', result.stderr)

    def test_plain_data_backup_warns(self):
        out, _path = self.backup('--include-data', '--encrypt', 'no')
        self.assertIn('WARN Not encrypted', out)

    def test_banner_and_dropdown(self):
        self.set_password('pw')
        self.backup()
        banner = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'preload', 'backup.py')],
                                env=self.env, capture_output=True, text=True).stdout
        self.assertIn('matches its checksum', banner)
        self.assertIn('encrypted', banner)
        listing = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'shared', 'backup_files.py'), 'list'],
                                 env=self.env, capture_output=True, text=True).stdout
        self.assertIn('.tar.gz.enc |', listing)
        self.assertIn('encrypted', listing)


if __name__ == '__main__':
    unittest.main()
