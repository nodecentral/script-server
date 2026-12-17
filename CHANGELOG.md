# What's new

This is the nodecentral fork of [Script-Server](https://github.com/bugy/script-server) by bugy,
running on the home NAS. The version number is the one in `version.txt`, shown at the bottom of
the sidebar. Newest first.

## 3.7.0 — 2026-12-17

Fixes from looking at forms on the iPad:

- **Uploading a file looks like it should.** The field's name sits above it, with a
  **Choose file** button and the chosen file's name, or "No file chosen", next to it, and an ×
  to remove it. Before, the name was drawn over a small icon and nothing showed until a file was
  picked.
- **Fields use their full width.** A text box or dropdown set wide on the form is now wide
  itself, so long choices and example text aren't cut off.
- **No red "required" on arrival.** A required field shows a * by its name, and says
  "required" only once you've left it empty or pressed Execute.
- **The banner's grey panel fits the banner.** A one-line banner no longer sits in a tall,
  empty panel before anything has run.
- **A note under a row of buttons** has a little space now, instead of touching them.
- **The (i) next to a field sits right after its name**, and its note opens beneath it. On a
  wide field it used to be at the far edge of the form.
- **Clear form.** A button next to Execute puts the form back to how it opens: defaults back,
  dropdowns filled in again, the last run's output kept. A runner can also ask for this to happen
  by itself after each run (`clear_after_execute`), for forms where you pick items, act on them,
  and they leave the list.
- **Ticking several boxes quickly is quick.** A form whose other fields depend on a multi-choice
  list no longer works through every tick in turn: changes still waiting are skipped when a newer
  one has come in. Six quick ticks that took 12 seconds to settle now take about 2.
- **Fixed:** on a Settings tab, the open guide was drawn underneath the form's (i) buttons and
  its Execute bar.
- Updated scripting guide (SCRIPTING.md 2.37.0): the banner sits under Execute; check a form on
  the real page before calling it done; keep list labels short; sections only where a title
  helps; how a banner can list a script's last runs, each linked to its output. And 2.38.0:
  what multiselect ticks cost, caching by a fingerprint of the data, and `clear_after_execute`.

## 3.6.0 — 2026-12-15

(3.5.1 was never built; its changes are included here.)

- **Import from Gitea is a page of tiles.** Each Script Server repo has its own tile, with its
  category's icon, a one-line description, how many scripts it has and whether it's installed,
  up to date or has newer changes. Tap **Install** or **Update**, or **Preview** to see what
  would change first. Filters show what has updates, what's installed and what isn't, and
  *Update all installed* / *Install all* are one tap each. Repos that aren't Script Server repos
  are left out (a repo counts when it has a `runners/` folder).
- **No token question.** The Gitea token in Secrets Manager is used automatically. If you've
  stored more than one, the page shows them and you tap one to make it the default (★). The
  old form is still there, with its rarely used fields folded under Advanced.
- **Secrets Manager is a page of cards.** One card per product, opening on what still needs a
  value. Tap a key, type the value, Save. **Test** tries the key right there; Delete removes
  one. A secret no script asks for can still be added at the bottom.
- **Install Package is a page of tiles** too: what can be installed, what's installed, and
  what's already in the image, with search and an Install button on each.
- **Ready scripts open folded.** When a script's settings are all filled in already, its page
  opens on one line, "Ready to run with" and the values, plus Execute, so the banner and the
  output have the screen (on a phone above all). Tap **Change** to open the form. A script that
  needs an answer opens with the form showing, and the form opens by itself if a setting stops
  being valid. On a phone the line stays on one row.
- **Shorter pages, a guide for the detail.** Every runner now opens with one line on what it
  does; the explanations moved into its **Guide**, which most Tools and every Settings tab now
  have.
- **Fixed: the Gitea cloud button failed** with "No repo selected" on every script. Since
  3.5.1 the Repo fields only show for *One repo*, and the button's saved settings predate that
  choice, so the repo was dropped. A setting a saved update or schedule doesn't mention now
  counts as its default.
- Messages that ask for a secret now say to tap it under **Needs a value** in Secrets Manager.
- Updated scripting guide (SCRIPTING.md 2.36.0): keep a runner's own text short and put the
  detail in its guide.

## 3.5.0 — 2026-12-15

- **Hear when a scheduled run fails.** A schedule now has an "If a run fails" setting: pick
  Pushover, Prowl, email or all, and you're sent the script's name and how it failed. The
  Schedules page shows which schedules alert, and the Overview suggests turning it on.
- **Email.** Notifications can now go by email too (set `smtp` in Secrets Manager). The new
  **Send Email** sends a message, or the last output of any script: a report page arrives as it
  looks on screen. Scripts can send their own formatted reports with attachments.
- **The last run, one tap away.** Next to the Gitea cloud at the top of a script there's a new
  icon that opens its last run's output in History. It turns red when that run failed.
- **Import from Gitea: all at once.** Choose *Update all installed* to refresh every repo you
  already imported, or *Install all* for every repo the token can see. One repo failing doesn't
  stop the rest, and the summary lists what happened to each.
- **Secrets Manager is easier.** It opens on the secrets that still need a value, with a switch
  for those already set, all, or a new entry, and only shows the fields your choice needs.
  Secrets Viewer, above the form, has a **Test** button for each product, which tries the key
  and shows the answer right there. Scripts can now say how their key should be tested.
- **Encrypted backups, and Restore.** With `backup | PASSWORD` set, backups are encrypted (🔒),
  and every backup gets a checksum so a damaged one is caught. The new **Restore a Backup**
  checks a backup or puts chosen folders back, after first saving a backup of how things are
  now.
- **Service Health.** Checks every service address stored in the Secrets Store still answers,
  how long certificates have left, and the NAS's public IP. Schedule it hourly with alerts: you
  hear only when something changes. The Overview has a new Services tile.
- **Find Duplicates.** Lists files with the same content and the space they waste. It can move
  the extra copies aside, after showing you the list first, and undo that. It never deletes.
- **Disk Usage** can now list the 20 biggest folders instead of a tree.
- Updated scripting guide (SCRIPTING.md 2.35.0): sending reports by email, failing a run only
  when it really failed, how a script says to test its secret, and an optional note on using
  Ollama where it's worth it.

## 3.4.0 — 2026-12-14

- **Script Server Overview.** The Script Server category now starts with an overview page that
  shows as soon as you open it. Status has a tile per area (secrets, notifications, storage,
  scripts, dependencies, settings). Each step is marked Done, Next or Needs attention, links to
  what fixes it, and the next actions are listed on top. It also shows which scripts ran in the
  last 30 days, how often and which failed, plus a short help tab.
- **A guide for the whole category.** Press **Guide** on the overview for a picture of how the
  Script Server tools fit together, first steps for a new install, and a tab per group.
- **Tools sorted by job.** The single Tools group is now Tools · Secrets, Tools · Notifications,
  Tools · Storage, Tools · Scripts and Tools · Dependencies, matching the overview's tiles.
- **No Execute needed to see a result.** Secrets Viewer, Secret Ingredients Check, MOTD, View
  Capabilities and Lua Version Check show their result as soon as they open. Disk Usage shows
  the folder check and free space, and Backup lists the backups you already have. Execute
  still refreshes, or runs with other choices.
- **MOTD** shows the container's vital signs and checks every script's files, guide included.
- **Updates reach runners you haven't changed.** Until now a newer runner or script from the
  image never replaced the one already installed. Now it does, but only while yours is exactly
  as an earlier image left it. Anything you edited is kept, and the log says where the new
  version is.
- Updated scripting guide (SCRIPTING.md 2.34.0): Script Server's own category is the worked
  example to copy.

## 3.3.0 — 2026-12-14

- **Forms that grow as you answer.** A script's form can now start with just the first question
  and show each next field only when your answers need it. Fields that don't apply stay out of
  the way, and aren't sent to the script.
- **Clearer fields.** Fields can have a proper label, a short hint underneath, and an (i) button
  for the longer explanation (hovering still works on a computer). Short choices can be buttons,
  and fields can be grouped under headings, with rarely used ones folded away.
- **A Guide button.** A script can come with a guide that opens over the form, in tabs, with
  pictures, instead of a long description at the top.
- **More room for the output.** When you press Execute the form folds into one "Ran with" line,
  so the output has the screen; tap it to change the form. Long descriptions fold behind
  **More**, a banner can fold to its first line, and Execute stays at the bottom of the screen.
  Under Execute, a short line says which field to fill in next.
- **Try it:** Script Server › Form Demos has three demos (Backup, Field Types, Rules) that change
  nothing and show what they received.
- **Existing scripts look and work as before.** Nothing needs changing.
- **New Settings tab: Schedules.** Everything scheduled, in the order it will run, with when it
  runs next. Edit any schedule (its timing and the values it runs with), run it now, pause and
  resume it, or delete it.
- **New Settings tab: Customisation.**
  - **Colours:** pick a colour (or any colour you like), light, dark or **automatic** mode, and
    a gradient or plain title banner. Automatic follows each device's own Light/Dark setting
    and switches with it straight away, so the iPad goes dark when it does. The page changes as you pick; nothing is saved until you press Save.
  - **Home screen and bookmark icon:** choose the icon, its colours and the name used when you
    add Script Server to the iPad home screen or bookmark it, and whether it opens like an app.
  - **Categories:** every sidebar category with its icon. Tap an icon to pick a new one from all
    the icons there are, shown as they look, with search. Reorder, add, and remove unused ones.
- **The old Categories tab is gone**: Customisation does its job. An unchanged copy of its runner
  is removed automatically; one you edited is left for you to delete
  (`conf/runners/manage_categories.json`).
- **Note for Script Server 2:** a paused schedule is only paused on 3.3.0 and later. If the same
  folders are ever run by an older server, it runs paused schedules.
- Updated scripting guide (SCRIPTING.md 2.32.1): "Presenting the form"; categories are edited in
  Settings › Customisation.
- Updated scripting guide (SCRIPTING.md 2.33.0): every category starts with its Overview and
  has a visual guide to what its runners do together; key scripts get a banner, and a read-only
  script with few or no fields shows its result as soon as it's opened, without Execute.

## 3.2.1 — 2026-11-25

- **The image builds on the NAS again.** 3.2.0 stopped near the end of the build on the QNAP
  NAS with "Bad address" errors. Nothing else changes.

## 3.2.0 — 2026-11-26

- **Python 3.12.** Script Server 3 now runs Python 3.12 (was 3.9, which is no longer maintained).
  The packages it ships (pandas, PyMuPDF, Pillow and others) stay on the same major versions as
  Script Server 2, so scripts behave the same on both.
- **Scripts can use Playwright (browser automation).** Its browser used to be installed where
  scripts couldn't reach it, so launching one failed. Script Server 2 still has this problem.
- Scripts that install their own Python packages reinstall them once on the first run.
- Updated scripting guide (SCRIPTING.md 2.30.0): write Python that runs on 3.9 and 3.12.

## 3.1.0 — 2026-11-24

- **New: Categories** (Settings page). See every sidebar category with its icon, how many
  scripts use it and which repo they came from. Add a category, change its icon, move it, or
  remove one no script uses. An icon name the icon font doesn't have is refused (it would show
  as a blank square), with the closest real names suggested. The previous file is kept as
  `categories.json.bak`.
