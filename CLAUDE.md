# Script-Server.md — Platform Context

Version: 2.7.0
Last updated: 2026-12-17

## Platform Overview

Script-Server by Bugy running in Docker on QNAP NAS. Provides a web UI
for running scripts with structured parameter forms and live streaming output.

- Scripts live in `scripts/`, runners in `runners/`. Non-standalone support
  scripts live in subfolders named for their role: `scripts/shared/` for
  dynamic-dropdown helpers, `scripts/preload/` for preload scripts (see
  Preload Scripts below)
- Prefer Lua for lightweight automation, Python where ecosystem matters
- Lua: code must run on 5.1 and 5.4 - Script Server 2 runs 5.1, Script
  Server 3 runs 5.4 (see Language Choice > Which Lua)
- Be conscious of QNAP OS limitations (limited shell utilities, non-standard paths)
- Confirmed version in use: v1.18

-----

## For Claude Sessions Working In Other Gitea Repos

Several independent Gitea repos (`ss_music_file_management`,
`ss_movie_file_management`, `ss_photo_file_management`,
`ss_finance_management`, `ss_health_management`, `ss_document_file_management`,
etc.) each produce scripts imported into **this** Script-Server instance via
**Import from Gitea** — all landing in the same flat `/app/scripts` +
`/app/conf/runners` namespace. **This file (and its focused companion,
`SCRIPTING.md`) is the single canonical source of convention for all of
them.**

If you're a Claude session working in one of those repos, fetch and read
**`SCRIPTING.md`** first — it's the trimmed, scripting-only doc (no UI/
sidebar/admin internals) built specifically so a scripting session doesn't
have to ingest this entire file:

```
https://raw.githubusercontent.com/nodecentral/script-server/master/SCRIPTING.md
```

Come back to this full file only if you need deeper rationale behind a
rule, or anything about Script-Server's own server/admin/UI internals that
`SCRIPTING.md` deliberately leaves out:

```
https://raw.githubusercontent.com/nodecentral/script-server/master/CLAUDE.md
```

Keep the two in sync — a rule that applies to script/runner authoring
belongs in both (trimmed appropriately for `SCRIPTING.md`); anything about
this app's own internals belongs only here. `SCRIPTING.md` itself carries
the same reminder at its top.

The highest-stakes rules — confirmed to actually bite in practice, not
theoretical:

- **Secrets go through the Secrets Store, nowhere else.** One consuming
  script (`paperless_metrics_dashboard.py`) arrived via Gitea import having
  independently invented its own mechanism — a gitignored `paperless.env`
  dotenv file plus a custom `scripts/shared/secrets.py` helper — with zero
  awareness that `paperless.URL`/`paperless.TOKEN` were *already* reserved
  placeholders in this repo's own `secrets_store.py`. Use
  `sys.path.insert(0, '/app/scripts/shared'); from secrets_store import
  get_secret; get_secret('paperless', 'TOKEN')` instead — see Secrets Store
  below. Never invent a parallel secrets mechanism.
- **Matched Pair Rule** (below): `name.ext` script + `name.json` runner,
  same base name, both versioned together.
- **Filenames collide across repos** — there is no per-source folder
  isolation on import, so a script here named the same as one in another
  repo will silently overwrite it the moment either is applied. Check
  `conf/runners/` in this repo (or ask) before naming something generic like
  `check_script_permissions` — that exact collision has already happened
  between multiple of these repos. **Exception:** if the collision is a
  deliberate, byte-for-byte identical generic admin script shared across
  sibling repos (confirmed real: `check_script_permissions.sh`/`.json` now
  ship identically from `ss_finance_management`, `ss_health_management`,
  and `ss_document_file_management`), it's harmless — re-import is
  idempotent and whichever import "wins" behaves the same. The warning is
  about **divergent** content sharing a name, not shared content sharing a
  name. A shared file must change in every repo in the same release, or
  the last import wins. Since Import from Gitea 5.2.0, a repo dropping a
  shared file no longer deletes it while another imported repo still ships
  it (reported `KEPT`). **`check_script_permissions` is retired**
  (2026-11-12, user's call): every repo deletes it. It duplicated the
  chmod the entrypoint and Import from Gitea already do, and its copies
  had diverged.
- **One home for shared code: platform files.** Anything several repos
  need ships once, from this repo (`tools/PLATFORM_FILES`), instead of as
  copies. `ensure_module.lua`/`ensure_binary.lua` moved here from
  ss_movie_file_management on that basis. Import from Gitea 5.3.0 ignores
  a repo's copy of a platform file (`PLATFORM` status) and never
  overwrites or deletes the installed one.
- **Names under `scripts/shared/` and `scripts/preload/` are stricter
  still.** Any name listed in `tools/PLATFORM_FILES` is a platform file:
  the entrypoint overwrites a differing copy on every container start, so
  a sibling repo's file with that name is quietly reverted at the next
  restart, whatever the import order. Being byte-identical doesn't help
  either, since the next image upgrade changes the image's copy. Sibling
  repos must never reuse a shipped name there. Prefix shared helpers with
  the repo's subject (`network_inventory.py`, `energy_paperless.py`).
- Execute bit (`chmod +x`), dynamic dropdown quoting/`shell: true`, and
  every other convention in this file applies equally regardless of which
  repo a script originated from — Script-Server itself has no idea which
  Gitea repo anything came from once it's imported.

If anything here is unclear or a convention seems to conflict with what a
specific repo needs, that's worth raising back in the `nodecentral/
script-server` session rather than deciding unilaterally — this file only
stays authoritative if changes flow through one place.

-----

## Matched Pair Rule

Every solution MUST produce a matched pair:

- `name.lua` / `name.py` / `name.sh` — the script
- `name.json` — the runner config
- Filenames must match exactly (same base name, different extension)
- Include `"_version": "x.y.z"` in every runner JSON — Script-Server ignores
  unknown fields, making it immediately clear which version is deployed on disk
- Increment both the script header `# Version:` AND runner `"_version"` together
  on every meaningful change, using semver:
  patch = bug fix · minor = new feature · major = breaking change
- A script that prints its own version reads it from its `Version:` line
  at run time (snippets in SCRIPTING.md), never from a `VERSION`
  constant: a second copy is never bumped. ss_finance_management's
  importer logged a stale 2.4.0 for two releases (2026-11-16), which made
  an up-to-date install look out of date while debugging.

-----

## Where a Script Shows Up — category, group, placement (v2.0.0+)

The full scripting-side rules (default category list, when to use
`placement`, Avoid items) are in `SCRIPTING.md`'s section of the same name.
This is the rationale and the internals.

**Three levels: Category > Group > Script.** `"category"` is a new runner
field above the existing `"group"`. The user view's left sidebar collapses
to a slim rail of category icons (the rail itself predates this - see the
2026-09-06 Core Changes entries) and expands to a collapsible tree. Both
levels are optional, in the same way upstream treats `group`. Missing
category → **Uncategorised**, always last. Inside a category, groups come
first and ungrouped scripts sit at the bottom, so a script with neither field
still shows, at the very bottom of Uncategorised. Search spans every
category and shows each hit's `Category › Group` breadcrumb. A group named exactly
`Overview` (any case) is the exception: always listed first, as a
category's optional landing page (2.4.0, `byGroupOrder` in
`main-app/utils/categories.js`). It came from ss_health_management, which
had been naming its group `(0) Overview` to sort it first; that works,
since punctuation sorts before letters, but shows the prefix.

**What goes in an Overview** (SCRIPTING.md has the full list):
**required for every repo's category** since 2026-11-22 (the user's
call; it was "recommended, not required" after Health's). One
`html_iframe` runner, `<Category> Overview`, in group `Overview`: a
one-line preload banner; a Status tab with one tile per area, each step
marked `Done` / `Next` / `Needs attention` / `Not possible yet` /
`Later`, every gap linked (`target="_top"`) to the runner that fixes it
or saying the fix isn't built yet, and Next actions on top; a "What the
data tells us" tab; a Help tab (groups, what to run when, glossary).
Check-and-fix runners go in `Tools · <area>` groups named after the
tiles. Since SCRIPTING.md 2.33.0 (2026-12-14, the user's call): the
Overview is alone in its group, so it is the category's first entry, and
it carries a visual guide (`help`, the 3.3.0 Guide) to what the
category's runners achieve together: the goal and a flow picture, getting
started, one tab per group, glossary. The Help tab stays as the short
fallback for servers older than 3.3.0, which have no Guide button. Learned from ss_health_management's Health Overview (2026-11-15:
its readiness tab caught an unmounted data folder, an unimported export
and unfiled files on first use) and ss_finance_management's
`docs/PRESENTATION.md`, which Photos had never seen because it lived
only in that repo.

**Icons are central, never per-runner** (`conf/categories.json`). Sibling
repos import into one flat namespace, so per-runner icons would let two repos
disagree about the same category's icon. The file is user content: it is
seeded fill-if-missing by the entrypoint and is *not* in `PLATFORM_FILES`,
because an admin edits icons on the NAS. `src/config/category_service.py`
also **writes** to it. When the script list loads and a runner uses a
category the file doesn't have, the category is appended with the icon
the image's own `/app/defaults/conf/categories.json` has for it (3.1.0),
else `default_icon`. That covers Import from Gitea, the admin form and
manual copies, with no hook in any of them. The service never changes or
removes an existing entry. Before 3.1.0 a category the image knew
(Energy, AI) still arrived on an older install with the generic icon,
because the NAS file is user content and never refreshed. Names match case-insensitively and the file's spelling wins.
Appends keep the one-entry-per-line layout, so the diff is one line.

**Settings › Customisation › Categories** (3.3.0, a native admin tab;
`CategoryService.admin_view`/`save_admin`, `CategoriesSection.vue`) is how
the admin edits the file: change icon (a picker showing every icon in the
font, with search, or one or two typed characters), add, reorder, remove
(refused while a runner uses it, since the service would append it
straight back), and a one-tap suggestion of the image's icon for a
category on the generic one. A category used by a runner can't be renamed
there: runners name their category, so a renamed entry would just be
re-appended under the old name; change the runners instead. An icon
matching the sidebar's ligature rule (`^[a-z0-9_]+$`, `isLigatureIcon`)
must be in the font's `codepoints`, which the Dockerfile copies from the
web build stage to `/app/defaults/material-icons-codepoints`. Writes keep
the one-line-per-entry layout and a `.bak`. It replaced the 3.1.0
Categories settings runner (`manage_categories.py`), retired through
`tools/RETIRED_FILES` (see Core Changes, 3.3.0).
**Runners and imported scripts never set icons**, the user's question
on 2026-11-24 included: the central file exists so repos can't disagree.

**Icon values:** a lowercase Material Icons ligature name from the bundled
`material-design-icons@3.0.1` font, or anything else (text/emoji), which
renders as text in the same 24×24 box. That's how Finance gets **£**: the
old font has no pound icon (`currency_pound` is a newer Material Symbols
name), and neither does `category`. Check names against the codepoints file
first; see the 2026-09-06 icon-name entry under Core Changes.

**`"placement": "settings"`** moves a runner into a tab of the admin
**Settings** page (`admin.html`, horizontal tab bar: Logs | Scripts | one
tab per settings runner). The tab shows the same preload banner, form, live
output, execution tabs and scheduling as the user view, below the bar. It is
enforced in `ConfigService._can_access_script`, the single choke point for
listing, the config websocket, execute and schedule, not just hidden in the
UI. `GET /scripts` excludes these by default. `?mode=settings` (admin only)
returns only these, and `?mode=edit` is unchanged. Unknown placement values
are logged and treated as "user view", so a typo hides nothing.

