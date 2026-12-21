# SCRIPTING.md — Script-Server Scripting Conventions (Core)

Version: 3.0.0
Last updated: 2026-12-21

The convention docs for any Claude session writing scripts and runners for
`nodecentral/script-server`: this repo's own, and every independent Gitea
repo that is imported into it (`ss_banking_management`,
`ss_music_file_management`, `ss_movie_file_management`,
`ss_photo_file_management`, `ss_health_management`,
`ss_document_file_management`, etc.). Script-Server's own UI internals and
server administration are left out; for those, and the reasons behind a
rule, see `CLAUDE.md` in this repo.

Since 3.0.0 the conventions are **three files**, so a session reads only
the half its task needs:

| File | Covers | Read it when |
|---|---|---|
| **`SCRIPTING.md`** (this file) | What the image provides and your repo must stay compatible with, file naming and versions, Import from Gitea, execute bits, how learnings come back | **Always.** It's short |
| **`SCRIPTING-SCRIPT.md`** | Script code and its output: parameter passing, secrets, storage and writing to files, saved state, output formats and colours, the Overview page, Python/Lua versions, dependencies, notifications, Ollama | Changing what a script does or shows. **Most changes need only this file and this one** |
| **`SCRIPTING-RUNNER.md`** | The runner JSON and its form: where a script shows up (category, group, Overview, settings), parameter types, dropdowns and their helper scripts, `visible_if` and the 3.3.0 form, `copy_from`, file pickers, preload banners, the guide | Adding a runner, or adding/changing a field, a dropdown, a banner or the guide |

```
https://raw.githubusercontent.com/nodecentral/script-server/master/SCRIPTING.md
https://raw.githubusercontent.com/nodecentral/script-server/master/SCRIPTING-SCRIPT.md
https://raw.githubusercontent.com/nodecentral/script-server/master/SCRIPTING-RUNNER.md
```

Each section lives in exactly one file. Where another file needs it, it
points there instead of repeating it.

### Versions: check before you read

Each file has its own version, bumped only when that file changes, so you
can tell from this table whether a file you've already followed has
changed:

| File | Version | Last changed |
|---|---|---|
| `SCRIPTING.md` | 3.0.0 | 2026-12-21 |
| `SCRIPTING-SCRIPT.md` | 3.0.0 | 2026-12-21 |
| `SCRIPTING-RUNNER.md` | 3.0.0 | 2026-12-21 |

**Record what you checked against** in your repo's README, one line per
file, e.g. `SCRIPTING.md 3.0.0 · SCRIPTING-SCRIPT.md 3.0.0 ·
SCRIPTING-RUNNER.md 3.0.0`. Next time, fetch this file, compare, and read
only the files whose version went up, starting from **Recent changes**
below. A repo checked against a single SCRIPTING.md 2.x version is
checked against all three files at that version: 2.34.0 is the same
content as 3.0.0, reorganised.

**Editing these files (script-server sessions):** bump the file you
changed (patch: a fix or clarification; minor: a new rule or section;
major: a rule that existing repos must change for), update its row above,
and add a line to Recent changes. Bump this file's own version only when
its own rules change: the table and Recent changes are an index, not
rules. Keep `CLAUDE.md` in step by hand, as before.

### Recent changes

- **3.0.0 (all three files, 2026-12-21):** SCRIPTING.md 2.34.0 split into
  this core, `SCRIPTING-SCRIPT.md` and `SCRIPTING-RUNNER.md`. Two rule
  changes: **a script and its runner are versioned separately**, so a
  script-only change no longer touches the runner (Matched Pair Rule
  below); and **the platform contract** below lists what the image
  provides and what your repo must stay compatible with. Also fixed:
  Parameter Passing still said a parameter has no `label` key, which
  stopped being true in Script Server 3.3.0.

### Where each 2.x section went

