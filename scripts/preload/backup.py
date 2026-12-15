#!/usr/bin/env python3
# Name: preload/backup.py
# Version: 1.2.0
# Description: Banner for Backup (scripts/backup.sh). Backup writes a file, so it can't run
#              itself as its banner; this shows what it is about to do instead: the newest
#              backups already kept, how old the last one is, whether new ones will be
#              encrypted, and whether the newest still matches its checksum (checked here when
#              it is 500 MB or smaller, so the banner stays quick).
#
#              --restore: the same list, worded for Restore a Backup (1.2.0).
#
# Standalone: python3 preload/backup.py [--restore]

import html
import os
import sys
from datetime import datetime, timezone

# One folder deeper than a main script, so two dirname()s to reach scripts/shared.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import backup_files  # noqa: E402
import script_server_status as status  # noqa: E402

SHOW = 5
CHECK_TEXT = {
    'ok': 'matches its checksum',
    'bad': '<b>does NOT match its checksum: it is damaged</b>. Make a new backup',
    'none': 'has no checksum (made before 3.5.0)',
    'skipped': 'is too big to check here: Restore a Backup checks it',
}


def main(argv=None):
    restore = '--restore' in (sys.argv[1:] if argv is None else argv)
    now = datetime.now(timezone.utc)
    backups = backup_files.list_backups()
    rows = []
    for backup in backups[:SHOW]:
        lock = ' 🔒' if backup.encrypted else ''
        rows.append(f'<tr><td>{html.escape(backup.name)}{lock}</td><td>{status.size_text(backup.size)}</td>'
                    f'<td>{status.age_text(backup.time, now)}</td></tr>')
    total = sum(b.size for b in backups)

    if not backups:
        if restore:
            print('<p><b>No backup yet</b>, so there is nothing to restore. Make one with Backup first.</p>',
                  flush=True)
            return 0
        headline = '<b>No backup yet.</b> Execute makes the first one.'
    else:
        newest = backups[0]
        age = status.age_text(newest.time, now)
        late = ' Time for a new one.' if (now - newest.time).days > status.BACKUP_MAX_AGE_DAYS else ''
        check = CHECK_TEXT[backup_files.verify(newest, backup_files.VERIFY_LIMIT_BYTES)]
        headline = f'<b>Last backup {age}</b>; it {check}.{late}'

    has_password = bool(backup_files.password(register=False))
    encryption = ('New backups are <b>encrypted</b> with "backup | PASSWORD" (keep a copy of it).'
                  if has_password else
                  'New backups are <b>not encrypted</b>: set "backup | PASSWORD" in Secrets Manager '
                  'to encrypt them (worth it when you include data, which holds your secrets).')

    if restore:
        print(f'<p>{headline} <b>Check it</b> lists what a backup holds and tests its password and '
              f'checksum, changing nothing. <b>Restore it</b> puts back the folders you pick, after first '
              f'making a backup of how things are now.</p>', flush=True)
    else:
        print(f'<p>{headline} A new backup saves <b>conf</b> (runners, schedules, settings) and <b>scripts</b>, '
              f'plus <b>data</b> if you tick it below (secrets, saved data: can be large). It is one file in '
              f'/app/data/backups, offered as a download when it finishes. {encryption}</p>', flush=True)
    if rows:
        more = f' Showing the newest {SHOW}.' if len(backups) > SHOW else ''
        tail = '' if restore else ' Restore a Backup puts one back.'
        print(f'<p>{status.plural(len(backups), "backup")} kept, {status.size_text(total)} in all.{more} '
              f'Delete old ones from the NAS folder when they are no longer needed.{tail}</p>'
              '<table><thead><tr><th>File</th><th>Size</th><th>Made</th></tr></thead>'
              f'<tbody>{"".join(rows)}</tbody></table>', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