- **One tap for generic icons.** "Give generic-icon categories the image's icon" fixes categories
  that arrived with the plain tag icon, such as Energy or AI on an older install.
- **New categories get their proper icon.** A category this image already knows (Energy, AI,
  Photos...) now arrives with its own icon instead of the plain tag.
- Updated scripting guide (SCRIPTING.md 2.28.0): scripts never set icons; the admin uses
  Categories.

## 3.0.0 — 2026-11-22

**Script Server 3** is a new image (`script-server:v3`) that runs next to Script Server 2, each
with its own folders. Script Server 2 carries on as it is.

- **Lua 5.4.** Plain `lua` now runs Lua 5.4. Lua 5.1 is still installed, so a script whose first
  line names `lua5.1` runs exactly as before. Scripts written for both work on v2 and v3.
- **New: Lua Version Check** (Script Server › Tools). Lists every Lua script installed, says
  whether it runs on v2 and v3, what to change if not, and which imported repo it came from.
- **Something broke on 5.4?** Set `LUA_DEFAULT=5.1` on the container and restart: plain `lua`
  goes back to 5.1 while the script is fixed.
- Lua modules a script installs for itself are kept apart per Lua version, so a module installed
  under 5.1 can't break a script running on 5.4.
- Updated scripting guide (SCRIPTING.md 2.25.0): which Lua to write for while v2 and v3 are both
  in use.

