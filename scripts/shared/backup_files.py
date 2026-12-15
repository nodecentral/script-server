#!/usr/bin/env python3
# Name: shared/backup_files.py
# Version: 1.0.0
# Description: The backups Backup (backup.sh) makes in /app/data/backups, for Backup's banner,
#              Restore a Backup and the Overview: list them, check their checksums, and open
#              an encrypted one. Platform file (tools/PLATFORM_FILES). Standard library and the
#              openssl command (in the image).
#
#              A backup is script-server-backup_<YYYYmmdd_HHMMSS>[-N].tar.gz, or .tar.gz.enc when
#              encrypted with the password in "backup | PASSWORD" (Secrets Manager), and has a
#              .sha256 file beside it written when it was made. Encryption is openssl's
#              AES-256-CBC with PBKDF2, so a backup can be opened on any computer with openssl:
#                  openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in FILE.tar.gz.enc | tar -xz
#
# Command line (for the Restore runner's dropdown):
#   backup_files.py list        newest first, one "<file> | <size>, <age>[, encrypted]" per line

import hashlib
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

APP = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
PREFIX = 'script-server-backup_'
# -N: a second backup in the same second (a restore's safety backup, say)
NAME = re.compile(r'^script-server-backup_(\d{8}_\d{6})(?:-(\d+))?\.tar\.gz(\.enc)?$')
OPENSSL_CIPHER = ['-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-md', 'sha256']
VERIFY_LIMIT_BYTES = 500 * 1024 * 1024   # a banner checks a backup this size or smaller
NO_BACKUPS = '-- no backups yet'


def folder():
    return os.path.join(APP, 'data', 'backups')


class Backup:
    def __init__(self, name):
        self.name = name
        self.path = os.path.join(folder(), name)
        match = NAME.match(name)
        self.encrypted = bool(match.group(3))
        self.order = (match.group(1), int(match.group(2) or 0))
        stat = os.stat(self.path)
        self.size = stat.st_size
        self.time = datetime.fromtimestamp(stat.st_mtime, timezone.utc)

    @property
    def checksum_path(self):
        return self.path + '.sha256'

    def recorded_checksum(self):
        try:
            with open(self.checksum_path, encoding='utf-8') as f:
                return f.read().split()[0].strip().lower()
        except (OSError, IndexError):
            return None


def list_backups():
    """Every backup in the folder, newest first."""
    try:
        names = [n for n in os.listdir(folder()) if NAME.match(n)]
    except OSError:
        return []
    backups = []
    for name in names:
        try:
            backups.append(Backup(name))
        except OSError:
            continue
    return sorted(backups, key=lambda b: b.order, reverse=True)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_checksum(path):
    value = sha256_of(path)
    with open(path + '.sha256', 'w', encoding='utf-8') as f:
        f.write(f'{value}  {os.path.basename(path)}\n')
    return value


def verify(backup, limit=None):
    """'ok', 'bad', 'none' (no checksum recorded: made before 3.5.0) or 'skipped' (over limit)."""
    expected = backup.recorded_checksum()
    if expected is None:
        return 'none'
    if limit is not None and backup.size > limit:
        return 'skipped'
    return 'ok' if sha256_of(backup.path) == expected else 'bad'


def password(purpose='used by Backup to encrypt backups', register=True):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from secrets_store import get_secret
    return get_secret('backup', 'PASSWORD', purpose, register=register)


def open_tar_stream(backup, backup_password=None):
    """(process, stream): a readable stream of the plain .tar.gz. For an encrypted backup the
    stream is openssl's output; the caller must call finish(process) after reading."""
    if not backup.encrypted:
        return None, open(backup.path, 'rb')
    if not backup_password:
        raise ValueError('this backup is encrypted: set "backup | PASSWORD" in Secrets Manager '
                         'to the password it was made with')
    env = dict(os.environ, BACKUP_PASSWORD=backup_password)
    process = subprocess.Popen(['openssl', 'enc', '-d', *OPENSSL_CIPHER, '-in', backup.path,
                                '-pass', 'env:BACKUP_PASSWORD'],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    return process, process.stdout


def finish(process):
    """Waits for openssl; raises ValueError when the password was wrong or the file damaged."""
    if process is None:
        return
    process.stdout.close()
    error = process.stderr.read().decode('utf-8', 'replace')
    if process.wait() != 0:
        if 'bad decrypt' in error or 'wrong final block' in error:
            raise ValueError('wrong password, or the backup is damaged')
        raise ValueError('could not decrypt: ' + error.strip()[:200])


def size_text(size):
    for unit in ('bytes', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            return f'{size:.0f} {unit}' if unit == 'bytes' else f'{size:.1f} {unit}'
        size /= 1024


def age_text(when, now=None):
    seconds = ((now or datetime.now(timezone.utc)) - when).total_seconds()
    if seconds < 3600:
        return f'{max(1, int(seconds // 60))} min ago'
    if seconds < 86400:
        return f'{int(seconds // 3600)} h ago'
    return f'{int(seconds // 86400)} days ago'


def dropdown_line(backup):
    extra = ', encrypted' if backup.encrypted else ''
    # No age here: a dropdown value must not change between opening the form and Execute, or the
    # server rejects the pick. The name already carries the date and time.
    return f'{backup.name} | {size_text(backup.size)}{extra}'


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'list':
        backups = list_backups()
        print('\n'.join(dropdown_line(b) for b in backups) if backups else NO_BACKUPS)
        return 0
    if len(sys.argv) > 1 and sys.argv[1] == 'default':
        backups = list_backups()  # the newest, as a runner's default; always exits 0
        print(dropdown_line(backups[0]) if backups else NO_BACKUPS)
        return 0
    print('Usage: backup_files.py list|default', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
