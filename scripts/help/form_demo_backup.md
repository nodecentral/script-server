# Form Demo: Backup

This is a demo. Nothing is backed up, restored or deleted: the script only prints what the form sent it.

## How it works

The form starts with one question, **What do you want to do?**, and grows from your answers:

![How the Backup form grows](form_demo_backup/flow.png)

- **Back up**: what to back up, then where to. Each destination asks only for what it needs (a folder, a drive or a repository).
- **Restore**: pick a backup, where it goes, and whether to overwrite. Overwriting asks you to type `RESTORE` first.
- **Prune**: how many backups to keep, with a preview that deletes nothing.

Fields that don't apply stay hidden, and **hidden fields aren't sent to the script at all**. If you switch from Back up to Restore, whatever you'd filled in for the backup is left out of the run.

When you press **Execute** the form folds up so the output has the screen. **Ran with** shows the choices that were used; tap it to open the form again.

## Secrets

`secrets.json` holds every value in the Secrets Store as plain text. Include it only in a backup that is encrypted, which is why ticking **Include secrets.json** asks for a password.

- The password field is `secure`: it's masked, and hidden from the run's history.
- Keep the password somewhere other than the backup itself, or the backup can't be restored.

Read more about the store in **Settings › Secrets Manager**.

## Restoring

1. Pick the backup. The newest is first.
2. Choose **Where it came from** to put files back in place, or **Somewhere else** to look through them first.
3. Leave **Overwrite** off to restore only files that are missing.

## Glossary

| Word | Means |
|---|---|
| Destination | Where a backup is written: a NAS folder, a USB drive, or a Gitea repository |
| Prune | Delete older backups, keeping the newest few |
| Preview | Show what would happen without changing anything |
