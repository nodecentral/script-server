# Secrets

Keys, tokens and service addresses your scripts use, kept in one place: the Secrets Store.

## How it works

A script asks the store for what it needs, for example `paperless | TOKEN`. If it isn't set yet, the script's request adds it to the store as **Needs a value**, with a note of which script asked and why.

So you never have to guess names: open **Settings › Secrets Manager**, tap the entry that needs a value, type it, and save.

- A **product** is the service (`gitea`, `paperless`, `pushover`). A **key** is one value within it (`URL`, `TOKEN`, `API_KEY`).
- One product per real service: don't group several providers under one name.
- Service addresses use the NAS's IP and published port (`http://10.0.0.41:8777`), never a container name.

## Setting a value

On the Secrets page:

1. **Needs a value** shows what scripts are waiting for.
2. Tap a key, type the value, and **Save**. A note is optional.
3. **Test** (on products that have a test) tries the key against the real service and shows what came back.

To add something no script has asked for yet, open **Add a secret no script has asked for** at the bottom.

## Viewing

**Secrets Viewer** lists every product and key, when each was set and how long it is. It never shows a value, not even part of one.

**Test a Secret** tries one secret, or all that are set, against its service: a reply from an AI model, a share price, your Paperless library, a test notification.

**Secret Ingredients Check** reads every script for the secrets it asks for and lists any that aren't set, and any set secret no script uses. It reads the code a line at a time, so a name built at run time can be missed.

## Safety

- Values are stored as plain text in `/app/data/secrets.json`, readable only by the container's user. This is the same protection as a Docker environment variable, not an encrypted vault.
- The page never shows a value back: only a character count.
- On the classic form, the Value field isn't masked, so a value typed there appears in that run's history. The Secrets page doesn't create a run, so nothing is kept in history.
