# Import from Gitea

Brings scripts from your Gitea repos into Script Server, and keeps them up to date.

## How it works

Each Script Server repo has a `scripts/` folder and a `runners/` folder. An import copies them in: `scripts/` into `/app/scripts`, `runners/` into `/app/conf/runners`.

- A file the repo imported before and no longer has is **removed**. Nothing else is touched.
- Shared files that ship with Script Server itself (its platform files) are never replaced or removed by an import.
- A file another imported repo still ships is **kept** when one repo drops it.

Only repos with a top-level `runners/` folder count as Script Server repos. The rest are hidden, and listed at the bottom of the page.

## The page

Each tile is one repo, with its category's icon and name:

- **Not installed**: tap **Install**.
- **Update available**: Gitea has changes since it was installed; tap **Update**.
- **Up to date**: **Re-install** copies it again anyway.
- **Preview** lists every file with its installed and Gitea version, and writes nothing.

**Update all installed** refreshes every repo you installed, each from its own branch. **Install all** installs every Script Server repo the token can see.

Each run is in **Logs**, like any script run; **Open log** goes straight to it.

## Token and address

Nothing is typed on this page. The Gitea address and token come from the Secrets Store:

- `gitea | URL`, for example `http://10.0.0.41:3011` (the NAS address and port, not a container name).
- `gitea | TOKEN`, a Gitea access token (Gitea › Settings › Applications › Generate New Token, with read access to repositories).

If one is missing, the page says which and links to Secrets Manager.

With **more than one token** stored, the page shows them as buttons: tap one to make it the default (starred). Installs, the Repo list and the update buttons all use the default.

## The form

**Use the form instead** opens the classic form, for the rare cases the tiles don't cover:

- a repo the Repo list can't show, typed as `owner/repo`;
- a branch other than the repo's default;
- a one-off token that isn't stored.

## Updating from a script

After an install, every script from that repo has a cloud button in its header. It updates the whole repo in one tap.
