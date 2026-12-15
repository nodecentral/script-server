#!/usr/bin/env python3
# Name: find_duplicates.py
# Version: 1.0.1
# Description: Finds files with exactly the same content under a folder (same size, then the same
#              SHA-256), and lists each set with the space the extra copies take. Read-only unless
#              asked: --action move puts every copy but one into <folder>/.duplicates_quarantine/
#              <time>/ (same relative path), keeping the copy chosen by --keep. Without --confirm
#              true it only shows what would move. Every move is written to a journal first, each
#              moved file is checked (size, gone from its old place), and --action undo moves the
#              last run's files back. Nothing is ever deleted: empty the quarantine folder yourself
#              once you're happy. --banner (the runner's banner) lists the moves that can be undone.
#              Run standalone: ./find_duplicates.py --folder /app/data [--min-size-mb 1]
#              [--action report|move|undo] [--keep shortest|oldest|newest] [--confirm true]

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone

DEBUG = os.environ.get('DEBUG', 'false').lower() == 'true'
APP = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
QUARANTINE = '.duplicates_quarantine'
JOURNAL = os.path.join(APP, 'data', 'script_server', 'find_duplicates.json')
SKIP_DIRS = {QUARANTINE, '@Recycle', '@Recently-Snapshot', '.@__thumb', '.deps', '__pycache__', '.git',
             '#recycle', '.Trash-1000', 'lost+found'}
HEAD_BYTES = 64 * 1024
SHOW_SETS = 50

BOLD_BLUE, GREEN, RED, MAGENTA, CYAN, GREY, RESET = (
    '\033[1;34m', '\033[1;32m', '\033[1;31m', '\033[1;35m', '\033[36m', '\033[90m', '\033[0m')


def say(text=''):
    print(text, flush=True)


def debug(message):
    if DEBUG:
        say(f'[{datetime.now():%Y-%m-%d %H:%M:%S}] DEBUG: {message}')


