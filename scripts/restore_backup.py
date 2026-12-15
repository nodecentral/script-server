#!/usr/bin/env python3
# Name: restore_backup.py
# Version: 1.0.1
# Description: Restore a Backup - checks a backup made by Backup, or puts it back.
#              Check (read-only): the checksum, that it opens (with the password if it is
#              encrypted), and what it holds, folder by folder.
#              Restore: first makes a backup of what is there now (so a restore can itself be
#              undone), then writes the chosen folders' files from the backup over the current
#              ones. Files that aren't in the backup are left alone; nothing is deleted.
#              conf/conf.json is only read when the container starts, so restart it if that
#              file changed.
#              Run standalone or from Script-Server:
#                  python3 restore_backup.py --backup script-server-backup_20261214_101500.tar.gz
#                  python3 restore_backup.py --backup NAME --action restore --folders conf,scripts --confirm true

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
import backup_files  # noqa: E402

OK = '\033[1;32m'
WARN = '\033[1;35m'
ERR = '\033[1;31m'
HEAD = '\033[1;34m'
DIM = '\033[90m'
RESET = '\033[0m'
FOLDERS = ('conf', 'scripts', 'data')


def say(text=''):
    print(text, flush=True)


def env(name, default=''):
    return os.environ.get('PARAM_' + name.upper(), default)


def find_backup(selection):
    name = (selection or '').split(' | ')[0].strip()
    if not name or name.startswith('--'):
        raise ValueError('pick a backup')
    for backup in backup_files.list_backups():
        if backup.name == name:
            return backup
    raise ValueError(f'{name} is not in {backup_files.folder()}')


def is_safe(member):
    """True when the member stays inside the target folder (no absolute path, no .., no link
    pointing outside), so a damaged or crafted backup can't write elsewhere."""
    if member.name.startswith('/') or '..' in member.name.split('/'):
        return False
    if member.issym() or member.islnk():
        return False   # scripts and conf have no links worth restoring; skip them all
    return member.isfile() or member.isdir()


def read_contents(backup, password):
    """{top folder: (files, bytes)} - reads the whole archive, which also proves it opens."""
    process, stream = backup_files.open_tar_stream(backup, password)
    counts = {}
    try:
        with tarfile.open(fileobj=stream, mode='r|gz') as tar:
            for member in tar:
                if member.isfile():
                    top = member.name.split('/', 1)[0]
                    files, size = counts.get(top, (0, 0))
                    counts[top] = (files + 1, size + member.size)
    except tarfile.TarError as e:
        raise ValueError(f'the archive is damaged: {e}')
    finally:
        if process is None:
            stream.close()
        backup_files.finish(process)
    return counts


def extract(backup, password, folders, target):
    process, stream = backup_files.open_tar_stream(backup, password)
    try:
        with tarfile.open(fileobj=stream, mode='r|gz') as tar:
            for member in tar:
                top = member.name.split('/', 1)[0]
                if top not in folders:
                    continue
                if not is_safe(member):
                    continue
                tar.extract(member, target, set_attrs=False)
    except tarfile.TarError as e:
        raise ValueError(f'the archive is damaged: {e}')
    finally:
        if process is None:
            stream.close()
        backup_files.finish(process)


def copy_over(staging, folders, app):
    written = 0
    for folder in folders:
        source_root = os.path.join(staging, folder)
        if not os.path.isdir(source_root):
            continue
        for dirpath, _dirs, files in os.walk(source_root):
            relative = os.path.relpath(dirpath, staging)
            os.makedirs(os.path.join(app, relative), exist_ok=True)
            for name in files:
                source = os.path.join(dirpath, name)
                target = os.path.join(app, relative, name)
                if os.path.islink(source):
                    continue
                shutil.copy2(source, target)
                written += 1
    return written


def check(backup, password):
    say(f'{HEAD}Checking {backup.name}{RESET} ({backup_files.size_text(backup.size)}'
        f'{", encrypted" if backup.encrypted else ""})')
    verdict = backup_files.verify(backup)
    if verdict == 'ok':
        say(f'{OK}OK{RESET}    The checksum matches: the file is as it was made.')
    elif verdict == 'bad':
        say(f'{ERR}ERROR{RESET} The checksum does NOT match: the file has changed or is damaged.')
        return False
    else:
        say(f'{DIM}No checksum was recorded (made before Script Server 3.5.0).{RESET}')
    contents = read_contents(backup, password)
    say(f'{OK}OK{RESET}    It opens' + (' with the password in "backup | PASSWORD".' if backup.encrypted else '.'))
    say()
    say(f'{HEAD}What it holds{RESET}')
    if not contents:
        say(f'{WARN}WARN{RESET}  no files at all: this backup is empty, so restoring it would change nothing.')
    for folder in sorted(contents):
        files, size = contents[folder]
        say(f'  {folder:<10} {files:>6} files  {backup_files.size_text(size)}')
    return True


def main():
    parser = argparse.ArgumentParser(description='Check or restore a Script Server backup.')
    parser.add_argument('--backup', default=env('backup'))
    parser.add_argument('--action', default=env('action', 'check'), choices=['check', 'restore'])
    parser.add_argument('--folders', default=env('folders', 'conf,scripts'))
    parser.add_argument('--confirm', default=env('confirm', 'false'))
    args = parser.parse_args()

    try:
        backup = find_backup(args.backup)
        password = backup_files.password('used by Restore a Backup to open encrypted backups',
                                         register=backup.encrypted) if backup.encrypted else None
        if not check(backup, password):
            return 1
        if args.action == 'check':
            return 0

        folders = [f.strip() for f in args.folders.split(',') if f.strip() in FOLDERS]
        if not folders:
            raise ValueError('pick at least one folder to restore')
        say()
        if args.confirm != 'true':
            say(f'{WARN}WARN{RESET}  Preview only: tick "Yes, restore" to write {", ".join(folders)} back.')
            return 0

        say(f'{HEAD}Restoring {", ".join(folders)}{RESET}')
        say('Backing up what is there now first, so this can be undone...')
        backup_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backup.sh')
        include = ['--include-data'] if 'data' in folders else []
        result = subprocess.run(['bash', backup_script, *include], capture_output=True, text=True)
        if result.returncode != 0:
            raise ValueError('the safety backup failed, so nothing was restored: '
                             + (result.stderr or result.stdout).strip()[-300:])
        safety = result.stdout.strip().splitlines()[-1]
        say(f'{OK}OK{RESET}    Safety backup: {os.path.basename(safety)}')

        app = backup_files.APP
        with tempfile.TemporaryDirectory(dir=os.path.join(app, 'data')) as staging:
            extract(backup, password, folders, staging)
            written = copy_over(staging, folders, app)
        say(f'{OK}OK{RESET}    Restored {written} files.')
        say(f'{DIM}Refresh the page to see restored runners. If conf/conf.json changed, restart the container.{RESET}')
        return 0
    except ValueError as e:
        say(f'{ERR}ERROR{RESET} {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