| Section (2.34.0) | Now in |
|---|---|
| Learning & Sharing, Platform Overview, Matched Pair Rule, Your version numbers are what Import from Gitea shows, Execute Permissions, One more time | `SCRIPTING.md` |
| Where a Script Shows Up (category, group, placement, default categories, the Overview *runner*, `Tools · <area>` groups), Runner Requirements, Parameter types, Dynamic Dropdown Values, Dependent / Chained Dropdowns, Presenting the form, copy_from, server_file / file_upload, Preload Scripts, Runner-Generator Pattern | `SCRIPTING-RUNNER.md` |
| Script Requirements, Parameter Passing, Secrets, Storage (incl. Writing to users' files), Persistent State, Asking for Input, Output Formats (incl. Terminal colours), What an Overview *page* shows, Language Choice (Which Python, Which Lua), Self-Installing Dependencies, Sending a notification, Calling Ollama, Network Scanning | `SCRIPTING-SCRIPT.md` |
| Avoid | split: each file ends with its own list |

-----

## Learning & Sharing — read this even if you skim everything else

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

-----

## Platform Overview

- Scripts live in `scripts/`, runners in `conf/runners/` (or `runners/`
  at your Gitea repo's own top level). **You do not need your own sync
  script.** Script-Server's own **Import from Gitea** runner (confirmed
  real, native, and already in production use — not a proposal) mirrors
  your repo's top-level `scripts/` → `/app/scripts` and `runners/` →
  `/app/conf/runners`, overwriting changed files and removing files it
  previously imported that are no longer present upstream. It resolves
  your Gitea URL/token from the Secrets Store and lists live `owner/repo`
  options — no manual sync/cp/diff script needed on your side. If a repo
  already has a hand-rolled puller for this, retire it in favour of Import
  from Gitea rather than maintaining both.
  Non-standalone support scripts live in subfolders named for their
  role: `scripts/shared/` for dynamic-dropdown helpers, `scripts/preload/`
  for preload scripts (`SCRIPTING-RUNNER.md`, Preload Scripts).
- Prefer Lua for lightweight automation, Python where ecosystem matters
  (`SCRIPTING-SCRIPT.md`, Language Choice).
- **Lua: write for both 5.1 and 5.4.** Script Server 2 runs Lua 5.1 and
  Script Server 3 runs 5.4, and both are in use (`SCRIPTING-SCRIPT.md`, "Which Lua").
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

Every solution MUST produce a matched pair:

- `name.lua` / `name.py` / `name.sh` — the script
- `name.json` — the runner config
- Filenames must match exactly (same base name, different extension)
- Include `"_version": "x.y.z"` in every runner JSON — Script-Server ignores
  unknown fields, making it immediately clear which version is deployed on disk
- **Each file has its own version, bumped when that file changes** (3.0.0),
  using semver: patch = bug fix · minor = new feature · major = breaking
  change.
  - **A change only to the script** (what it does, what it shows) bumps
    only the script's `Version:` line. Leave the runner alone.
  - **A change only to the runner** (wording, a hint, layout, its guide
    `scripts/help/<name>.md`, which has no version of its own) bumps only
    the runner's `_version`.
  - **A change to what passes between them** (a field added, renamed,
    removed, or its values changed) bumps both, since each needs the
    other's new version.
  - A preload or helper script has its own `Version:` line and is bumped
    the same way.

  Import from Gitea reads and compares each file's version on its own
  (`file_status()` in `scripts/import_from_gitea.py`), so a script-only
  change shows the script as `UPDATE` and its runner as `SAME`. Before
  3.0.0 the rule was to bump both together on every change; repos that
  still do that are fine, it just touches the runner for nothing.

**Filenames collide across repos.** There is no per-source folder
isolation on import — a script here named the same as one in another
repo silently overwrites it the moment either is applied. Check
`conf/runners/` in the main script-server repo (or ask) before naming
something generic like `check_script_permissions`.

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

### Your version numbers are what Import from Gitea shows (v2.1.0+)

Import from Gitea's report (dry run and apply) lists every file in your
repo's `scripts/` and `runners/` with the **installed version → Gitea
version**, read from the runner's `"_version"` and a `Version: x.y.z`
line in the script's header comment, plus when it last changed in Gitea
and a status. Write that line in the script's own comment style: `# Version:`
in bash/Python, `-- Version:` in Lua (`#` isn't a comment in Lua), inside a
`--[[ ]]` block is fine too. Spaces before the colon are fine
(`Version     : 1.0.0`).

| Status | Meaning |
|---|---|
| `NEW` | not installed yet |
| `UPDATE` | Gitea's version is higher |
| `CHANGED` | content differs but the version didn't go up (or there's no version) - **bump it** |
| `SAME` | identical |
| `OLDER` | Gitea's version is *lower* than installed - usually the wrong branch |
| `REMOVED` | imported from this repo before, gone from Gitea now - deleted on apply |
| `KEPT` | gone from this repo, but another imported repo still ships the same file - left in place |
| `PLATFORM` | your repo carries a copy of a Script-Server platform file - ignored, **delete it from the repo** |

So bumping each file's version when it changes (Matched Pair Rule above)
is what makes this readable: a file that only ever shows `CHANGED` gives
the person importing it nothing to go on. Keep the `Version:` line near the top of
the header - within the first few lines, not at the bottom of a long
comment block (the importer reads the first 16 KB; a line past that is
missed and the file shows `CHANGED`).

**If the script prints its own version, read it from that `Version:` line
when it runs; don't keep a second copy in a constant.** A
`VERSION = "2.4.0"` constant is never bumped with the header:
ss_finance_management's importer printed 2.4.0 in its run log for two
releases, so an up-to-date install looked stale while it was being
debugged. Tested:

```python
import re
def own_version():
    with open(__file__, encoding='utf-8') as f:
        m = re.search(r'Version\s*:\s*([0-9][^\s]*)', f.read(16384))
    return m.group(1) if m else 'unknown'
```
```lua
local function own_version()
  local f = io.open(arg[0], 'r'); if not f then return 'unknown' end
  local head = f:read(16384) or ''; f:close()
  return head:match('Version%s*:%s*(%d[^%s]*)') or 'unknown'
end
```
```bash
VERSION=$(grep -m1 -oE 'Version[[:space:]]*:[[:space:]]*[0-9][^[:space:]]*' "$0" | sed -E 's/.*:[[:space:]]*//')
```

Once a repo has been imported, admins get a **cloud icon in the header of
each of its scripts** that re-imports the repo straight away, no dry run -
the quick loop for testing a script you're iterating on in Gitea: push,
tap, re-run. It re-imports the **whole repo**, including removing files
deleted upstream, exactly like ticking *apply*.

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
- Changing a file without bumping its own version - Import from Gitea then
  reports it as `CHANGED` with nothing to show what's new
- A rule kept in your repo's own docs that restates or overrides one in
  these files - link to it instead, or flag a learning

-----

## One more time: flag learnings, don't silently diverge

If you've read this far and you're about to do something not covered
above — a new parameter pattern, a new integration, a new gotcha you
just hit — that's exactly the moment to pause and write the
`⚙ LEARNING DETECTED` block from the top of this file, even if you also
go ahead and solve your immediate problem. The five minutes it takes to
flag it is what keeps every other repo's Claude session from hitting the
same wall, or worse, quietly building an incompatible answer to the same
question. See "Learning & Sharing" above.
