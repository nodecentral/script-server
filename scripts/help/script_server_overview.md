# Script Server

The **Script Server** category is the platform's own toolbox: it keeps everything the other categories' scripts rely on working. That means the keys they use, the alerts they send, the NAS folders they write to, the packages they install, and the runners themselves.

## What this category does

Every other category (Finance, Health, Photos…) brings its own scripts. This one makes sure they can run. Its runners do four jobs, roughly in this order, and the **Script Server Overview** checks all four each time you open it:

![How the Script Server category fits together](script_server_overview/flow.png)

1. **Set up:** store the keys and addresses scripts need, set up alerts to your phone, and check the NAS folders are connected.
2. **Bring scripts in:** import them from Gitea, with the programs and packages they need.
3. **Check them:** every runner has its files, every Lua script runs on both Lua versions, and every secret a script asks for is set.
4. **Run and keep safe:** run scripts by hand or on a schedule, and back up before big changes.

Solid boxes are in the sidebar under Script Server. Dashed boxes are on the **Settings** page (the cog), which only admins see.

## Getting started

On a new install, work down the Overview's **Next actions**. The usual first steps:

1. **Admin access.** If there's no cog at the top of the sidebar, only the NAS itself is an admin. Add `"access": {"admin_users": ["*"]}` to `conf/conf.json` and restart the container.
2. **Folders.** The Overview's Storage tile should say *conf, scripts, data and logs are all on the NAS*. If not, add the missing bind mounts to the compose file. Anything not mounted is lost when the container is recreated.
3. **Gitea.** In **Settings › Secrets Manager**, set `gitea | URL` and a token, then use **Settings › Import from Gitea** with *Install all* to bring in every repo of scripts at once.
4. **Secrets.** Open each imported script once: a script that needs a secret puts a *not set yet* entry in Secrets Manager. Secrets Manager opens on those; pick each one and type its value, then press **Test** on each product to check its key works.
5. **Alerts.** Set up Pushover, Prowl or email, and send a test from **Send Notification**. When you schedule a script, set *If a run fails* so you hear about it.
6. **A first backup** with **Backup**, after setting `backup | PASSWORD` so it's encrypted.
7. **Services.** Run **Service Health**, then schedule it hourly with Alert on.

Then open the Overview again. Each step it marks **Done** is finished.

## Overview

**Script Server Overview** is the first entry in the category and changes nothing. It is shown as soon as you open it; **Execute** only refreshes it.

- **Status:** one tile per area. Each step is marked:
  - **Done:** set up and current.
  - **Next:** the next step, and you can take it now.
  - **Needs attention:** something that was working isn't (a folder not mounted, a runner missing its file, a full disk).
  - **Not possible yet:** waiting on something else, which it names.
  - **Later:** optional, or not built yet.

  Every step that isn't Done has a link to the runner or Settings tab that fixes it. The **Next actions** list at the top gathers them, the most urgent first.
- **What the data tells us:** the runs of the last 30 days (which scripts, how often, which failed), scripts per category, and the newest backup.
- **Help:** a short version of this guide.

The tiles, and the groups that hold their tools:

| Tile | Its tools |
|---|---|
| Secrets | Tools · Secrets |
| Notifications | Tools · Notifications |
| Storage | Tools · Storage |
| Scripts | Tools · Scripts |
| Dependencies | Tools · Dependencies |
| Settings | the Settings page |

## Tools · Secrets

The keys, tokens and addresses scripts use live in one store, `/app/data/secrets.json`. You change them in **Settings › Secrets Manager**. These runners only look:

- **Secrets Viewer:** which secrets are set, and which a script asked for that have no value yet. Values are never shown. *Shown on opening.*
- **Secret Ingredients Check:** reads every script for the secrets it asks for and compares them with the store. Use it when a script fails over a key. *Shown on opening.*
- **Test a Secret:** tries each stored key against its service (an AI model, a share price, Paperless, Gitea, a test notification or email) and shows what came back. Run it after setting or changing a key. The banner lists what's set; Execute makes the calls. Secrets Viewer's **Test** buttons run the same checks one product at a time.

## Tools · Notifications

