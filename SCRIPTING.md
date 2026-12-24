# SCRIPTING.md — Script-Server Scripting Conventions (Core)

Version: 3.5.0
Last updated: 2026-12-24

Conventions for any Claude session writing scripts and runners for
`nodecentral/script-server`: this repo's own, and every Gitea repo
imported into it (`ss_banking_management`, `ss_movie_file_management`,
etc.). Script-Server's own internals are in this repo's `CLAUDE.md`.

## Scope first, then read only that half

The conventions are three files, and the line between them is the line
between the two halves of every script:

| File | Covers |
|---|---|
| **`SCRIPTING.md`** (this file) | Rules for both halves: file names and versions, Import from Gitea, execute bits, what the image provides, how learnings come back |
| **`SCRIPTING-SCRIPT.md`** | The script: what it does with its inputs and what it shows. Parameter passing, secrets, storage and writes, saved state, output, the Overview page, Python/Lua, dependencies, notifications, Ollama |
| **`SCRIPTING-RUNNER.md`** | The runner JSON and its form: placement and categories, parameter types, dropdowns and their helpers, `visible_if` and the 3.3.0 form, file pickers, preload banners, the guide |

**The runner JSON is the interface between the halves.** Its field
`name`s, types, values, defaults and `param` flags are everything the
script receives. So before reading anything, decide which half the task
is in:

- **Script only:** the form stays as it is (a reader learning a new
  statement layout, a fix, a new report on the same inputs). Read the
  runner JSON if you need to know what arrives; **don't open
  `SCRIPTING-RUNNER.md`.**
