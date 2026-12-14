#!/usr/bin/env python3
# Name: preload/backup.py
# Version: 1.0.0
# Description: Banner for Backup (scripts/backup.sh). Backup writes a file, so it can't run
#              itself as its banner; this shows what it is about to do instead: the newest
#              backups already kept, how old the last one is, and what a new one contains.
#              Read-only and quick (lists one folder).
#
# Standalone: python3 preload/backup.py

import html
import os
import sys
from datetime import datetime, timezone

# One folder deeper than a main script, so two dirname()s to reach scripts/shared.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import script_server_status as status  # noqa: E402

SHOW = 5


def main():
    now = datetime.now(timezone.utc)
    folder = status.app_path('data', 'backups')
    try:
        names = sorted((n for n in os.listdir(folder)
                        if n.startswith('script-server-backup_') and n.endswith('.tar.gz')), reverse=True)
    except OSError:
        names = []

    rows, total = [], 0
    for name in names:
        try:
            stat = os.stat(os.path.join(folder, name))
        except OSError:
            continue
        total += stat.st_size
        if len(rows) < SHOW:
            when = datetime.fromtimestamp(stat.st_mtime, timezone.utc)
            rows.append(f'<tr><td>{html.escape(name)}</td><td>{status.size_text(stat.st_size)}</td>'
                        f'<td>{status.age_text(when, now)}</td></tr>')

    newest = status.newest_backup()
    if newest is None:
        headline = '<b>No backup yet.</b> Execute makes the first one.'
    elif (now - newest['time']).days > status.BACKUP_MAX_AGE_DAYS:
        headline = (f'<b>Last backup {status.age_text(newest["time"], now)}.</b> '
                    'Time for a new one.')
    else:
        headline = f'<b>Last backup {status.age_text(newest["time"], now)}.</b>'

    print(f'<p>{headline} A new backup saves <b>conf</b> (runners, schedules, settings) and <b>scripts</b>, '
          f'plus <b>data</b> if you tick it below (secrets, saved data: can be large). It is one .tar.gz in '
          f'/app/data/backups, offered as a download when it finishes.</p>', flush=True)
    if rows:
        more = f' Showing the newest {SHOW}.' if len(names) > SHOW else ''
        print(f'<p>{status.plural(len(names), "backup")} kept, {status.size_text(total)} in all.{more} '
              'Delete old ones from the NAS folder when they are no longer needed.</p>'
              '<table><thead><tr><th>File</th><th>Size</th><th>Made</th></tr></thead>'
              f'<tbody>{"".join(rows)}</tbody></table>', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