def size_text(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024:
            return f'{n:.0f} {unit}' if unit == 'B' else f'{n:.1f} {unit}'
        n /= 1024
    return f'{n:.1f} TB'


# ---------------------------------------------------------------------------------------------
# Finding

def walk(folder, min_size, problems):
    """{size: [paths]} for regular files of at least min_size bytes. Unreadable folders are listed
    in problems, never treated as empty."""
    by_size = {}

    def on_error(error):
        problems.append(f'{error.filename}: {error.strerror}')

    for root, dirs, files in os.walk(folder, onerror=on_error):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = os.path.join(root, name)
            try:
                if os.path.islink(path):
                    continue
                size = os.path.getsize(path)
            except OSError as e:
                problems.append(f'{path}: {e.strerror}')
                continue
            if size >= min_size:
                by_size.setdefault(size, []).append(path)
    return by_size


def digest(path, limit=None):
    h = hashlib.sha256()
    read = 0
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(1024 * 1024 if limit is None else min(1024 * 1024, limit - read))
            if not chunk:
                break
            h.update(chunk)
            read += len(chunk)
            if limit is not None and read >= limit:
                break
    return h.hexdigest()


def group_by(paths, key, problems):
    groups = {}
    for path in paths:
        try:
            groups.setdefault(key(path), []).append(path)
        except OSError as e:
            problems.append(f'{path}: {e.strerror}')
    return [g for g in groups.values() if len(g) > 1]


def find_sets(folder, min_size, problems):
    """Lists of paths with identical content: size first, then the first 64 KB, then everything."""
    sets = []
    for size, paths in walk(folder, min_size, problems).items():
        if len(paths) < 2:
            continue
        for same_head in group_by(paths, lambda p: digest(p, HEAD_BYTES), problems):
            if size <= HEAD_BYTES:
                sets.append(sorted(same_head))
                continue
            sets.extend(sorted(g) for g in group_by(same_head, digest, problems))
    sets.sort(key=lambda s: os.path.getsize(s[0]) * (len(s) - 1), reverse=True)
    return sets


def keeper(paths, keep):
    if keep == 'oldest':
        return min(paths, key=lambda p: (os.path.getmtime(p), len(p), p))
    if keep == 'newest':
        return max(paths, key=lambda p: (os.path.getmtime(p), -len(p), p))
    return min(paths, key=lambda p: (len(p), p))


# ---------------------------------------------------------------------------------------------
# Journal

def load_journal():
    try:
        with open(JOURNAL, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_journal(runs):
    os.makedirs(os.path.dirname(JOURNAL), exist_ok=True)
    tmp = JOURNAL + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(runs[-20:], f, indent=2)
    os.replace(tmp, JOURNAL)


# ---------------------------------------------------------------------------------------------
# Actions

def report(sets, folder, keep):
    wasted = sum(os.path.getsize(s[0]) * (len(s) - 1) for s in sets)
    say(f'{BOLD_BLUE}== Duplicates under {folder} =={RESET}')
    if not sets:
        say('  No duplicates found.')
        return
    say(f'  {len(sets)} {"set" if len(sets) == 1 else "sets"} of identical files; the extra copies take {CYAN}{size_text(wasted)}{RESET}.')
    say(f'  {GREY}KEEP marks the copy "Keep" picks ({keep}); the others would move.{RESET}')
    for number, paths in enumerate(sets[:SHOW_SETS], 1):
        size = os.path.getsize(paths[0])
        kept = keeper(paths, keep)
        say()
        say(f'  {number}. {len(paths)} copies of {size_text(size)}')
        for path in paths:
            label = f'{GREEN}KEEP{RESET}' if path == kept else f'{GREY}copy{RESET}'
            say(f'     {label} {os.path.relpath(path, folder)}')
    if len(sets) > SHOW_SETS:
        say()
        say(f'  ... and {len(sets) - SHOW_SETS} smaller sets.')


def move(sets, folder, keep, confirm):
    plan = []
    for paths in sets:
        kept = keeper(paths, keep)
        plan.extend(p for p in paths if p != kept)
    total = sum(os.path.getsize(p) for p in plan)
    if not plan:
        say('Nothing to move.')
        return 0
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    target_root = os.path.join(folder, QUARANTINE, stamp)
    if not confirm:
        say()
        say(f'{MAGENTA}PREVIEW{RESET} {len(plan)} files ({size_text(total)}) would move to {CYAN}{target_root}{RESET}.')
        say('Nothing was moved. Set "I have checked the list" to Yes and Execute again to move them.')
        return 0

    run = {'time': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'folder': folder,
           'quarantine': target_root, 'moves': [], 'undone': False}
    runs = load_journal()
    runs.append(run)
    failed = 0
    say()
    say(f'{BOLD_BLUE}== Moving {len(plan)} files to {target_root} =={RESET}')
    for path in plan:
        destination = os.path.join(target_root, os.path.relpath(path, folder))
        size = os.path.getsize(path)
        run['moves'].append({'from': path, 'to': destination, 'size': size})
        save_journal(runs)  # written before the move, so a crash mid-way can still be undone
        try:
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.move(path, destination)
            if os.path.exists(path) or os.path.getsize(destination) != size:
                raise OSError('the move could not be confirmed')
            debug(f'moved {path}')
        except OSError as e:
            failed += 1
            run['moves'][-1]['error'] = str(e)
            say(f'  {RED}ERROR{RESET} {os.path.relpath(path, folder)}: {e}')
    save_journal(runs)
    moved = len(plan) - failed
    say(f'  {GREEN}OK{RESET} {moved} moved and checked' + (f', {RED}{failed} failed{RESET}' if failed else '') + '.')
    say(f'  Undo puts them back. Nothing was deleted: empty {target_root} yourself when you are happy.')
    return 1 if failed else 0


def undo():
    runs = load_journal()
    run = next((r for r in reversed(runs) if not r.get('undone')), None)
    if run is None:
        say('Nothing to undo.')
        return 0
    say(f'{BOLD_BLUE}== Putting back the move of {run["time"]} =={RESET}')
    failed = 0
    for entry in run['moves']:
        if entry.get('error') and not os.path.exists(entry['to']):
            continue
        if not os.path.exists(entry['to']):
            if os.path.exists(entry['from']):
                continue  # never moved (the run stopped before it)
            say(f'  {RED}ERROR{RESET} {entry["to"]} is gone, can\'t put back {entry["from"]}')
            failed += 1
            continue
        if os.path.exists(entry['from']):
            say(f'  {RED}ERROR{RESET} {entry["from"]} exists again; left the copy in quarantine')
            failed += 1
            continue
        try:
            os.makedirs(os.path.dirname(entry['from']), exist_ok=True)
            shutil.move(entry['to'], entry['from'])
        except OSError as e:
            say(f'  {RED}ERROR{RESET} {entry["from"]}: {e}')
            failed += 1
    if not failed:
        run['undone'] = True
        try:
            shutil.rmtree(run['quarantine'])  # only empty folders are left in it now
        except OSError:
            pass
    save_journal(runs)
    say(f'  {GREEN}OK{RESET} put back.' if not failed else f'  {failed} files could not be put back; run Undo again after fixing.')
    return 1 if failed else 0


def banner():
    runs = [r for r in load_journal() if not r.get('undone')]
    say('Lists files with the same content. Read-only unless you pick "Move extra copies" and confirm;')
    say('nothing is ever deleted.')
    if runs:
        last = runs[-1]
        moved = [m for m in last['moves'] if not m.get('error')]
        say()
        say(f'Last move: {len(moved)} files ({size_text(sum(m["size"] for m in moved))}) on {last["time"][:16].replace("T", " ")}'
            f' into {CYAN}{last["quarantine"]}{RESET}. "Undo the last move" puts them back.')
    return 0


def parse_args(argv=None):
    env = os.environ.get
    parser = argparse.ArgumentParser(description='Find files with the same content.')
    parser.add_argument('--folder', default=env('PARAM_FOLDER', os.path.join(APP, 'data')))
    parser.add_argument('--min-size-mb', default=env('PARAM_MIN_SIZE_MB', '1'))
    parser.add_argument('--action', default=env('PARAM_ACTION', 'report'), choices=['report', 'move', 'undo'])
    parser.add_argument('--keep', default=env('PARAM_KEEP', 'shortest'), choices=['shortest', 'oldest', 'newest'])
    parser.add_argument('--confirm', default=env('PARAM_CONFIRM', 'false'))
    parser.add_argument('--banner', action='store_true')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.banner:
        return banner()
    if args.action == 'undo':
        return undo()
    folder = os.path.realpath(args.folder.strip())
    if not os.path.isdir(folder):
        say(f'{RED}ERROR{RESET} {folder} is not a folder.')
        return 1
    try:
        entries = os.listdir(folder)
    except OSError as e:
        say(f'{RED}ERROR{RESET} can\'t read {folder}: {e.strerror}. Is the share mounted and readable?')
        return 1
    if not entries:
        say(f'{MAGENTA}WARN{RESET} {folder} is empty. Is the share mounted?')
        return 1
    try:
        min_size = int(float(args.min_size_mb) * 1024 * 1024)
    except ValueError:
        min_size = 1024 * 1024
    problems = []
    sets = find_sets(folder, max(min_size, 1), problems)
    report(sets, folder, args.keep)
    if problems:
        say()
        say(f'{MAGENTA}WARN{RESET} {len(problems)} files or folders could not be read and were left out:')
        for problem in problems[:10]:
            say(f'  {problem}')
    if args.action == 'move':
        if problems:
            say(f'{RED}ERROR{RESET} not moving anything while part of the folder can\'t be read.')
            return 1
        return move(sets, folder, args.keep, args.confirm.lower() in ('true', 'yes'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