## 2.9.0 — 2026-11-20

- **New: Test a Secret** (Script Server › Tools). Pick a secret, or all that are set, and see it
  work for real: a short reply from an AI model, a live share price, the latest US inflation
  figure, your Paperless library, your Gitea repos, or a test notification on your phone. Keys
  are never shown. Every secret in the default list can be tested here, and new ones always will
  be.
- **The default list of secrets now updates itself.** New entries appear in Secrets Manager after
  an update, instead of only on a fresh install. This includes the AI keys (Anthropic, OpenAI,
  Gemini, xAI and DeepSeek) added last time.
- **A script's banner that fails now says why**, instead of the banner just not appearing.
- Updated scripting guide (SCRIPTING.md 2.20.0): Test a Secret, and how banner failures show.

## 2.8.0 — 2026-11-19

- **A slow script no longer freezes Script Server for everyone.** When a script's dropdowns are
  slow to fill (for example, they ask an online service), pressing Execute or saving a schedule
  used to hold up every other page until they finished. Now only that one Execute waits.
- Updated scripting guide (SCRIPTING.md 2.17.0): keep dropdown scripts quick, because they run
  again each time you press Execute.

## 2.7.0 — 2026-11-17

- **A script that won't open now says why.** Instead of "Failed to connect to the server", the
  page shows what went wrong, e.g. which field's dropdown script failed and its error
  ("Permission denied", "cannot reach Gitea"). A runner file with a JSON mistake shows the file
  and the line, for admins.