- **Send Notification:** sends a test, or any message, to your phone through Pushover or Prowl, or by email. The banner shows which is set up and your Pushover devices. Other scripts send their alerts through the same service, and so do schedules set to alert when a run fails.
- **Send Email:** emails a message, or the last output of any script: a report page is sent as it looks, terminal output as text. Needs `smtp | HOST`, `USERNAME`, `PASSWORD` and `TO` in Secrets Manager.

## Tools · Storage

- **Disk Usage:** the banner checks that the conf, scripts, data and logs folders are connected, and shows the free space. Pick a folder and press Execute for a tree of what uses the space, or its 20 biggest folders. That reads every file, so it can take a while on a big folder.
- **Find Duplicates:** lists files with the same content and the space the extra copies take. Read-only unless you ask it to move the extra copies: it shows what would move first, moves them into a `.duplicates_quarantine` folder only once you confirm, and *Undo the last move* puts them back. Nothing is ever deleted.
- **Backup:** saves conf and scripts (and data if you tick it) as one file in `/app/data/backups`, offered as a download. The banner lists the backups already kept and how old the last one is. Back up before importing a lot or changing settings. With a `backup | PASSWORD` set in Secrets Manager, backups are encrypted (🔒), and each one gets a checksum so a damaged file is caught.
- **Restore a Backup:** check a backup (it lists what's inside and confirms the password and checksum), or put chosen folders back. It makes a safety backup of how things are now first, so a restore can itself be undone.

## Tools · Services

- **Service Health:** checks every service URL in the Secrets Store (and any you type in) still answers, how fast, and how long an https certificate has left. It can also watch the NAS's public IP. The banner re-checks on opening. Schedule it hourly with Alert on: you're told only when something changes.

## Tools · Scripts

- **MOTD:** the container's vital signs (up time, memory, free space, folders) and a check of every runner. Does its script, banner script and guide exist? A missing file means that runner won't open or run. *Shown on opening.*
- **Lua Version Check:** checks every Lua script runs on Lua 5.1 (Script Server 2) and 5.4 (Script Server 3), and which repo it came from. *Shown on opening.* Execute checks again, can list every file, and updates the Overview's Scripts tile.

## Tools · Dependencies

- **View Capabilities:** what's built into the image, what can be installed, and what scripts have installed for themselves. *Shown on opening.*
- To add a package by hand, use **Settings › Install Package**. Most scripts install what they need the first time they run.

## Demo and Form Demos

Examples that change nothing, kept to show what a script can do:

- **Demo:** output styles (colours, progress, a chart, a download, a confirmation step).
- **Form Demos:** the form features: fields that appear as you answer, buttons, sections, and a guide like this one. Each prints exactly what it received.

## Glossary

- **Runner:** the settings file (`conf/runners/<name>.json`) that puts a script in the sidebar with its form.
- **Category, group:** the two levels of the sidebar, for example *Script Server › Tools · Secrets*. A group named **Overview** is always first.
- **Banner:** what shows on a script's page, under the Execute button, as soon as it opens (its *preload*). For a script that only reports, the banner is the result itself.
- **Guide:** the **Guide** button at the top of a script: a longer explanation, in tabs, like this one.
- **Secret:** a key, token or address kept in the Secrets Store, never in a script.
- **Not set yet:** a secret a script asked for that has no value. Pick it in Secrets Manager and type the value.
- **Settings page:** the cog. Admins only: Logs, Scripts, Schedules, Customisation, and runners such as Secrets Manager.
- **Platform file:** a shared file the image keeps up to date on every start, such as `notify_send.py`.

## For script writers

This category follows SCRIPTING.md's rules, so you can copy from it:

- **The Overview:** `scripts/script_server_overview.py` draws the page, and `scripts/shared/script_server_status.py` works out the tiles and steps. One function per tile, each step a state, a title, a detail and a link. Its runner has no fields, so its banner is the script itself.
- **Read-only scripts show their result on opening:** Secrets Viewer, Secret Ingredients Check, MOTD and View Capabilities use their own script as the banner. Lua Version Check adds `--preload` to change nothing and save nothing. Disk Usage adds `--mounts-only` to skip its slow part.
- **Scripts that change things** get a banner that describes what they would do: `scripts/preload/backup.py`.
- **This guide:** `scripts/help/script_server_overview.md`. The picture is drawn from `script_server_overview/flow.html`: change the HTML, then screenshot its `#d` element to `flow.png` at 2× (any browser, or Playwright's `locator('#d').screenshot()`).