- **Runner only:** the script keeps receiving the same field names and
  values (wording, labels, hints, sections, `visible_if`, the guide, the
  banner's layout). Read the runner JSON and, if needed, the script's own
  argument handling to see which fields it reads; **don't open
  `SCRIPTING-SCRIPT.md`.**
- **Both:** a field is added, renamed or removed, or its values change.
  Only then read both halves.

If a task turns out to cross the line partway through, stop and say so
before widening what you read.

**Read sections, not whole files.** Each file is a set of `##` sections
that stand on their own. If a clone of `nodecentral/script-server` sits
beside your repo, `git pull` it, list the headings
(`grep -n '^## ' SCRIPTING-SCRIPT.md`) and read only the sections the
task needs. Otherwise fetch the file from
`https://raw.githubusercontent.com/nodecentral/script-server/master/<file>`.
A repo's own `CLAUDE.md` can list which sections its usual tasks need.

From this file, every change needs the **Matched Pair Rule** (versions).
Read the rest when it applies: the **platform contract** for anything the
image provides, **Execute Permissions** for a new file, **Learning &
Sharing** when you find something these files don't cover.

## Versions of these files

| File | Version | Last changed |
|---|---|---|
| `SCRIPTING.md` | 3.5.0 | 2026-12-24 |
| `SCRIPTING-SCRIPT.md` | 3.3.0 | 2026-12-24 |
| `SCRIPTING-RUNNER.md` | 3.3.0 | 2026-12-24 |

Each file's version goes up only when that file changes. A repo records
the versions it was last checked against in its README; to re-check it,
read **Recent changes** and only the files whose version moved. A repo
checked against SCRIPTING.md 2.34.0 matches 3.0.0, the same content
reorganised. (Editing these files: bump the file you changed and its row
here, add a Recent changes line, and keep `CLAUDE.md` in step.)

**Recent changes**
- **3.5.0**, from ss_audiobook_file_management, ss_email_management and the
  user's rule that an Overview isn't a form:
  - `SCRIPTING-RUNNER.md` 3.3.0: the Overview is always its own preload, with
    no fields; the work it used to do gets its own runner. An illustrated
    guide as an option for every category; no user guide as a runner.
  - `SCRIPTING-SCRIPT.md` 3.3.0: new sections "Pages that draw themselves on
    opening" and "Media libraries".
  - This file: one library, one repo (Naming a new file).
- **3.4.0 (`SCRIPTING-SCRIPT.md` 3.2.0, `SCRIPTING-RUNNER.md` 3.2.0), the user's Overview design:**
  an Overview sets the scene, as Banking Overview does: a `Summary` tab
  (goal, scale, a tile per area, what to do next, what has been found),
  then a tab per area. Detail goes in `Reports`. The "What the data tells
  us" and Help tabs are gone; the guide explains the figures and has the
  glossary.
- **3.3.0 (`SCRIPTING.md`), from ss_finance_management's stale copies:**
  runner `name`s must be unique across every repo, not only file names;
  a split or renamed repo deletes the files it handed over in the same
  release; on today's image Import from Gitea copies every file, `OLDER`
  and clashing ones included, so read the dry run first (Naming a new
  file, Import from Gitea's report).
- **3.2.0 (`SCRIPTING.md`; `SCRIPTING-RUNNER.md` 3.1.0), from ss_energy_management:**
  a `Reports` group for read-only runners, apart from `Tools · <area>`
  (previews count as tools); a scheduled runner must keep its name and
  its list labels, or its schedules quietly stop running; two runners may
  share one script as modes (Matched Pair Rule).
- **3.1.0 (`SCRIPTING.md`, `SCRIPTING-SCRIPT.md`; `SCRIPTING-RUNNER.md` 3.0.1):** "Scope first": the
  runner JSON is the interface, and a script-only or runner-only task
  reads only its half, by section. The version-reading snippets moved to
  `SCRIPTING-SCRIPT.md`, Script Requirements; the old section map moved
  to `CLAUDE.md`.
- **3.0.0 (all three):** SCRIPTING.md 2.34.0 split into three files. A
  script and its runner are now versioned separately (Matched Pair Rule).
  New: the platform contract. Fixed: a parameter does have a `label` key
  since 3.3.0.

-----

## Learning & Sharing

Every rule below was learned the hard way, in this project, on a real
instance — confirmed bugs, not guesses. That only stays true if new
learnings flow back the same way. **You cannot write to
`nodecentral/script-server` from another repo's session** — different
repo, different access. So the loop is human-mediated:

1. When you hit something new and valuable — a confirmed gotcha, a
   mistake in this guidance, a convention that should exist but doesn't —
   flag it clearly in your own reply, in this exact format:

   ```
   ⚙ LEARNING DETECTED
   What was learned: <concise description>
   Confidence: high / medium
   Suggested update: <exact text to add, change, or remove, and which
   file it belongs in — SCRIPTING-SCRIPT.md for script code and output,
   SCRIPTING-RUNNER.md for runners and forms, SCRIPTING.md for anything
   that applies to both or to the image itself, CLAUDE.md if it's
   Script-Server-internals-specific>
   ```

2. Say plainly that it needs relaying: *"This is worth raising back in
   the `nodecentral/script-server` session so it's shared with every
   other repo — I can't update that doc myself from here."*
3. The human carries it across. A `nodecentral/script-server` session
   folds it into the canonical doc(s) and pushes.

Don't invent a parallel doc, a parallel secrets mechanism, or a parallel
convention "for now" instead of doing this — including restating this
document's own explanations in a repo-local README instead of linking to
it. A per-repo copy of a platform convention drifts the same way a
per-repo secrets mechanism does, and since every sibling repo is built by
a separate, context-isolated Claude session, it can happen independently
N times over. This is exactly how the `ss_document_file_management`
incident happened (see Secrets in `SCRIPTING-SCRIPT.md`): a real script shipped with its own
bespoke secrets file, unaware that the product it needed already existed
in the shared store. A flagged learning that takes a day to land beats a
silent divergence that takes months to notice.

So whenever you're about to do something these files don't cover (a new
parameter pattern, a new integration, a gotcha you just hit), that's the
moment to write the `⚙ LEARNING DETECTED` block, even if you also go
ahead and solve your immediate problem.

-----

## Platform Overview

- Scripts live in your repo's `scripts/`, runners in `runners/`; Import
  from Gitea copies them in (platform contract below), so you need no sync
  script of your own. Retire any hand-rolled puller.
- Support scripts live in subfolders named for their role:
  `scripts/shared/` for helpers and dropdown scripts, `scripts/preload/`
  for preload banners.
- Prefer Lua for lightweight automation, Python where the ecosystem
  matters; both must run on Script Server 2 and 3 (`SCRIPTING-SCRIPT.md`,
  Which Python, Which Lua).
- Be conscious of QNAP OS limitations (limited shell utilities,
  non-standard paths).

-----

## The platform contract: what the image provides

`nodecentral/script-server` is also the source of the Docker image every
install runs. It ships the platform: the server, its runtimes, and a set
of standard scripts and helpers maintained with the image. Your repo is
imported into that image, so it builds on these and must stay compatible
with them. **Use them; never copy, replace or work around them.** If you
need something they don't do, flag a learning (Learning & Sharing above)
so it's added to the image for every repo. The image's own scripts follow
these files too (its Script Server category is the worked example, and
its tests check that category's layout), so a rule changed here can mean
a change to the image's runners in the same release.

**Standard runners, maintained in the image** (your repo never ships its
own version of any of these):

| Runner | What your repo relies on it for |
|---|---|
| **Import from Gitea** (Settings) | Gets your repo onto the server: `scripts/` → `/app/scripts`, `runners/` → `/app/conf/runners`, removes what you deleted. Reads each file's version (below). **Keep that top-level layout** |
| **Secrets Manager** (Settings), **Secrets Viewer**, **Test a Secret** | Where the user sets, checks and tests the secrets your scripts ask for. Your scripts use `get_secret()`; they never store secrets themselves (`SCRIPTING-SCRIPT.md`, Secrets) |
| **Send Notification** | Tries out the notification services your scripts send through `notify_send.py` |
| **Install Package** (Settings), **View Capabilities** | What's installed in the image, and installing more |
| **Script Server Overview** and the rest of the Script Server category | The worked example of the category rules (`SCRIPTING-RUNNER.md`, Where a Script Shows Up) |

**Platform files**, listed in `tools/PLATFORM_FILES` and refreshed from
the image on every container start: `scripts/shared/secrets_store.py`,
`gitea_client.py`, `notify_send.py`, `ensure_module.lua`,
`ensure_binary.lua`, `list_mounts.sh`, `list_optional_packages.py`,
`script_server_status.py`, `scripts/secret_test.py`,
`scripts/lua_version_check.py`, the image's own preloads, and
`conf/secrets_defaults.json` (see that file for the full list). Load
the helpers from `scripts/shared/`; never ship a copy or reuse one of
their names (Matched Pair Rule below).

**Central settings the admin owns**, which your runners and scripts never
write: `conf/categories.json` (category icons and order), `conf/conf.json`
(including the upload limit), the theme and Customisation.

**What the image guarantees to every script**, and so what you can rely
on (details in `SCRIPTING-SCRIPT.md`):
- Python **3.9** (Script Server 2) and **3.12** (Script Server 3); Lua
  **5.1** (2) and **5.4** (3). Both servers are in use, so write for both.
- Scripts run as the `PUID` user, not root, yet `pip install`,
  `luarocks install` and `apt-get install` work, and Python and Lua
  installs are kept in `/app/data/.deps`.
- Your data in `/app/data/<subject>`; libraries other apps own in
  `/app/media/<library>`; host networking, so services are reached at the
  NAS's IP and published port, never a container name.
- Live output streaming, `PYTHONUNBUFFERED=1`, and `PARAM_<NAME>`
  variables for every field that's sent.

**Stay compatible:**
1. **Your scripts must run on every image version in use** (today Script
   Server 2 and 3). A feature only a newer server has needs a fallback,
   or must be harmless on an older one: the 3.3.0 form fields are ignored
   by older servers, which is why they're safe (`SCRIPTING-RUNNER.md`,
   Presenting the form).
2. **When the image changes something here**, these files say so, with
   the server version that has it, in Recent changes above. That's the
   one place a repo needs to watch.
3. **When your repo needs something from the image** (a new platform
   file, a package, a curated secret, a category icon), ask for it in the
   script-server session. Don't build a local version in the meantime.

-----

## Matched Pair Rule

Every change needs this section.

- Each runner is a matched pair: `name.py` / `name.lua` / `name.sh` (the
  script) and `name.json` (the runner), with exactly the same base name.
- **Every file carries its own version, bumped when that file changes**
  (semver: patch = bug fix · minor = new feature · major = breaking
  change):
  - a change only to the **script** bumps only its `Version:` line;
  - a change only to the **runner** (or its guide, `scripts/help/<name>.md`,
    which has no version of its own) bumps only its `"_version"`;
  - a change to **what passes between them** (a field added, renamed,
    removed, or its values changed) bumps both;
  - a preload or helper script has its own `Version:` line, bumped the
    same way.
- **The script's version line** goes in its header, in the script's own
  comment style: `# Version: 1.2.0` in Python/bash, `-- Version: 1.2.0`
  in Lua. Keep it within the first few lines: Import from Gitea only reads
  the first 16 KB, and a file with no readable version shows `CHANGED`.
- **The runner's** is a top-level `"_version": "1.2.0"` (Script-Server
  ignores unknown fields).
- **Two runners can share one script as two modes**, e.g. Preview and
  Import: `name_preview.json` and `name.json` both run `name.py`, each with
  a `constant` field (`mode`) the script reads. Each runner keeps its own
  `_version` and its own guide, `scripts/help/<runner base name>.md`. The
  script has one `Version:` line, bumped when it changes, whichever
  runner the change was for. Name the second runner `<script>_<mode>` so
  all the files still sort together. This is in use in
  ss_banking_management and ss_energy_management.

Import from Gitea compares each file's version on its own
(`file_status()` in `scripts/import_from_gitea.py`), so a script-only
change shows the script as `UPDATE` and the runner as `SAME`. (Before
3.0.0 both were bumped together on every change; repos that still do so
are fine.) A script that prints its own version reads it from that line:
`SCRIPTING-SCRIPT.md`, Script Requirements.

-----

## Naming a new file: names must not clash

Read this when adding a script, runner or helper.

**Filenames collide across repos.** There is no per-source folder
isolation on import: every repo lands in the same `/app/scripts` and
`/app/conf/runners`, so a script here named the same as one in another
repo silently overwrites it the moment either is applied. Check
`conf/runners/` in the main script-server repo (or ask) before naming
something generic like `check_script_permissions`.

**Runner names must be unique too, across every repo.** Script-Server
finds a runner by its `name` (`config_service._find_config`), not by
its file, so two runner files in different places with the same `name`
still conflict: only one of them can be opened. Prefix generic names
with your subject (`Banking Overview`, not `Overview`).

**Splitting or renaming a repo: delete the moved files from the old
repo in the same release.** Confirmed 2026-12-21: ss_finance_management
had not been touched since its 2026-12-07 split into
ss_banking_management and ss_investment_management, and still shipped
236 files at their paths, at lower versions. Importing it after them
put the old copies back over the new ones (Portfolio Prices 3.8.0 over
3.9.0, banking's statement import 2.14.9 over 2.19.0), and those
runners showed under Finance. Fixed by deleting the copies
(ss_finance_management `00a4696`). A repo that is split keeps only what
it still owns, and is re-imported once so its `REMOVED` rows clear the
handed-over files from its record.

**Exception:** a deliberate, byte-for-byte identical generic admin
script shared across sibling repos is fine - re-import is idempotent,
whichever import "wins" behaves the same. The warning above is about
**divergent** content sharing a name, not shared content sharing a name.

**But a shared file must change in every repo in the same release.** The
moment one repo's copy differs, whichever repo was imported last decides
what's installed. Change it everywhere at once, or not at all.
**Retiring** a shared file is safe one repo at a time (Import from Gitea
2.2.0+): a file one repo stops shipping is reported **KEPT** and left in
place while another imported repo still ships it, and only removed when
the last one drops it. Better still, don't share copies at all: anything
several repos need belongs in the main repo as a platform file (next
paragraph).

**One home for shared code - the platform files.** Anything more than
one repo needs lives **once**, in the main script-server repo, as a
*platform file*: listed in `tools/PLATFORM_FILES`, shipped in the image
and refreshed on every container start. Current ones include
`scripts/shared/secrets_store.py`, `gitea_client.py`, `notify_send.py`,
`ensure_module.lua` and `ensure_binary.lua` (see that file for the full list). Rules:
- **Use them, don't copy them.** Load them from `scripts/shared/` (see
  `SCRIPTING-SCRIPT.md`: "Loading a shared Lua helper" for Lua, the
  Python secrets example for Python). Never ship your own copy of a platform file. Import from
  Gitea ignores a repo's copy (reported as `PLATFORM` - "delete it from the
  repo"), never overwrites or deletes the installed one, and the container
  would put the image's copy back on restart anyway.
- **Never reuse a platform file's name** under `scripts/shared/` or
  `scripts/preload/`, even for different content.
- **Something you need isn't there?** If a helper is useful to more than
  your repo, propose it in the script-server session to become a platform
  file - don't copy it from a sibling repo. This is how `ensure_module.lua`
  and `ensure_binary.lua` (originally ss_movie_file_management's) became
  platform files instead of drifting copies.
- **A helper only your repo uses** stays in your repo, prefixed with your
  repo's subject (`network_inventory.py`, `energy_paperless.py`) so it can
  never clash.

-----

### One library, one repo

- Files that belong to an item stay with it: an ebook beside its audiobook is
  the audiobook repo's.
- A collection with its own storage gets its own repo, even when the file types
  are the same: publications (manuals, ebooks, brochures, comics, magazines)
  kept apart from the audiobooks are not the audiobook repo's.
- Neither scans the other's folder. A page that needs both reads what the other
  repo saved (ss_finance_management reads Banking's and Investments' data).

-----

## Import from Gitea's report

Its report (dry run and apply) lists every file in your repo's `scripts/`
and `runners/` with the installed version → the Gitea version, when it
last changed in Gitea, and a status:

| Status | Meaning |
|---|---|
| `NEW` | not installed yet |
| `UPDATE` | Gitea's version is higher |
| `CHANGED` | content differs but the version didn't go up (or there's no version) - **bump it** |
| `SAME` | identical |
| `OLDER` | Gitea's version is *lower* than installed - usually the wrong branch, or a stale repo shipping another repo's files. **Still copied on apply**: don't apply until it's explained |
| `REMOVED` | imported from this repo before, gone from Gitea now - deleted on apply |
| `KEPT` | gone from this repo, but another imported repo still ships the same file - left in place |
| `PLATFORM` | your repo carries a copy of a Script-Server platform file - ignored, **delete it from the repo** |

**Dry run first, and read the top of the report.** The current Import
from Gitea (5.3.0) warns about `OLDER` but copies every file on apply,
and doesn't check whether another repo ships the same file or uses the
same runner name. Before ticking *apply*: no `OLDER` rows you can't
explain, and no `UPDATE`/`CHANGED` row for a file your repo doesn't own
(it belongs to a sibling repo, or to the image). A check that refuses
these is planned for a later image.

Once a repo has been imported, admins get a **cloud icon in the header of
each of its scripts** that re-imports the repo straight away, no dry run -
the quick loop for testing a script you're iterating on in Gitea: push,
tap, re-run. It re-imports the **whole repo**, including removing files
deleted upstream, exactly like ticking *apply*, with no dry run: use it
only on a repo whose last report was clean.

-----

## Execute Permissions — CRITICAL

Script-Server will fail to run any `.sh` file without the execute bit.
For a dropdown's values script, or a `default` script, it's worse than a
greyed-out dropdown - see "A failing values or default script stops the
whole runner loading" in `SCRIPTING-RUNNER.md`. Always `chmod +x` any new `.sh`/`.py`/`.lua`
file, and call dropdown helpers through their interpreter.

**QNAP quirk, confirmed on a real NAS:** `chmod` from *inside* a
container against a bind-mounted host folder can fail with
`chmod: changing permissions of 'X': Bad address`, even though the same
command run natively on the NAS shell (over SSH) succeeds. If a script
you added shows as greyed out after import, try a native `chmod +x`
over SSH before assuming something else is wrong.

**`check_script_permissions` is retired - delete it from your repo**
(`scripts/check_script_permissions.sh` and `runners/check_script_permissions.json`).
Both the container (on every start) and Import from Gitea (after every
import) already make scripts executable, so it only duplicated that - and
its copies had started to diverge across repos. Thanks to the `KEPT`
behaviour, each repo can delete it in its own time; the installed copy
disappears once the last repo that shipped it is re-imported without it.
The QNAP "Bad address" note above is the part worth keeping.

-----

## Avoid (both)

- Copying a platform file (`secrets_store.py`, `ensure_binary.lua`...) or
  another repo's helper into your repo - use the installed one, or propose
  a new platform file in the script-server session
- `check_script_permissions` - retired, delete it (see Execute Permissions)
- A runner `name` another repo might use (`Overview`, `Settings`,
  `Import`): runners are found by name across every repo
- Leaving moved files in an old repo after a split - delete them in the
  same release
- Applying an import whose dry run shows `OLDER` rows you can't explain
- Changing a file without bumping its own version - Import from Gitea then
  reports it as `CHANGED` with nothing to show what's new
- A rule kept in your repo's own docs that restates or overrides one in
  these files - link to it instead, or flag a learning