- Updated scripting guide (SCRIPTING.md 2.15.0): a dropdown or default script that fails stops the
  whole script from opening, not just its dropdown. Call these scripts through their interpreter,
  and always have them exit 0.

## 2.6.0 — 2026-11-15

- **Send Notification is now a full notification tester.** Its banner shows whether Pushover and
  Prowl are set up, and lists your Pushover devices. The form has every option each service
  offers:
  - both: priority (up to Emergency) and a link;
  - Pushover: sound (including your custom sounds), a single device, link text, HTML or
    monospace formatting, and auto-delete after a time;
  - Prowl: the sender name.
- Send to Pushover, Prowl, or both at once. The result shows what each service said, such as
  Prowl's calls left this hour.
- Scripts that send their own alerts can use all of these options too.

## 2.5.0 — 2026-11-15

- **Any script can send you an alert.** A new shared helper sends a Pushover or Prowl notification
  through whichever you've set up in Secrets Manager, so scripts no longer need their own sender.
  Send Notification uses it too.
- Updated scripting guide (SCRIPTING.md 2.10.0): how to send an alert from a script, and the size
  limit on uploading files through the browser (10 MB unless raised in `conf.json`).

## 2.4.0 — 2026-11-14

- **Overview first.** In the sidebar, a group called **Overview** is now always listed first in its
  category, so a category's summary page sits at the top.
- Updated scripting guide (SCRIPTING.md 2.7.0): scripts can ask questions in the run console (with
  a time limit so scheduled runs never get stuck), and the new Overview group.

## 2.3.2 — 2026-11-13

