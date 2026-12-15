#!/usr/bin/env python3
# Name: form_demo_backup.py
# Version: 1.0.1
# Description: Form demo (Script Server 3.3.0): a pretend Backup / Restore / Clean up form whose
#              fields appear as you choose. It changes nothing: it prints exactly what it was
#              given (PARAM_ variables and command-line arguments), so you can see that a field
#              the form hid is never sent. Run standalone: ./form_demo_backup.py --action backup
import os
import re
import sys

DEBUG = os.environ.get('PARAM_DEBUG', 'false') == 'true'

# (env name, label, secure) in form order
FIELDS = [
    ('ACTION', 'What to do', False),
    ('WHAT', 'What to back up', False),
    ('DEST', 'Where to', False),
    ('FOLDER', 'Folder', False),
    ('DRIVE', 'Drive', False),
    ('EJECT', 'Eject when done', False),
    ('REPO', 'Repository', False),
    ('COMPRESS', 'Compress', False),
    ('LEVEL', 'Compression', False),
    ('SECRETS', 'Include secrets.json', False),
    ('PASSWORD', 'Encryption password', True),
    ('PICK', 'Backup to restore', False),
    ('RESTORE_TO', 'Restore to', False),
    ('TARGET', 'Target folder', False),
    ('OVERWRITE', 'Overwrite files', False),
    ('CONFIRM', 'Typed confirmation', False),
    ('KEEP', 'Keep the newest', False),
    ('PREVIEW', 'Preview only', False),
    ('DEBUG', 'Debug output', False),
]

BOLD_BLUE, GREEN, CYAN, GREY, MAGENTA, RESET = '\033[1;34m', '\033[1;32m', '\033[36m', '\033[90m', '\033[1;35m', '\033[0m'


def own_version():
    with open(os.path.abspath(__file__), encoding='utf-8') as f:
        for line in f:
            match = re.match(r'#\s*Version\s*:\s*(\S+)', line)
            if match:
                return match.group(1)
    return '?'


def say(text=''):
    print(text, flush=True)


def debug(text):
    if DEBUG:
        from datetime import datetime
        say(f'{GREY}{datetime.now():%Y-%m-%d %H:%M:%S} DEBUG {text}{RESET}')


def main():
    say(f'{BOLD_BLUE}Form Demo: Backup {own_version()}{RESET}  {GREY}(changes nothing){RESET}')
    say()
    say(f'{BOLD_BLUE}What the script received{RESET}')

    sent, not_sent = [], []
    for env, label, secure in FIELDS:
        value = os.environ.get('PARAM_' + env)
        if value is None:
            not_sent.append(label)
            continue
        shown = '••••' if (secure and value) else (value if value != '' else '(blank)')
        sent.append(env)
        say(f'  {GREEN}OK{RESET}  {label:<22} {CYAN}PARAM_{env}{RESET}={shown}')

    say()
    say(f'{GREY}Not sent (hidden by your choices, or never filled in):{RESET}')
    say('  ' + (', '.join(not_sent) if not_sent else 'nothing'))

    args = ['••••' if previous == '--password' else a for previous, a in zip([''] + sys.argv[1:], sys.argv[1:])]
    say()
    say(f'{GREY}Command-line arguments:{RESET} {" ".join(args) or "(none)"}')
    debug(f'{len(sent)} fields sent, {len(not_sent)} not sent')

    say()
    action = os.environ.get('PARAM_ACTION', '')
    if action == 'backup':
        where = os.environ.get('PARAM_FOLDER') or os.environ.get('PARAM_DRIVE') or os.environ.get('PARAM_REPO') or '?'
        say(f'{MAGENTA}PLAN{RESET} would back up {os.environ.get("PARAM_WHAT", "?")} to {where}'
            + (' (compressed)' if os.environ.get('PARAM_COMPRESS') == 'true' else ''))
    elif action == 'restore':
        say(f'{MAGENTA}PLAN{RESET} would restore {os.environ.get("PARAM_PICK", "?")}'
            + (' over existing files' if os.environ.get('PARAM_OVERWRITE') == 'true' else ''))
    elif action == 'prune':
        say(f'{MAGENTA}PLAN{RESET} would keep the newest {os.environ.get("PARAM_KEEP", "?")} backups'
            + (' (preview only)' if os.environ.get('PARAM_PREVIEW') == 'true' else ''))
    else:
        say(f'{MAGENTA}PLAN{RESET} no action chosen')
    say(f'{GREEN}Done{RESET} - nothing was changed, this is a demo.')


if __name__ == '__main__':
    main()