**This repo's own runners (v2.1.0):** Import from Gitea, Install Package
and Secrets Manager → `placement: settings` (Categories, 3.1.0 to 3.2.x, was
one too, until 3.3.0's Customisation tab replaced it). Since 3.6.0 those
three tabs open a native tile page instead of the runner form (see Core
Changes, 3.6.0); the runners stay. Everything else → category
**Script Server** (icon `dns`). Since 3.4.0 it follows SCRIPTING.md's
category rules to the letter, as the example sibling repos copy (the
user's call, 2026-12-14):
- **Overview:** Script Server Overview, alone in the group, with its
  guide (`scripts/help/script_server_overview.md`) and itself as its
  banner. Tiles: Secrets, Notifications, Storage, Services, Scripts,
  Dependencies, Settings (`scripts/shared/script_server_status.py`).
- **Tools · Secrets:** Secrets Viewer, Secret Ingredients Check, Test a
  Secret. **Tools · Notifications:** Send Notification, Send Email.
  **Tools · Storage:** Disk Usage, Find Duplicates, Backup, Restore a
  Backup. **Tools · Services:** Service Health (3.5.0, with a Services
  tile). **Tools · Scripts:** MOTD, Lua Version Check. **Tools ·
  Dependencies:** View Capabilities. (All were one `Tools` group from
  2.1.0 to 3.3.0.)
- `src/tests/script_server_overview_test.py` fails if the layout drifts:
  a runner added to the category must go in the Overview's Help tab
  (`GROUPS` in `script_server_overview.py`) and, if it's a tool, in a
  group matching a tile, with a banner.
- **Demo:** Hello World, Progress Demo, Terminal Colors, Confirm Gate,
  Download Image, File Info and Disk Usage Chart.
- **Form Demos** (3.3.0): Form Demo: Backup, Form Demo: Field Types and
  Form Demo: Rules. Each shows the 3.3.0 form fields and prints exactly
  what it received, so they double as the test bed for the form. The
  older Demo runners stay unchanged on purpose: they show that a runner
  without the new fields looks and behaves as before.

The old flat `Admin` group is retired; this was the user's call, so that
"admin" means the Settings page and nothing else. v2.0.0 briefly used
`System` › Secrets/Maintenance/Examples. Secrets Viewer and Secret
Ingredients Check deliberately stay user-visible, so anyone can check
what's configured. `tools/migrate_runners_v2.py` applies this layout to
an existing install's runner files in place.

-----

## Script Requirements

- Shebang line always
- Header comment block: name, version, description
- Debug toggle (`DEBUG=true/false`) with timestamped output — declare it as
  a normal `parameters` list entry, not a top-level `"env": [...]` block in
  the runner JSON. `env` is not a recognized runner JSON field (confirmed
  against `script_config.py`'s actual recognized-fields list - nothing
  named `env` appears anywhere in it), so Script-Server silently ignores
  it like any other unknown field, leaving a script that relies on it with
  no working toggle and nothing in the UI to say so.
- Flush stdout after every print — Script-Server streams live, buffered output
  will not appear until the buffer fills or the script exits
- Safe argument handling with defaults — never assume a parameter exists
- Runnable standalone from terminal AND inside Script-Server

-----

## Execute Permissions — CRITICAL

Script-Server will fail to run any `.sh` file without the execute bit.
For a values script with no `${...}`, or a `default` script, the whole
runner fails to load (see "A failing values or default script stops the
whole runner loading" below), not just a greyed-out dropdown.

**Fix at the Docker level** — add to your `docker-compose.yml` so permissions
are set automatically on every container start. Use `;` (or `2>/dev/null;`),
**not** `&&`, between the chmod and the app launch — see the QNAP note below
for why a failing chmod must never block the container from starting:

```yaml
services:
  script-server:
    entrypoint: ["/bin/sh", "-c", "chmod -R +x /app/scripts 2>/dev/null; exec python /app/server.py"]
```

**Manual fix** (after copying files into a running container):

```bash
chmod +x /app/scripts/shared/my_helper.sh
```

Never assume execute permissions survive a file copy into a Docker volume.

### QNAP: `chmod` inside a container can fail with "Bad address" (EFAULT)

Confirmed on a real QNAP NAS (Container Station): running `chmod` from *inside*
a container against a bind-mounted host folder can fail with
`chmod: changing permissions of 'X': Bad address`, even though the exact same
`chmod` command run natively on the NAS shell (outside Docker, directly via
SSH) on the same files succeeds without issue. This looks like a QNAP
bind-mount-specific quirk, not a general filesystem/ACL problem — test by
running the chmod natively first; if that works, the container-side chmod is
the only thing affected.

Consequences and fix:
- If your entrypoint uses `chmod ... && exec ...`, a failing chmod means the
  app **never starts at all** — always make the chmod best-effort (`;` or
  `2>/dev/null;`, not `&&`) so a permissions hiccup degrades to "scripts
  might not be executable yet" instead of "container won't boot."
- After extracting a ZIP download on the NAS (which doesn't preserve the
  execute bit), run `chmod +x scripts/*.sh scripts/**/*.sh` once, natively,
  directly over SSH — before relying on the container to fix it for you.
- **It can also happen inside `docker build` on the NAS.** 3.2.0's
  `RUN ... && chmod -R a+rX /opt/ms-playwright` failed with "Bad address"
  on every file of the just-unpacked browser and stopped the build
  (2026-11-25); the same Dockerfile built cleanly off the NAS. Single-file
  `chmod`s in the same Dockerfile (websocat, the entrypoint, the sudoers
  file) have always built fine there, so the cause isn't pinned down.
  Avoid recursive `chmod` in a build step that must succeed: rely on
  umask 022 (already world-readable), or end it with `|| true`.
- When a script needs to verify a bind mount is genuinely connected (as
  opposed to just an empty directory created inside the image), check for a
  file that only ever arrives via that mount and is never baked into the
  image — don't rely on `df`/`mount` output alone, since bind-mount visibility
  there varies by host and storage driver.

-----

## Runner Requirements

### script_path — CRITICAL

When `working_directory` is set, `script_path` must be the **filename only**:

- ✓ CORRECT: `"script_path": "my_script.py"`
- ✗ WRONG:   `"script_path": "scripts/my_script.py"`

Including the folder in both fields causes a path error. Applies to all
script types: `.py`, `.lua`, `.sh`.

### Parameter types

- Use `"type": "list"` NOT `"type": "select"`
- Use `"type": "multiselect"` when the user must pick multiple values
- Display labels use `"values_ui_mapping": {"value": "Label"}` — a key/value object
- ⚠ `"labels": []` does NOT exist in Script-Server — silently ignored, never use it
- Label strings in `values_ui_mapping` are plain text. Only use UTF-8 characters or plain ASCII
- `"type": "editable_list"`: free text plus autocomplete from `values`
  (static or a script, via `textfield.vue`). `ParameterModel.validate_value`
  only checks `list`, `multiselect` and plain `server_file` against their
  values, so any typed value is accepted. Use it for "pick an existing one
  or type a new one".
- **Field width:** `"ui": {"width_weight": N}` (`ParameterModel.ui_width_weight`).
  `script-parameters-view.vue` makes `floor(width / 200px)` grid columns
  and spans a field `min(N, columns)`, so 10 is a full row;
  `multiline_text` is always full width. Before 3.7.0 the input inside
  the cell stayed ~225px whatever N (materialize's `.input-field.inline`
  is `inline-block`); from 3.7.0 it fills the cell, and a `file_upload`
  spans 2 by default (buttons 3). `"separator_before"`:
  `{"type": "new_line"}`, `{"type": "line"}` or `{"title": ...}`
  (`_read_ui_separator`, `ParameterSeparator.vue`).

### list example

```json
{
  "name": "phase",
  "param": "--phase",
  "type": "list",
  "values": ["preview", "analyse"],
  "values_ui_mapping": {
    "preview": "Phase 1 — Preview only",
    "analyse": "Phase 2 — Full analysis"
  },
  "default": "preview"
}
```

### multiselect example

```json
{
  "name": "tag_ids",
  "param": "--tags",
  "type": "multiselect",
  "multiselect_argument_type": "single_argument",
  "separator": ",",
  "values": ["1", "2", "3"],
  "values_ui_mapping": {
    "1": "Invoices (12 docs)",
    "2": "Contracts (4 docs)",
    "3": "Reports (7 docs)"
  }
}
```

Script receives selections as one comma-separated string — split on `,` to parse.

-----

## Dynamic Dropdown Values via Helper Scripts

A `list` or `multiselect` parameter can populate its values at runtime by
calling a shell script instead of using a static array. This is the primary
mechanism for dropdowns whose content depends on live state — folder contents,
API results, database entries, etc.

```json
{
  "name": "target_file",
  "type": "list",
  "values": {
    "script": "/app/scripts/shared/fs_browse.sh /app/data",
    "shell": true
  }
}
```

### How it works

- The `script` key replaces the `values` array entirely
- Script-Server executes the helper when the form loads (and when an upstream
  parameter changes — see Dependent/Chained Dropdowns below)
- The helper must print **one value per line** to stdout
- Each line becomes one entry in the dropdown

### Helper script rules

- Store shared helpers in `scripts/shared/` — they are not standalone SS scripts,
  just callables used by runner JSON
- Use absolute paths in `values.script` to avoid working_directory ambiguity
- Call the helper through its interpreter (`python3 /app/scripts/shared/x.py`)
  and make it always exit 0 (see the next section). The older advice
  follows: the helper MUST have the execute bit set (`chmod +x`) — missing execute
  permission silently greys out the dropdown with no error in the UI
- Keep helpers fast (a second or two) — they run on form open, on every
  upstream parameter change, and again on Execute (next-but-one section)
- Return a sentinel first line (e.g. `-- skip --`) so users can opt out of
  a level without the main script failing

### A failing values or default script stops the whole runner loading

Reported 2026-11-17 by a sibling repo, reproduced with `ConfigModel`, and
confirmed here in code and on a live server. A `values.script` with no
`${...}` runs in `ScriptValuesProvider.__init__`
(`src/config/script/list_values.py`), and a `default` script runs in
`ParameterModel`'s constructor. Both run while the runner loads, and any
`ExecutionException` (non-zero exit, 126 for a missing execute bit)
aborts the load. `DependantScriptValuesProvider` (with `${...}`) runs
later, catches the error, logs a warning and returns `[]`, so only that
case is "greyed out". The 2.1.1 `default-token` incident was the default
script case.

Rule (in SCRIPTING.md): call these scripts through their interpreter and
always exit 0, printing a sentinel or nothing when there are no values.
Since 2.7.0 the page says which parameter failed and why (see Core
Changes).

### Dropdown scripts run again on Execute (blocked the server before 2.8.0)

Reported 2026-11-18 from ss_finance_management ("Connection error. Please
contact the system administrator" on Execute, a slow form). `ScriptExecute.post`
(`src/web/server.py`) is synchronous: it calls `load_config_model`, which
builds every `ParameterModel` (runs each static values script and default
script), then `set_all_param_values`, which re-runs the dependent ones, all
on the Tornado IOLoop thread. Measured here with a `sleep 3` values script:
Execute took 3.2 s and an unrelated `GET /conf` sent meanwhile waited 2.7 s.
The config websocket instead loads the model with `_start_task` on its own
`ThreadPoolExecutor`, so a slow form open only slows that page (parallel
`GET /conf`: 7 ms). If Execute takes long enough, `executions/start` gets no
usable response and `scriptExecutionManager.js` shows "Connection error".

Rule (in SCRIPTING.md, with a tested cache helper): keep values scripts to
a second or two, fetch only what's needed, cache remote answers for a few
minutes in the temp folder, never cache errors. Values are stable ids or
names, never counts or dates (`Birkett Long (39 documents)` was rejected
on Execute once documents were deleted, 2026-12-16). Data the runner owns is
cached by a fingerprint of its sources (`st_mtime_ns` + size of the
database, its `-wal`, files read and the script), built in the banner;
tested here, a key without `-wal` served a stale list. Cache files are
named with `hashlib`, never `hash()` (randomised per process).

**Every multiselect tick re-runs each field that uses it, queued.**
`sendParameterValue` (`main-app/store/scriptConfig.js`) sends every
change at once, with no debounce, and `ScriptConfigSocket` runs each
`parameterValue` on its own `ThreadPoolExecutor(max_workers=1)`, so ticks
× dependent scripts (values and default) × script time queue up.
ss_banking_management (2026-12-17): two ~20 s scripts on `${Names}`, ten
ticks, over five minutes. Rule in SCRIPTING.md: a script using a
multiselect works only from the text passed in. Since 3.7.0 the server
skips a queued change when the next one waiting is for the same field
(see Core Changes, 3.7.0), so quick ticks cost about one run. Since 2.8.0 the Execute
and Add Schedule model loads run on a worker thread (see Core Changes), so
a slow helper no longer blocks other requests; Execute itself still waits
for it.

### shell option

```json
"values": {
  "script": "./shared/my_helper.sh '${some_param}' /app/data",
  "shell": true
}
```

- `"shell": false"` (default when variables present) — raw exec, no bash
  interpretation. Single-quoted args, pipes, and empty-string literals `''`
  will NOT work.
- `"shell": true` — full bash interpretation. Required whenever the script
  string uses shell quoting, empty literals, or pipe operators.
- Security note: `shell: true` with variable substitution is a shell injection
  risk if untrusted users can access the server. Safe for home lab use.

### Parameter substitution in script strings

- `${parameter_name}` — injects the current value of another parameter
- `${auth.username}` — authenticated username
- `${auth.audit_name}` — user info when auth is disabled

**Never substitute a `secure`, `constant`, or `no_value` parameter into
another parameter's `values.script`.** Confirmed on a real instance, not
assumed: Script-Server hard-refuses to even load the runner, throwing
`Unsupported parameter "X" of type "secure" in values.script!`
(`parameter_config.py`'s `validate_parameter_dependencies`, called for
every parameter at config-load time) — the whole script fails with
"Failed to load script info / Failed to connect to the server" in the UI,
not just a greyed-out dropdown like a missing execute bit would cause.
Bit this in practice: Import from Gitea's live Repo dropdown originally
substituted `${token}` (the manual, `secure: true` token field) alongside
`${token_key}` (a plain `list` field, fine) — removing `${token}` fixed
it. If a dropdown genuinely needs a secret to do its job, resolve that
secret server-side inside the dropdown script itself (e.g. via
`secrets_store.get_secret()`/`gitea_client.resolve_gitea_token()`) rather
than passing it through form-field substitution — exactly the pattern
`gitea_client.py dropdown-repos` uses, driven only by `token_key` (which
picks a *name*, not a secret) with the actual token value resolved
internally. A one-off manually-typed secure value (like Import from
Gitea's manual `token` field) simply can't drive a live dropdown at all;
say so in the field's own description rather than leaving it to silently
not work.

-----

## Dependent / Chained Dropdowns

Parameters can depend on each other — each level’s values script receives the
upstream selection and filters accordingly. The script re-runs live whenever
the upstream value changes; no browser refresh needed.

```json
{
  "parameters": [
    {
      "name": "root_path",
      "type": "text",
      "default": "/app/data"
    },
    {
      "name": "path_l1",
      "type": "list",
      "values": {
        "script": "/app/scripts/shared/fs_browse.sh '' ${root_path}",
        "shell": true
      }
    },
    {
      "name": "path_l2",
      "type": "list",
      "values": {
        "script": "/app/scripts/shared/fs_browse.sh '${path_l1}' ${root_path}",
        "shell": true
      }
    },
    {
      "name": "path_l3",
      "type": "list",
      "values": {
        "script": "/app/scripts/shared/fs_browse.sh '${path_l2}' ${root_path}",
        "shell": true
      }
    }
  ]
}
```

### Substitution details, and fields that follow an Action field

From ss_finance_management (2026-11-19), source-checked and tested here
in a browser against a live server:
- `fill_parameter_values` substitutes `str(mapped_script_value)`, with no
  quoting. A multiselect becomes a Python list repr (`['a | b', 'c']`),
  not comma-joined: comma-joined is only how the main script's own
  argument/env is built (`to_script_args`). A value containing `'` breaks
  `'${x}'` in a shell command.
- `DependantScriptValuesProvider.get_values` returns `[]` without running
  the script while any referenced field is empty, so give the controlling
  field a default.
- A `default` with `${...}` is a `TemplateProperty`
  (`ParameterModel._set_default_value`'s `update_default`), re-run whenever
  a referenced value changes. On the client, `scriptSetup.initFromParameters`
  (fired by the `scriptConfig.parameters` watcher in `store/index.js`)
  applies a new default only when the field is empty or still equals
  the last default it set (`_default_values_from_config`). `combobox.vue`
  drops a value that isn't in the new options (`_fixValueByAllowedValues`).
  So unused fields can offer and hold a sentinel such as `N/A (not used
  for this action)`.
- **Typed text is kept.** In the browser test, a Note typed by hand
  survived every later Action switch. So the main script must ignore
  fields the chosen action doesn't use, not rely on the sentinel.
- A script that moves its own listed items elsewhere rejects an immediate
  re-run with the same ticks (`validate_value`: `has value X, but should
  be in [...]`), the same mechanism as the stale-time-in-dropdown case in
  the Gitea token history (Core Changes, v2.1.0). Since 3.7.0,
  `"clear_after_execute": true` reloads the form after such a run.

SCRIPTING.md has the runner example and the form-writing advice: lead
with the Action, label actions `(read-only)`/`(changes …)`, and prefer one
runner with N/A fields over several runners. Reference:
ss_finance_management `statement_categorise.json` 2.2.0.

### Sentinel pattern for optional levels

When chaining 3+ levels, the user may want to stop at level 1 or 2 without
being forced to interact with every downstream dropdown. Emit a sentinel as
the first output line:

```bash
echo "-- skip --"   # always the first line
# then list real values...
```

In the main script, resolve the deepest non-sentinel selection:

```bash
SKIP="-- skip --"
strip_icon() { echo "$1" | sed 's/^[^ ]* //'; }

resolve_selection() {
  local resolved=""
  for val in "$1" "$2" "$3"; do
    stripped=$(strip_icon "$val")
    if [ -n "$stripped" ] && [ "$stripped" != "$SKIP" ] && [ "$val" != "$SKIP" ]; then
      resolved="$stripped"
    fi
  done
  echo "$resolved"
}
```

### Icon encoding in dynamic values

`values_ui_mapping` is static — it cannot be populated dynamically. To add
folder/file icons to dynamic list entries, encode the icon into the value
the helper script prints:

```bash
echo "📁 /app/data/reports/"
echo "📄 /app/data/reports/summary.csv"
```

The main script must then strip the prefix before using the path:

```bash
clean_path=$(echo "$selected" | sed 's/^[^ ]* //')
```

### When to use each pattern

|Need                                                  |Use                                  |
|------------------------------------------------------|-------------------------------------|
|Dropdown depends on another field’s current value     |Dynamic values script                |
|Values fetched live from a local service or filesystem|Dynamic values script                |
|Simple recursive file/folder picker (no custom logic) |Native `server_file` type (see below)|
|Injecting complex data with UI labels known in advance|Runner-Generator Pattern             |
|Pre-populating values before the form opens           |Runner-Generator Pattern             |

-----

## Native File Browser — server_file type

For pure file/folder picking without custom logic, Script-Server has a built-in
`server_file` parameter type that provides recursive folder navigation natively:

```json
{
  "name": "input_file",
  "type": "server_file",
  "file_dir": "/app/data",
  "file_recursive": true,
  "file_extensions": ["pdf", "csv", "json"]
}
```

- `file_dir` — root directory (required)
- `file_recursive` — shows folder navigation UI (default: false)
- `file_extensions` — restrict to specific types (optional)
- `file_type` — `"file"` or `"dir"` to restrict selection type (optional)

Use the chained dynamic dropdown pattern instead when you need:
icon decoration, per-level filtering, or processing logic at each level.

### Uploading a file: `file_upload` and its size limit

A `"type": "file_upload"` parameter lets the user send a file from their
browser; the script receives the path of the saved copy.

- **The limit is `max_request_size` in `conf/conf.json`, in MB, default
  10.** A bigger upload (an Apple Health `export.zip`, a photo batch) is
  refused before the script starts (`src/model/server_conf.py`, applied in
  `src/web/server.py` with `set_max_body_size`). Raising it means editing
  the NAS's `conf.json`, e.g. `"max_request_size": 2048`, and restarting
  the container: `conf.json` is only read at start-up.
- **Uploads are temporary.** They're saved under `/app/temp` inside the
  container (not a NAS share) and deleted after 24 hours, so copy anything
  the script needs later into `/app/data/<subject>`.
- **For large or repeated files, skip the upload.** Have the user copy the
  file over SMB into the script's `/app/data/<subject>` folder (or a media
  library), and let the script pick it from there, e.g. with a
  `server_file` parameter (above). No size limit, and the file stays.
- Say the limit in the parameter's `description`, so a refused upload
  isn't a mystery.
- Before 3.7.0 the field looked broken on an iPad (label over the icon,
  no button, nothing shown until a file was picked); see Core Changes,
  v3.7.0. For older servers: a short `label`, and what to pick in `hint`.

-----

## Secrets

```json
{
  "name": "API_KEY",
  "description": "Your API key",
  "secure": true,
  "pass_as": "env_variable"
}
```

### Other runner fields

- `"output_files": []` — files to offer as downloads after run
- `"output_format": "html_iframe"` — preferred for rich output
- `"output_format": "terminal"` — plain stdout with ANSI support
- `"working_directory": "scripts"` — default for all scripts

-----

## Parameter Passing

- All positional args arrive as **strings** — cast manually:
  - `tonumber(arg[1])` in Lua
  - `int(args.value)` / `args.flag == "true"` in Python
- Named flags: `--flag value` or `--flag` for booleans
- `multiselect` delivers comma-separated selected values as a single string
- Env vars preferred for secrets: `os.getenv("KEY")` / `os.environ.get("KEY")`
- In Python, prefer `os.environ.get('PARAM_{NAME}')` over argv parsing —
  Script-Server sets this automatically for every parameter (v1.18+)
- All parameters are passed as both arguments AND env variables by default.
  Default env var name: `PARAM_{CAPITALIZED_NAME_WITH_UNDERSCORES}`
  Override with `"env_var": "MY_CUSTOM_NAME"` in the runner
- A parameter's `name` is its form label and may have spaces and capitals
  (`"Current category"`); there is no `label` key. `executor._to_env_name`
  transliterates, turns each run of `[^0-9a-zA-Z_]` into `_` and upper-cases:
  `PARAM_CURRENT_CATEGORY`. `${Current category}` works in another field's
  script, because `model_helper.fill_parameter_values` is a plain
  `str.replace`.
- **A cleared field arrives as an empty `PARAM_X`; its flag is dropped.**
  Checked on a real server: clearing a field that has a default gives
  `PARAM_X=""` in the environment and no `--x` on the command line. A
  field that was never sent at all (e.g. no default and never touched)
  has no `PARAM_X`. So:
  - `os.environ.get('PARAM_X') or default` turns blank into the default,
    because `""` is falsy. Use `os.environ.get('PARAM_X', default)`: the
    default applies only when the variable is absent (a standalone run),
    and blank stays blank.
  - argparse (`--x`, `default=...`) can't tell blank from not given,
    because the flag is missing either way. Read the `PARAM_` variable
    when blank has to mean "none".
  - Bash: `${PARAM_X-default}` (no colon) keeps blank; `${PARAM_X:-default}`
    doesn't. Lua: `os.getenv('PARAM_X')` is `''` when cleared, `nil` when
    absent.
  Source: `_build_env_variables` in `src/execution/executor.py` skips
  only `None` (a field not sent), and `parametersToFormData` in
  `web-src/src/main-app/store/mainStoreHelper.js` sends `""` for a
  cleared field; `build_command_args` drops empty values. Reported
  2026-11-15 from ss_energy_management as "a cleared field is not passed
  at all", but the server test showed `PARAM_X=""`; their symptom came
  from `or default`.

-----

## Admin Access Without Auth Configured

If no `"auth"` block is set in `conf/conf.json` (the common case for a
single-user home-lab NAS — no login screen at all), Script-Server still
decides who gets admin rights (the settings cog, admin.html, editing
runner configs) via a server-side check against `access.admin_users` in
`conf/conf.json` — confirmed in `src/model/server_conf.py`/
`src/web/server.py`/`src/auth/identification.py`, not assumed. With no
`access` block at all, the default is only requests from `127.0.0.1`/
`::1` (literal localhost) — a browser on the LAN, even the NAS's own
regular IP, never qualifies, with nothing in the UI hinting this is
IP-dependent. Confirmed on a real instance: a user accessing exclusively
from an iPad over the LAN (never localhost) never had admin rights,
consistent with the default and with an absent `conf/conf.json` — not a
regression from any frontend change.

Fix: `conf/conf.json` is deliberately **not** tracked in git (see
`.gitignore`) since it's NAS-local/user-specific — create it directly on
the NAS:

```json
{
  "access": {
    "admin_users": ["*"]
  }
}
```

Grants admin rights to any device on the LAN — matches this fork's
existing "safe for home lab, trusted network" posture (same trade-off
already accepted for the plaintext Secrets Store, `shell: true` dropdowns,
etc.), and the server logs `Any user is allowed to access admin page, be
careful!` on startup as confirmation it was actually parsed. Prefer
`"admin_users": ["<your IP>"]` (or `"trusted_ips"`) over the wildcard if
the NAS is reachable beyond a fully trusted LAN.

**Read only once, at process startup — `docker compose up -d` alone is
NOT enough and was confirmed NOT to pick up a conf.json change on a real
instance.** `up -d` only recreates a container whose *service definition*
changed (image, env, volume list); it's a no-op for a bind-mounted file's
*content* changing underneath an already-running container. An actual
restart is required so the Python process re-execs and re-reads the file:

```bash
docker compose restart script-server
```

Verify the fix actually took with `docker compose logs script-server 2>&1
| grep admin_users` — that startup warning line is the confirmation, not
just running the restart command. The app logs to stdout (`conf/logging.json`'s
`console` handler at root DEBUG), so `docker compose logs` reliably
captures it — an empty grep result is a real signal the config was never
re-read, not a logging gap.

-----

## Environment Variables

**Script-Server has NO UI panel for environment variables.** Two approaches:

**1. Docker environment block** — best for values that don’t change per-run:

```yaml
services:
  script-server:
    environment:
      - MY_API_KEY=abc123
      - SERVICE_URL=http://192.168.1.x:8080
```

**2. Secure runner parameter** — user enters at run time, masked in logs:

```json
{ "name": "MY_API_KEY", "secure": true, "pass_as": "env_variable" }
```

Never hardcode secrets in scripts. Always use env vars for host/URL config
so scripts are portable across environments.

**3. Secrets Store** — persistent, multiple values, no per-run re-entry, no
container restart. See below.

-----

## Secrets Store (Multi-Value, Admin-Managed, Persistent)

For secrets that many different scripts need repeatedly (a Finnhub API key,
a Paperless-ngx token, etc.) — as opposed to a one-off value entered per run
(secure runner parameter) or a single value that rarely changes for the
whole container (Docker environment block) — use the secrets store: one
JSON file, `/app/data/secrets.json`, organized as
`{product: {key: {value, updated_at}}}` (e.g. product `finnhub` holding
`API_KEY`, product `paperless` holding `TOKEN`). One file rather than one
file per service: nothing here is injected into container-level environment
the way Docker's `env_file:` would need separate files, so a product is
just a namespace inside one store, not a filesystem boundary.

**Design evolution: from two separate worlds to scripts asking first.**
The original design kept secrets and scripts deliberately apart — the
store was an admin-managed area a script could *read* but never write to
or announce itself into, on the theory that "the ability to add secrets
that are not part of a script seems strange." In practice that separation
meant a missing secret was invisible until the script actually failed on
it. The design has since moved to the opposite, and now-settled, model:
**every script looks to the store first for what it needs, and if it's
not there, the script's own request is what puts a placeholder in the
store** (self-registration via `get_secret(product, key, purpose)`, see
"Every script owns preparing for its own secret" below) — not a separate
scanner guessing from outside. The user's own framing of this: the
"clear separation" idea was the starting point, but the platform adapted
to a process where scripts look to the store first, and if it's not
there, add it as a placeholder and prompt the user to fill it in. That's
the current, intended design, not a compromise of the original one.

**Terminology: "product," not "category."** A product is the actual
service/product the secret belongs to (`gitea`, `paperless`, `finnhub`,
`adobe`...) — **one product, one real product, always**. Do not create a
grouping/topic product that bundles several unrelated providers under one
umbrella name (an earlier version of this store had a `finance` product
holding eight different providers' keys - `EOD_API_KEY`, `FINNHUB_API_KEY`,
etc. - and it caused real, repeated user confusion, see the "Real
confusion, three times" account below). If several providers are related,
give each its own product; a shared key name across them (most now use
`API_KEY`) is enough consistency.

Managed via two runners in `conf/runners/` (`secrets_manager.py` /
`secrets_viewer.py`), both backed by the shared module
`scripts/shared/secrets_store.py`:

- **Secrets Manager** — set, update, or delete one entry. Pick an existing
  or `not set yet` placeholder from a dynamic dropdown (product/key already
  carried by the selection, nothing else to fill in) - **this is how every
  secret a script needs gets set**. Only for an ad hoc secret no script
  asks for, choose the sentinel `+ CREATE NEW ENTRY` and fill in **New Product** (an
  `editable_list` field - suggests every existing product via autocomplete,
  but still accepts a typed new one, e.g. `Adobe`) and **New Key** (plain
  text, e.g. `API_KEY`) together with Value, all in the same run. The value
  field is deliberately **plain text, not `secure: true`** — see "The
  `secure` flag is one setting for two different things" below for why. No
  script in this pattern ever echoes a stored value back on its own — the
  Secrets Viewer-style confirmation shown after every run (success or
  error, reusing `secrets_viewer.render_body()` directly) only ever shows a
  character count, never the value itself, and the same confirmation lets
  you immediately verify the change and set the next entry without leaving
  the page.

  ### The `secure` flag is one setting for two different things

  `"secure": true` on a runner parameter controls two separate effects from
  one config value, confirmed in the actual source
  (`src/model/parameter_config.py`'s `value_to_str`/`get_secured_value` for
  logging, `web-src/src/common/components/textfield.vue`'s `fieldType` for
  the `<input type="password">` rendering) — there's no way to have one
  without the other via this flag. `type="password"` is also what makes a
  browser (especially iOS/iPadOS Safari) treat the field as a login password
  and offer to save/autofill it, and masked dots make it hard to proofread
  what was typed before submitting - real friction reported in practice for
  Secrets Manager's value field specifically.

  Decision made here: Secrets Manager's value parameter deliberately has NO
  `secure` flag at all, trading away Script-Server's own execution-history
  redaction (a value typed here **will** be visible to anyone who can view
  this script's past runs, unlike a genuinely `secure: true` field) for a
  plain, proofreadable input with no browser password-manager interference.
  Accepted as consistent with this fork's existing "safe for home-lab,
  trusted-network" posture (same trade-off already made for the plaintext
  Secrets Store file itself, `shell: true` dropdowns, etc.) — the runner's
  own description states this explicitly so it's a conscious choice, not a
  silent gap. Reconsider `secure: true` (accepting the masked-input/
  password-manager friction) if this NAS is ever reachable beyond a fully
  trusted network.

  ### Real confusion, three times - the field design's actual history

  Script-Server had no conditional field visibility before 3.3.0
  (`visible_if`, see Core Changes) — every parameter shows
  on the form regardless of what's picked elsewhere, so a second "only used
  if you picked X" field reads as a required next step even when it isn't.
  This drove three real, reported rounds of confusion, each fixed a
  different way - worth keeping the full history so a future redesign
  doesn't re-walk the same dead ends:

  1. **A user picked a suggested entry straight from the dropdown** (which
     already carried its own category/key) and still felt obligated to
     fill in the separate new-entry fields sitting right there on the
     form. Fixed by merging what would be multiple "only if creating new"
     fields into one `new_entry` field taking `category/KEY`, and making
     the sentinel option itself carry the instruction (`+ CREATE NEW ENTRY
     (fill in New Entry field below: category/KEY)`) rather than relying
     on a field description that's easy to skip past.
  2. **Merging into one `category/KEY` text field then hid that category
     and key were two separate concepts**, and gave no way to reuse an
     existing category without retyping it from memory (risking a silent
     `Finance`-vs-`finance` duplicate). Fixed by pushing the category
     choice into the dropdown itself: `dropdown-entries` emitted one
     `+ ADD NEW KEY TO <category>` sentinel per existing category, so
     picking one was a selection, not something typed.
  3. **Both of the above were still built around a `finance` category that
     was never really one product** - it was a grouping of eight unrelated
     providers, which broke the entire product/key mental model for that
     one case and made "Category" impossible to honestly rename to
     "Product." Root-caused and fixed properly this time, not patched
     again: `finance` was split into one product per provider (`eod`,
     `finnhub`, `alphavantage`, etc.), which let the whole "add a key to an
     existing category" sentinel mechanism from fix #2 be **deleted
     entirely** in favor of something simpler - an `editable_list` field
     (**New Product**) that suggests every real product via autocomplete
     but still accepts a typed new one, paired with a plain **New Key**
     field. Two always-visible fields instead of one, but each field now
     means exactly one thing, and category/key are never packed into a
     string a human has to parse. "Category" was renamed to "Product"
     throughout the UI, docs, and `secrets_store.py`'s own function
     signatures (`get_secret(product, key)`, `list_products()`,
     `list_product_keys()`) once every real category actually was one.

     **Cost of the fix:** the already-built `Portfolio Setup/Update Prices`
     script in `ss_finance_management` calls
     `get_secret('finance', 'EOD_API_KEY')` (the old grouped name) - it
     needs updating to `get_secret('eod', 'API_KEY')` to match. That's a
     change to a different repo, outside this session's access; flagged in
     `conf/secrets_defaults.json`'s entry for `eod` and in `ROADMAP.md` for
     whoever picks up that repo next.

  4. **The missing-secret banner's link sent the user to `+ CREATE NEW
     ENTRY`** - a query-string deep link pre-selected that sentinel and
     pre-filled New Product/New Key, found wrong in the first real NAS
     test. By then the script's own `get_secret()` call had already
     written the placeholder, and it was sitting in the Entry dropdown as
     `not set yet`; the link skipped past it and had the user create the
     same entry again by hand. Fixed by making the flow one path only:
     **a script's request writes the placeholder, the user picks it from
     the Entry dropdown, types the value.** The link now just opens
     Secrets Manager (nothing pre-filled) and the banner names the exact
     `product | KEY` entry to pick. `+ CREATE NEW ENTRY` stays, but only
     for an ad hoc secret no script asks for - nothing a script prints
     should ever point at it.
  5. **Round 4's fix left New Product/New Key/Description visibly blank
     even when picking an existing or placeholder entry** - technically
     correct (they're genuinely unused on that path, per round 4), but
     still looked like an incomplete form, and there was still no way to
     confirm the picked entry's product/key at a glance without reading
     the Entry dropdown's own text closely. Direct user request: "if
     things are known upfront then should be pre-populated." Fixed with
     `copy_from` (see "Pre-filling a Field's Value from Another Field" in
     SCRIPTING.md) - New Product/New Key/Description now visually echo
     back whatever the picked Entry line actually carries, and clear
     themselves back to blank the moment `+ CREATE NEW ENTRY` is picked
     instead (never left stale from a previous pick). This is a genuine
     Core (frontend) change, the first one this "Secrets Manager UX"
     history required - everything through round 4 was Python/JSON only.

  The lesson generalizes: minimizing field count is the right instinct
  when the merge doesn't hide a real distinction, but forcing two genuinely
  different concepts (a product name and a key name) into one delimited
  string is not the same kind of merge as removing a redundant field - it
  just moves the confusion into string-parsing. When a rename like
  "Category" → "Product" doesn't cleanly apply to every existing value,
  that's a signal the underlying data model has an exception worth fixing,
  not just a label worth avoiding. And round 4's version: when a
  mechanism already put the data where the user will look for it, send
  them there to pick it - don't build a shortcut that re-creates it.
- **Secrets Viewer** — read-only, `output_format html_iframe`, themed like
  the network device inventory viewer (now `network_inventory_viewer.py` in
  `claude/ss_network_management`). Shows product/key/last-set only, never any part
  of the actual value.

### Placeholders: the "not set yet" checklist (curated + script-registered)

`conf/secrets_defaults.json` - checked into git, a JSON list of
`{"product": ..., "key": ..., "description": ...}` objects - names
product/key pairs a script actually calls `get_secret()` for (or expects
to, once built), each with a one-line description. This is deliberately
**data, not code**: `secrets_store.py`'s `load_known_integrations()`
reads it at call time, so the expected-secrets checklist is visible and
diffable in git without opening a Python file, and it's a completely
separate file from `/app/data/secrets.json` (gitignored, NAS-local, the
real values) - nothing here is ever copied into that file, so a fresh
`git pull` that adds a new placeholder can never clobber a real stored
value.

**This is one of two sources of placeholders**, and the smaller one. The
other is **self-registration**: any `get_secret(product, key, purpose)`
call that finds nothing set records a placeholder in
`/app/data/secrets_discovered.json` (see "Every script owns preparing for
its own secret" below). `list_known_placeholders()` merges both — curated
entries win on a duplicate, since their description is hand-written —
and drops anything already set in `secrets.json`. Secrets Manager's
dropdown lists the result alongside real entries — a `not set yet` row is
selectable exactly like an already-set one, so filling one in never
requires re-typing its product/key by hand. Secrets Viewer surfaces the
same list as a **Not Yet Configured** section with a Source column
(`defaults` or `requested by a script`), so a missing credential is
visible and ready to fill in before a script fails on it.

**Add an entry to `conf/secrets_defaults.json` when you want a
hand-written description, or a placeholder visible before any script has
run** (e.g. `paperless` below, added ahead of an actual Paperless-ngx
integration script - say so in its description so it's clear nothing
reads it yet). It's no longer the only way a secret becomes visible: a
script that calls `get_secret()` with a purpose registers itself either
way. Whether self-registered entries should get a "promote to
`secrets_defaults.json`" action is still open (see `ROADMAP.md`).

**Every curated entry has a test, and the file is a platform file (2.9.0,
the user's call).** `conf/secrets_defaults.json` used to be user content
(fill-if-missing), so an existing NAS never saw new entries. It's now in
`tools/PLATFORM_FILES` and refreshed on every start, so don't edit it on
the NAS. The rule that came with it: each product in it needs a check in
**Test a Secret** (`scripts/secret_test.py`, `CHECKS`), which makes one
cheap, read-only call with the stored key and shows something real (AI
reply, live price, CPI, Paperless counts, Gitea repos, a notification).
`src/tests/secret_test_test.py` fails if a product has no check, or the
check and the file list different keys. So adding a default means adding
its check in the same commit.
- `secret_test.py` and its preload are platform files too, so they stay in
  step with the defaults file. Its runner is user content and never
  refreshed, so the Secret dropdown comes from `secret_test.py --choices`
  rather than a list in the runner.
- Lookups use `register=False`: the tester only tries what's configured.
- Keys are never shown: values are replaced, and so are masked fragments
  some providers echo (`sk-proj-****abcd`, `****abcd`). URLs are not
  secrets and stay readable.
- Alpha Vantage returns a quote even for unknown keys (checked with
  "dummy"), so its card says UNVERIFIED instead of OK.
- Verified against every live endpoint with dummy keys (each one rejected
  cleanly), and in a browser on a live server. A real success needs real
  keys, so success cards were checked with canned replies only.

Confirmed real integration (`notify.py` calls these directly):

```json
[
  {"product": "pushover", "key": "TOKEN", "description": "Pushover application token - used by Send Notification"},
  {"product": "pushover", "key": "USER_KEY", "description": "Pushover user key - used by Send Notification"},
  {"product": "prowl", "key": "TOKEN", "description": "Prowl API key - used by Send Notification"}
]
```

A **set** secret can also carry its own description, entered via Secrets
Manager's optional Description field and stored in `secrets.json` itself
(`{value, updated_at, description}`) - shown in Secrets Viewer's per-entry
table. Leaving Description blank on an update keeps whatever was already
stored, so re-setting just the value never silently wipes a description
out. A user-entered description naturally supersedes the
`secrets_defaults.json` one in the UI once a value is actually set, since
Secrets Viewer's "set" table reads live from `secrets.json`, not the
defaults file, at that point.

**Never guess a product/key name for a script you can't see the source
of.** A wrong guess is worse than no placeholder at all — it looks
configured (a value sitting in the store) while the actual consuming
script, expecting a different key, still fails. Scripts imported from a
private Gitea repo (see Import from Gitea) are the case that bites here:
their source isn't visible from outside the NAS, so confirm the exact
`os.environ.get(...)` / `get_secret(...)` calls in the real script — by
reading it directly or grepping the imported copy under `/app/scripts` —
before telling anyone which product/key to set. Self-registration (below)
makes this much less of a guessing game: once the script has run (or its
preload has loaded) on the NAS, the exact product/key it asked for is
already sitting in Secrets Manager's dropdown as `not set yet`.

### Every script owns preparing for its own secret — no centralized discovery

The essence of this platform is running scripts, so **every script that
needs a secret, whatever it is, makes its own preparations for its
`get` to succeed** - it declares the secret it needs so a placeholder
exists in the store for the user to fill in, and it points straight at
how to add it. Nothing central guesses on its behalf. This applies
uniformly regardless of how the script arrived - imported from Gitea or
added by any other means.

**What every secret-consuming script must do:**

**The workflow is always the same, for every secret:** the script's
request writes a placeholder → it shows in Secrets Manager's Entry
dropdown as `not set yet` → the user picks it there and types the value.
A script never sends the user to `+ CREATE NEW ENTRY` or asks them to
type the product/key themselves (see round 4 of "Real confusion" above).

1. **Call `get_secret()` with literal product/key names and a purpose** -
   `get_secret('sonarr', 'API_KEY', 'used by Media Library Scan')`, or
   `secrets_store.py get sonarr API_KEY "used by Media Library Scan"` from
   Lua/bash. On a miss this **self-registers a placeholder** in
   `/app/data/secrets_discovered.json` (product, key, which script asked,
   its purpose) and returns `None` as before. The secret then appears in
   Secrets Manager's dropdown and Secrets Viewer's Not Yet Configured
   list, so the user only has to pick it and type the value.
2. **Check it in the script's preload** with `missing_secret_banner_html()`
   (below). The preload runs as soon as someone opens the script, so the
   banner - and, because it goes through `get_secret()`, the placeholder -
   exist before the script is ever run. Add a preload for this if the
   script doesn't have one yet.
3. **Fail clearly on `None`** - say which entry to pick (`"sonarr |
   API_KEY"` from Secrets Manager's Entry dropdown) and to set its value,
   rather than crashing with a `TypeError` or carrying on silently with no
   credential. `secrets_store.dropdown_entry_label(product, key)` gives the
   exact text.

**Why this is per-script, and how it squares with the rejected
"auto-generated placeholders" idea.** A design that *statically scanned*
script source for `get_secret()` calls and generated placeholders from
that was considered and explicitly rejected: it could create a secret
entry not tied to a real, currently-installed script ("having the ability
to add secrets that are not part of a script seems strange"), and a
regex scan drifts from what scripts actually call. Self-registration is
the opposite design, not a variant of it - the placeholder is written by
the script's *own* `get_secret()` call, at the moment it genuinely asks,
so it's always tied to a real script and always the exact product/key it
uses. The placeholder carries names and purpose text only, never a
value, so writing it is not a security concern; it goes to a separate,
NAS-local, gitignored file rather than `conf/secrets_defaults.json` purely
so a later `git pull` of that curated file can't wipe it.

`register=False` opts a single lookup out - only for a call that isn't a
real requirement, e.g. `gitea_client.resolve_gitea_token()` resolving a key
the user just picked from a dropdown of already-stored keys (a miss there
is a stale pick, not a secret any script needs). Registration never
raises: if the file can't be written (e.g. a standalone run with no
`/app/data`), `get_secret()` just returns `None` as normal. Deleting a
script-registered `not set yet` entry in Secrets Manager removes it; if a
script still asks for it, it comes straight back on that script's next
call - which is correct, that script still needs it.

`secrets_store.py` provides the building blocks so no script hand-rolls
this:

```python
from secrets_store import missing_secret_banner_html

banner = missing_secret_banner_html('sonarr', 'IP_PORT', 'used by Media Library Scan')
if banner:
    print(banner)
    # return here if nothing downstream in this preload can proceed without it
```

`missing_secret_banner_html(product, key, purpose='')` returns `''` if the
secret is already set (so the `if banner:` guard is all a caller needs),
otherwise a themed warning `<div>` that registers the placeholder along
the way, then tells the user to **open Secrets Manager** (a link) and
**pick `product | KEY` from the Entry dropdown**. It checks the
placeholder really is listed (`is_placeholder_listed()`) before saying
so; if registration failed (e.g. `/app/data/secrets_discovered.json` not
writable), it says that instead - it never falls back to telling the user
to create the entry by hand.
`missing_secrets_banner_html([(product, key, purpose), ...])` is the same
for a script needing more than one secret, concatenating whatever's still
missing. For alternatives (either service A *or* B will do), see
`scripts/preload/notify.py`: red banners only when neither is configured,
otherwise a confirmation plus the other service's entries to pick.

**The link deliberately pre-fills nothing.** `secrets_manager_link()` is
just `/admin.html#/settings/Secrets%20Manager` (it was `/#/Secrets%20Manager`
before v2.0.0 moved Secrets Manager into the admin Settings page - see
"Where a Script Shows Up" below; the link therefore only works for admins,
the same people the server lets run Secrets Manager at all). Script-Server's router *can* pre-fill a form
from the URL's query string (`web-src/src/main-app/store/scripts.js`'s
`selectScriptByHash` / `store/index.js`'s `predefinedParameters` watcher,
keyed by parameter `name`) - an earlier version used exactly that to
pre-select `+ CREATE NEW ENTRY` with New Product/New Key filled in, and
that was the wrong workflow (round 4 above). Don't reintroduce it, for
that entry or to pre-select the placeholder: the user picks the entry from
the dropdown themselves.

**`target="_top"` on the link is required, not decorative.** A preload
using `output_format: html_iframe` renders inside a same-origin
`<iframe>` with no router of its own - a plain link would try to navigate
the iframe itself and just fail silently. `missing_secret_banner_html()`
already sets this; if you ever hand-build a similar link, don't forget it.

**Styling degrades gracefully under plain `html` output, not broken -
just plain.** The banner uses inline `style=` attributes for its
red-warning theme; Script-Server's `html` sanitizer strips those (see
Output Formats above), so under `output_format: html` this renders as
unstyled text with a working link, not a colourful banner. Use
`html_iframe` if the styling matters, same as any other custom-CSS need
in this fork.

**Reference implementation:** `scripts/preload/import_from_gitea.py` -
checks `gitea.URL` and `gitea.TOKEN` this way before its own
Gitea-specific logic (multi-token picker, live connectivity test) even
runs. Retrofitted from hand-written banner HTML with no link at all to
prove the shared helper works end-to-end, not written from scratch
alongside it. `scripts/preload/notify.py` is the second, for a script whose secrets
are alternatives rather than all required.

**Where this leaves `secret_ingredients_check.py`:** still useful, but as
a secondary, administrative audit - "did any script forget to implement
this check on itself" - not the primary mechanism. It scans for literal
`get_secret(...)`, `missing_secret_banner_html(...)` and `secrets_store.py get` calls, one line at a time, skipping whole-line
comments (usage examples in a header comment otherwise look exactly like
real calls). Keep a call's product/key on the call's own line for it to
be seen. It's a periodic report
a human runs on demand, not something proactively shown to the person
about to run the script that actually needs the secret.

### Letting a runner pick among several stored keys for one product

Some products legitimately hold more than one value under different key
names — e.g. `gitea` might need a different access token per repo, not one
token for everything. `secrets_store.py`'s generic `dropdown-product
<product>` subcommand (distinct from `dropdown-entries`, which lists
across *all* products for Secrets Manager) is the reusable building
block for this — a second dropdown's `values.script`, alongside
`list_product_keys(product)` for resolving the pick in the consuming
script:

```json
{
  "name": "token_key",
  "param": "--token-key",
  "type": "list",
  "values": { "script": "/app/scripts/shared/secrets_store.py dropdown-product gitea" }
}
```

The dropdown always includes `secrets_store.AUTO_SENTINEL` as its first
value, meaning "don't force a specific one." Resolve it as: an explicit
manual value (if the runner also has one, e.g. a `token` field) always
wins; otherwise if exactly one key is stored under that product,
auto-select it silently; if more than one is stored, require an explicit
pick (`token_key` not equal to `AUTO_SENTINEL`) and fail loudly rather
than guessing which one applies. Log which source was used
(`"gitea.MUSIC_REPO (Secrets Store)"`, `"the manually entered token
field"`, etc.) so a run's own output explains itself — never log the
value.

**When the product also holds a non-token value** (see the URL example
below), the generic `dropdown-product` would wrongly offer it as if it
were a token. Import from Gitea's actual dropdown is
`gitea_client.py dropdown-tokens`, a thin domain-specific wrapper around
`list_gitea_tokens()` (itself `list_product_keys('gitea')` filtered
through `RESERVED_GITEA_KEYS`) — same output shape as `dropdown-product`
so `resolve_gitea_token()`'s parsing is unchanged, just with the reserved
key excluded. Keep the domain-specific exclusion knowledge in the
domain's own shared module (`gitea_client.py`), not leaked into
`secrets_store.py`, which stays fully generic — see
`gitea_client.resolve_gitea_token()`/`resolve_gitea_url()` for the
reference implementation, shared across Import from Gitea's main script,
preload banner, and both dropdowns.

### Storing more than a token for one product — e.g. a service's own URL

A product isn't limited to tokens. Import from Gitea stores its Gitea
instance's base URL as `gitea.URL` alongside its token(s), rather than as
a runner form field — motivated directly by preload scripts receiving
**no parameter values at all** (see Preload Scripts above): a URL typed
into the form could never reach the preload banner anyway, so storing it
means the preload, both dropdowns, and the main script all resolve the
exact same value with no risk of a stale runner-JSON default drifting
from what's actually configured. `gitea_client.resolve_gitea_url()` is
the reference implementation — raises the same `GiteaApiError` pattern as
token resolution when unset, with a message pointing at Secrets Manager.
Add any such reserved key to `RESERVED_GITEA_KEYS` (or the equivalent set
for a different domain's shared module) so it's excluded everywhere
tokens are enumerated, and add it to `conf/secrets_defaults.json` too,
exactly like a token, so it shows up in Secrets Manager/Viewer's
readiness checklist the same way.

### Deriving an identity from a token instead of asking for it separately

If the token itself is tied to a specific identity (a Gitea personal
access token belongs to one account, same idea as a GitHub PAT), don't add
a separate "username"/"owner" field the user has to keep in sync with
whichever token they picked — call the service's own "who am I" API
endpoint and derive it. Import from Gitea used to have a manual `owner`
text field (default `"claude"`, silently wrong the moment a different
token was used); replaced with `gitea_client.list_user_repos()` calling
Gitea's `GET /user/repos`, which returns each accessible repo's real
`full_name` (`owner/repo`) already resolved for that exact token — own
repos and any orgs it belongs to, in one call, no separate identity
lookup needed for that part. `gitea_client.get_authenticated_user()`
(`GET /user`) is used separately only where a human-readable name is
actually wanted (the preload banner's "Connected as `<username>`").
Dropdown values carrying real data this way also need a way to signal
"this failed" without crashing the dropdown blank — `dropdown-repos`
prefixes every sentinel/error line with `--` specifically so the
consuming script can tell a real `owner/repo` selection apart from an
error message that might itself contain a URL (and therefore slashes) —
never assume "contains a `/`" alone means "real value" once error text is
in the mix.

**Consuming a secret from a Python script:**

```python
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
from secrets_store import get_secret

api_key = get_secret('finnhub', 'API_KEY', 'used by Portfolio Prices')
if api_key is None:  # placeholder now registered in Secrets Manager
    sys.exit('finnhub.API_KEY is not set - pick "finnhub | API_KEY" from Secrets Manager\'s Entry dropdown and set its value.')
```

**Consuming a secret from Lua/bash** (same "shell out to a Python helper"
pattern as Lua's JSON handling above) — prints just the raw value to stdout,
exit code 1 if unset (registering the placeholder, same as Python; the
purpose argument is optional but always worth passing):

```bash
API_KEY=$(python3 /app/scripts/shared/secrets_store.py get finnhub API_KEY "used by Portfolio Prices") \
  || { echo "finnhub.API_KEY is not set - pick 'finnhub | API_KEY' from Secrets Manager's Entry dropdown and set its value." >&2; exit 1; }
```

**Service URLs stored here use `http://<NAS IP>:<published port>`, never
a container name.** Script-Server runs with host networking, where Docker
container names don't resolve (found when Paperless's
`http://paperlessngx:8000` broke on the move to v2 - see Core Changes,
v2.1.0). Scripts' banners and error messages must say the same.

**Security posture — read before treating this as more than it is:**
Storage is plaintext on disk (`chmod 600` best-effort after every write,
same QNAP bind-mount chmod caveat as elsewhere in this repo) — this is the
same risk tier as a Docker environment block or a plain `.env` file already
sitting on the NAS filesystem, *not* an encrypted vault. Fine for a
home-lab, trusted-network API key; genuine encryption-at-rest with real key
management is a separate, bigger piece of work (tracked in `ROADMAP.md`'s
Ideas/Backlog) — don't assume this store provides it.

### Sending a notification from your script

Don't write your own Pushover/Prowl sender. `scripts/shared/notify_send.py`
is a platform file that sends through whichever service is set up in the
Secrets Store (`pushover.TOKEN` + `pushover.USER_KEY`, or `prowl.TOKEN`):

```python
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
from notify_send import send, NotifyError

try:
    send('Tariff Watch', 'Agile price below 5p', priority=1,
         url='https://...', purpose='used by Tariff Watch')
except NotifyError as e:
    print(f'WARN alert not sent: {e}', flush=True)   # don't fail the run over it
```

Lua/bash: `python3 /app/scripts/shared/notify_send.py --title 'Tariff Watch'
--message 'Price low' --priority 1 --purpose 'used by Tariff Watch'` (exit
0 sent, 1 not sent, reason on stderr).

- **Which service:** by default the first one set up, Pushover then Prowl.
  `service='all'` sends to every one set up; `'pushover'`/`'prowl'` forces
  one.
- **Nothing set up:** both services' secrets are registered as `not set
  yet` placeholders, with your `purpose`, and `NotifyError` names the
  entries to pick in Secrets Manager. Pass a `purpose` so the user knows
  which script wants alerts.
- **Common options:** `priority` -2 to 2 on both services (2 = emergency;
  Pushover repeats it until acknowledged), `url` for a link.
- **Provider-only options** go in a dict per provider; the other provider
  ignores them, so one call works whichever is set up:
  `pushover={'sound': 'cashregister', 'device': 'iphone', 'url_title':
  'Open', 'format': 'html', 'ttl': 3600}`, `prowl={'application': 'Tariff
  Watch'}`. Over-long text is trimmed to each provider's limits. The
  command line has the same as `--sound`, `--device`, `--url-title`,
  `--format`, `--ttl`, `--application`.
- To see a result per service (Prowl's API calls left, a Pushover
  emergency receipt), use `send_detailed()`, which returns
  `(sent, failed)` lists.
- **Try it first in Script Server › Tools › Send Notification**: it has
  every option on its form, and its banner shows which service is set up
  and your Pushover devices.
- Standard library only: nothing to install.

Added 2026-11-15 from ss_energy_management, which had written its own
Prowl sender (`energy_tariffs/prowl.py`) because the only sender was inside
the Send Notification runner's script. `scripts/notify.py` 1.5.0 now uses
`notify_send.send_pushover`/`send_prowl` itself, so the HTTP code lives in
one place.

-----

## Calling Ollama (local AI models)

Reported 2026-11-20 from ss_document_file_management (reproduced on the
live Ollama, not here: this sandbox has no Ollama). Always set
`options.num_ctx` (and `num_predict`): Ollama truncates longer prompts to
its small default context and only logs it server-side. Vision OCR:
~150 dpi pages, `num_ctx` >= 16384 (a 300-dpi page overflows 4k, HTTP
400). glm-ocr: prompt `Text Recognition:`, stop on ```` ``` ````, keep the
first reading, or it repeats until `num_predict`. SCRIPTING.md has the
example payload.

`POST /api/show` returns a `capabilities` list (`completion`, `vision`,
`tools`, `thinking`, `audio`): filter model dropdowns by it and send
`think` only to `thinking` models (ss_ollama_llm_experience, Ollama
0.34.2, 2026-11-24; not reproduced here). That repo's category is **AI**
(icon `memory`, checked in the bundled font's codepoints).

Its cloud-AI fallbacks use one Secrets Store product per provider
(`anthropic`, `openai`, `gemini`, `xai`, `deepseek`, each `API_KEY`),
registered by `paperless_ai_analysis.py` and curated in
`conf/secrets_defaults.json` since the same day.

-----

## Network Scanning Scripts Need Host Networking

A script that uses `nmap`, `arp-scan`, or reads the ARP cache to discover
*real* LAN devices will silently find nothing (or only Docker-internal
addresses) unless the container runs with `network_mode: host` in
`docker-compose.yml`. A normal bridge-networked container only ever sees
Docker's own virtual network, never the physical LAN.

Trade-off: `network_mode: host` removes network isolation for the **whole**
container, not just the one script, and makes the `ports:` mapping
meaningless (the app just binds directly to the host's port). It's a
Linux-only Docker feature. Weigh this against the isolation you're giving
up before turning it on just for one scanning script.

**Reference implementation: `claude/ss_network_management`** (Gitea) —
`network_scan.lua`, `network_label_device.py`, `network_inventory_viewer.py`,
`shared/network_inventory.py`. These replaced the bundled Network Scanner /
Network Device Labelling / Network Device Inventory examples
(`network_scanner.lua`, `label_device.py`, `view_inventory.py`,
`shared/merge_inventory.py`, `shared/list_inventory.py`), which were removed
from this repo and the image on 2026-10-25. While the image still shipped
them, fill-if-missing seeding re-created them on every start, so both sets
showed in the UI side by side. Upgraded installs keep their old copies
(the entrypoint never deletes) — remove them once on the NAS.

Parsing bugs fixed there, each reproduced against the original scripts —
check for the same in any scanner:
- arp-scan's trailing summary line parsed as a device with MAC `5`, and
  `ip neigh` `FAILED` entries as MAC `b` — accept only a full
  `xx:xx:xx:xx:xx:xx` MAC.
- Vendor names containing commas split the CSV hand-off between the Lua
  scanner and the Python merge into extra columns.
- ARP-cache entries from outside the scanned subnet got merged in.
- A later "Unknown Vendor" result overwrote a vendor already known for that
  MAC.

-----

## Storage

Two kinds of storage, two places:

| What | Where | Mount |
|---|---|---|
| Data Script-Server owns: databases, caches, reports, state | `/app/data/<subject>` (e.g. `/app/data/photos`) | the existing data mount; nothing to add |
| Libraries other apps own: photos, films, music, audiobooks | `/app/media/<library>` (e.g. `/app/media/pictures`) | one bind per NAS share, added to the compose file |

- **Media binds are writable, not `:ro`.** Every current media repo writes
  to its library (photo EXIF geotags, movie conversion, music tag saves
  and quarantine, audiobook `metadata.opf`). Make each share writable by
  the `PUID` user on the NAS.
- **Any other path outside `/app/data` needs its own bind mount** that
  the `PUID` user can write to. Without one, the script fails with
  `Permission denied`: the app doesn't run as root, so it can't create
  `/app/<x>` itself. ss_health_management hit this on its first live run.
  `/app/backups` is an existing exception, documented by the repo that
  uses it; don't add new ones without raising it here first.
- **Library paths are defaults, not hard-coded.** Put `/app/media/<library>`
  in the runner parameter's default and as the script's fallback, so a
  different mount only needs a new value.
- Never hardcode other paths.

**Check a library is really there before comparing it with stored state**
(2026-11-22, ss_photo_file_management 770f1ac, after the `/app/pictures` to
`/app/media/pictures` move; movies and audiobooks face the same move). A
moved or missing bind mount leaves an empty mount point, and
`find … 2>/dev/null` against it, or against an unreadable library, lists
nothing, exactly like a library whose files were all deleted (reproduced
here as uid 65534). The catalogue update then wiped the catalogue. Rules,
with the tested `library_problem()`/`list_files()` helpers, are in
SCRIPTING.md's Storage section: check exists/readable/not empty and stop
with "share not mounted?"; keep the listing's errors and never treat an
unreadable folder's entries as deleted; rewrite stored paths when only the
prefix moved. This complements the QNAP note above (check for a file that
only arrives through the mount): that proves the mount, this protects the
data when the check is skipped.

**Writing to users' files: assured, but not painful** (2026-11-22,
ss_photo_file_management `13e9d4f`, sabotage-tested there; SCRIPTING.md
has the steps). Trial on copies (all files, or a sample per kind of
change for bulk), one confirmation with optional only/except/detail
narrowing, a journal of old values that can undo any run including
failed files, then read back every file: only the expected tags
changed, each to its value, modified time exact. Checked here (exiftool
12.76): a full `-j -n -G1 -a` diff of an `-o` copy shows tags the format
adds by itself (GPS write on a plain JPEG added `GPSVersionID`, IFD0
resolution tags, `ExifByteOrder`). `-P` keeps the modified time only to
the second, while `stat -c %y` plus `touch -d` restores it to the
nanosecond. exiftool isn't in the image, so scripts install it with
`ensure_binary` (`libimage-exiftool-perl`).

For films, where a trial copy isn't practical (2026-11-26,
ss_movie_file_management `movie_fix_default_audio.lua`, sabotage-tested
there): compare each file's full metadata report before and after
instead. Checked here with mkvtoolnix 82: after an in-place `mkvpropedit`,
`mkvmerge -J` differed only in the edited flags. ffprobe also showed
`format.size`/`format.bit_rate` changing, because the file grew 327 bytes,
so those must be excluded.


-----

## Persistent State Across Runs (Inventories / Registries)

A script can build up state *across* runs instead of just reporting a point-in-time
snapshot — e.g. a device inventory, a backup registry, a list of processed jobs.
The pattern is the same regardless of domain:

1. **A collector script** gathers current data and upserts it into a JSON file
   under `/app/data`, keyed by a **stable identifier** — something that won't
   change between runs (MAC address for devices, not IP; a filename hash for
   backups, not a timestamp; a serial number, not a display name). Preserve any
   fields a human has already customized (e.g. a label) rather than overwriting
   them each run.
2. **An editor script** lets a human customize one entry — pick it from a
   dynamic dropdown (see Dynamic Dropdown Values via Helper Scripts) sourced
   from the same JSON file, then update just the field(s) being changed.
3. **A viewer script** renders the whole store as a table, typically via
   `output_format: html`.

```
scripts/
  collector.py              # gathers data, merges into the store
  editor.py                 # updates one entry, picked from a dropdown
  viewer.py                 # renders the store as a table
  shared/
    list_store_entries.py   # dropdown helper: reads the store, prints one line per entry
```

### Lua has no JSON library by default

Neither Lua 5.1 nor 5.4 ships with JSON support. Don't
hand-roll a JSON encoder/decoder in Lua for this. Two options:

- Write the store read/write logic in Python (stdlib `json` module) as a small
  shared helper, and have a Lua collector script call it via `os.execute`/
  `io.popen` with the scan results passed as a temp file. This is the simpler,
  lower-risk option and works fine even when the rest of the script is Lua.
  Verified this way: an `nmap`/`arp-scan` device scanner written in Lua calls a
  Python helper to update `/app/data/network_inventory.json` — now in
  `claude/ss_network_management` (`network_scan.lua` + `shared/network_inventory.py`),
  moved out of this repo; see SCRIPTING.md's "Network Scanning Scripts" for
  the parsing fixes made there.
- Or keep it in Lua with **`dkjson`, the standard Lua JSON library for every
  repo** (2026-11-21), loaded through `ensure_module.lua`. Never a bare
  `require("cjson")`: nothing installs it, and ss_finance_management's
  daily price run failed on the NAS with `module 'cjson' not found`. Movie
  and photo already used dkjson this way.

```lua
local SHARED_DIR = ((arg and arg[0] or ""):match("^(.*)/") or ".") .. "/shared/"
local ensure_ok, ensure_mod = pcall(dofile, SHARED_DIR .. "ensure_module.lua")
local json = ensure_ok and ensure_mod.ensure("dkjson", "luarocks install dkjson")
    or require("dkjson")

local function decode(text)
    local data, pos, err = json.decode(text)   -- doesn't raise on bad input
    if err then return nil, "bad JSON at character " .. pos .. ": " .. err end
    return data
end
```

  dkjson is pure Lua (no compiler); cjson is a C build, and both decode
  numbers as doubles, so cjson gains nothing on precision. Two traps,
  checked here under Lua 5.1 and 5.4: `decode` returns `nil, pos, err` on bad
  input instead of raising (so `pcall` reports success), and `null`
  decodes as `nil` unless `json.null` is passed as the third argument.

**A Lua JSON library (`dkjson`, and `lua-cjson` too) silently loses
precision on large integer IDs** — JSON numbers decode as Lua
floats/doubles, so a 64-bit value like an `mkvmerge -J` track UID
(`17386562085573927355`) comes back as `1.7386562085574e+19`. Not
mkvtoolnix-specific — this bites any ID past 2^53 (API resource IDs,
snowflake-style IDs...). If a script needs to pass such an ID back out
verbatim (into a shell command, another API call), extract it from the
raw JSON **text** as a string instead of trusting the decoded number, or
use an addressing scheme that avoids large integers entirely (e.g.
`mkvpropedit`'s ordinal `track:aN` instead of `track:=<uid>`). Confirmed
directly in `ss_movie_file_management`, real `mkvmerge -J` output, a real
Lua interpreter.

### Escape user-supplied text before rendering as HTML

If an editor script lets a human type free text (a label, a note) and a viewer
renders it with `output_format: html` or `html_iframe`, escape that text before
embedding it (Python: `html.escape()`). `html` format sanitizes scripts/CSS
links, but don't rely on that alone — escape at the point you build the markup.

-----

## Preload Scripts — Info Banner Before the Form

A runner can show a banner on the script's page — drawn **under the Execute
button**, not above the form (`script-view.vue`: the preload `LogPanel` comes
after `.actions-panel`), so scripts and guides call it "below" or "under
Execute" — populated by running a
separate command/script the moment the page opens — before any parameter is
set or Run is clicked. Good for precondition checks, warnings, or context that
would otherwise bloat the `description` field.

```json
{
  "preload_script": {
    "script": "/app/scripts/shared/check_something.sh",
    "output_format": "html"
  }
}
```

- `script` — a command string, executed directly (see below). Can be inline
  (`"echo '...'"`) or a path to a separate file, exactly like a dynamic
  dropdown's `values.script`.
- `output_format` — same options as a script's own output (`terminal`, `html`,
  `html_iframe`), independent of the main script's format.

### Critical differences from a dynamic dropdown's `values.script`

- **No `shell` option exists.** Only `script` and `output_format` are read —
  it always executes directly (no shell), never via `shell: true`. Pipes,
  `&&`, `$VAR` expansion, etc. won't work in the command string directly. If
  you need real shell behavior, invoke `bash -c "your pipeline here"` as the
  command itself (this exact pattern is used in script-server's own test
  suite).
- **No stdin.** A preload script cannot read input, so it can't implement
  anything interactive — that has to live in the main script itself (see
  "Runnable standalone from terminal AND inside Script-Server" above: a
  confirmation prompt needs to work even when there's no preload banner at
  all, i.e. run standalone from a terminal).
- **Purely informational, never blocking.** It cannot prevent the main script
  from running. If a precondition actually matters, the main script must
  re-check it itself rather than trusting the banner.
- **Failure is visible, not silent (since 2.9.0).** A non-zero exit, or a
  script that can't start (no execute bit), shows "The banner script
  failed" and the reason where the banner would be. Before 2.9.0
  `_send_preload_script` only logged an `ExecutionException` and let any
  other error kill its thread, so the page just showed no banner. Write it
  as carefully as any other script, and call it through its interpreter.

### Where the preload script should live

Since `script` is just a command string, the path of least resistance is
dropping a new file into `scripts/shared/` — but that gives one runner two
script files with unrelated names, breaking the Matched Pair convention's
naming alignment (seen in practice: an early version pointed `preload_script`
at `check_jq_preload.sh` while the main script was `preload_demo.py` — two
unrelated names for one runner). The right choice depends on what the preload
is actually for:

1. **Inline**, for a one-line static message (`"script": "echo '...'"`).
2. **The main script itself, with a flag** — ONLY when the preload content is
   genuinely a subset/mode of what the main script already computes (a true
   self-referential case, e.g. `motd.py` rendering its own stats as `--html`
   for the banner and as an ANSI report when actually run):
   ```json
   "preload_script": { "script": "/app/scripts/motd.py --html", "output_format": "html" }
   ```
3. **A standalone file under `scripts/preload/<name>.<ext>`, using the same
   `<name>` as the main script** — this is the common case, not the
   exception. A preload script's real job is preparing the user for what
   they're about to configure and run: current defaults, live context ("3
   devices already in inventory", "last backup was 2 days ago"), warnings —
   content that's genuinely different from the main script's own logic, not
   a mode of it. Putting it in `scripts/preload/` keeps `scripts/shared/` for
   actually-shared dynamic-dropdown helpers, and matching the base name
   (`scripts/preload/network_scan.sh` for `scripts/network_scan.lua` +
   `conf/runners/network_scan.json`) keeps all three files aligned by name
   despite living in different folders.

Real example in this repo: `scripts/preload/motd.py` (live system stats banner)
and `scripts/motd.py` (a "Script Ingredients Check" auditing every runner for
missing script/preload files, grouped and collapsible via `<details>`) are
deliberately different scripts, not a self-referential flag toggle — the
preload's job here is genuinely different content, matching case 3 above,
not case 2.

4. **Another runner's own script, pointed at directly** — when the desired
   preload content isn't a subset of *this* runner's own logic (ruling out
   case 2) but is *exactly* what a separate, independently-existing runner
   already does as its whole job, don't duplicate that rendering logic into
   a new `scripts/preload/<name>` file (case 3) — just point `preload_script`
   straight at the other runner's script:
   ```json
   "preload_script": { "script": "/app/scripts/secrets_viewer.py", "output_format": "html_iframe" }
   ```
   Real example: **Secrets Manager**'s banner shows what's already in the
   store before you change anything, by reusing **Secrets Viewer**'s script
   directly rather than re-implementing the same store-rendering logic a
   second time — one place to fix if the store's schema ever changes, and
   the preload always stays in sync with what running Secrets Viewer
   standalone actually shows. Only safe when the reused script is already
   preload-compatible on its own merits (no required arguments, no stdin,
   side-effect-free) — true here since Secrets Viewer is read-only by design.

### Which scripts get a preload (SCRIPTING.md 2.33.0)

The user's call, 2026-12-14: **every key script has a preload** (its
Overview, anything needing a secret, folder or service, the main
import/sync/report runners), saying whether it can run and the context
for this run. And **a read-only script with few or no fields runs itself
as its preload** (case 2), so its result is there on opening with no
Execute. Why the limits in SCRIPTING.md: `_send_preload_script` runs
`run_preload_script()` on every config websocket open, i.e. every page
visit, with no confirmation and no field values (`process_invoker.invoke`
of the bare command). So only read-only scripts, falling back to their
own defaults (matching the runner's), a few seconds at most (else show a
copy saved by Execute, with its age), and never one that writes,
imports, notifies or calls a paid API.

**Showing the last runs** (from ss_ollama_llm_experience, 2026-12-16,
source-checked here). `executor._build_env_variables` sets
`EXECUTION_ID` unless a parameter already uses that env name, and the
main-app router's `/history/:executionId` (`executions-log-page`) shows
that run, so a banner can link `/#/history/<id>` (`target="_top"`).
`ExecutionLoggingService.start_logging` writes the header `id`,
`user_name`, `user_id`, `script`, `start_time` (ms), `command` (from
`get_secure_command`, so secure values masked) and `output_format`;
`_write_post_execution_info` adds `exit_code` at the end. Values passed
only as `PARAM_` env variables aren't in it, so a script that wants
"what was asked" saves it itself, keyed by `EXECUTION_ID`. SCRIPTING.md
"Showing the last runs"; `script_server_status.run_history()` reads the
same headers.

-----

## Asking for Input While a Script Runs

Scripts **do** get input. While a run is going, the run console shows an
input box (`your input >>`) under the output, for every output format
including `html_iframe`. Each line typed there is sent to the script's
stdin (`ScriptStreamSocket` in `src/web/server.py`, the input panel in
`script-view.vue`). Only the main script gets this: a preload or a
dropdown script has no stdin.

- **It's a pseudo-terminal by default on Linux.** `requires_terminal`
  defaults to true, so `isatty()` is true and prompts behave as in a
  shell. Set `"requires_terminal": false` in the runner for a plain pipe.
- **Always read with a timeout and a safe default.** Nobody types during a
  scheduled run, so a bare `input()`/`read` waits forever. Time out to
  the safe choice (preview, skip, no) and say so in the output.
- **Prefer a `confirm` list parameter for one up-front yes/no.** It's on
  the form, works when scheduled, and is recorded in the run's history.
  Keep console prompts for questions that only make sense mid-run (per
  item, or after showing a preview).

Python (checked through a pipe and a pseudo-terminal, answered and not):
```python
import select, sys

def ask(prompt, timeout=120, default='n'):
    print(prompt, flush=True)
    ready, _, _ = select.select([sys.stdin], [], [], timeout)
    if not ready:
        print(f'(no answer in {timeout}s - using "{default}")', flush=True)
        return default
    return (sys.stdin.readline().strip() or default).lower()
```
Bash: `read -r -t 120 answer || answer=n`. Lua has no read timeout of its
own; use `io.popen` on that bash line, or a `confirm` parameter.

-----

## Output Formats

- `terminal` — plain stdout, ANSI colour codes supported
- `html_iframe` — full HTML/CSS/JS rendered inline, no sanitisation
- `html` — sanitised HTML (no scripts or CSS links)
- `text` — a real, distinct 4th format, confirmed in `script_config.py`'s
  `OUTPUT_FORMATS = [OUTPUT_FORMAT_TERMINAL, 'html', 'html_iframe', 'text']`
  and the frontend's `TextOutput.js` (a bare `<code>` element) versus
  `terminal`'s full ANSI-aware `TerminalOutput.js` - not an alias for
  `terminal`, not something to avoid. No ANSI escape-code interpretation
  at all (raw codes show as literal garbage) and no inline image support
  (`TextOutput.js` logs a console warning if attempted). Use only when
  output is genuinely plain text that must never be misread as ANSI.

### Terminal colours: which ANSI codes are readable

The `terminal` output panel is **light grey, `#EEEEEE`** (`--surface-color`
in `web-src/src/assets/css/shared.css`; the indigo `theme.css` doesn't
change it). Each ANSI code is drawn in a fixed colour from
`web-src/src/assets/css/bash_styles.css`, picked for a dark terminal, so
several are close to invisible here. Only the 16 basic colours plus bold
(`1`), dim (`2`) and underline (`4`) work: 256-colour (`38;5;n`) and
true-colour (`38;2;r;g;b`) codes are ignored.

**Use these for these jobs:**

| Content | Code | Shown as | Contrast on `#EEEEEE` |
|---|---|---|---|
| Normal text | none (or `0`) | near-black | 13.6 |
| Title / section heading | `1;34` bold blue | `#1976D2`, closest to the theme | 4.0 |
| Important / must-read | `1;30` bold black | `#000000` | 18.1 |
| Success / OK / done | `1;32` bold green | `#689F38` | 2.7 (needs bold) |
| Warning / needs attention | `1;35` bold magenta | `#D81B60` | 4.3 |
| Error / failed | `1;31` bold red | `#F44336` | 3.2 |
| Values, paths, names to pick out | `36` cyan | `#0097A7` | 3.0 |
| Secondary: timestamps, DEBUG, hints | `90` dark grey | `#616161` | 5.3 |
| Highlighted badge (e.g. `WARN`) | `30;43` black on yellow | `#000` on `#FDD835` | 15+ |

**Don't use these for text:** `33` yellow (1.2), `93` light yellow (1.0),
`97` white (1.2) and `37` light grey (1.6) are effectively invisible, and
the other light/bright colours (`91`, `92`, `94`, `96`, `95`) are too
faint (1.5 to 2.6). This is why warnings aren't yellow here: yellow only
works as a **background** behind black text (the badge row). For grey, use
`90`, never `37`.

**Script Server 2.3.2+ darkens the faint colours** through the default
indigo `theme.css`, so existing scripts that use yellow or the light
variants become readable (yellow shows as dark gold, white as dark grey).
Still follow the table above: the figures in it are the built-in colours,
which is what any other theme, or an install with an older `theme.css`,
shows.

Keep colour as a second signal, not the only one. Start a line with a word
such as `OK`, `WARN` or `ERROR` too, so it still reads in Copy/Download
(plain text) and for anyone who can't tell red from green. Reset with `0`
at the end of every coloured span (`\033[1;31mERROR\033[0m ...`).

**Links from an `html_iframe` page to another runner** (2026-11-21, from
ss_finance_management's Overview): `HtmlIFrameOutput.js` writes the output
into the iframe's `srcdoc` and sets no `sandbox`, so the page is
same-origin and `<a href="/#/<encodeURIComponent(name)>" target="_top">`
navigates the top page to that runner (`/:scriptName` in the main-app
router). Settings runners are `/admin.html#/settings/<name>`, the same
form `secrets_store.secrets_manager_link()` has used since 2.0.0. If a
future change adds a `sandbox` attribute to that iframe, it must keep
`allow-top-navigation-by-user-activation` and `allow-same-origin`, or
these links break.

**Progress indicators in html_iframe:**
CSS spinners never self-terminate. Pattern for live progress feedback:

1. Emit `<span class="spinner" id="spin-x"></span>` with the phase label
1. Do the work
1. On success emit `<script>document.getElementById('spin-x').className='done';</script>`
1. Define `.done::after { content: '✓'; color: green; }` in the page `<style>` block

**Note on iOS/iPadOS:** `html_iframe` output renders correctly on desktop.
On iOS/iPadOS, avoid copy-pasting code from rendered HTML output — use
`terminal` format or plain code blocks for anything the user needs to copy.

**Copy/Download buttons now work for `html_iframe`** (fixed in this fork,
see Core Changes below). Copy extracts the visible text of the rendered
iframe; Download saves the actual rendered HTML document (`.html`), not a
`.txt` file — reopening it in a browser looks the same as the on-screen
output.

-----

## Core Changes (Fork Divergence from Upstream)

Almost everything in this repo is "Admin scripts" — runner JSON + a
standalone script under `scripts/`, added without touching script-server's
own source. That's the default, low-risk way to extend this platform (see
`ROADMAP.md`'s effort classes). Occasionally a real bug lives in
script-server's own frontend/backend (`src/`, `web-src/`) and can only be
fixed there. Those are logged here — each entry says exactly what changed,
in which files, and why — because they're easy to lose track of on a
`git pull`/rebase from upstream `bugy/script-server`, and a full Docker
image rebuild (not just a scripts/conf file copy) is required to pick them
up.

### 2026-09-06 — Copy/Download buttons did nothing for `html_iframe` output

**Symptom:** running any script with `"output_format": "html_iframe"`
(e.g. MOTD's Script Ingredients Check), the log panel's Copy and Download
buttons produced nothing — no clipboard content, no file, no error.

**Root cause:** `HtmlIFrameOutput.js`'s `.element` is the outer `<iframe>`
tag. The rendered content actually lives in the iframe's own
`contentDocument`, a separate DOM document. `downloadLog()` read
`element.innerText`/`.textContent` directly off the `<iframe>` tag (always
empty for an iframe), and `copyLogToClipboard()`'s underlying
`Range.selectNodeContents()`/`window.getSelection()` calls used the *main
page's* `document`/`window`, which can't select across into a same-origin
iframe's separate document either.

**Fix:**
- `web-src/src/common/utils/common.js` — `readUserVisibleText(elem)` (now
  exported) resolves the document/window from `elem.ownerDocument`/
  `defaultView` instead of the global `document`/`window`, so it works
  correctly for elements inside an iframe. `copyToClipboard()` was
  simplified to take a plain string instead of a DOM element — extraction
  is now each Output class's job (see below), not the clipboard utility's.
- Every Output class (`TerminalOutput.js`, `TextOutput.js`, `HtmlOutput.js`,
  `HtmlIFrameOutput.js`) gained a `getText()` method returning its visible
  text — for `HtmlIFrameOutput` this reads from `contentDocument.body`.
- `HtmlIFrameOutput.js` additionally gained `getHtml()`, returning
  `contentDocument.documentElement.outerHTML` — the full rendered document.
- `web-src/src/common/components/log_panel.vue` — `copyLogToClipboard()`
  now calls `this.output.getText()` and passes the string to
  `copyToClipboard()`. `downloadLog()` uses `getHtml()` when the current
  Output class provides one (i.e. only for `html_iframe`), saving a real
  `.html` file; otherwise it falls back to `getText()` and saves `.txt`,
  matching prior behaviour for `terminal`/`text`/`html`.

**Result:** Copy still extracts plain text for every format, unchanged for
`terminal`/`text`/`html`. Download now saves a genuine, reopenable `.html`
file for `html_iframe` scripts instead of an empty/plain-text one.

**Deploying this fix:** since it changes compiled Vue frontend source
(`web-src/`), a file copy + `chmod` is not enough — the Docker image must
be rebuilt (`docker compose up -d --build`) so `npm run build` recompiles
`web-src/` into `web/`.

### 2026-09-06 — Slim "auto-hide" sidebar rail for desktop

**Motivation:** the main script-running UI's left sidebar was a fixed
300px, always docked, with no way to reclaim that width for script
output/parameters on desktop. A collapse mechanism already existed for
mobile (`<992px`, sidebar fully hides off-canvas, hamburger button brings
it back as an overlay) but nothing above that breakpoint.

**Design:** extended the existing mobile mechanism to desktop rather than
building a true VS-Code-style icon-per-item rail — scripts/groups have no
icon data today, so a real icon rail would need new iconography (auto
avatars or a new runner JSON field), a separate, bigger piece of work.
Instead: a persistent 56px slim rail with a single menu-toggle icon,
in normal document flow (not hidden, unlike mobile) so it always stays
reachable; clicking it expands the full sidebar as a temporary overlay on
top of content (not a layout push) with the same dark backdrop as mobile;
clicking outside it, or navigating to a script (reusing the existing
`router.afterEach` hook that already auto-collapses on mobile), snaps it
back to the rail. A pin icon in the expanded sidebar's header lets a user
turn rail mode off entirely, reverting to the original always-docked
behaviour — persisted in `localStorage` (`sidebarRailMode`), default on.

**Files:**
- `web-src/src/common/components/AppLayout.vue` — added `railMode` state
  (persisted), `isRailCollapsed`/`isRailOverlay`/`sidebarClasses`
  computeds, `toggleRailMode()`. The sidebar slot is now a **scoped
  slot**, passing `railCollapsed`/`railMode`/`onToggleExpand`/
  `onToggleRailMode` down to whatever fills it (Vue scoped-slot props use
  the exact key as written on the `<slot>` binding, unlike component
  props which auto-convert kebab-case - bound them in camelCase directly
  to avoid a real mismatch bug here). New CSS: `.rail-collapsed` (56px,
  static, in-flow) and `.rail-expanded` (`position: fixed`, 300px,
  elevated z-index) plus a `.sidenav-overlay.rail-overlay` backdrop
  variant scoped separately from the pre-existing mobile-only overlay
  styling so neither interferes with the other.
- `web-src/src/main-app/components/MainAppSidebar.vue` — new
  `railCollapsed`/`railMode` props; renders just the toggle button when
  collapsed, otherwise the existing full content plus a pin/unpin icon in
  the header.
- `web-src/src/main-app/MainApp.vue` — destructures the new scoped-slot
  props and wires them into `MainAppSidebar`.

**Scope:** only the main script-running UI (`MainApp.vue`) uses
`AppLayout.vue` - the admin panel (`admin.html`) has its own separate
layout and is unaffected.

**Verified:** `vue-cli-service build` compiles cleanly. Full interactive
verification wasn't possible in this environment (no live backend to run
the actual app against), so the exact CSS/JS state-transition logic was
reproduced in a standalone HTML/JS mock and checked visually via
Playwright screenshots for all four states: rail-collapsed, expanded via
the rail icon (overlay + backdrop), collapsed again via clicking the
backdrop, and pinned open (rail mode off, classic docked layout). **Ask
for a live-browser check on the real NAS instance before considering this
fully verified** - genuine Vue reactivity/router-integration bugs
wouldn't show up in a static mock.

**Deploying this fix:** same as above — Vue frontend source changed, so
`docker compose up -d --build` is required, not just a file copy.

### 2026-09-06 — Sidebar rail follow-up: invalid Material Icons names broke the header layout

**Symptom, confirmed on the real NAS instance** (exactly the live-browser
check the entry above asked for): the server name in the sidebar header
was squeezed down to its first visible letter, and the admin settings cog
appeared to have been "replaced" by the GitHub link.

**Root cause:** the two new icon names used for the pin/auto-hide toggle -
`push_pin` and `keyboard_double_arrow_left` - do **not exist** in this
project's bundled icon font (`material-design-icons@3.0.1`, the classic
932-icon set predating Google's newer Material Symbols, where both of
these names were later added). Confirmed directly against the installed
package's `iconfont/codepoints` file, not assumed. Effect in a real
browser: Material Icons is a ligature font — you write the icon's plain
English name as literal text and the font's own OpenType ligature table
substitutes it for a glyph; there's no CSS `content:` fallback involved.
`push_pin` matched no ligature at all and rendered fully invisible
(no glyphs exist for plain ASCII letters in an icon-only font, no
fallback font was specified). `keyboard_double_arrow_left` partially
matched — the font substituted just the `keyboard` prefix into an
unrelated keyboard glyph, then rendered the remaining ~18 characters as
invisible-but-still-space-reserving `.notdef` glyphs. Both cases silently
consumed real horizontal width in the header row without showing any
visibly broken text to hint at the cause - it just looked like everything
else got squeezed for no visible reason, including pushing the
admin/GitHub link link partially out of its usual space.

**Lesson for future icon choices:** always confirm a `material-icons`
name against this project's actual bundled font before using it -
`grep <name> web-src/node_modules/material-design-icons/iconfont/codepoints`
after `npm install` in `web-src/`, or cross-check every icon name already
used in `web-src/src` against that file in one pass:
```bash
comm -23 \
  <(grep -rohE 'class="material-icons[^"]*">[a-z_]+' web-src/src --include=*.vue | sed -E 's/.*>//' | sort -u) \
  <(cut -f1 -d' ' web-src/node_modules/material-design-icons/iconfont/codepoints | sort -u)
```
An empty result means every icon name in use is valid. A name existing in
newer Google documentation/Material Symbols is not sufficient proof it
exists in *this* older bundled set.

**Fix:** swapped to `lock_open`/`lock` (confirmed present in the
codepoints file, and confirmed rendering as correctly-sized real glyphs
against the actual bundled font file via a Playwright screenshot) for the
same pin/auto-hide toggle. Also hardened `.pin-toggle-button` in
`MainAppSidebar.vue` with a fixed 24x24 box and `overflow: hidden` so a
bad icon name in the future degrades to a small blank square instead of
blowing out the whole header row's width again.

**Verified:** ran the cross-check command above against every icon name
in `web-src/src` post-fix - no other invalid names found anywhere in the
codebase. Re-rendered the actual header markup against the real bundled
font file via Playwright, confirming the server name now truncates
reasonably (e.g. "My Home N...") rather than collapsing to one letter,
with both icons rendering as small, correctly-sized glyphs.

### 2026-09-07 — iPad Safari silently mangled a typed text-field value

**Symptom, reported directly from the real NAS instance (iPad browser,
the only way this fork is ever accessed):** typing `EOHD` into a plain
text parameter (Secrets Manager's "New Entry" field) submitted as `Eohd`
- no error, no visible change on screen while typing, the value was just
silently different from what was typed by the time the form posted.

**Root cause:** `web-src/src/common/components/textfield.vue`'s `<input>`
sets no `autocapitalize`, `autocorrect`, or `spellcheck` attribute, so
every plain-text parameter falls back to the browser's own defaults.
iOS/iPadOS Safari's default for a text input is `autocapitalize="sentences"`
plus autocorrect on - exactly the combination that can re-case or "correct"
a short all-caps token a human typed deliberately (a category name, an API
key fragment, a hostname) into something else, with nothing in the UI to
show it happened. This is a plain `type="text"` field, not the masked
`secure`/password-manager issue documented in the Secrets Store section
above - a different iOS input quirk hitting a different field type.

**Fix:** added `autocapitalize="off"`, `autocorrect="off"`, and
`spellcheck="false"` to the `<input>` in `textfield.vue`. Applies to every
plain-text parameter across every runner (category/key combos, hostnames,
manual tokens, file paths) - none of these are natural-language input, so
there's no case where autocapitalize/autocorrect was ever doing something
wanted, only cases where it silently could have been doing harm.

**Verified:** `vue-cli-service build` not run in this environment (no
`node_modules` installed here) - this is a static attribute addition to a
single `<input>` element with no logic change, but **still needs a
live-iPad check on the real NAS instance** before being considered fully
verified, per this fork's own standing rule for frontend changes that
can't be exercised against a live backend.

**Deploying this fix:** same as every other `web-src/` change in this
log - `docker compose up -d --build` is required, a file copy is not
enough.

### 2026-11-11 — v2.0.0: Settings tabs, Category > Group > Script sidebar

The design is described under "Where a Script Shows Up" above. Files:

**Backend (Python):**
- `src/model/script_config.py`: `ShortConfig.category`/`.placement`, both
  parsed in `read_short`, with `PLACEMENT_SETTINGS`.
- `src/config/config_service.py`: `list_configs` gains `mode='settings'`,
  the default mode excludes settings runners, and `_can_access_script`
  enforces admin-only.
- `src/config/category_service.py` (new): reads and extends
  `conf/categories.json`.
- `src/web/server.py`: `GET /scripts` returns `category` (canonical
  spelling), `placement`, `categories` and `uncategorised`.
- Tests: `tests/category_service_test.py` (new), placement tests in
  `tests/config_service_test.py`, and `tests/web/server_test.py` updated
  for the new fields.

**Frontend (Vue):**
- `main-app/utils/categories.js` (new, tree building/ordering).
- `common/components/CategoryIcon.vue` (new).
- `main-app/store/scripts.js` (`categoryTree` getter).
- `MainAppSidebar.vue` (rail icons; owns the open category/group because
  `ScriptsList` isn't rendered while collapsed).
- `ScriptsList.vue` (rewritten), `ScriptListCategory.vue` (new),
  `ScriptListItem.vue` (search breadcrumb).
- Admin side:
  - `admin/AdminApp.vue`: tab bar without `M.Tabs`. Its JS indicator only
    measures tabs present at mount, and these arrive later. The bar scrolls
    sideways, hides its scrollbar, and the active tab is underlined via
    `box-shadow`.
  - `admin/router/router.js` (`/settings/:scriptName`).
  - `admin/components/settings/SettingsScriptPage.vue` (new).
  - `admin/store/settings-runner-store.js` (new): a second Vuex store built
    from the main app's own store modules, injected via the component-level
    `store:` option. The admin store already owns `scripts`/`scriptConfig`
    with a different shape, so reusing `MainAppContent`/`ScriptView`/
    `ScriptHeader` unchanged needs their own store under the names they
    expect. Plain-object module state is deep-cloned, because two stores in
    one page would otherwise share e.g. `auth` state.
  - Config editor: Category field and "Settings tab (admin only)" checkbox
    in `ScriptConfigForm.vue`, and each script's location in
    `ScriptsList.vue`.

**Verified:**
- `vue-cli-service build` is clean (only the pre-existing `>>>`/Sass
  deprecation warnings).
- Python suite passes.
- Driven with Playwright against a real local server (not a mock), at
  desktop and iPad Mini sizes: rail icons, open-category-from-rail, nested
  groups, Uncategorised ordering, search breadcrumbs, pinned mode, all three
  Settings tabs including Secrets Manager's preload, and the config form.

**Still needs a live-iPad check on the real NAS**, per this fork's standing
rule.

**Deploying — two things a plain rebuild does NOT do:**
1. `docker compose up -d --build` is required (frontend changed).
2. **Runners are user content (fill-if-missing), so an existing NAS keeps
   its old `import_from_gitea.json`/`install_package.json`/
   `secrets_manager.json` and every other runner in `conf/runners/`.**
   Without the new `placement`, those three stay in the sidebar and the
   Settings bar shows no script tabs. Copy the updated runner JSONs from
   this repo into `/share/conf/runners/` (or delete the old ones and
   restart, so they re-seed). `conf/categories.json` is new, so it seeds
   itself. `secrets_store.py` is a platform file and updates itself.

### 2026-11-11 — v2.0.0: theme, visible version, "What's new" page

- **Theme:** `samples/themes/indigo/theme.css` is this fork's default look. The
  image seeds it to `/app/conf/theme/theme.css` (fill-if-missing). This uses
  upstream's own hook: every page loads `theme/theme.css` after the built-in
  CSS, and `ThemeStaticFileHandler` returns an empty body when the file is
  missing. No upstream CSS was edited. **To recolour, use Settings ›
  Customisation (3.3.0+), or edit `/share/conf/theme/theme.css` and reload
  the browser.** No rebuild or
  restart is needed. An empty file gives upstream's teal back, and
  `samples/themes/orange|dark` are alternatives. Every colour in the Vue app
  goes through the CSS variables in `web-src/src/assets/css/shared.css`; none
  is hard-coded, as of v2.0.0.
- **Terminal colours (v2.3.2):** the indigo `theme.css` also overrides the
  ANSI text colours from `bash_styles.css` (yellow, white, light grey and the
  bright variants were near-invisible on the `#EEEEEE` panel). Selectors are
  `html body span.text_color_*`, which outrank the built-in rules whichever
  file loads last. Background colours are untouched. An existing install
  keeps its old `theme.css` (fill-if-missing), so copy the block in by hand.
- **Known gap:** script `html_iframe` output can't see the theme, because an
  iframe is a separate document. These scripts hard-code the old teal:
  `secrets_viewer.py`, `secret_ingredients_check.py` and the
  `import_from_gitea`/`notify` preloads. Tracked in `ROADMAP.md`. Since
  3.4.0 `script_server_status.page_colours()` reads Customisation's
  `appearance.json` (including Automatic dark mode), and the Overview and
  MOTD use it.
- **Version:** `version.txt` at the repo root, copied into `/app` by the
  Dockerfile. It's read by upstream's existing `tool_utils.get_server_version`
  and served in `GET /conf`. Before this the fork had no `version.txt`, so the
  server ran as "custom version". It's shown at the bottom of the sidebar and
  on the right of the admin header.
- **Changelog:** `CHANGELOG.md` at the repo root, also copied into `/app`. It
  is served by the new `GET /changelog` (`GetChangelog` in `server.py`) and
  rendered with `marked` + `DOMPurify` at `#/changelog`
  (`main-app/components/changelog/`). Both version links open it.
- **Rule from now on:** every release bumps `version.txt` and adds a
  `CHANGELOG.md` entry **in the same commit**. Write entries for the person
  using the UI ("what changed for me"), not as a file list; file lists
  belong in this Core Changes log.

### 2026-11-11 — v2.1.0: Gitea token pre-fill, import report, one-tap update, deploy/

**Import from Gitea** (`scripts/import_from_gitea.py` 5.1.0, runner 5.1.0,
preload 2.2.0, `scripts/shared/gitea_client.py`):
- **Token pre-fill:** the `token_key` field defaults to
  `gitea_client.py default-token`, which prints the dropdown line for the
  most recently set token. A list parameter's default must match one of
  its values exactly, so both commands build the line with
  `token_dropdown_line()`. The preload checks that same token instead of
  stopping when several are stored.
- **Preload repo table** (`list_user_repo_details()`): each repo's Gitea
  `updated_at`, default branch, and what's imported here, from the state
  file. It flags "Gitea has newer changes".
- **Why times aren't in the Repo dropdown itself:** Script-Server re-runs
  a list's values script when the execution starts and rejects a value
  that's no longer in the list. A dropdown value carrying "updated 14:02"
  would fail the moment you pushed between opening the form and pressing
  Execute, which is exactly the testing loop. Values stay plain
  `owner/repo`.
- **Report:** one row per file, with installed → Gitea version (runner
  `_version`, script `Version:` within the first 4 KB), the last commit
  that touched it, and a status: NEW / UPDATE / CHANGED / SAME / OLDER /
  REMOVED. OLDER prints a wrong-branch warning. The clone is now a full
  single-branch clone, without `--depth 1`, because per-file
  `git log -1 -- <path>` needs the history. The last output line is
  `SUMMARY: owner/repo @ sha (time): ...`, which the update button shows.
- **State file** (`data/gitea_import_state.json`): each source now also
  records `url/owner/repo/branch/commit/commit_time/imported_at`, the
  token key **name** (never the value), and `update_parameters`: exactly
  what to POST to re-run that import. The import script owns that format.
  On a repeat import whose `token_key` is the auto sentinel, it reuses the
  key recorded for that source, so it can't pick the wrong one of several
  tokens.

**One-tap update (Core change):**
- `src/features/gitea_origin.py` (new) reads the state file from
  `<cwd>/data`. That's `/app/data`, because `launcher.py` chdirs to its
  own folder.
- `ConfigService.find_runner_relpath()` (admin only), and
  `GET /admin/scripts/<name>/origin` → `{"origin": {...} | null}`.
- `web-src/src/main-app/components/scripts/GiteaUpdateButton.vue` (new),
  added to `ScriptHeader.vue`, so it's in the user view and the Settings
  tabs alike. Admins only, and only when an origin exists.
- **How the button runs an update:** it posts `executions/start` for
  `Import from Gitea` with the origin's `updateParameters` (apply on, so
  no dry run, as the user asked). It polls `executions/status`, reads the
  log via `history/execution_log/long`, toasts the `SUMMARY:` line (or the
  error plus a link to the log), cleans the execution up and dispatches
  `resetScript` so the new runner shows.
- Imports recorded before 5.1.0 get a synthesised
  `manual_repo` + `main` + apply.

**Fresh install / deploy:**
- The root `docker-compose.yml` was removed. It built and mounted
  `/share/conf` etc. from wherever it ran, which created stray `/share/...`
  folders on the NAS root and crashed on host port 5000.
- In its place:
  - `deploy/standalone/` (compose + `conf/conf.json`, port 5012) and
    `deploy/side-by-side/` (port 5013, v1 folders via `${V1_DIR}`). Both
    use host networking, with relative `./` mounts.
  - `tools/build_and_push.sh <tag>`: refuses `latest` without
    `--allow-latest`.
  - `tools/migrate_runners_v2.py`: minimal in-place runner edits, dry run
    by default, idempotent. Tested against the real pre-v2 runner files.
- **`tools/docker-entrypoint.sh`:** `SEED_DEFAULTS` and
  `PLATFORM_REFRESH` accept `conf`, which seeds or refreshes only
  `/app/conf`. Bad values are rejected. In `conf` mode the chown pass also
  skips the shared folders. `SEED_DEFAULTS=false` on a side-by-side
  instance had left `capabilities.json`/`secrets_defaults.json` missing,
  which crashed Install Package's dropdown ("Failed to connect to the
  server").
- **Host networking, why:** a network scanner needs it, and the port lives
  in one place (`conf.json`). **Correction:** this entry originally blamed
  bridge networking for History's odd `...sbcglobal.net` user name, calling
  `172.2.2.31` a Docker address. It was the iPad's real address. This NAS's
  LAN is `172.2.2.0/24` (NAS `172.2.2.93`), which is *public* address space
  (AT&T's), not RFC 1918, so the reverse-DNS lookup goes to public DNS.
  Docker's port mapping did preserve the client IP. The real fault was
  `trusted_ips` not covering that range, so identity fell back to the
  per-instance cookie. **Resolved 2026-11-11:** the LAN was renumbered to
  the private `10.0.0.0/26` (UniFi DHCP; NAS now `10.0.0.41`), and
  `deploy/*/conf/conf.json` trust that range. `10.x` was preferred over
  `172.22.x` because Docker allocates its own networks from `172.17–31.x`
  (and then `192.168.x`), and an overlap breaks routing to the LAN.
- **Container names don't resolve under host networking.** Paperless
  Inventory Statistics failed on v2 with `paperlessngx:8000` not
  resolving: under v1's bridge network Docker's DNS knew that name. Store
  `http://<NAS IP>:<published port>` in the Secrets Store instead
  (`http://10.0.0.41:8777` for Paperless, after the renumbering), which works from bridge and
  host containers alike. `extra_hosts` only helps when the published port
  matches the container port.

**Deploying now means building an image, not `--build`:** the
`docker compose up -d --build` lines in older entries above predate
`deploy/`. Build with `tools/build_and_push.sh`, then `docker compose
pull && docker compose up -d` in the install folder.

**Verified:**
- Python suite, plus `gitea_origin_test.py` and the new
  `config_service_test.py` cases.
- Frontend 698/698, including `GiteaUpdateButton_test.js`.
- The entrypoint modes were run for real via its `APP_ROOT`/`DEFAULTS_DIR`
  hooks: `conf` mode left the pre-filled shared folders byte-identical.
- The import was run against a real git repo served by a fake Gitea
  (dumb HTTP + the two API endpoints). It went through every status, then
  the full browser loop: pre-filled token, repo table, a push to Gitea,
  then tapping the cloud icon. The runner went from 1.1.0 to 1.2.0 on
  disk, the toast showed the new commit, and the tooltip refreshed.

**Still needs** a check on the real NAS with the real Gitea.

### 2026-11-11 — v2.1.1: side-by-side platform-file tug of war

**Symptom on the NAS:** v2's Import from Gitea failed to load ("Failed to
connect to the server"). The log showed the runner's token default failing
with `Unknown command: default-token`.

**Cause:** the shared `scripts/shared/gitea_client.py` and
`scripts/preload/import_from_gitea.py` were v1's copies. The user had
copied the new ones in, but **v1's own entrypoint**, with platform refresh
on by default, put its image's copies back on its next start.
`PLATFORM_REFRESH=conf` on v2 only stops v2 doing that, so two instances
sharing `scripts/` need it off on the *old* one too. The new
`import_from_gitea.py` (user content, so not reverted) was left next to
the old `gitea_client.py` and failed to import `format_time`, which broke
v1's Import from Gitea as well.

**Fix:**
- The runner's `token_key` default is now
  `gitea_client.py default-token 2>/dev/null || true` with `shell: true`.
  A failing *default* script raises at config load and takes the whole
  form down, unlike a values script, which only empties its dropdown.
- `import_from_gitea.py` 5.1.1 falls back to a local `format_time` when
  `gitea_client` is older.
- `deploy/side-by-side/docker-compose.yml` and the README tell you to set
  `PLATFORM_REFRESH=false` on v1.

**General rule:** never make a runner's default depend on a newer shared
helper without a fallback. Platform files can be older than the runner on a
mixed install.

**Outcome: v1 retired, side-by-side removed (same day).** Sharing
`scripts/` between two images means each start-up puts that image's
platform files back. Rather than keep managing that, v2 became a
standalone install with its own copies of runners, scripts and data. It
runs from QNAP Container Station at `/share/Container/script-server-v2`
on port 5012, and is defined by `deploy/container-station/` (absolute
paths; Container Station keeps its own copy of the YAML).
`deploy/side-by-side/` was deleted. The `SEED_DEFAULTS=conf` /
`PLATFORM_REFRESH=conf` entrypoint modes stay, as generic options. The
README's bind-mount notes now advise against sharing folders between
instances.

### 2026-11-12 — Import from Gitea 5.2.0, SCRIPTING.md 2.2.0 (feedback from a sibling repo)

Seven learnings came back from the `ss_*` refresh (ss_photo_file_management's
session), all accepted:
- **Import from Gitea 5.2.0:**
  - **A file one repo stops shipping is `KEPT` while another imported repo
    still ships it.** `files_of_other_sources()` reads the state file.
    Before, retiring a byte-identical shared file in one repo deleted it
    for every repo.
  - **Version lines match `Version\s*:`**, so
    `Version     : 1.0.0` headers like check_script_permissions' now
    parse, within the first 16 KB (was 4 KB).
  - Tested with two local repos sharing a file.
- **SCRIPTING.md 2.2.0:**
  - service URLs (host networking: NAS IP + published port);
  - the shared-file release rule;
  - relative `sys.path` in the Python secrets example (was hard-coded
    `/app/scripts/shared`, first flagged 2026-11-04);
  - an arg[0]-relative Lua `dofile` example;
  - Version line comment style per language;
  - the `confirm` list parameter instead of prompts.

  The matching rules were synced here.
- **The user's decisions, done the same day:**
  - **`check_script_permissions` retired.** SCRIPTING.md tells each repo
    to delete it. It's removed from the NAS once the last repo shipping it
    is re-imported, thanks to `KEPT`.
  - **`ensure_module.lua`/`ensure_binary.lua` promoted to platform
    files**, with the "one home for shared code" ethos written into
    SCRIPTING.md.
- **Import from Gitea 5.3.0** skips platform files: it doesn't copy a
  repo's copy or delete the installed one, and it drops them from the
  state lists. It reads `/app/defaults/PLATFORM_FILES`. Tested: a repo's
  stale `ensure_binary.lua` left the installed one byte-identical, and
  deleting it from the repo removed nothing.

### 2026-11-12 — v2.2.1/v2.3.0: scripts install dependencies without root

**Symptom:** Photo Dashboard and Create Photo DB (ss_photo_file_management)
failed on the NAS: `ensure_module`/`ensure_binary`'s `apt-get`/`luarocks
install` hit `Permission denied`, because the app runs as `PUID=1005`. The
self-install pattern had only ever been confirmed in a root container.

**v2.2.1** built `lsqlite3` into the image and made `ensure_*.lua` 1.1.0
refuse up front as non-root. **v2.3.0** (the user's call: scripts should
install what they need, not wait for an image change) makes the installs
work instead:
- `tools/rootless/apt-get` → `/usr/local/bin/apt-get` (+ `apt` symlink):
  `sudo -n /usr/bin/apt-get` when not root. `/etc/sudoers.d/script-server-apt`
  allows apt-get/apt only, keeping `DEBIAN_FRONTEND`. This is effectively
  root for scripts (a package's maintainer scripts run as root), accepted
  under the home-lab posture. `ALLOW_APT=false` makes the entrypoint
  delete the rule.
- The entrypoint adds passwd **and shadow** entries for `PUID` and creates
  `/app/data/.deps`. sudo refuses a uid with no passwd entry ("you do not
  exist in the passwd database"), and with no shadow entry PAM's account
  check fails ("account validation failure, is your account locked?").
  2.3.0 only added the passwd line, which the NAS hit at once (Create Photo
  DB); 2.3.1 adds `name:*:20000:0:99999:7:::`. Reproduced and fixed in an
  `unshare --mount` namespace with bind-mounted copies of `/etc/passwd`,
  `/etc/shadow` and `/etc/sudoers.d`, running the entrypoint's own block,
  then Create Photo DB's install as uid 1005: apt-get got its lock via
  sudo and dkjson installed into the tree.
- `tools/rootless/luarocks` → `/usr/local/bin/luarocks`: adds
  `--tree=$SCRIPT_DEPS_DIR/lua` unless `--tree`/`--local` is given. The
  Dockerfile's `LUA_PATH`/`LUA_CPATH` put that tree first.
- `PIP_USER=1`, `PYTHONUSERBASE=/app/data/.deps/python`,
  `PIP_BREAK_SYSTEM_PACKAGES=1`. The server runs `python3 -s` (no user
  site) so a script's packages can't shadow tornado etc.; `-s` is a flag,
  not inherited by child processes.
- `ensure_*.lua` 1.2.0 install as before, with a hint on failure;
  Install Package 2.1.0 says which installs are kept.

**Verified here** as uid 1005 via `setpriv`: `luarocks install lua-cjson`
through the wrapper and `ensure_module` (installed into the tree, found
on the next run), the documented pip pattern (mutagen into the user base,
importable), and `python3 -s` not seeing it. The sudoers file passes
`visudo -c`. **Not verified here:** the Docker build, and `apt-get update`
through sudo (this sandbox's proxy refuses the plain-HTTP mirrors).

### 2026-11-17 — v2.7.0: "Failed to load script info" says what failed

**Symptom:** any runner that failed to load showed "Failed to load script
info. Try to reload the page. Error message: Failed to connect to the
server", whatever the cause. The real error was only in the server log.

**Cause:** `ScriptConfigSocket._prepare_model` closed the websocket with
code 500 and a fixed reason, and `scriptConfig.js` replaced any close
before the first config with that text. A websocket close reason is also
capped at 123 bytes, too short for most errors.

**Fix:**
- `src/model/script_config.py`: `ParameterLoadException` wraps any error
  from building a `ParameterModel` (`_create_parameter`, used for
  original and included parameters), naming the parameter.
- `src/web/script_config_socket.py`: before closing, sends a `loadError`
  event with the full detail (`describe_load_error()` follows the
  exception chain, max 2000 chars). The close reason is cut to 120 bytes
  (`_truncate_utf8`). The 422 (cannot parse) path sends it too.
- `src/config/config_service.py` / `ShortConfig.parsing_error`: for
  admins only, a JSON parse failure keeps `file.json: <JSON error>` and
  `CorruptConfigFileException` carries it. Non-admins still get the plain
  message, because it names the file.
- `web-src/src/main-app/store/scriptConfig.js`: a `loadError` event sets
  the error and stops the following close from replacing it.
  `GENERIC_LOAD_ERRORS` lists the messages that have no detail.
- `MainAppContent.vue`: the detail is shown in a pre-wrapped box. "Try to
  reload the page" now shows only for generic errors; otherwise the panel
  points to the server log.

**Verified:**
- `tests/runner_load_error_test.py` (new, 9 tests) and a new
  `scriptConfig_test.js` case.
- Python suite: the same 23 sandbox-only failures before and after.
- Frontend: 701/701.
- On a live server, with Playwright against the built page: a values
  script with no execute bit, a values script exiting 3, and invalid
  runner JSON each showed their real cause.

**Still needs** a look on the NAS (iPad).

### 2026-11-19 — v2.8.0: a slow dropdown script no longer freezes the server

**Symptom:** with a slow values script (a remote API), pressing Execute
froze Script-Server for everyone until the script finished, and could
fail with "Connection error" (ss_finance_management, see "Dropdown
scripts run again on Execute" above).

**Cause:** `ScriptExecute.post` and `AddSchedule.post` were synchronous
and loaded the runner (`load_config_model`, plus `set_all_param_values`)
on the Tornado IOLoop thread. Each dropdown and default script is a
blocking subprocess call.

**Fix (`src/web/server.py`):** both handlers are now `async`, and run that
work through `run_off_ioloop()` on `_model_load_executor`, a
`ThreadPoolExecutor` with 4 threads. This is what `ScriptConfigSocket`
already does for the form. `execution_service.start_script` still runs
on the IOLoop after the await, so starting a run is unchanged. The
scheduler already calls `load_config_model`/`start_script` from its own
thread, which shows they're safe off the IOLoop; `IdGenerator` is locked.
Execute itself still waits for the scripts, because it needs their
values to check the picked ones.

**Verified:**
- Two new `server_test.py` tests: a 1.5 s values script no longer delays a
  parallel `GET /conf` (fails without the fix: 1.2 s), and a value not in
  the list still returns 422 through the new path.
- Python suite: the same 23 sandbox-only failures.
- Live server, 3 s values script: a parallel request took 9 ms during
  Execute (2.7 s before) and 12 ms during Add Schedule. The run started
  with its value, the schedule was created, and a bad value still got 422.

### 2026-11-20 — v2.9.0: a failed banner says why; secrets defaults are a platform file

**Banner errors (`src/web/script_config_socket.py`):** `_send_preload_script`
now catches any exception and sends a `preloadScript` event in `terminal`
format: "The banner script failed: <reason>" (`describe_preload_error`,
built on `describe_load_error`), plus a hint for `PermissionError`. Found
while building Test a Secret, whose banner script had no execute bit and
simply didn't appear. Two new tests in `script_config_socket_test.py`
(a script exiting 3, and an unrunnable one), which fail on the old code.

**Platform files:** `conf/secrets_defaults.json`, `scripts/secret_test.py`
and `scripts/preload/secret_test.py` added to `tools/PLATFORM_FILES`; the
entrypoint's comments updated. Checked by running the entrypoint through
its `APP_ROOT`/`DEFAULTS_DIR` hooks against an old install: the 15-entry
defaults file became 20, both scripts were installed, the runner seeded.
See "Every curated entry has a test" under Secrets Store.

### 2026-11-22 — v3.0.0: Script Server 3, Lua 5.4 next to 5.1

A new major version, run next to v2 rather than replacing it (the user's
call). The design is under Language Choice > Which Lua. Files:
- `tools/Dockerfile`: `lua5.4` + `liblua5.4-dev`; `lsqlite3` built with
  `--lua-version=5.1` and `5.4`; `update-alternatives --set` makes plain
  `lua`/`luac` 5.4, checked at build; `LUA_PATH_5_4`/`LUA_CPATH_5_4`.
- `tools/rootless/luarocks`: adds `--lua-version` (from
  `LUAROCKS_LUA_VERSION`, else plain `lua`) unless one is given.
- `tools/docker-entrypoint.sh`: `LUA_DEFAULT=5.1|5.4` (as root) re-points
  the alternatives, and logs which Lua plain `lua` runs.
- `scripts/shared/ensure_module.lua` 1.3.0: exports
  `LUAROCKS_LUA_VERSION` from `_VERSION` around the install command.
- `scripts/lua_version_check.py` + runner 1.0.0 (new; the script is a
  platform file). The demo scripts' first line is now plain `lua` (1.2.1).
- `tools/build_and_push.sh` refuses a tag whose major version differs
  from `version.txt` (`v2` from 3.x source). `deploy/container-station-v3/`
  is the v3 install: `/share/Container/script-server-v3`, container
  `script-server-v3`, port 5014, image `:v3`.

**Verified:**
- The image was built here from `tools/Dockerfile`; only a sandbox copy
  added this sandbox's proxy certificate. trixie has every package, and
  the build-time checks passed: `lsqlite3` built for 5.1 and 5.4, plain
  `lua` is 5.4.
- Run as `PUID=1005` with empty folders:
  - seeding installed Lua Version Check, and the log says `plain lua
    runs Lua 5.4.7`;
  - as uid 1005, `ensure_module` installed dkjson under 5.4 and 5.1 into
    separate folders, and both versions loaded the image's `lsqlite3`;
  - Lua Version Check ran through `executions/start`: 5 files, all OK;
  - `LUA_DEFAULT=5.1` switched plain `lua` and luarocks to 5.1, and
    `LUA_DEFAULT=6.0` warned and left 5.4.
- The check was tested with fixtures for every case: unshimmed and
  shimmed `unpack`, a pinned 5.1 script, a runner-pinned script, a
  5.4-only file, and a `#!lua5.4` file.
- Python suite: the same 23 sandbox-only failures.
- **Not verified:** the push to the NAS registry (not reachable from
  here), Container Station, and imported sibling repos' Lua on 5.4.

**Supporting both:** v2 fixes are built from the last 2.x commit
(`e9ab6bf`, 2.9.0 + docs), since this branch is now 3.x. Never point the
two installs at the same folders (see v2.1.1's tug of war).

### 2026-11-24 — v3.1.0: Categories settings tab; new categories get the image's icon

The user asked for a way to review and edit categories, and whether an
import or script could set its own icon (no, by design; see "Icons are
central"). Their NAS showed Energy and AI with the generic icon.
- `src/config/category_service.py`: `CategoryService(conf_folder,
  defaults_file)`; an appended category takes the icon from
  `default_categories_file()` (`$DEFAULTS_DIR/conf/categories.json`) when
  it lists the name. `server.py` passes it. Two new tests.
- `scripts/manage_categories.py` + `conf/runners/manage_categories.json`
  (new), `src/tests/manage_categories_test.py` (11 tests: every action,
  font check, layout, backup, runner/script action lists in step).
- `tools/Dockerfile`: copies the font's `codepoints` into
  `/app/defaults`; `tools/PLATFORM_FILES` lists the script.

**Verified:** image rebuilt here and run as `PUID=1005` against an older
`categories.json` (Energy on `label`, no AI): AI was appended with
`memory`, an unknown Garden with `label`, Energy untouched. In a browser,
through the form: the banner drew real icons and flagged Energy; the
image-icon action set `flash_on`; `local_florsit` was refused with
`local_florist` suggested; `local_florist` was accepted; an unused
category was removed; the sidebar rail showed the new icons; a `.bak`
was kept. Python suite: the same 23 sandbox-only failures.

### 2026-11-26 — v3.2.0: Python 3.12, and Playwright works for scripts

- `tools/Dockerfile`: `FROM python:3.12-slim` (was 3.9); `'pandas<3'`,
  `'pymupdf<2'`, `'pillow<12'`; `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright`.
  3.2.0 also ran `chmod -R a+rX` on it, which failed on the NAS with
  "Bad address" and stopped the build; 3.2.1 removed it (see the QNAP
  chmod note under Execute Permissions). Before, `playwright install` put the browser in
  `/root/.cache`, and scripts run as PUID with `HOME=/tmp` failed with
  "Executable doesn't exist" (checked on the 3.9 image too, so v2 has it).
- This repo's own Python compiles clean on 3.12 with `SyntaxWarning` and
  `DeprecationWarning` as errors (the tests have some invalid escapes;
  harmless).

**Verified** (image built here, run as `PUID=1005`): Python 3.12.16 with
pandas 2.3.3, PyMuPDF 1.28.2, Pillow 11.3.0, Playwright 1.65.2,
paddlepaddle 3.3.1, paddleocr 3.7.0; all import. The suite on the
image's 3.12: 20 failures, all in this sandbox's environment-only set
(and the built-in crypt htpasswd tests pass there, unlike on the
sandbox's 3.13). A user `pip install` landed in
`.deps/python/lib/python3.12`; Lua Version Check, Categories and Test a
Secret ran; Playwright launched Chromium 159 as uid 1005
(`PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright`), which failed before the fix.

### 2026-12-14 — v3.3.0: dynamic forms, labels and hints, sections, guide, fold on Execute

The user asked for forms that don't fill the screen: fields that appear
only when needed, better labels and hints, and a guide that opens over
the form instead of a long description. iPad first, hover tooltips kept.
The proposal and every decision is in `FORM_PRESENTATION.md`; the
scripting rules are SCRIPTING.md's "Presenting the form". All new runner
fields are optional and ignored by older servers, so no runner needs
changing.

**Backend:**
- `src/model/visibility.py` (new): `evaluate`, `validate_rule`,
  `compute_hidden`, `to_ui_values`. Rules use script values; the model
  and the form hold `values_ui_mapping` labels, so the rule is translated
  to labels once, at load (`_validate_parameter_configs`).
- `src/model/parameter_config.py`: `label`, `hint`, `placeholder`,
  `help_anchor`, `section`, `visible_if`, `ui.style`; `hidden` and
  `set_hidden()`. A hidden field's dependent values script doesn't run
  (`_values_stale`) until it's shown again.
- `src/model/script_config.py`: `update_visibility()` after defaults, on
  every `set_param_value` and in `set_all_param_values` (Execute,
  schedules, the config websocket). A hidden field's value is dropped and
  logged, and it is neither validated nor passed. Runner fields
  `summary`, `help`, `sections`, `fold_on_execute`,
  `preload_script.collapsed`.
- `src/model/external_model.py`: the new fields go to the client.
- `src/config/config_service.py` `find_help_file()` and `server.py`
  `GET /scripts/<name>/help` (the Markdown) and
  `/scripts/<name>/help/<asset>` (png/jpg/gif/webp, only inside the
  guide's own folder). Access goes through `_can_access_script`.

**Frontend:**
- `main-app/utils/visibility.js`: the same evaluator. Both are tested
  against `tests/unit/main-app/utils/visibility_cases.json`.
- `scriptSetup.js` getters `hiddenParameters`/`visibleErrors`;
  `scriptExecutionManager.js` and `scriptSchedule.js` send visible values
  only (`filterVisibleValues`).
- `script-parameters-view.vue` (sections, separators, newly shown fields
  highlighted and scrolled into view), `ParameterField.vue` (new: (i)
  popover, hint), `ButtonGroup.vue` (new), `common/utils/parameterLabel.js`
  (new; every input shows `label`), `script-view.vue` (summary, folding
  description, collapsible banner, "Ran with" chips, "Next: fill in X",
  sticky Execute bar), `ScriptGuidePanel.vue` (new: slide-over, `##` tabs,
  `marked` + DOMPurify, pictures through the help endpoint),
  `ScriptHeader.vue` (Guide button).
- Admin editor (`ParameterConfigForm.vue`, `parameter-fields.js`): Label,
  Hint, Placeholder, Section, Visible if (JSON). `updateUiFields` now
  keeps other `ui` keys, which fixed `ui.style` being dropped on save.

**Demos:** `form_demo_backup`, `form_demo_fields`, `form_demo_rules`
(script + runner), guides in `scripts/help/`, and
`scripts/preload/form_demo_backup.py` (a platform file).

**Verified:**
- Python: `tests/visibility_test.py` (27 new tests); the suite has the
  same 31 sandbox-only failures as before the change.
- Frontend: 741/741, including the shared rule cases and the guide
  renderer. `vue-cli-service build` is clean.
- Live server, Playwright at iPad Mini size: each demo's form grows and
  closes as described; Execute folds the form and the Backup output lists
  hidden fields as not sent; the guide opens with its picture; Rules'
  File dropdown filled (28 entries) only once shown; Hello World looks as
  before; the admin editor shows the new fields.

**Still needs** the user's check on the NAS (iPad), and their existing
runners on this image.

### 2026-12-14 — v3.3.0: Schedules and Customisation settings tabs

The user asked to see every category icon and pick one by tapping it, to
make that a Customisation tab with other look-and-feel settings (colours,
an icon for bookmarks and the home screen), and for a tab listing what's
scheduled, in order, with everything editable. Both are native Vue admin
pages after Logs | Scripts, not settings runners: they need live previews,
a canvas and a picker no runner form can give.

**Schedules (`src/scheduling/`, `server.py`):**
- `ScheduleService` keeps a registry of jobs (id → job, file, queued
  event). `list_jobs()` sorts by `next_run_time()` (soonest first, then
  finished, then paused). `update_job()` validates values with
  `load_config_model`/`validate_script_config` and the timing as
  `create_job` does, keeps `executions_count`, cancels the queued event
  (`Scheduler.cancel`; `schedule()` now returns the event) and saves to the
  same file. `_execute_job` skips a job that was replaced or paused, so an
  already queued old event is harmless. `delete_job`, `run_now` (runs as
  the schedule's user, doesn't count as a scheduled run).
- `SchedulingJob.enabled` is written to the file only when false. **An
  older server ignores it and runs a paused job.**
- Endpoints (admin only): `GET /admin/schedules`, `GET|PUT|DELETE
  /admin/schedules/<id>`, `POST /admin/schedules/<id>/form` (choices for
  changed values, so dependent dropdowns follow), `POST .../run`. Stored
  values are UI values (labels), as the form sends them.
- `admin/components/schedules/`: `SchedulesPage.vue`, `ScheduleEditor.vue`
  (timing, then plain controls per parameter type; `computeHidden` hides
  fields as on the script's form, `filterVisibleValues` on save; missing
  values start at their default), `scheduleText.js`.

**Customisation:**
- `src/features/customisation.py` (new): `AppearanceService` keeps
  `conf/theme/appearance.json` and generates `theme.css` from it
  (`generate_theme_css`: presets or any colour, light/dark/auto, gradient
  or plain banner; light mode keeps the terminal colour block). **Auto**
  (the user's request, to follow the iPad) writes the light palette as the
  base and the dark one in `@media (prefers-color-scheme: dark)` (same
  `html:root` specificity, later, so it wins), and the light terminal
  colours in `@media not all and (prefers-color-scheme: dark)`. Every mode
  sets `color-scheme`, so the browser's own scrollbars and pickers match.
  No JavaScript: a device switches the moment its setting changes. Checked
  with Playwright's `emulateMedia`: `--background-color` went `#fff` →
  `#242424` → `#fff` without a reload, on the admin and script pages. The
  manifest's `background_color` stays white for auto (a manifest can't
  follow the device). The file starts
  with a marker comment, so a hand-edited file is detected and warned
  about; a save keeps `theme.css.bak`. The preview (`POST
  /admin/customisation/theme`) returns the CSS without saving, and the page
  injects it as a `<style>`, so the preview and the saved file are one
  generator.
- App icon: the browser draws the PNGs (`appIcon.js`, canvas, the app's
  own icon font) at 32/180/192/512 px and uploads them as data URLs
  (`PUT /admin/customisation/app-icon`); the server checks the PNG
  signature, size and dimensions and writes `conf/theme/app-icon-*.png`.
  So the server needs no image library. `ThemeStaticFileHandler` serves
  `web/img/app-icon-*.png` (built from `web-src/public/img`) while none is
  saved. `GET /manifest.webmanifest` (no login: name, colours, icon paths)
  gives the home-screen name, `display` (standalone or browser) and icons;
  `/theme/` was already allowed before login. `index.html`, `admin.html`
  and `login.html` link the 32px icon, the 180px `apple-touch-icon` and
  the manifest instead of `favicon.ico`.
- Categories: `category_service.py` `admin_view`/`save_admin`,
  `known_icon_names`/`check_icon`; `GET|PUT /admin/customisation/categories`.
- `common/components/IconPicker.vue` (every icon by the font's own groups,
  from `common/utils/materialIconNames.js`, generated from the package's
  category folders: 932 names in 16 groups), `admin/components/customisation/`.

**Retiring a shipped file: `tools/RETIRED_FILES` (new).** Lines of `<path
in the defaults layout> <sha256>...`. With `PLATFORM_REFRESH=true` the
entrypoint deletes each listed file only while its sha256 is one an image
shipped, and logs a file it keeps because it was changed. First entries:
the Categories runner and script (`manage_categories`). Without this, the
user-content runner would stay a Settings tab forever. Checked by running
the entrypoint through its `APP_ROOT`/`DEFAULTS_DIR` hooks: the unchanged
runner was removed, an edited script kept and logged.

**Verified:**
- Python: `tests/scheduling/schedule_admin_test.py` (13) and
  `tests/customisation_test.py` (20) are new; the suite has the same 31
  sandbox-only failures. `manage_categories_test.py` went with its script.
- Frontend: 748/748 (new `scheduleText_test.js`); build clean.
- Live server, Playwright at iPad Mini size: the schedule list in run
  order; edit (Rules demo: switching Colour to Green showed File and
  filled its 27 choices; weeks period and run count saved); pause (moved
  last, "Paused"); Run now (toast with log link); colours preview and save
  (light and dark, through to the script pages); icon picker search and
  pick; app icon saved (PNGs, manifest colours); categories icon, reorder
  and add saved to `categories.json`.

**Still needs** the user's check on the NAS (iPad), including adding the
page to the home screen.

### 2026-12-14 — v3.4.0: Script Server category as the worked example; runner updates reach installs

The user asked for this repo's own category to follow SCRIPTING.md 2.33.0
(Overview first, a visual guide, banners for key scripts, read-only
scripts showing their result on opening) and to be the example other
repos refer to. Layout under "This repo's own runners" above.

**Scripts and runners:**
- New: `scripts/script_server_overview.py` + runner (no fields, its own
  `html_iframe` banner, `help`), `scripts/shared/script_server_status.py`
  (tiles, `runner_file_check`, `run_history` from the execution logs'
  headers, `page_colours`; `SCRIPT_SERVER_APP_ROOT` relocates `/app` for
  tests), `scripts/preload/backup.py`, `scripts/help/script_server_overview.md`
  and `script_server_overview/flow.png` (drawn from `flow.html` beside it).
- MOTD 3.0.0: stats plus runner check (now banner and guide files too,
  and `python3 /app/...` banner commands resolved), its own banner.
  `preload/motd.py` is unused but still shipped.
- Lua Version Check 1.1.0: `--preload`; a run without it saves
  `/app/data/script_server/lua_version_check.json` for the Overview.
- Disk Usage 1.4.0: `--mounts-only` for its banner (the tree walks
  every file).
- Secrets Viewer, Secret Ingredients Check and View Capabilities: their
  own script as the banner. All Tools runners regrouped, `_version` and
  script `Version:` bumped together.

**Runner updates now reach existing installs (`tools/SHIPPED_VERSIONS`):**
until now a changed runner or user-content script never reached an
existing install (fill-if-missing), so the regrouping would only have
shown on new ones. `tools/update_shipped_versions.py` writes, for every
tracked runner and non-platform script, the sha256 of each earlier
committed version (it refuses a shallow clone). With
`PLATFORM_REFRESH=true` the entrypoint's `upgrade_unchanged_files`
replaces an installed copy with the image's only while it is exactly one
of those versions, and logs an edited one as kept with the image's path.
**Rule: regenerate it in the same commit as any runner/script change**;
`ShippedVersions` in the new test fails otherwise (in a full clone).
Checked through the entrypoint's `APP_ROOT`/`DEFAULTS_DIR` hooks with the
3.3.0 files installed and `backup.json` edited: 15 files updated, the
edited one kept and logged, the Overview runner seeded.

**Verified:**
- `src/tests/script_server_overview_test.py` (19 tests, new).
- Live server, Playwright at iPad Mini size: the category lists Overview
  first and the five Tools groups; the Overview opens with its page
  (headline, Next actions, tiles, data and help tabs) without Execute;
  its links open the right runner in the top page; the Guide shows the
  flow picture; MOTD, Secrets Viewer, Secret Ingredients Check, View
  Capabilities, Lua Version Check and Disk Usage show their result on
  opening, Backup its kept backups.

**Still needs** the user's check on the NAS, which is the first real test
of `SHIPPED_VERSIONS` against runners installed by older images.

### 2026-12-15 — v3.5.0: failed-run alerts, email, last run, Gitea all, Secrets Manager, backups

The user's list for 3.5.0, plus the five tools proposed after the script
collection surveys. Only the alerts and the last-run button touch the
server or the frontend; the rest is scripts and runners.

**Failed-run alerts (server):**
- `src/scheduling/failure_alert.py` (new): `normalize_alert` (`True` →
  `auto`; services `auto|pushover|prowl|email|all`), `send_failure_alert`
  runs `notify_send.py` with `sys.executable -s` in a daemon thread
  (90 s timeout), so a slow provider never holds the scheduler.
- `SchedulingJob.alert_on_failure`, written to the file only when set
  (an older server ignores it and sends nothing).
- `ScheduleService`: `create_job`/`update_job` take it (`None` keeps the
  old value); `_alert_when_failed` adds a finish listener ahead of
  auto-cleanup and alerts on a non-zero exit code; a run that fails to
  start alerts too; `run_now` alerts like a scheduled run.
- `server.py`: `alertOnFailure` in AddSchedule, `_schedule_to_external`
  and the admin PUT. Frontend: `common/utils/failureAlert.js`, an "If a run
  fails" select in `SchedulePanel.vue` and `ScheduleEditor.vue`, an icon
  in `SchedulesPage.vue`.

- `SchedulePanel.vue`: upstream's "End:" `<div>` was never closed, so the
  compiler closed it late and anything after the Repeat fields landed
  inside them. Closed in place; the alert select now shows for one-time
  schedules too.
- No runner in this repo had `"scheduling": {"enabled": true}`, so the
  Schedule button never showed for them. Service Health, Backup and Send
  Email have it now.

**Last run (frontend):** `main-app/components/scripts/LastRunButton.vue`
(new, in `ScriptHeader.vue` before the Gitea cloud). It reads
`history/execution_log/short` (search by name, newest first), picks the
script's own last run (`pickLastRun`), goes red when it failed, reloads
when a run of the open script finishes, and routes to `/history/<id>`
(`/logs/<id>` on admin.html).

**Scripts and runners:**
- Email: `scripts/shared/email_send.py` (platform file; `smtp` HOST,
  USERNAME, PASSWORD, TO, optional FROM; 465 SSL, else STARTTLS, refused
  without it; `report_html` with inline styles), `notify_send.py` 1.2.0
  `email` service, Send Notification 1.8.0, Send Email (new, with
  `preload/send_email.py`), Test a Secret's `check_smtp`.
- Import from Gitea 5.4.0: `--which one|installed|all`, `import_repo`
  per repo, one failure doesn't stop the rest, exit 1 if any failed.
- Secrets: `get_secret(..., test=spec)` / `get --test-url --test-header
  --test-expect` store a test spec with the placeholder;
  `secret_test.check_from_spec` runs it. Secrets Manager 2.1.0: `show`
  filter (not set / set / all / new, default from `default-filter`),
  `dropdown-entries <filter>`, fields shown by `visible_if`. Secrets
  Viewer 1.10.0: a Test button per product, which starts Test a Secret
  through `executions/start` from inside the iframe (Tornado's JSON has
  no JSON content type, so the page parses the text).
  `secrets_store.py` paths follow `SCRIPT_SERVER_APP_ROOT`.
- Backups: `scripts/shared/backup_files.py` (platform file: list,
  checksum, verify, decrypt stream), Backup 1.4.0 (`--encrypt auto|yes|no`,
  openssl AES-256-CBC with PBKDF2 200000 from `backup | PASSWORD`, a
  `.sha256` next to each, `-N` suffix for a second backup in one second,
  `--dereference` when a top folder is a symlink, which otherwise saved an
  empty backup; the dropdown value carries no age, so it can't go stale
  before Execute),
  Restore a Backup (new: check, or restore chosen folders after a safety
  backup; staged in `/app/data`, tar members with absolute paths, `..` or
  links skipped).
- Service Health (new, Services tile): `service_health.py` checks stored
  `URL`/`*_URL` secrets plus typed ones (HTTP < 500 is up), certificate
  days (`openssl x509` for an untrusted one), public IP via api.ipify.org;
  saves `/app/data/script_server/service_health.json`; `--alert` sends
  only changes (down, back up, certificate steps 14/7/3/1, IP moved).
  Exits 0 when a service is down, so a schedule's failure alert doesn't
  repeat it.
- Find Duplicates (new): size, then first 64 KB, then full SHA-256;
  `--action move` previews until `--confirm true`, moves into
  `<folder>/.duplicates_quarantine/<time>/`, journals each move before
  making it, checks it, and `undo` reverses the last run. Refuses to move
  while any part of the folder was unreadable.
- Disk Usage 1.5.0: `--view biggest` (20 biggest folders, `du -k`).

**MOTD and Secrets Viewer "run the same script"** (reported with this
list): not reproduced. The runners are distinct, and in a browser both
pages, opened directly, by hash and by sidebar, showed and ran their own
script. Waiting for the user's steps on the NAS.

**Verified:**
- New tests: `email_send_test.py`, `scheduling/failure_alert_test.py`,
  `import_from_gitea_test.py` (bare git repos over file://),
  `secrets_filter_test.py`, `backup_restore_test.py`,
  `storage_services_tools_test.py`, `LastRunButton_test.js`.
- Frontend 752/752; `vue-cli-service build` clean.
- Live server, Playwright at iPad Mini size: Secrets Manager's filter and
  fields, and Secrets Viewer's Test button running a spec check inline.

### 2026-12-15 — v3.6.0 (folds in the unbuilt 3.5.1): Import from Gitea shows only Script Server repos

Reported on Unraid: the banner listed every repo the token sees (30,
several not Script Server repos), and the form was 3.2-style (raw names,
token fields first). Install all already skipped repos without
`runners/`, but only after cloning each one.
- `scripts/shared/gitea_client.py`: `has_runners_folder()` (`GET
  /api/v1/repos/{o}/{r}/contents/runners?ref=<branch>`: a list is a
  folder, 404 is none, anything else `None`), `script_server_repos()`
  (8 at a time, cached in `/app/data/script_server/gitea_repo_kinds.json`
  per `url|owner/repo` until its `updated_at` or default branch changes;
  `None` is never cached), `default_branch()`. `dropdown-repos` lists
  only repos not known to lack the folder.
- `scripts/preload/import_from_gitea.py` 2.3.0: a count line, the table of
  Script Server repos (installed ones always), the rest folded in a
  `<details>`.
- `scripts/import_from_gitea.py` 5.5.0: `all_sources` returns `(sources,
  other)` and leaves out a repo Gitea says has no folder before cloning;
  `require_runners` stays as the backstop for `None`. A blank Branch
  resolves to Gitea's default branch (`repo_default_branch`), which is
  what gets stored for the update button.
- Runner 5.5.0: `summary`, sections Import and Advanced (collapsed),
  labels, hints, placeholders. **Parameter names are unchanged**, since
  saved `update_parameters` and `GiteaUpdateButton` post them; a test
  checks the set.
- Tests: `gitea_repo_kinds_test.py` (new), three new cases in
  `import_from_gitea_test.py`.

### 2026-12-15 — v3.6.0: tile pages for Import from Gitea, Secrets, Install Package; default token; short runner text

The user asked: no token question when one is stored, a default among
several, as little typing as possible, short runner descriptions with the
detail in the guide, and Customisation-style tiles instead of dated
dropdowns for the three settings runners.

**Native pages at the runner's own route.** `SettingsScriptPage.vue` has
`NATIVE_PAGES` (`Import from Gitea` → `GiteaPage`, `Secrets Manager` →
`SecretsPage`, `Install Package` → `PackagesPage`, all in
`admin/components/tools/`, with `tools.css` and `ToolGuide.vue`). The
route stays `/settings/<name>`, so `secrets_manager_link()` and every
banner link land on the tiles; `?form=1` shows the classic runner form
(with "Back to the tiles"). **The runners stay**: the Gitea cloud button,
schedules and older links post to them, and their parameter names and
the `token_key` auto sentinel are unchanged.

**The server calls the platform helpers, it doesn't reimplement them.**
`src/features/admin_tools.py` runs `sys.executable scripts/<helper> ...`
(JSON on stdout; a secret value goes on stdin, never argv; exit 1 +
stderr → 422, else 500), under `SCRIPT_SERVER_APP_ROOT` or the cwd.
Endpoints in `server.py` (admin only, async, off the IOLoop,
`{"error": ...}` on failure): `GET /admin/tools/gitea`, `PUT
/admin/tools/gitea/default-token`, `GET|PUT|DELETE /admin/tools/secrets`,
`POST /admin/tools/secrets/test`, `GET /admin/tools/packages`. Set and
delete are logged with the audit name, never the value. Long actions
(import, package install) go through `executions/start` with
`common/utils/runScript.js`, so they're in Logs like any run. **List
parameters are posted as UI labels** (`WHICH_LABELS` in `GiteaPage.vue`):
the first live import with the script value `one` was refused.

**Gitea (`gitea_client.py`):**
- Default token: `/app/data/script_server/gitea.json` (`default_token`,
  a key name). `default_gitea_token()` is it while still stored, else the
  newest. `resolve_gitea_token` with the auto sentinel and several tokens
  now uses the default instead of failing; `default-token` prints it.
- Tile data: `repo_info()` reads `runners/` and each runner file (raw,
  up to 40) for the most common category, runner count and a summary
  (the Overview runner's `summary`, else its description's first
  sentence). Cached in `gitea_repo_kinds.json` with `version: 2`.
  `page_data()` / `page-json` add the import state (new/newer/current).
  `CategoryService.lookup_icons()` gives each tile its icon without
  writing `categories.json`.
- Preload 2.4.0 names the default token.

**Secrets:** `secrets_store.py` `page_data()` / `page-json` (products with
label, group, icon and whether Test a Secret can test them, from
`secret_test.catalogue()`), `set-json` (stdin), `delete` (set entry or
placeholder). `secret_test.py` 1.3.0 `--json`. Messages across the
shared helpers now say "tap … under Needs a value".

**Packages:** `list_optional_packages.py --json` (installed via
`importlib.metadata` / `dpkg-query`).

**Fixed, `visible_if` and values not sent:** the Gitea cloud button failed
with "No repo selected" on every runner. It posts the import's recorded
`update_parameters` (`manual_repo`, `branch`, `token_key`, `apply`), which
predate 3.5.1's `which` field. `update_visibility` treated the missing
`which` as empty, so `manual_repo`/`repo`/`branch` (`visible_if: {which:
one}`) were hidden and dropped. Now a field **absent** from the posted
values counts as its default for the rules (`_default_user_value`, the UI
value, which the rules are translated to); a field sent empty stays
empty. Covers old schedules too. Three tests in `visibility_test.py`, and
the real runner loaded with the button's values keeps `manual_repo`.

**Fold when ready (`fold_when_ready`, default true):** the user asked for
a runner whose defaults are enough to open collapsed, as after Execute,
and to open (and stay dynamic) when something must be edited, with
phones in mind. `script-view.vue`: `formReady` (config loaded, at least
one visible field, no `visibleErrors`), `foldedWhenReady` (not touched,
no run shown, no validation errors, not scheduling, not
`foldWhenReady === false`), `formFolded = foldedByRun || foldedWhenReady`.
The bar says "Ready to run with … Change" (after a run, "Ran with … Edit
the form"). `formTouched` is set by Change, or by a **trusted** change/
click/focusin/input on the new `.parameters-holder` wrapper, so a
dropdown that fills itself in on load doesn't count. It's reset when
another script is opened. Readiness is live: a field that becomes
invalid unfolds the form. Under 600 px the bar is one line (chips
clipped with a fade, Change as its icon only). Backend: `fold_when_ready`
in `script_config.py`, `foldWhenReady` in `external_model.py`.
`tests/unit/main-app/script_view_fold_test.js` (8 tests); checked at
iPhone 13 size on a live server (Disk Usage and Hello World open folded,
Form Demo: Backup open, Change opens, Execute shows "Ran with").

**Runner text rule** (SCRIPTING.md 2.36.0): `summary` ≤ 120 characters,
`description` ≤ 200 or none, `help` on every Tools-group and settings
runner; new guides in `scripts/help/` (import_from_gitea, secrets,
packages, backup, notifications, service_health, find_duplicates,
script_checks). All 27 runners and their scripts bumped together.
`src/tests/runner_text_test.py` enforces it.

**Verified:**
- New tests: `admin_tools_test.py`, `runner_text_test.py`,
  `runScript_test.js`; `DefaultTokenTest` and `repo_info` cases in
  `gitea_repo_kinds_test.py`. Frontend 755/755, build clean.
- Live server against a fake Gitea, Playwright at iPad Mini size: tiles
  with icons and status; tapping a token made it the default; Install on
  a repo imported its files and the tile turned Up to date; Secrets save,
  Test (a dummy key correctly rejected with 401) and delete; a pip
  package installed from its tile.

**Still needs** the user's check on the NAS against the real Gitea.

### 2026-12-16 — v3.7.0: form fixes from iPad feedback; one branch from now on

Learnings fed back from sibling repos (local 3.4.0 builds and the user's
iPad screenshots), each reproduced first on 3.6.0 with a test-only runner
on a local server, then fixed and screenshotted at 1180×820:
- **Upload field** (`common/components/file_upload.vue`, rewritten): the
  label was drawn over the upload icon, with no visible button and nothing
  shown until a file was picked. Now the label sits above (as for every
  field), a **Choose file** / **Change file** button, the file name or
  "No file chosen", and a clear (×) on optional fields. The error line
  goes under the row (`.file-upload-field:after` in the parameters view).
  Ids are unique per instance (`file-upload-N`), not the parameter name.
- **Inputs fill their cell** (`script-parameters-view.vue`):
  `.input-field.parameter.inline { display: block; width: 100% }`.
  Measured: a `width_weight` 10 text field went from 225px to 1076px.
  `file_upload` spans 2 by default.
- **"required" only after touching** (`script-parameters-view.vue`,
  `ParameterField.vue`, `script-view.vue`): `touchedFields` (native
  `focusout`/`change` on the field's wrapper) and `errorsRevealed` (set
  by `validatePreExecution` failing, through `revealErrors()`), both reset
  when another script opens. Until then a field whose only error is
  `required` gets `.quiet-required`, which hides the red text and
  underline (not while focused). The error still reaches the store, so
  Execute, "Next: fill in X" and `fold_when_ready` are unchanged.
- **Hint under buttons**: `.button-group-field (+ .parameter-info-button)
  + .parameter-hint { margin-top: 6px }` in `ParameterField.vue`.
- **(i) after the label** (`ParameterField.vue`): it was `position:
  absolute; top: -6px; right: -6px` in the cell, so a full-row field's
  (i) sat at the far edge of the form. `placeInfo()` finds the label
  (`.button-group-label`, `.checkbox > span`, `.input-field > label`),
  measures its text with a `Range` (labels are `transform: scale(0.8)`ed,
  which `getBoundingClientRect` includes) and sets the button's
  `left`/`top` right after it, clamped inside the cell; no label keeps
  the corner. Re-measured on mount, after 350 ms (label transition), on
  `document.fonts.ready`, on a `ResizeObserver` of the cell and in
  `updated()` (a no-op when unchanged). The popover opens under the
  button (`placePopover()`), not at the cell's right edge. No field
  component changed.
- **Banner panel fits the banner** (`log_panel.vue` prop `fitContent`,
  set on the preload panel in `script-view.vue`): `flex: 0 1 auto`,
  content up to 70vh; an `html_iframe` banner takes its document's height
  on each `load`. The run output panel is unchanged.
- **Settings tab guide** (`SettingsScriptPage.vue`): `.settings-script-content`
  gets `position: relative; z-index: 0`. The guide panel lives in the
  header's `z-index: 1` context, and the form's (i) buttons and Execute
  bar painted over it (found 2026-12-16 on the unmerged 3.5.0 branch).
- `script_server_status.py` 1.2.1: `_in_app()` reads a runner's `/app/...`
  paths under `SCRIPT_SERVER_APP_ROOT`, so
  `test_every_shipped_runner_has_its_files` no longer needs a real `/app`
  (it failed for every runner without one).
- Docs: the banner is under Execute (this file, SCRIPTING.md, Script
  Server Overview's glossary and guide); SCRIPTING.md 2.37.0 adds width,
  upload, `required`, sections and hint-under-buttons notes for older
  servers, "Showing the last runs", and step 7 of "Writing a dynamic
  form": check the form on the real page.
- The "form can't start folded" learning is answered by 3.6.0's
  `fold_when_ready` (default on), so no new setting.
- SCRIPTING.md 2.37.0 also: with a `summary` and a Guide, leave out
  `description` unless it adds something (`script-view.vue`'s
  `showDescriptionToggle` shows **More** for it). This repo's 8 runners
  with both keep theirs: each is a one-line safety note or tip the
  summary lacks.

**Skip superseded form updates** (from ss_banking_management,
2026-12-17; the ROADMAP idea, built): `ScriptConfigSocket` runs a form's
changes one at a time (`ThreadPoolExecutor(max_workers=1)`) and the page
sends every multiselect tick at once, so each tick re-ran every dependent
values and default script. `ParameterUpdateQueue` in
`src/web/script_config_socket.py` records each task's key in order (the
parameter for a `parameterValue`, `None` for a model load). When a task's
turn comes and the next one waiting has the same key, it's skipped (logged
at debug). Changes to different fields keep their order, and model loads
are never skipped and never merged across. A skipped update sends no
version beat: the client clears a field's loading state on any event
with a version at least the one it waits for, and the newer update sends
its own. Measured on a local server with a 2 s dependent script: six
ticks sent at once ran it six times (12 s) on 3.6.0 and once (2.1 s) here,
with the same final values. Tests: `ParameterUpdateQueueTest` (4) and
`test_superseded_updates_of_one_field_are_skipped` in
`script_config_socket_test.py`; `test_client_version`'s v5 now changes a
different field, so it doesn't depend on timing.

**Clear form, and `clear_after_execute`** (from a sibling repo,
2026-12-17). The learning said there was no way back to a fresh form
without a reload. Partly wrong: the **+** tab beside a run already called
`resetScript` (`ExecutionInstanceTabs.addNew`), but only after a run, and
nothing said it resets. Now:
- `script-view.vue`: a **Clear form** button after Execute in the actions
  panel (icon only under 600 px), on every runner with a shown field,
  disabled while loading or running. `clearForm()` unfolds the form,
  forgets touched fields and shown errors (`resetFeedback()` in
  `script-parameters-view.vue`) and dispatches `resetScript`: the config
  websocket reconnects, values scripts and the banner run again, every
  field goes back to its default. The run's output and tab stay. Not on
  the folded "Ran with" bar as the learning suggested: that bar is itself
  a `<button>`, and the actions panel is always visible anyway.
- Runner field `clear_after_execute` (default false; `script_config.py`,
  `clearAfterExecute` in `external_model.py`): when a run started from
  this page reaches FINISHED, after the usual cleanup, `clearForm()` runs.
  The page has no exit code, so it clears after a failed run too. It
  doesn't fire for a finished run picked from a tab, or after switching
  script.
- Tests: `script_view_clear_test.js` (7), `visibility_test.py`
  (`clearAfterExecute` in the external model). Checked on a local server
  at 1180×820, 744×1133 and 390×844: Clear form emptied a typed field and
  the form refolded to "Ready to run with"; with `clear_after_execute`
  the form reloaded after the run with the output kept.

**One branch.** 3.5.0/3.6.0 had been built on
`claude/magical-knuth-vyq10x` while a second session built a different
3.5.0 (`fold_on_load`, its own guides) on `claude/busy-tesla-k9yrai`,
both from 3.4.0. The second was dropped; its pieces 3.6.0 lacked are
above. From now on (the user's call): one working branch, built and
checked (tests, build, a local server, screenshots) before it's merged
to `master`.

## Upstream Sync Status

This fork was imported as a **snapshot, not a git fork**, so there is no
shared history with `bugy/script-server` and `git merge` won't work. Sync by
patch instead:

```bash
git fetch https://github.com/bugy/script-server.git master:refs/remotes/upstream/master
git log --oneline <last-synced>..upstream/master          # what's new
git diff <last-synced> upstream/master | git apply --3way # bring it in
```

**Last synced: upstream `62bd38a` (2026-08-21), applied 2026-11-11.** The
fork originally matched `f92e29e` (2025-12-26). Use `62bd38a` as
`<last-synced>` next time, and update this line after every sync. That
sync brought in:
- **Paginated execution history (#826):** cursor-based paging, indexed in
  the logging service. The History page now has Rows/Previous/Next
  controls. `common/store/executions-module.js` changed, and it's shared
  by the main app, admin Logs and the settings runner store; all three
  were smoke-tested.
- **Cookie hardening:** httponly always; `cookie_secure` defaults to
  whether SSL is on, so it's fine on plain-HTTP LAN access. Also includes
  #812, the xsrf cookie fix.
- **[Breaking, only with `access.user_header_name`]:** the identity header
  is now trusted only with `access.user_header_secret`. This NAS doesn't
  use it.
- **Housekeeping:** configurable `web` folder, `pyproject.toml`, Azure AD
  OAuth scopes.

**Test fixes made alongside the sync.** Each was a stale test, not a code
bug:
- Upstream's cookie change broke upstream's own OAuth/Keycloak tests,
  because their mock request handlers had no `.application`. The mocks in
  `tests/test_utils.py` and `tests/auth/test_auth_abstract_oauth.py` were
  fixed, which turned 23 failing tests green. Upstream `master` still has
  this bug.
- `tests/web/script_config_socket_test.py` never learned about the fork's
  `copyFrom` parameter field, so 4 tests failed from 1.x onwards.
- `ScriptEditDialog.vue` had a `transitionend` listener that called
  `$refs.codeEditor.resize()` after destroy. This is a latent upstream bug,
  and it aborted the whole frontend unit run partway in this fork, which
  hid 14 more failures. It's now guarded and removed on destroy.
- The frontend tests for the sidebar list, `MainAppSidebar` and the admin
  scripts module were rewritten or extended for v2, and
  `tests/unit/main-app/utils/categories_test.js` was added.

**Test baseline after the sync:**
- **Frontend:** 693/693 pass (`NODE_OPTIONS=--openssl-legacy-provider npx
  vue-cli-service test:unit -b ChromeHeadless`).
- **Python:** 1679 pass and 31 fail. All 31 come from the container, not
  the code:
  - `bcrypt`/`crypt` modules missing (htpasswd login only; Python 3.13
    dropped `crypt`)
  - the container's own `HTTPS_PROXY`/`NO_PROXY` env (tornado client config)
  - running as root, so "unreadable" dirs are readable (server_file)
  - no pseudo-terminal (env_utils)
  - pytest's `PYTEST_CURRENT_TEST` env var (executor)

-----

## Language Choice: Lua vs Python

**Use Lua for:**

- Single-endpoint HTTP calls to local services
- File operations and text processing
- ANSI terminal output scripts
- Runner-generator scripts (read/patch/write JSON)
- Lightweight automation with minimal dependencies

**Use Python when:**

- Calling multiple external HTTPS APIs with JSON bodies
- Generating substantial HTML output
- Dispatching across multiple provider SDKs
- Needing ecosystem libraries (parsing, data processing, etc.)

### Which Python: 3.9 (v2) and 3.12 (v3 from 3.2.0)

Scripts must still run on 3.9 while v2 is supported; SCRIPTING.md has the
table. Found 2026-11-26 when AI Overview (`llm_overview.py`,
ss_ollama_llm_experience) failed at import with `str | None` in a
signature; reproduced and both fixes checked on the image. `py_compile`
doesn't catch it (it's a runtime `TypeError`).

Why 3.12 for v3 (the user asked for the best version, 2026-11-26): 3.9 is
past end of life and was holding pandas, PyMuPDF and Playwright on old
releases (their latest need 3.10/3.11+). paddlepaddle has wheels up to
3.13 only. 3.13 also removed `crypt` (`auth_htpasswd.py`'s built-in crypt
path) and modules sibling scripts may use (`imghdr`, `cgi`, `pipes`).
3.12 is supported to October 2028, on the same Debian (trixie). pandas,
PyMuPDF and Pillow are pinned to v2's major versions (`<3`, `<2`, `<12`),
since 3.12 alone pulls pandas 3, PyMuPDF 2 and Pillow 13; lift the pins
with v2's retirement.

### Which Lua: Script Server 2 (5.1) and 3 (5.4), both supported

Script Server 3.0.0 (2026-11-22, the user's call) is Script Server 2 plus
Lua 5.4. The user wanted the 5.1 dependency lessened, and asked for the
change to be a new major version that runs next to v2. Both are
supported, so sibling repos write to the 5.1/5.4 common subset with
`#!/usr/bin/env lua`. SCRIPTING.md has the rules and the difference
table, checked under 5.1.5 and 5.4.6.

Why 5.4: it's the current packaged release (Debian trixie, the
`python:3.9-slim` base, has 5.4.7). Lua 5.5 isn't packaged, and LuaJIT is
5.1. It adds 64-bit integers: dkjson keeps an ID up to 2^63 exact on 5.4
(checked: `4611686018427387905` round-trips), but an mkvmerge UID above
2^63 is still lost.

How the image does it (internals in Core Changes, v3.0.0):
- Debian ranks `lua5.1` (priority 110) above `lua5.4` (20), so
  installing 5.4 leaves plain `lua` on 5.1. The Dockerfile sets the
  `lua-interpreter`/`lua-compiler` alternatives to 5.4 explicitly, and
  `LUA_DEFAULT=5.1` switches back at start-up.
- A C module built for one version can't load in the other. Lua 5.4
  reads `LUA_PATH_5_4`/`LUA_CPATH_5_4` ahead of `LUA_PATH`/`LUA_CPATH`,
  so each version gets its own folders under `/app/data/.deps/lua`
  (luarocks already lays a tree out by version).
- A plain `luarocks` builds for 5.1 on Debian whatever runs the script,
  so the wrapper passes `--lua-version`: `LUAROCKS_LUA_VERSION`, which
  `ensure_module.lua` 1.3.0 sets from `_VERSION`, else plain `lua`'s
  version.

**Lua Version Check** (`scripts/lua_version_check.py`, a platform file)
reports, per installed `.lua` file, its interpreter (from the `#!` line,
or a runner `script_path` such as `lua5.1 x.lua`), `luac5.1 -p`/
`luac5.4 -p` results, functions removed in 5.4 (with shims such as
`table.unpack or unpack` recognised), 5.4-only functions, and `%d` with a
division. It groups files by the repo that imported them (from
`gitea_import_state.json`). It matches patterns, so it can miss things or
raise false alarms; a real run under both versions is still the test.

**Retiring v2** would allow 5.4-only code and `lua5.4` lines, after Lua
Version Check is clean on every repo. That's the user's call, and is
tracked in `ROADMAP.md`.

-----

## Self-Installing Dependencies (Modules and Binaries)

Script-Server's own container is persistent, not recreated per run, so a
script needing a dependency it can't assume is already installed should
install it once, on first run, and reuse it from then on — not require a
human to pre-install anything, and not re-install on every single
execution (`docker run` per invocation is the wrong model here, same
principle as a dependency graduating into `tools/Dockerfile` once it's
needed repeatedly rather than staying ad hoc).

**Scripts install what they need themselves, without root (Script Server
2.3.0+).** The NAS runs scripts as `PUID`, not root, and the image makes
the usual install commands work anyway, so a script needs nothing special:
- **Python:** the `pip install` pattern below installs into
  `/app/data/.deps/python` (`PIP_USER`/`PYTHONUSERBASE`), which Python
  finds automatically. It's kept when the container is recreated.
- **Lua:** `luarocks install x` installs into `/app/data/.deps/lua`
  (a `luarocks` wrapper adds `--tree`), found via `LUA_PATH`/`LUA_CPATH`.
  Also kept. Script Server 3 keeps 5.1 and 5.4 modules apart (see Which
  Lua).
- **Programs:** `apt-get install x` goes through `sudo`, which the image
  allows for apt-get only. These are lost when the container is
  recreated; `ensure_binary.lua` reinstalls on the script's next run.
  `ALLOW_APT=false` on the container turns this off.

Use `ensure_binary.lua`/`ensure_module.lua` (Lua) or the try/except
pattern (Python) as below; don't add `sudo` or `--user`/`--target`
yourself. A dependency many scripts need, or a slow build, can still be
asked for in the image (`tools/Dockerfile` in `nodecentral/script-server`),
as `lsqlite3` was, but that's an optimisation, not a requirement. The
server itself runs with `python3 -s`, so nothing a script installs can
replace its own packages.

**Python module:**
```python
try:
    import mutagen
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, '-m', 'pip', 'install',
                            '--break-system-packages', 'mutagen'])
    import mutagen
```
`--break-system-packages` is required on Debian/Ubuntu Python images (PEP
668) — a bare `pip install` fails with `externally-managed-environment`
otherwise. Confirmed directly: uninstalled `mutagen`, watched the exact
failure, confirmed this recovers it (`ss_music_file_management`).

**System binary — the same shape, generalized:** check `command -v
<bin>`, `apt-get install` on failure, retry once, fail clearly if still
missing. A script that shells out to `ffmpeg`, `mkvtoolnix`,
`imagemagick`, etc. should self-install it the same way a missing Python
package does. `scripts/shared/ensure_binary.lua` and
`ensure_module.lua` are **platform files shipped by this repo** since
2026-11-12. They came from ss_movie_file_management, with the code
unchanged; the usage comment now shows the arg[0]-relative `dofile`, and
both were tested under Lua 5.1 here (`ensure_module` 1.3.0 under 5.1 and
5.4, installing dkjson and lsqlite3 into separate per-version folders). `ensure_binary` checks
`command -v`; `ensure_module` checks `pcall(require)`, otherwise the same
shape. Confirmed working end-to-end for real: forced
`mkvtoolnix` to be absent, watched it self-install via `apt`, confirmed
the script then completed (`ss_movie_file_management`).

-----

## Runner-Generator Pattern

A script can rewrite another script’s runner JSON at runtime to inject
dynamic data — e.g. fetching live values from an API and writing them
into a `multiselect` parameter.

Rules:

- Only patch the parameters you own — leave all others untouched
- Refresh ALL dynamic parameters in a single run (not just the primary one)
- After the generator runs, the user must **refresh the browser** —
  Script-Server does not hot-reload runner configs
- Use `_version` in the runner JSON to confirm the update took effect

-----

## Avoid

- `"type": "select"` — use `"type": "list"`
- `"labels": []` — use `"values_ui_mapping": {}` instead
- A bare `require("cjson")` (or any JSON module) in Lua: nothing installs it.
  Use `dkjson` through `ensure_module.lua` (see Persistent State)
- A top-level `"env": [...]` block in the runner JSON for a DEBUG toggle
  (or anything else) — not a recognized field, silently ignored; use a
  normal `parameters` entry instead
- Folder prefix in `script_path` when `working_directory` is set
- Hardcoded paths, IPs, or credentials anywhere in scripts
- Assuming parameters always exist — always provide defaults
- Claiming Script-Server has a UI for environment variables (it doesn’t)
- A console prompt without a timeout - a scheduled run has nobody to
  answer and waits forever (see Asking for Input While a Script Runs).
  For a simple yes/no, use a `confirm` list parameter instead
  (`["false","true"]`, default `"false"`: preview when false, write
  when true)
- `"shell": false` (or omitting `shell`) when the values script string uses
  quoting, empty literals `''`, or pipe operators — dropdown will be silently
  greyed out
- A values or `default` script that can exit non-zero (missing execute
  bit, unset secret, unreachable service): with no `${...}` in it, the
  whole runner fails to load. Call it through its interpreter and always
  exit 0
- Substituting a `secure`/`constant`/`no_value` parameter into another
  parameter's `values.script` — Script-Server refuses to even load the
  runner (see Parameter substitution in script strings above), a more
  severe failure than a greyed-out dropdown

-----

## Self-Learning Protocol

When you discover something new and valuable during a session — a corrected
convention, a confirmed quirk, or a mistake in this guidance — flag it:

```
⚙ LEARNING DETECTED
What was learned: <concise description>
Confidence: high / medium
Suggested update: <exact text to add, change, or remove>
```

If confidence is high and the learning applies platform-wide:

```
📝 PROPOSED SCRIPT-SERVER.MD UPDATE
Section: <which section>
Change: add / replace / remove
New text: <proposed text>
```

If the learning is project-specific, capture it in the project’s own `.md`
file instead — keep this platform doc free of project-specific detail.

```
🚀 TO DEPLOY
1. This file is CLAUDE.md at the root of nodecentral/script-server — any
   Claude Code session working in this repo loads it automatically.
2. Propose edits in place (see Self-Learning Protocol above) rather than
   maintaining a separate copy elsewhere, so history stays in one place.
```