- **Readable script output.** Yellow, white, light grey and the other pale colours in script
  output were hard or impossible to read on the light grey background. They're now shown in
  darker shades of the same colours. On an existing install, copy the new lines at the end of
  `theme.css` into `conf/theme/theme.css` and reload the page.
- Updated scripting guide (SCRIPTING.md 2.5.0): which colours to use for titles, warnings, errors
  and so on.

## 2.3.1 — 2026-11-12

- **Fixed:** scripts still couldn't install programs ("account validation failure, is your account
  locked?"). They can now, e.g. Create Photo DB.

## 2.3.0 — 2026-11-12

- **Scripts can install what they need again.** A script that needs a program (like `exiftool`),
  a Lua module or a Python package installs it on its first run, as it was meant to, even though
  Script Server doesn't run scripts as root.
- **Lua modules and Python packages are kept** in the data folder (`data/.deps`), so they
  survive recreating the container and upgrading Script Server.
- **Programs need installing again after the container is recreated:** the script does this by
  itself on its next run, which is slower that one time.
- **Install Package works the same way,** and says which installs are kept.
- Don't want scripts installing system packages? Set `ALLOW_APT=false` on the container.

## 2.2.1 — 2026-11-12

- **Photo Dashboard works:** the SQLite module for Lua (`lsqlite3`) now comes with Script Server.
  Scripts can't install it themselves because Script Server doesn't run them as root.
- **Clearer message for a missing dependency.** When a script needs a program or Lua module that
  isn't installed, it now says straight away that it can't install it, and how to add it,
  instead of failing with "Permission denied".
- New categories with their own icons: **Audiobooks**, **Energy**, **Docker**.

## 2.2.0 — 2026-11-12

- **Import from Gitea keeps shared files.** If two repos ship the same file and one of them stops,
  the file now stays (shown as **KEPT**, "still shipped by …") instead of being deleted for both.
- **More versions recognised in the import report:** lines like `Version     : 1.0.0`, and version
  lines further down a long header, no longer show as CHANGED.
- **Shared helpers now ship with Script Server:** `ensure_module.lua` and `ensure_binary.lua` (which
  install a missing Lua module or program on first use) come with Script Server itself instead of
  being copied between repos. Import from Gitea never overwrites or deletes Script Server's own shared
  files; a repo still carrying a copy is shown **PLATFORM**, with a note to delete it.
- **Check Script Permissions is retired:** Script Server already makes scripts runnable on start-up
  and after every import.
- Updated scripting guide (SCRIPTING.md 2.2.0) for the `ss_*` repos.

## 2.1.1 — 2026-11-11

- **Fixed:** Import from Gitea wouldn't open ("Failed to connect to the server") when the shared
  `gitea_client.py` was an older copy, which happens when v1 runs alongside v2 and puts its own
  copy back on start. The form now always opens, without the token pre-fill in that case, and the
  import itself works with either copy.
- v1 is retired: v2 now runs on its own (QNAP Container Station, port 5012), with its own copies
  of the scripts, runners and data. `deploy/container-station/` holds the setup to paste into
  Container Station. The temporary "v2 alongside v1" setup has been removed.

## 2.1.0 — 2026-11-11

### Import from Gitea
- **Your Gitea token is filled in for you.** The Gitea Token field now starts on the token
  stored in Secrets Manager (the most recently set one if you have several), so the Repo list
  fills in straight away.
- **See what you're about to pick up.** The banner lists your repos, most recently updated
  first, with the time each last changed in Gitea, its default branch, and when it was last
  imported here. It flags any repo where Gitea has newer changes.
- **Versions and dates per file.** The import report lists every file with its installed and
  Gitea version, when it last changed in Gitea, and whether it's new, an update, unchanged, or
  **older** than what's installed (a warning that you may be on the wrong branch).
- **One-tap update (admins).** Scripts imported from Gitea get a cloud icon at the top right, next
  to the parameter-history clock. Tap it to re-import that script's repo straight away, without a
  dry run, and the script reloads with the new version. Hover over it to see which repo, branch
  and commit it came from.

