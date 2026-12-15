# Backup and restore

## Backup

Saves `conf/` and `scripts/` (and `data/` if you choose) into one file under `/app/data/backups`, which you can also download.

- With `backup | PASSWORD` set in Secrets Manager, backups are **encrypted** (🔒). Keep the password somewhere else too: without it a backup can't be opened.
- Every backup gets a **checksum**, so a damaged file is caught before you rely on it.
- The banner shows the backups kept, how old the newest is, and whether it's intact.

Schedule it (the Schedule button) to back up regularly, with an alert if a run fails.

## Restore a Backup

- **Check** reads a backup without changing anything: its checksum, that it opens, and what it holds.
- **Restore** first makes a backup of how things are now, so it can be undone. Then it writes the chosen folders' files from the backup over the current ones. Files not in the backup are left alone.

If `conf/conf.json` was restored, restart the container afterwards: it's only read at start-up.