### Sidebar
- The built-in scripts now sit under a **Script Server** category, in two groups: **Tools** (Secrets
  Viewer, Secret Ingredients Check, MOTD, Disk Usage, Backup, Send Notification, View
  Capabilities) and **Demo** (Hello World, Progress Demo, Terminal Colors, Confirm Gate, Download
  Image, File Info, Disk Usage Chart). The old "Admin" group is gone: real admin tools are on the
  Settings page.

### Installing and updating
- New ready-to-copy setups in `deploy/`: a standalone install, plus (for a while) v2 running
  alongside v1 sharing its scripts. Both use host networking, so History shows each device's real name and
  the port is set in `conf/conf.json`.
- `tools/build_and_push.sh v2` builds the image and pushes it to the registry (it won't push
  `latest` unless you ask).
- `tools/migrate_runners_v2.py` moves existing runner files to the v2 layout in one go.
- An instance sharing another's scripts (`SEED_DEFAULTS=conf`) now gets all of its own
  configuration on first start, so nothing can go missing.

## 2.0.0 — 2026-11-11

**A new layout: admin tools have their own Settings page, and scripts are organised by category.**

### Settings page (admins only)
- The admin page (the ⚙ cog) now has a horizontal menu: **Logs · Scripts · Import from Gitea ·
  Install Package · Secrets Manager**. The menu scrolls sideways when it doesn't fit.
- Import from Gitea, Install Package and Secrets Manager run right there, with the same banner, form
  and live output as before, and they no longer appear in the sidebar.
- Only admins can see or run them, even by typing the address in directly.
- Any runner can be moved here with `"placement": "settings"`, or with the new
  **Settings tab (admin only)** box when editing a script.

### Categories in the sidebar
- Scripts are now arranged **Category › Group › Script**. When the sidebar is tucked away, the slim
  bar on the left shows one icon per category (e.g. **£** for Finance). Click one to open it.
- Scripts without a category are listed under **Uncategorised**, always last. Scripts without a
  group are listed after the groups.
- Search looks across every category and shows where each match lives, e.g. *Finance › Portfolio*.
- Category icons and order are set in one place, `conf/categories.json`. A new category used by a
  script is added there automatically, with a plain label icon you can change.
- The built-in scripts now sit under one category (see 2.1.0 for where they ended up).

### Look and feel
- New indigo colour scheme, set by `conf/theme/theme.css`. Edit or empty that file to change it.
- The version number is shown at the bottom of the sidebar, with this page one click away.

### From upstream Script-Server (up to August 2026)
- **History loads in pages:** a Rows / Previous / Next control under the list, so History stays
  quick however many runs build up.
- Login cookies are hardened (httponly; "secure" automatically when using HTTPS).
- Only if `access.user_header_name` is set in `conf.json` (not used here): the identity header is
  now trusted only with a matching `access.user_header_secret`.

### Under the hood
- Missing-secret banners now link to Secrets Manager on the Settings page.
- Runner JSON gains two fields: `category` and `placement`.
- Fixed the script editor dialog occasionally erroring after it closes.

## 1.x — September – October 2026

The first releases of this fork, built on upstream Script-Server (December 2025).

- **Secrets Store**: Secrets Manager and Secrets Viewer keep API keys and tokens in one place.
  Scripts ask for the secrets they need, and anything not set yet shows up ready to fill in, with a
  warning banner on the script itself.
- **Import from Gitea**: pull scripts and runners from the Gitea repos, with a live repo
  picker and a readiness check before you run it.
- **Install Package**, **MOTD** (system stats plus a check that every script's files exist),
  **Send Notification** (Pushover/Prowl), **Backup**, **Disk Usage** and more example scripts.
- **Slim sidebar rail** on desktop, so scripts get more room. The lock icon pins the sidebar open.
- **Fixes**: Copy/Download now work for rich (HTML) script output. iPad Safari no longer changes
  the capitalisation of what you type into fields.
- **Docker**: a fresh install with empty folders sets itself up; NAS folders live under
  `/share/...`.
- The network scanner examples moved to their own repo, `ss_network_management`.
