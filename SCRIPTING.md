# SCRIPTING.md — Script-Server Scripting Conventions (Focused)

Version: 2.38.0
Last updated: 2026-12-17

This is the **focused** convention doc for any Claude session writing
scripts/runners destined for import into `nodecentral/script-server` —
whether you're working directly in that repo or in one of the independent
Gitea repos that feed it (`ss_music_file_management`,
`ss_movie_file_management`, `ss_photo_file_management`,
`ss_finance_management`, `ss_health_management`, `ss_document_file_management`,
etc.). It covers exactly what you need to produce a compliant script +
runner pair — parameter types, dropdowns, secrets, output formats — and
deliberately leaves out anything about Script-Server's own UI internals
(sidebars, colour themes, Vue components) or server administration (auth
config, admin access). If you need those, or deeper rationale behind any
rule here, the full doc is `CLAUDE.md` in the same repo:

```
https://raw.githubusercontent.com/nodecentral/script-server/master/CLAUDE.md
```

Fetch **this** file (`SCRIPTING.md`) before writing anything:

```
https://raw.githubusercontent.com/nodecentral/script-server/master/SCRIPTING.md
```

*(Kept in sync with `CLAUDE.md` by hand — if you're editing scripting rules
in one, check whether the other needs the same update.)*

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
   file it belongs in — SCRIPTING.md if any script-writing session needs
   it, CLAUDE.md if it's Script-Server-internals-specific>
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
incident happened (see Secrets below): a real script shipped with its own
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
  for preload scripts (see below).
- Prefer Lua for lightweight automation, Python where ecosystem matters
  (see Language Choice below).
- **Lua: write for both 5.1 and 5.4.** Script Server 2 runs Lua 5.1 and
  Script Server 3 runs 5.4, and both are in use (see "Which Lua" below).
- Be conscious of QNAP OS limitations (limited shell utilities,
  non-standard paths).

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
  "Loading a shared Lua helper" below for Lua; the Python secrets example
  for Python). Never ship your own copy of a platform file. Import from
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

## Where a Script Shows Up — category, group, placement (v2.0.0+)

The user view's sidebar is a three-level tree: **Category > Group > Script**.
Collapsed, the sidebar is a slim rail of category icons (e.g. **£** for
Finance). Click one to open that category with its groups and scripts.
Every runner should say where it belongs:

```json
{
  "_version": "1.3.0",
  "name": "Update Prices",
  "category": "Finance",
  "group": "Portfolio",
  "script_path": "update_prices.py"
}
```

- **`category`** — the top level. Use one of the default categories below,
  spelled the same way (matching is case-insensitive, but the spelling in
  `categories.json` is what's shown). Each sibling repo normally uses one
  category for everything it ships: the repo's subject.
- **`group`** — unchanged, now the second level inside the category.
  Optional.
- **Neither is required.** No category → the script goes under
  **Uncategorised**, always the last rail icon. Inside any category, groups
  come first (alphabetical), then scripts with no group (alphabetical). So a
  script with neither category nor group is listed at the bottom of
  Uncategorised, and it still shows up.
- **A group named `Overview` is always listed first** in its category
  (Script Server 2.4.0+; any case, exact name). Use it for a category's
  landing page. **Every repo's category needs one, and it is the first
  entry in the category**: put only the `<Category> Overview` runner in
  that group, so it is the first thing anyone sees on opening the
  category (see "What an Overview runner should contain" below).
  Don't number or prefix group names (`(0) Overview`) to force an order;
  that text shows in the sidebar.

#### What an Overview runner should contain

**Required for every repo's category** (strongly recommended core
requirement, the user's call, 2026-11-22): if your repo adds scripts to a
category, it ships that category's Overview. It answers, in order: **what
is set up and what isn't**, **what to do next**, and **what the data
says**. Proven in ss_health_management (Health Overview, 2026-11-15),
whose first live run caught a data folder that wasn't mounted, an export
left unimported and files nobody had filed, and worked out in
ss_finance_management's Finance Overview. Reference: health's
`scripts/health_overview.py`, `preload/health_overview.py` and
`shared/health_status.py`.

**The worked example to copy is Script Server's own category** (Script
Server 3.4.0, in `nodecentral/script-server`): it follows every rule in
this section and in "Which scripts get a preload".
- `scripts/script_server_overview.py` draws the page.
- `scripts/shared/script_server_status.py` works out the tiles: one
  function per tile, each step a state, title, detail and link. Read it
  for how to check folders, secrets (presence only), backups, run
  history and a result another tool saved.
- `scripts/help/script_server_overview.md` is the guide, with its flow
  picture and the HTML it is drawn from.
- `src/tests/script_server_overview_test.py` checks the layout itself:
  the Overview is alone in its group, every `Tools · <area>` group
  matches a tile, the Help tab lists every runner, and every key script
  has a banner. Copy those tests too.

One runner, group `Overview` (and nothing else in that group, so it is
the category's first entry), named `<Category> Overview`,
`output_format: html_iframe`, with a guide (`help`, item 7) and a preload
(item 1):

1. **Preload banner:** one line, e.g. `3 to do · newest data 2 days old`.
   Read-only, under a second, no network calls: it runs every time
   someone opens the script.
2. **Tab 1, Status: one tile per area** of the category (e.g. Finance:
   Accounts, Statements, Prices, Budgets). Each tile lists that area's
   steps, each marked with one of five states:

   | State | Means |
   |---|---|
   | `Done` | set up and current |
   | `Next` | the next step to take, and it can be taken now |
   | `Needs attention` | was working, now isn't: stale data, a missing folder or secret, a failed last run |
   | `Not possible yet` | waiting on an earlier step (say which) |
   | `Later` | planned, not built yet |

   What a step checks: each folder the area uses (create it if missing
   and allowed; if it can't be created, say why, e.g. not mounted, see
   Storage), each secret (presence only, through `get_secret()`, never the
   value), each package, each data source's freshness and its coverage by
   month, so gaps show.
3. **Every gap links to the runner that fixes it** (`target="_top"`, see
   "Linking to another runner from an `html_iframe` page" under Output
   Formats), or says plainly that the fix isn't built yet. Never a gap
   with no way forward.
4. **Next actions:** the `Next` and `Needs attention` steps from every
   tile in one short ordered list at the top of Tab 1, each with its
   link.
5. **Tab 2, What the data tells us:** the category's key figures and
   trends, worked out from the same sources.
6. **Help tab:** the category's groups and what each is for, which runner
   to use when ("new statement arrived → Import statements"), and a
   glossary of the category's own terms. Keep it short and point to the
   Guide button; it is the fallback on a server older than 3.3.0, which
   has no guide.
7. **A visual user guide for the whole category** (Script Server 3.3.0+,
   required): `"help": "help/<category>_overview.md"` on the Overview
   runner, opened with the Guide button over the page (see "The guide"
   under Presenting the form). It explains what the category's runners
   set out to achieve together, not one script:
   - **"What this category does"** first: the goal in two or three
     sentences, then **a picture of the flow**: data in → the runners
     and groups that handle it → what comes out (the Overview's figures,
     reports, files). One diagram, groups as boxes, arrows for the order
     things are run in, the folders or services each box uses.
   - **"Getting started"**: the first-time steps in order (secrets,
     folders, first import), each naming the runner and its group.
   - **One tab per group**, `Overview` and each `Tools · <area>` in
     sidebar order: what the group is for, each of its runners in a line
     (what it does, when to run it, whether it changes anything), and a
     screenshot of a typical result where it helps.
   - **"Glossary"** last.

   Draw the pictures as png, jpg, gif or webp (the only types served), in
   `scripts/help/<category>_overview/`, e.g. an HTML or SVG drawing
   screenshotted to png, and keep the drawing's source next to it so the
   next change can redraw it rather than patch pixels. Keep text out of
   the picture that the tab already says, and update the picture when a
   group or runner is added, moved or retired.
8. **Optional, a "process new data" step** (a parameter, default on): file
   and import whatever is waiting before drawing the page, with streamed
   progress (a spinner, then ✓ or ✗ per step, see Output Formats) and a
   "Just processed" summary.
9. **Optional, an extra tab only while files need a decision** (e.g. an
   Inbox): what each file contains and what to do with it.

If the Overview's checks are quick (a few seconds, no network calls)
and it has no fields besides item 8's switch, its preload can run the
Overview itself with processing off, instead of the one-line banner, so
the whole page shows on opening with no Execute (see "Which scripts get
a preload" under Preload Scripts). Execute then only processes new data
and redraws. A preload must never file or import anything.

The tabs are the page's own HTML/JS; Script-Server has no tab feature for
output. Never block: a missing source is a Next action, not a failed run.

#### Groups that check and fix: `Tools · <area>`

Runners that check or repair one area (re-import, rebuild an index,
repair tags, verify a mount) go in a group named `Tools · <area>`, one
per area, matching the Overview's tile names: `Tools · Statements`,
`Tools · Prices`. The `·` is U+00B7 with a space each side. Groups
sort by name after `Overview` (`byGroupOrder`), so these sit together,
and the Overview can name the group a fix lives in. A category with only one area can use plain
`Tools`. Script Server's own category has five: `Tools · Secrets`,
`Tools · Notifications`, `Tools · Storage`, `Tools · Scripts` and
`Tools · Dependencies`, one per tile of its Overview.

### Default categories (`conf/categories.json`)

Icons and order live in **one central file in the main script-server
repo**, never in your runner. That way two repos importing into the same
category can't disagree about its icon.

| Category | Icon | For |
|---|---|---|
| `Finance` | £ | `ss_finance_management` |
| `Documents` | `description` | `ss_document_file_management` |
| `Movies` | `movie` | `ss_movie_file_management` |
| `Music` | `music_note` | `ss_music_file_management` |
| `Photos` | `photo_library` | `ss_photo_file_management` |
| `Health` | `favorite` | `ss_health_management` |
| `Files` | `folder` | general file tools |
| `Network` | `router` | `ss_network_management` |
| `Audiobooks` | `headset` | `ss_audiobook_file_management` |
| `Energy` | `flash_on` | `ss_energy_management` |
| `Docker` | `layers` | `ss_docker_registry` |
| `AI` | `memory` | `ss_ollama_llm_experience` |
| `Script Server` | `dns` | script-server's own scripts: group `Tools` (real utilities) and `Demo` (examples) |

**There is no "Admin" group any more.** Genuinely administrative tools use
`"placement": "settings"` (below) and live on the Settings page; everything
else goes in a real category. Don't put new runners in a group called
`Admin`.

**A new category name is fine — it registers itself.** The first time the
script list loads with a runner using a category `categories.json`
doesn't have (whether added via Import from Gitea, the admin form or a
manual copy), the server appends it: with the icon the image's own list
(the table above) has for it, from Script Server 3.1.0, otherwise the
default icon (`label`). Nothing breaks, but the icon is generic until
someone picks a better one. Prefer an existing category, and if you do
need a new one, raise it in the `nodecentral/script-server` session so it
gets a proper icon in the shipped file. **Your runner and scripts must not
set an icon or write `conf/categories.json`:** the admin owns it, and
changes it in **Settings › Customisation** (3.3.0+; Settings › Categories
in 3.1.0 to 3.2.x), which also suggests the image's icon for any category
stuck on the generic one. One character fits
the icon box, so a text icon is a single character (£ or one emoji). An icon is a Material Icons name **from the bundled
`material-design-icons@3.0.1` font** (newer names like `category` or
`currency_pound` don't exist there), or any short text/emoji, which is
rendered as-is (that's how £ works).

### `"placement": "settings"` — admin-only scripts

`"placement": "settings"` moves a runner out of the sidebar into its own
tab in the admin **Settings** page (`admin.html`'s horizontal tab bar, next
to Logs and Scripts). It's **enforced server-side**: non-admins can't list,
open, run or schedule it, even by URL. Import from Gitea, Install Package and
Secrets Manager use it. `category`/`group` are ignored for these runners,
since a settings tab has no sidebar position.

Use it only for genuinely administrative tools that change the platform
itself. Anything a regular user should run or *check* belongs in the
sidebar (e.g. Secrets Viewer and Secret Ingredients Check stay there).

**Linking to a settings script:** its URL is
`/admin.html#/settings/<encodeURIComponent(name)>`, not `/#/<name>`. For
Secrets Manager, use `secrets_store.secrets_manager_link()` rather than
hand-building it.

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

So the Matched Pair Rule's "bump both versions together" is what makes
this readable: a file that only ever shows `CHANGED` gives the person
importing it nothing to go on. Keep the `Version:` line near the top of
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

## Script Requirements

- Shebang line always
- Header comment block: name, version, description
- Debug toggle (`DEBUG=true/false`) with timestamped output — declare it as
  a normal `parameters` list entry (`"type": "list"`, values `false`/`true`),
  not a top-level `"env": [...]` block in the runner JSON. `env` is **not**
  a recognized runner JSON field (confirmed against `script_config.py`'s
  actual recognized-fields list - nothing named `env` appears anywhere in
  it) - Script-Server silently ignores it exactly like any other unknown
  field (see Matched Pair Rule above), so a script relying on it for a
  working DEBUG toggle has none, with nothing in the UI to say so.
- Flush stdout after every print — Script-Server streams live, buffered output
  will not appear until the buffer fills or the script exits. **Python is
  already covered**: Script-Server forces `PYTHONUNBUFFERED=1` into every
  script's environment (confirmed in `src/execution/process_base.py`,
  `prepare_env_variables()` — applies to both its execution paths), so bare
  `print()` already streams live with no `flush=True` or
  `sys.stdout.reconfigure()` needed. The requirement is real for **Lua and
  bash**, which have no such automatic override — flush explicitly there
  (e.g. `io.stdout:flush()` in Lua).
- Safe argument handling with defaults — never assume a parameter exists
- Runnable standalone from terminal AND inside Script-Server

-----

## Execute Permissions — CRITICAL

Script-Server will fail to run any `.sh` file without the execute bit.
For a dropdown's values script, or a `default` script, it's worse than a
greyed-out dropdown - see "A failing values or default script stops the
whole runner loading" below. Always `chmod +x` any new `.sh`/`.py`/`.lua`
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
- Use `"type": "editable_list"` for **"pick an existing one or type a new
  one"** (a category, a tag, a product): free text with autocomplete from
  its `values`, which can be a values script. The server never checks the
  value against the list (only `list`, `multiselect` and `server_file`
  are checked), so a new name goes straight through. Tested: `list`
  rejects `Brand new`, `editable_list` accepts it.

**Field width and rows.** The form is a grid of columns at least 200px
wide (about 4-5 on an iPad in landscape, 1 on a phone). A field takes one
column unless its `ui.width_weight` says more, capped at what fits, so
`10` always means a full row. `ui.separator_before` starts a new row:
`{"type": "new_line"}`, `{"type": "line"}` for a rule above, or
`{"title": "Advanced"}` for a heading. `multiline_text` is always full
width. Long lists (merchants, paths) are much easier to read full width:
- **Before Script Server 3.7.0, `width_weight` widened the cell, not the
  input:** text fields and dropdowns stayed about 225px wide whatever the
  weight, cutting off long dropdown labels and placeholders. From 3.7.0
  the input fills its cell. For both: keep list labels short (about 25
  characters), put the detail in `hint`, and use `multiline_text` for
  anything typed at length.
- From 3.7.0 a `file_upload` takes two columns unless its `width_weight`
  says otherwise (buttons take three), so the file name fits.

```json
{"name": "Merchants", "type": "multiselect", "values": {"script": "..."},
 "ui": {"width_weight": 10, "separator_before": {"type": "new_line"}}}
```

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
calling a shell script instead of using a static array — the primary
mechanism for dropdowns whose content depends on live state.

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

- Script-Server executes the helper when the form loads (and when an
  upstream parameter changes — see Dependent/Chained Dropdowns).
- The helper must print **one value per line** to stdout.
- Store shared helpers in `scripts/shared/`.
- Use absolute paths in `values.script`.
- **A failing values script can stop the whole runner loading** (below).
  Call it through its interpreter and always exit 0.
- Keep helpers fast (a second or two): they run on form open, on every
  upstream change, **and again on Execute**, which can't start until they
  finish (see below).
- Return a sentinel first line (e.g. `-- skip --` or `-- error: <reason> --`)
  so a failure or an optional level is visible/selectable, never a
  silently empty dropdown.

### A failing values or default script stops the whole runner loading

**Confirmed against Script-Server's own code and a live server.** A
`values.script` with **no** `${...}` variables, and every `default`
script, runs while Script-Server loads the runner (`ScriptValuesProvider`'s
constructor in `src/config/script/list_values.py`). If it exits non-zero
(including **126, no execute bit**), the whole runner fails to load: no
form, just the error panel. A dropdown is *not* simply greyed out. A
values script **with** `${...}` variables runs later; if that one fails,
its dropdown is just empty and a warning goes to the server log.

So every values or default script:
- **Is called through its interpreter**, so the execute bit doesn't
  matter: `python3 /app/scripts/shared/x.py`, `bash /app/scripts/shared/x.sh`,
  `lua /app/scripts/shared/x.lua`.
- **Always exits 0.** When it can't produce values (no secret yet, service
  down), print a sentinel such as `-- error: Gitea unreachable --`, or
  nothing at all, and exit 0. For a default script, add
  `2>/dev/null || true` with `"shell": true`, as Import from Gitea's
  `token_key` default does.

Script Server 2.7.0+ says what failed instead of only "Failed to connect
to the server", e.g. `Parameter "repo": Execution failed. Code 126:
/bin/sh: 1: /app/scripts/shared/x.sh: Permission denied`. A runner file
that isn't valid JSON shows the file and the JSON error to admins.

### Keep dropdown scripts to a second or two: they run again on Execute

**Confirmed in the source and on a live server.** A values script runs
when the form opens, when a field it depends on changes, **and again when
you press Execute**: the server reloads the runner and checks each picked
value is still in its list. So a slow helper makes the form slow to open
and **Execute slow to start**: the run can't begin until every helper has
answered again. Slow enough, and Execute fails with "Connection error.
Please contact the system administrator" before your script starts.

Before Script Server 2.8.0 it was worse: the Execute pass ran on the
server's single request thread, so **the whole Script-Server waited** for
every user and page (a 3-second helper held up an unrelated request for
2.7 s). 2.8.0 runs it on a worker thread, so only that Execute waits.

So:
- **Fetch only what the list needs**, in as few requests as you can (one
  call with the right fields, not one per item; no paging through a whole
  API for a dropdown).
- **Cache a remote API's answer briefly** (a few minutes) in the temp
  folder, keyed on everything the answer depends on. **Never cache an
  error**: the next try should ask again. Tested:

```python
import hashlib, json, os, tempfile, time

def cached(key, max_age, fetch):
    """fetch()'s result, reused for max_age seconds. Errors are never cached."""
    path = os.path.join(tempfile.gettempdir(),
                        'ss_cache_' + hashlib.sha1(key.encode()).hexdigest() + '.json')
    try:
        if time.time() - os.path.getmtime(path) < max_age:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    result = fetch()                      # raises on failure: nothing is written
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(result, f)
    os.replace(tmp, path)
    return result

# in the dropdown helper: key on everything the answer depends on
try:
    for symbol in cached('finance-symbols-' + account, 300, fetch_symbols):
        print(symbol)
except Exception as e:
    print(f'-- error: {e} --')         # a sentinel, and still exit 0
```

- **Cache data the runner owns by what it was built from, not by
  time.** For a list worked out from your own SQLite database or JSON
  state, a few-minute cache either serves a stale list or redoes work
  for nothing. Key it on each source's modified time (`st_mtime_ns`) and
  size instead: the database **and its `-wal` file** (a write in WAL
  mode often changes only `-wal`, so leaving it out served a stale list
  in the test), every config or state file you read, and the script
  itself. **Build it in the banner**, which runs as the page opens, so
  the form's later steps only read it back (ss_banking_management: 4.4 s
  down to 0.2 s a step). Name the file with `hashlib`, **never
  `hash()`**: Python randomises `hash()` for every process, so the file
  is never found again. Tested (a change written only to `-wal`, an
  error not cached):

```python
import hashlib, json, os, tempfile

def fingerprint(paths):
    """Changes whenever any source file changes, appears or goes away."""
    h = hashlib.sha1()
    for p in paths:
        try:
            st = os.stat(p)
            h.update(f'{p}|{st.st_mtime_ns}|{st.st_size}\n'.encode())
        except OSError:
            h.update(f'{p}|missing\n'.encode())
    return h.hexdigest()

def cached_derived(name, sources, build):
    """build()'s result, reused until a source changes. Errors are never cached."""
    key = fingerprint(sources)
    path = os.path.join(tempfile.gettempdir(),
                        'ss_derived_' + hashlib.sha1(name.encode()).hexdigest() + '.json')
    try:
        with open(path, encoding='utf-8') as f:
            saved = json.load(f)
        if saved.get('key') == key:
            return saved['data']
    except (OSError, ValueError):
        pass
    data = build()                        # raises on failure: nothing is written
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'key': key, 'data': data}, f)
    os.replace(tmp, path)
    return data

# the same call in the banner and in every dropdown helper:
names = cached_derived('banking-merchant-names',
                       [DB, DB + '-wal', RULES_FILE, os.path.abspath(__file__)],
                       load_names)
```

- **Values are stable identifiers: a name or an id, nothing that
  changes.** Execute re-runs the script and rejects a picked value that's
  no longer in the list, so a value carrying a time, a count or a state
  (`Birkett Long (39 documents)`) fails as soon as that changes between
  opening the form and Execute (seen in ss_document_file_management after
  documents were deleted). Show counts and dates in the banner or a
  `hint` instead.
- **A script that changes what its own dropdown lists** (it files the
  ticked items, so they drop off the list) rejects an immediate re-run
  with the same ticks: `has value X, but should be in [...]`. That's
  correct, not a bug. On Script Server 3.7.0+ set
  `"clear_after_execute": true` so the form refills its lists when the run
  ends, or tap **Clear form**. On older servers, say in the output that
  the form needs a fresh pick (the **+** tab next to the run, or a page
  reload, does it).

Reported from ss_finance_management (2026-11-18).

### shell option

- `"shell": false"` (default when variables present) — raw exec, no bash
  interpretation. Single-quoted args, pipes, and empty-string literals `''`
  will NOT work.
- `"shell": true` — full bash interpretation. Required whenever the script
  string uses shell quoting, empty literals, or pipe operators.
- Security note: `shell: true` with variable substitution is a shell injection
  risk if untrusted users can access the server. Accepted for home-lab use.

### Parameter substitution — and a hard rule

- `${parameter_name}` — injects the current value of another parameter
- `${auth.username}` / `${auth.audit_name}` — auth/user info

**Never substitute a `secure`, `constant`, or `no_value` parameter into
another parameter's `values.script`.** Confirmed on a real instance:
Script-Server hard-refuses to even load the runner —
`Unsupported parameter "X" of type "secure" in values.script!` — the
whole script fails with "Failed to load script info / Failed to connect
to the server" in the UI, not just a greyed-out dropdown. If a dropdown
genuinely needs a secret, resolve it server-side *inside* the dropdown
script itself (`secrets_store.get_secret(...)`), driven only by a plain
field that picks a *name*, never a secret value directly.

-----

## Dependent / Chained Dropdowns

Parameters can depend on each other — each level's values script receives
the upstream selection and filters accordingly, re-running live whenever
the upstream value changes (no browser refresh needed):

```json
{
  "parameters": [
    {"name": "root_path", "type": "text", "default": "/app/data"},
    {
      "name": "path_l1",
      "type": "list",
      "values": {"script": "/app/scripts/shared/fs_browse.sh '' ${root_path}", "shell": true}
    },
    {
      "name": "path_l2",
      "type": "list",
      "values": {"script": "/app/scripts/shared/fs_browse.sh '${path_l1}' ${root_path}", "shell": true}
    }
  ]
}
```

- **A dependent list is empty while any field it uses is empty**, and
  the script isn't even run. Give the controlling field a default.
- **`${multiselect_field}` arrives as a Python list**: `['Tesco | groceries',
  'Shell | fuel']`, not comma-separated (that's only for your main
  script's own arguments and `PARAM_` variable). Wrap it in double
  quotes and parse it, e.g. with `ast.literal_eval`. Confirmed in the
  source and in a browser.
- **Substitution is a plain text replace, with no quoting.** A value
  containing `'` breaks a `'${field}'` in the command. Only substitute
  values you control (fixed options, names from your own lists).
- **A field that uses `${multiselect_field}` re-runs on every tick**,
  once for its values script and once for its default script, and the
  runs queue one after another (the page sends each tick at once, and the
  server works through one form's changes one at a time). The wait is
  ticks × scripts × script time: in ss_banking_management two scripts
  that each loaded ~5,700 names (~20 s) made ten ticks queue for over
  five minutes. So a script that uses a multiselect works **only from the
  text passed in** (which items are ticked); it never loads the data.
  Put anything expensive in a field before the multiselect, or cache it
  (see "Cache data the runner owns" above). Script Server 3.7.0+ skips a
  waiting change when a newer one for the same field is right behind it,
  so quick ticks cost about one run rather than one per tick (measured:
  six ticks against a 2 s script, 12 s on 3.6.0, 2 s on 3.7.0). Older
  servers don't, and a slow tap still costs a run each, so keep the
  script cheap either way.

**Sentinel pattern for optional levels** — emit a sentinel as the first
line (e.g. `echo "-- skip --"`) so a user can stop early without
breaking the main script; resolve the deepest non-sentinel selection in
the main script.

**Icon encoding** — `values_ui_mapping` is static, can't be populated
dynamically. To add icons to dynamic entries, encode them into the value
itself (`echo "📁 /app/data/reports/"`) and strip the prefix before use
(`sed 's/^[^ ]* //'`).

### Fields that follow an Action field

**On Script Server 3.3.0+, hide the fields instead:** `visible_if` (see
"Presenting the form" below) shows a field only for the actions that use
it. What follows is the way to do it on older servers, which have no
way to hide a field; there a field can **follow** another one.
Both a list's `values` and **any field's `default`** can be a script that
uses `${Action}`, and both re-run when Action changes. Then, in the form:
- a list shows its new options and **drops a pick that isn't one of them**;
- a field takes the new default **if it's empty or still holds the old
  default**. Text the user typed is kept.

So a field the chosen action doesn't use can offer and hold only a
sentinel, e.g. `N/A (not used for this action)`. A text field can only
follow through `default`. One helper can answer for every field:

```json
{"name": "Action", "type": "list", "default": "review",
 "values": ["review", "recategorise", "note"],
 "values_ui_mapping": {"review": "Review spending (read-only)",
                       "recategorise": "Recategorise (changes the ledger)",
                       "note": "Add a note (changes the ledger)"}},
{"name": "Category", "type": "list",
 "values":  {"script": "python3 /app/scripts/shared/finance_form.py values Category '${Action}'", "shell": true},
 "default": {"script": "python3 /app/scripts/shared/finance_form.py default Category '${Action}'", "shell": true}},
{"name": "Note", "type": "text",
 "default": {"script": "python3 /app/scripts/shared/finance_form.py default Note '${Action}'", "shell": true}}
```

`finance_form.py values Category recategorise` prints the categories;
for any other action it prints only the sentinel, and `default` prints
the sentinel too. Tested in a browser:
- Action review → recategorise → review: Category went from N/A to the
  categories (default picked) and back to N/A.
- Note followed too, **until the user typed in it**. After that it kept
  the typed text through every switch, including to actions that don't
  use it.

So the **main script must ignore every field the chosen action doesn't
use**, rather than relying on seeing the sentinel. Treat the sentinel as
blank when it does arrive.

Writing the form:
- **Lead with "what do you want to do?"** (the Action field first, its
  labels saying `(read-only)` or `(changes …)`), not with how the
  mechanism works.
- One runner with N/A fields suited the user better than splitting the
  job into several runners.
- Keep the helper fast. It runs on every Action change and again on
  Execute (see above).
- Real example: ss_finance_management `statement_categorise.json` 2.2.0.

Two small patterns that build on this:
- **Pick the only choice automatically.** Give the list a `default`
  script using the same `${...}` as its values, which prints the option
  when there is exactly one and nothing otherwise. The form takes it while
  the field is empty or still holds the last default, so it never
  overrides the user's own pick. (Checked with `ConfigModel`: the default
  follows the Action both ways.)
- **Pick an existing one or type a new one** as an action's target: an
  `editable_list` whose values script uses `${Action}`. A typed name
  passes Execute, because only `list` and `multiselect` values are checked
  against their options, so match it to an existing one case-insensitively
  in the script (`Tesco` = `tesco`) before creating a new one.

| Need | Use |
|---|---|
| Dropdown depends on another field's value | Dynamic values script |
| Values fetched live (API, filesystem, DB) | Dynamic values script |
| Simple recursive file/folder picker | Native `server_file` type |
| Complex data with UI labels known in advance | Runner-Generator Pattern |
| A field's *value* pre-filled from another field's pick, purely for the user to see/confirm | `copy_from` (below) — not a dependent dropdown |

-----

## Presenting the form (Script Server 3.3.0+)

A runner can start with only the first question and let the form grow
from the answers, give each field a label and a hint, group fields into
sections, and have a guide that opens over the form. Every field below is
optional. An older Script Server ignores them and shows every field, as
before, so a runner using them still loads everywhere.

Try **Script Server › Form Demos** (Backup, Field Types, Rules) to see each
one working. Their runners (`conf/runners/form_demo_*.json` in
`nodecentral/script-server`) are the reference examples.

### Runner fields

| Field | What it does |
|---|---|
| `"summary"` | One line under the title. The `description` then folds behind **More**. Without a summary, a description longer than three lines folds anyway. **With a summary and a Guide, leave out `description`** unless it says something neither does: otherwise it only adds a **More** link to repeated text. (A server older than 3.3.0 shows the description and no summary, so a runner that must read well there keeps one.) |
| `"help"` | A Markdown guide, path relative to `working_directory`, ending `.md`: `"help/my_script.md"`. Shows a **Guide** button that opens it over the form. |
| `"sections"` | `[{"id": "where", "title": "Where to"}, {"id": "adv", "title": "Advanced", "collapsed": true}]`. Headings, in this order. A collapsed one opens with a tap and shows how many fields it holds. |
| `"fold_on_execute"` | Default `true`: on Execute the form folds to a **Ran with** line of chips, so the output has the screen. `false` keeps it open (for a form you re-run with small changes). |
| `"fold_when_ready"` | Script Server 3.6.0+, default `true`: when every shown field already has a usable value, the page opens folded to a **Ready to run with** line of chips (description hidden too), so the banner and the output have the screen. Tap **Change** to open it. A field that needs an answer opens it by itself; once the user changes anything it stays open. `false` always opens the form. |
| `"clear_after_execute"` | Script Server 3.7.0+, default `false`: when a run started from the page ends (whatever its exit code), the form goes back to its defaults and its dropdowns are filled in again; the output stays. For "pick, tick, act" runners whose lists change after each run (an item filed moves out of the list). Every runner with fields also has a **Clear form** button next to Execute, which does the same by hand. |
| `"preload_script": {..., "collapsed": true}` | The banner shows only its first line, with **Show** to open it. |

### Parameter fields

| Field | What it does |
|---|---|
| `"label"` | Text shown on the form. `name` stays the key (`PARAM_<NAME>`, `${name}`), so a label can change without breaking anything. |
| `"hint"` | A short line under the field, always visible. Keep it to one line. Before 3.7.0 a hint under a `ui.style: "buttons"` row sits hard against the buttons; on such a server put that line in `description` (the (i)) instead. |
| `"description"` | Now behind an (i) button next to the field (a hover tooltip on a desktop too). Use it for the longer explanation. From 3.7.0 the (i) sits right after the field's label; before, it sat in the top-right corner of the field's cell, so on a full-row field (a row of buttons on an iPad) it was at the far edge of the form. |
| `"placeholder"` | Grey example text in an empty text field. It's not a value: use `default` for that. |
| `"help_anchor"` | The guide tab the (i) popup's **Open in guide** link goes to: the `##` heading, lower case, spaces as `-` (`## How it works` is `how-it-works`). |
| `"section"` | A section `id` from the runner's `sections`. |
| `"visible_if"` | When the field is shown at all (below). |
| `"ui": {"style": "buttons"}` | A `list` drawn as a row of buttons. Use it for two to five short choices. It works with a values script too, so the choices can follow the state. |
| `"required"` | The label gets a `*`. Before 3.7.0 the field showed a red **required** as soon as the page opened, which read as an error on arrival; from 3.7.0 that shows only once the user has left the field empty or pressed Execute. If the runner must look right on an older server, don't make the main typed field `required`: check it in the script with a friendly message. |

### `visible_if`

The rule looks at the fields **above** this one, by `name`, and uses the
values the script receives (`"nas"`), not the `values_ui_mapping` labels.

```json
{"action": "backup"}                         equals
{"action": ["backup", "restore"]}            any of these
{"dest": {"not": "usb"}}                     anything but (empty counts as "not usb")
{"note": {"empty": false}}                   filled in ({"empty": true}: left empty)
{"what": "all", "dest": "nas"}               several keys: all must match
{"any": [{"action": "prune"}, {"debug": true}]}   either one
```

- A tick box (`no_value`, or a `true`/`false` field) compares as
  `true`/`false`. A multiselect matches if any ticked value matches.
- A hidden field counts as empty for the rules below it, so a chain
  (action → destination → folder) closes back up when an early answer
  changes.
- The runner fails to load, with the reason on the page, if a rule names
  a field that is below it, itself, an unknown field or a `secure` one.

**A hidden field isn't sent.** The script gets no `PARAM_X` and no
`--x`. A hidden `required` field doesn't stop Execute. A value for a
hidden field from a schedule or an old run is dropped (and logged), not
an error. So:
- A field that isn't sent at all (an older schedule, a saved call) counts
  as its `default` for the rules (Script Server 3.6.0+; before, as empty).
  So give the field that drives the rules a default.
- **Read every field with a fallback** (`os.environ.get('PARAM_X', default)`):
  a field your action doesn't use may simply be absent.
- Don't rely on a hidden field's `default` reaching the script. If the
  script needs a value whatever the form shows, keep that field visible.
- A dependent dropdown script (one with `${...}`) doesn't run while its
  field is hidden. It runs when the field is shown. A dropdown script
  with no `${...}` still runs when the form loads.

**On a server older than 3.3.0** every field shows and is sent, and
`required` applies to all of them. If the runner must work there too,
don't make a conditional field `required`; check it in the script
instead, or keep the `N/A` sentinel pattern from "Fields that follow an
Action field" above.

### The guide

- `scripts/help/<name>.md`, with `<name>` the script's base name: one
  more file of the matched set. Pictures go in `scripts/help/<name>/`
  and are linked relatively: `![Flow](<name>/flow.png)`. Only png, jpg,
  gif and webp, and only from the guide's own folder.
- Each `##` heading becomes a tab. Start with what the user does (a
  "How it works" tab), then reference tabs (secrets, glossary).
- Links: `https://...` opens a new browser tab; `/#/Runner%20Name`
  opens another runner.
- Import from Gitea copies `scripts/help/` like every other file under
  `scripts/`.
- Bump the runner's `_version` when you change the guide.

### Keep the runner's own text short (Script Server 3.6.0+)

The page above the form is for doing, the guide for reading (the user's
call, 2026-12-15, after older runners opened with a wall of text):
- `summary`: one line, at most 120 characters, saying what the runner
  does ("Install or update Script Server repos from Gitea.").
- `description`: at most 200 characters, or none at all. It shows under
  **More** and as the sidebar tooltip.
- Everything else (how it works, what each choice does, secrets,
  troubleshooting) goes in the `help` guide. Every `Tools · <area>`
  runner and every settings runner has one.
- The same goes for a field: `hint` is one line, the longer text in its
  `description` (behind the (i)) or the guide.

`src/tests/runner_text_test.py` in `nodecentral/script-server` checks
this repo's runners against these limits; copy it if you want the same
check in yours.

A test that loads your runners with Script Server's own `ConfigModel`
(to prove they load, as the page would) must give `ProcessInvoker` an
`EnvVariables`, not a dict: `ProcessInvoker({})` fails with `'dict'
object has no attribute 'build_env_vars'` as soon as a runner has a
values or default script.

```python
from model.script_config import ConfigModel          # Script Server's src/ on sys.path
from utils.env_utils import EnvVariables
from utils.process_utils import ProcessInvoker

invoker = ProcessInvoker(EnvVariables(dict(os.environ)))
model = ConfigModel(config, path, 'test', 'test', False, runners_dir, invoker)
```

### Writing a dynamic form

1. Lead with **What do you want to do?** as buttons, with nothing else
   shown until it's answered.
2. Show each next field only when the answer before it needs it.
3. Put rarely used options (debug, retries) in a collapsed `Advanced`
   section rather than hiding them with a rule.
   **Leave the leading questions outside any section**: their labels
   already ask the question. Fields without a section are drawn at the
   top with no heading, and a section whose fields are all hidden shows
   no heading. Use sections only for groups that need a title, chiefly
   the collapsed `Advanced`, and never give a section the same words as
   its first field's label (the question then shows twice).
4. Give every field a `label`. Put the one line a user needs in `hint`,
   and anything longer in `description` or the guide.
5. Have the script print what it received, or at least the choice it
   acted on, so a run's output explains itself.
6. **Give every field a default that does the everyday job** (Script
   Server 3.6.0+). Then the page opens folded, one tap from Execute, and
   on a phone the banner and the output aren't pushed off the screen by
   the form. A field with no sensible default (what to restore, a name)
   keeps the form open, which is right: the user has to answer it. A
   field only some actions need goes behind `visible_if`, so it doesn't
   keep the form open for the others.
7. **Check the form on the real page before calling it done.** JSON
   checks and a clean load prove the runner works, not that the form
   reads well: forms that passed both have looked poor on the iPad. Either
   ask the user for an iPad screenshot, or run Script Server locally and
   screenshot it at iPad size:
   ```bash
   cd web-src && npm install && NODE_OPTIONS=--openssl-legacy-provider npm run build
   cd .. && python3 launcher.py   # needs conf/conf.json (port, "admin_users": ["*"]) and conf/logging.json
   ```
   then open `http://localhost:<port>/#/<Runner%20Name>` at 1180×820
   (iPad landscape) and 744×1133 (iPad Mini portrait), with a browser
   or Playwright. Check: nothing cut off, nothing overlapping, the banner
   says the right thing, and the form opens as you meant (open, or
   folded when ready).

-----

## Pre-filling a Field's Value from Another Field — copy_from

Different problem from Dependent Dropdowns above: that re-fetches a
dropdown's *options*; `copy_from` sets a plain (or `editable_list`)
field's *value* itself from a segment of another field's current value,
purely so the user sees it echoed back rather than staring at a blank
field. Built for Secrets Manager: picking `sonarr | API_KEY | ○ not set
yet | needed for X` in the Entry dropdown fills **New Key** with
`API_KEY` and **Description** with `needed for X` — nothing the user
has to type, and nothing the *submitted* value actually depends on
(New Key/Description are still ordinary fields; the pre-fill is a
convenience, not a hidden coupling — the user can always overtype it):

```json
{
  "name": "new_key",
  "param": "--new_key",
  "copy_from": {"parameter": "entry", "segment": 1}
}
```

`copy_from: {parameter, segment, separator?, rest?}` — `parameter` is
the source field to watch; `segment` (0-based) picks out one piece after
splitting the source's current value on `separator` (default `' | '`,
matching this fork's existing pipe-delimited dropdown-line convention —
see `dropdown-entries`/`dropdown-tokens`/`dropdown-repos` throughout
`scripts/shared/`); `rest: true` rejoins from `segment` to the end
instead of taking that one piece alone, for a free-text trailing field
that might itself contain the separator (Secrets Manager's Description
uses this). No skip-list is needed for "don't fill this in" cases (e.g.
Secrets Manager's `+ CREATE NEW ENTRY` sentinel, or nothing picked yet):
a source value clears the target to `''` unless it actually contains
`separator` at least once — checking against `segment` alone isn't
enough on its own (splitting a value with *no* separator still yields
one part, so for `segment: 0` that one part would otherwise pass
straight through as if it were real — caught live in a browser, not
just by reading the code, see CLAUDE.md's Secrets Store history).

Read once at parameter-config load time server-side
(`ParameterModel.copy_from` in `src/model/parameter_config.py`, passed
through untouched via `parameter_to_external()`) and applied client-side
in `web-src/src/main-app/store/scriptSetup.js`'s `setParameterValue()` /
`deriveCopyFromValue()` — a genuine Core (frontend) change, so it needs
`npm run build` + a Docker image rebuild to take effect, unlike every
other change in this doc's Secrets section which is plain Python/JSON.

-----

## Native File Browser — server_file type

For pure file/folder picking without custom logic:

```json
{
  "name": "input_file",
  "type": "server_file",
  "file_dir": "/app/data",
  "file_recursive": true,
  "file_extensions": ["pdf", "csv", "json"]
}
```

`file_dir` required; `file_recursive` (default false), `file_extensions`,
`file_type` (`"file"`/`"dir"`) optional. Use chained dynamic dropdowns
instead when you need icon decoration, per-level filtering, or logic at
each level.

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
- **Before Script Server 3.7.0 the field looks broken on an iPad:** its
  label is drawn over the small upload icon, there's no "Choose file"
  button, and nothing shows until a file is picked. Keep the `label`
  short and put what to pick in `hint` (`CSV or PDF, up to 10 MB`). From
  3.7.0 the label sits above, with a **Choose file** button and the file
  name (or "No file chosen") beside it.

-----

## Secrets

**Use the Secrets Store for anything shared or repeated.** Three tiers,
in order of preference for most cases:

1. **Secrets Store** (preferred for API keys/tokens reused across runs) —
   a JSON store (`/app/data/secrets.json`) keyed by **product** (the
   service the secret belongs to - `gitea`, `paperless`, `finnhub`) then
   **key** (the credential within it - `TOKEN`, `API_KEY`, `URL`), managed
   via the **Secrets Manager**/**Secrets Viewer** runners in the main
   script-server repo, backed by `scripts/shared/secrets_store.py`. A
   product should always be one real product/service - never a grouping of
   several unrelated providers under one umbrella name (an earlier version
   of this store had exactly that, a `finance` product holding eight
   different providers, and it caused real confusion - see CLAUDE.md's
   Secrets Store section for the full account). If you're adding a new
   integration, give it its own product.

   **Consume from Python:**
   ```python
   import os
   import sys
   # Relative to this script, so it also runs standalone outside the container.
   # A preload under scripts/preload/ needs one more os.path.dirname(...).
   sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
   from secrets_store import get_secret

   api_key = get_secret('finnhub', 'API_KEY', 'used by Portfolio Prices')
   if api_key is None:  # placeholder now registered in Secrets Manager
       sys.exit('finnhub.API_KEY is not set - pick "finnhub | API_KEY" from Secrets Manager\'s Entry dropdown and set its value.')
   ```

   **Consume from Lua/bash** (shell out to the same Python helper - exit
   code 1 if unset):
   ```bash
   API_KEY=$(python3 /app/scripts/shared/secrets_store.py get finnhub API_KEY "used by Portfolio Prices") \
     || { echo "finnhub.API_KEY is not set - pick 'finnhub | API_KEY' from Secrets Manager's Entry dropdown and set its value." >&2; exit 1; }
   ```

   **Service URLs: `http://<NAS IP>:<published port>`, never a container
   name.** Script-Server runs with host networking (`network_mode: host`),
   so Docker container names (`paperlessngx`, `sonarr`...) don't resolve
   from it. A URL stored in the Secrets Store must use the NAS's address and
   the port the service publishes (`docker ps` shows it), e.g.
   `http://10.0.0.41:8777` - and any preload banner or error message that
   tells the user what to set must say the same.

   **The workflow, for every secret a script needs:** the script's request
   writes a placeholder → it shows in Secrets Manager's **Entry** dropdown
   as `not set yet` → the user picks it there and types the value. Never
   send the user to `+ CREATE NEW ENTRY` or ask them to type the
   product/key themselves - that was tried (a link pre-filling Create New
   Entry) and found wrong in the first real test: it bypassed the
   placeholder the script had already written.

   **Every script that needs a secret, whatever it is, prepares for its
   own `get` to succeed - three things, all required:**
   1. **Call `get_secret()` with literal product/key names and a purpose**
      (the third argument - same for the Lua/bash `get`). If the secret
      isn't set, that call **registers a placeholder** in the store
      (`/app/data/secrets_discovered.json`, names + purpose only, never a
      value), so it appears in Secrets Manager's dropdown as `not set
      yet` and the user just picks it and types the value.
   2. **Check it in the script's preload** with
      `missing_secret_banner_html()` (below) - add a preload if the script
      has none. The preload runs as soon as the script is opened, so the
      banner and the placeholder both exist before it's ever run.
   3. **Fail clearly on `None`** - tell the user which entry to pick
      (`"finnhub | API_KEY"` from Secrets Manager's Entry dropdown) and to
      set its value; never crash on it or carry on silently.

   **Say how to test it (Script Server 3.5.0+).** Pass a `test` spec with
   the request, so Secrets Viewer's **Test** button (one per product) and
   **Test a Secret** can try the key with no code of their own. One
   read-only GET, the sample URL with `{KEY}` placeholders for the same
   product's keys (filled in at test time, URL-encoded in a query string):

   ```python
   get_secret('sonarr', 'API_KEY', 'used by Media Scan',
              test={'url': '{URL}/api/v3/system/status',
                    'headers': {'X-Api-Key': '{API_KEY}'},
                    'expect': 'version'})        # optional: text the reply must contain
   ```

   Lua/bash: `secrets_store.py get sonarr API_KEY "used by Media Scan"
   --test-url '{URL}/api/v3/system/status' --test-header 'X-Api-Key:
   {API_KEY}' [--test-expect version]`. A 2xx answer is OK; 401/403 means
   the key was refused. Pick an endpoint that only reads (a status, a
   "who am I", a one-item list) and never costs money. Never put a real
   value in a spec: only `{KEY}` placeholders. Until every key in the spec
   is set, the button says which one is still missing. A spec is optional,
   but a product without one (and without a built-in check) can't be
   tested.

   **Never invent a parallel secrets mechanism** (a local `.env` file, a
   custom `secrets.py` helper, etc.) — this has already happened once
   (a `paperless_metrics_dashboard.py` script arrived with its own
   dotenv-based secrets, unaware `paperless.URL`/`paperless.TOKEN` were
   already reserved in the shared store). Check whether your service's
   product already exists (ask, or read `conf/secrets_defaults.json` -
   checked-in data, not a Python file) before building anything of your
   own.

   **Setting a secret, via Secrets Manager (a settings page in the main
   script-server repo, not something you edit here):** since 3.6.0 the
   page shows one card per product, with every key a script asked for
   under **Needs a value**; the user taps the key and types the value.
   Its classic form (still there, and on older servers) works the same
   way: pick the entry from the Entry dropdown - a set entry to
   update it, or a `not set yet` placeholder (curated in
   `conf/secrets_defaults.json`, or registered by a script's own
   `get_secret()` call) to fill it in. That alone carries the product/key.
   Only for an ad hoc secret that no script asks for, pick
   `+ CREATE NEW ENTRY` and fill in two fields together with Value in the
   same run: **New Product** (an `editable_list` - pick an existing
   product from the autocomplete, or type a brand new one, e.g. `Adobe`)
   and **New Key** (plain text, e.g. `API_KEY`). An optional **Description**
   field records what the secret is for - leaving it blank on an update
   keeps whatever description was already there. Run it - the value is
   never echoed back, only a character count confirms it was set. This is
   a human action inside Script-Server's UI; a Claude session in a
   sibling repo should tell the user exactly which `product | KEY` entry
   to pick (never guess), but can't run Secrets Manager itself.

   **Never guess a product/key name** for a value you're about to
   consume — a wrong guess is worse than none (looks configured while
   silently failing). Confirm the exact key your script calls
   `get_secret()` for. You don't need `conf/secrets_defaults.json` for a
   new secret to show up - step 1 above registers it on the NAS the first
   time the script (or its preload) asks. Flag a new product as a
   learning anyway (see Learning & Sharing above) if it deserves a
   curated, hand-written description there.

   **A curated default comes with a test (Script Server 2.9.0+).** Every
   entry in `conf/secrets_defaults.json` must have a check in **Script
   Server › Tools › Test a Secret**, which tries the key against its real
   service and shows something back (an AI reply, a live price, your
   library's size, a notification). A test in the main repo fails the
   build if one is missing. So when you ask for a new curated entry, say
   which **cheap call proves the key works** and what it could show (one
   request, read-only, no paid tier), and the main repo adds both
   together. The file is a platform file since 2.9.0, so new entries
   reach every install on its next restart.

   **Try a key before relying on it:** Test a Secret, pick the entry (or
   "All secrets that are set"), Execute. Keys are never shown, even where
   a provider echoes them in an error.

   **There is no central scanner that discovers what a script needs from
   its source** - that design was rejected (it could invent secrets no
   real script uses). Registration happens only through the script's own
   `get_secret()` call, so a placeholder always belongs to a real script
   asking for exactly that product/key. The preload check (step 2):
   ```python
   from secrets_store import missing_secret_banner_html

   banner = missing_secret_banner_html('sonarr', 'IP_PORT', 'used by Media Library Scan')
   if banner:
       print(banner)  # names the "sonarr | IP_PORT" entry to pick, links to Secrets Manager
   ```
   `banner` is `''` if already set (and registers the placeholder if
   not). The banner tells the user to open Secrets Manager (a link,
   deliberately with nothing pre-filled) and pick `product | KEY` from the
   Entry dropdown. If the placeholder couldn't be written it says so rather
   than suggesting a manual entry. See `scripts/preload/import_from_gitea.py`
   in the main repo for a working reference. Use `missing_secrets_banner_html([(product, key, purpose),
   ...])` for a script needing more than one secret, and
   `scripts/preload/notify.py` for secrets that are alternatives (either
   service will do). Always use `output_format: html_iframe` for the
   preload if you want the warning styled - plain `html` strips the
   inline styles (link still works, just unstyled).

   **Security posture:** plaintext on disk (`chmod 600` best-effort),
   same risk tier as a Docker environment block — not an encrypted
   vault. Fine for a home-lab, trusted-network key.

2. **Secure runner parameter** — a one-off value entered per run, masked
   in the UI and in execution-history logs:
   ```json
   { "name": "API_KEY", "secure": true, "pass_as": "env_variable" }
   ```
   Note: `secure: true` controls *both* the masked `<input type="password">`
   rendering *and* history-log redaction from one flag — there's no way
   to get one effect without the other.

3. **Docker environment block** — for a single value that rarely changes
   for the whole container (`environment:` in `docker-compose.yml`).
   Script-Server has **no UI panel** for environment variables generally.

Never hardcode secrets, paths, or IPs directly in a script.

-----

## Parameter Passing

- All positional args arrive as **strings** — cast manually:
  `tonumber(arg[1])` in Lua, `int(args.value)` / `args.flag == "true"` in Python
- Named flags: `--flag value` or `--flag` for booleans
- `multiselect` delivers comma-separated selected values as a single string
- In Python, prefer `os.environ.get('PARAM_{NAME}')` over argv parsing —
  Script-Server sets this automatically for every parameter (v1.18+)
- Default env var name: `PARAM_{CAPITALIZED_NAME_WITH_UNDERSCORES}`,
  override with `"env_var": "MY_CUSTOM_NAME"` in the runner
- **A parameter's `name` is its label on the form**, so make it readable:
  `"Current category"`. There's no separate `label` key. Every run of
  characters that aren't letters, digits or `_` becomes one `_`, then
  upper case: `PARAM_CURRENT_CATEGORY`. Another field's script refers to
  it as `${Current category}`.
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

### Check a library is really there before comparing it with stored state

**A moved or missing bind mount usually leaves an empty folder behind**,
not an error. A script that lists the library (`find … 2>/dev/null`,
`os.walk`) and compares it with a catalogue then sees every file as
deleted, and an "update" wipes the catalogue. This happened to
ss_photo_file_management on 2026-11-22, after the move from
`/app/pictures` to `/app/media/pictures`; the movie and audiobook moves
have the same risk. Checked here: an empty mount point and an unreadable
library both list zero files with the errors thrown away, the same as a
library that really was emptied.

So, before any comparison that can drop or rewrite entries:
- **Check the folder exists, can be read and isn't empty.** If not, stop
  with a "share not mounted?" message and change nothing.
- **Don't throw away errors from the listing.** A folder that can't be
  read isn't a folder of deleted files: leave its entries alone. In shell,
  keep `find`'s stderr and its exit code (1 when anything was unreadable).
- **When the library's path changes but the files are the same**, rewrite
  the stored paths (old prefix to new) instead of rebuilding from scratch.
- Worth adding: if a run would drop more than, say, half the catalogue,
  ask first (a `confirm` parameter) rather than doing it.

Tested here, including as a non-root user with an unreadable sub-folder:

```python
import os

def library_problem(path):
    """Why the library can't be trusted to list its files, or None if it can."""
    if not os.path.isdir(path):
        return f'{path} is missing. Is the NAS share mounted?'
    try:
        with os.scandir(path) as entries:
            if next(entries, None) is None:
                return f'{path} is empty. Is the NAS share mounted?'
    except OSError as e:
        return f"{path} can't be read ({e.strerror}). Check the share's permissions."
    return None

def list_files(root):
    """(files, unreadable folders). Never mistake an unreadable folder for deleted files."""
    files, unreadable = [], []
    for folder, _dirs, names in os.walk(root, onerror=lambda e: unreadable.append(e.filename)):
        files += [os.path.join(folder, n) for n in names]
    return files, unreadable
```

-----

### Writing to users' files: assured, but not painful

From ss_photo_file_management (2026-11-22, `13e9d4f`, sabotage-tested;
the exiftool points re-checked here with exiftool 12.76). It applies to
every repo that changes a library: photo EXIF, movie tracks, music tags,
audiobook `metadata.opf`. **Assured:** the user sees the real effect
first, confirms once, and every file is read back afterwards, with
nothing else changed. **Not painful:** a bulk job is one confirmation,
and per-file control is there when asked for, never required.

1. **Show the real effect first, on copies.** Write to a copy
   (`exiftool -o trial.jpg -TAG=value original.jpg`), then diff every
   tag of the original and the copy:
   `exiftool -j -n -G1 -a FILE`. Only a full diff shows what the format
   adds by itself. Setting just `GPSLatitude` on a plain JPEG also added
   `GPS:GPSVersionID`, four `IFD0` resolution tags and
   `File:ExifByteOrder`. Small job: trial every file. Bulk job: trial a
   sample of each **kind** of change (e.g. "add GPS", "fix date"), and
   show the diff per kind.
   **Large media (films), where a trial copy isn't practical:** skip the
   copy. Instead, show the planned change per file, then compare each
   file's **complete** metadata report before and after the write; only
   the intended fields may differ. From ss_movie_file_management
   (`movie_fix_default_audio.lua`, 2026-11-26), where it caught a fake
   `mkvpropedit` that also renamed a track. Checked here (mkvtoolnix 82):
   - `mkvmerge -J` after an in-place `mkvpropedit` changing two default
     flags differed in exactly those two fields, so compare all of it.
   - `ffprobe -show_streams -show_format` also showed `format.size` and
     `format.bit_rate` changing: `mkvpropedit` grew the file (43,677 to
     44,004 bytes), and `bit_rate` is derived from the size. Exclude those
     two, or every file fails the check.
   - The modified time changed as well, so step 5 still applies; the
     journal (step 3) and the read-back (step 4) still do too.
2. **One confirmation for the whole job:** a `confirm` list parameter,
   default `false` = preview (see Asking for Input). Offer narrowing as
   optional fields: **only** these files, **except** these, **detail**
   (show every file's diff). Leave them empty and the whole job runs.
3. **Journal before writing.** Record each file's old values and its
   modified time in `/app/data/<subject>/`, per run, so any run can be
   undone, **including files that failed the check**. Those are the
   ones most likely to need it.
4. **Read back every file after writing.** Check that only the expected
   tags changed, each to the value asked for (the trial's diff for its
   kind is the expected list, so a bulk job checks every file without
   copying the library), and that the modified time is exactly as before.
   List each failure with what differs; summarise the successes in one
   line.
5. **Keep the modified time exactly.** `exiftool -P` keeps it only to the
   whole second (`10:20:30.123456789` became `10:20:30.000000000`).
   Save `stat -c %y FILE` before writing and `touch -d "<saved>" FILE`
   afterwards; that restored it to the nanosecond.

- **exiftool isn't in the image:** `ensure_binary("exiftool", "apt-get
  install -y libimage-exiftool-perl")`.
- A new script still needs its execute bit (Execute Permissions above).
- Reference: ss_photo_file_management `scripts/shared/photo_write.lua`.

## Persistent State Across Runs (Inventories / Registries)

A script can build up state *across* runs (device inventory, backup
registry, processed-jobs list) instead of just reporting a snapshot:

1. **Collector** gathers current data, upserts into a JSON file under
   `/app/data`, keyed by a **stable identifier** (MAC address, not IP; a
   filename hash, not a timestamp). Preserve human-customized fields
   (e.g. a label) rather than overwriting them each run.
2. **Editor** lets a human customize one entry, picked from a dynamic
   dropdown sourced from the same JSON file.
3. **Viewer** renders the whole store as a table.

**Lua has no JSON library by default** (5.1 or 5.4).
Don't hand-roll one. Either write the store logic in Python (stdlib
`json`) as a shared helper that a Lua collector calls via
`os.execute`/`io.popen`, or use **`dkjson`, the standard Lua JSON library
for every repo**, loaded through `ensure_module.lua`:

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

- **Never a bare `require` of a JSON module.** Nothing installs it, so it
  fails on the NAS with `module 'cjson' not found` (ss_finance_management's
  daily price run, 2026-11-21). Load it with `ensure_module.lua` as above.
- **`decode` returns `nil, pos, err` on bad input; it doesn't raise.** So
  `pcall` alone reports success. Check `err`, as above.
- **`null` decodes as `nil`**, so the key looks missing. Pass `json.null`
  as the third argument (`json.decode(text, 1, json.null)`) when you need
  to tell `null` from absent.
- dkjson is pure Lua (no compiler needed); `lua-cjson` is a C build. Both
  decode numbers as doubles, so cjson has no precision advantage (below).

Checked here with dkjson under Lua 5.1 and 5.4, including that snippet
loaded through the real `ensure_module.lua`.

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

**Escape user-supplied text before rendering as HTML** — if an editor
lets a human type free text and a viewer renders it with
`output_format: html`/`html_iframe`, escape it (`html.escape()` in
Python) at the point you build the markup.

-----

## Preload Scripts — Info Banner Before the Form

A runner can show a banner on the script's page via a separate
command run the moment the page opens — before any parameter is set.
**The banner is drawn under the Execute button, not above the form**, so
in a banner, a guide or an error message call it "below" or "under
Execute", never "above". (Script Server 3.7.0+ sizes its panel to the
banner when nothing has run yet; before that a short banner sat in a tall
grey panel.)

```json
{
  "preload_script": {
    "script": "/app/scripts/shared/check_something.sh",
    "output_format": "html"
  }
}
```

**Critical differences from a dynamic dropdown's `values.script`:**
- **No `shell` option** — always executes directly, never via `shell: true`.
  For pipes/`&&`/`$VAR`, invoke `bash -c "..."` as the command itself.
- **No stdin, no parameter values at all** — a preload script cannot
  read input or see any form field's value, even a default. Anything it
  needs (like a service URL) must come from somewhere else it CAN reach —
  the Secrets Store is the right answer here, not a hardcoded constant.
  **Yes, a preload script can call `get_secret()`** - it's a plain file
  read with no dependency on runner parameters at all, so it works
  identically inside a preload script and a main script. Real, working
  precedent: `scripts/preload/import_from_gitea.py` imports
  `secrets_store.get_secret` and `gitea_client.resolve_gitea_url()`
  directly to check readiness before the form even loads. One gotcha: a
  preload script under `scripts/preload/` is one directory deeper than a
  main script under `scripts/`, so its `sys.path.insert(...)` needs an
  extra `os.path.dirname(...)` to still land on `scripts/shared` - copying
  a main script's path-setup line verbatim into a preload script will look
  right but resolve one level wrong.
- **Purely informational, never blocking** — cannot prevent the main
  script from running; re-check anything that actually matters in the
  main script too.
- **Failure is visible (Script Server 2.9.0+)** — a non-zero exit, or a
  script that can't start at all (e.g. no execute bit), shows "The banner
  script failed" and the reason where the banner would be. Before 2.9.0
  nothing showed at all. Call the script through its interpreter
  (`"script": "python3 /app/scripts/preload/name.py"`), so it doesn't
  depend on the execute bit.

**Where the preload script should live** — four cases, in order of how
common they are:
1. **Inline** for a one-line static message (`"script": "echo '...'"`).
2. **The main script itself, with a flag** — ONLY when the preload
   content is genuinely a subset of what the main script already
   computes (true self-referential case).
3. **A standalone file under `scripts/preload/<name>.<ext>`**, matching
   the main script's base name — the common case. A preload's real job
   is different content (current defaults, live context, warnings), not
   a mode of the main script.
4. **Another runner's own script, pointed at directly** — when the
   desired content isn't a subset of *this* runner's logic, but is
   *exactly* what a separate, already-existing runner does as its whole
   job, point `preload_script` straight at it rather than duplicating
   the logic. Only safe when the reused script has no required
   arguments, no stdin, and is side-effect-free.

### Which scripts get a preload

**Every key script has one.** A key script is one the category depends
on or one people use regularly: its Overview, anything that needs a
secret, a mounted folder or another service, and the main import, sync
and report runners. Its banner says, before anyone fills in the form:
- whether it can run: each secret, folder and service it needs, with a
  link to the fix (`missing_secret_banner_html()` for secrets);
- the context for this run: when it last ran, how old the newest data
  is, how much is waiting (`4 statements waiting to import`).

Start it with a one-line **Ready** / **Not ready** status, then the
context; a banner that's only a heading isn't worth its space. Small
demos and one-off tools can skip it.

**Showing the last runs.** A banner can list a script's recent runs and
link each one to its full output:
- Every run gets an `EXECUTION_ID` environment variable (unless one of
  your fields already uses that name).
- `/#/history/<id>` opens that run's saved output; from an `html_iframe`
  banner use `<a href="/#/history/<id>" target="_top">`.
- The run logs are `/app/logs/processes/*.log`. Each starts with a
  header of `key:value` lines, ending at `>>>>>  OUTPUT STARTED <<<<<`:
  `id`, `user_name`, `script` (the runner's name), `start_time` (epoch
  milliseconds), `command` and `output_format`, plus `exit_code` once the
  run has finished (none while it's running, so show it as in progress,
  not failed). Read only the header, and only your own script's logs.
- `command` includes `--flag` values (secret ones masked) but not values
  passed only as `PARAM_X` environment variables. So a script that wants
  to show what each run was asked saves that itself, under
  `/app/data/<subject>/`, keyed by `EXECUTION_ID`.
- Examples: `shared/llm_history.py` in ss_ollama_llm_experience, and
  `script_server_status.run_history()` in this repo.

**A script with few or no fields runs itself in its preload, so nobody
has to press Execute.** When a script only reads and reports (a
dashboard, viewer, status page or report), and it has no fields or every
field has a sensible default, the preload is the script itself with
those defaults (case 2 above). The result is on screen when the page
opens; the form and Execute stay for a different choice or a refresh.

```json
"preload_script": {
  "script": "python3 /app/scripts/library_report.py --preload",
  "output_format": "html_iframe"
}
```

- **Only for read-only scripts.** The preload runs every time anyone
  opens the page, with no confirmation. A script that writes, moves or
  deletes anything, imports, sends a notification, or calls a paid or
  rate-limited API never runs as its own preload. Its preload shows what
  it would do instead, if that is cheap to work out (`12 files would be
  renamed`).
- **No field values reach a preload**, so the script falls back to its
  own defaults when an argument is missing, and those match the runner's
  `default`s. Use one flag (`--preload`) for anything that must differ,
  e.g. skipping a slow section or giving the output a "Change the
  options below and press Execute for another view" line. Never pass a
  different set of defaults in the preload command.
- **A few seconds at most.** Everyone waits for it on every visit. If the
  result takes longer, Execute saves it (in `/app/data/<subject>/`) and
  the preload shows the saved copy with its age (`from 2 hours ago,
  press Execute to refresh`), never a fresh slow run.
- Use the script's own `output_format`, so the banner and an Execute
  result look the same, and leave `collapsed` off: the banner is the
  result.
- Catch its own errors and print a readable line (`Can't read
  /app/media/music: share not mounted?`) instead of a traceback.

Examples in Script Server's own category (3.4.0): Secrets Viewer, Secret
Ingredients Check, MOTD and View Capabilities are their own banner as
they are. Lua Version Check adds `--preload` (it saves its counts for the
Overview only on Execute). Disk Usage adds `--mounts-only` to skip its
slow tree. Backup, which writes a file, has `scripts/preload/backup.py`
listing the backups already kept instead.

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

- `terminal` — plain stdout, ANSI colour codes supported (full terminal
  emulator on the frontend - cursor control, inline images, the works)
- `html_iframe` — full HTML/CSS/JS rendered inline, **no sanitisation**
- `html` — sanitised HTML — **strips `<style>` tags and inline `style=`
  attributes**, so any script needing custom CSS/theming must use
  `html_iframe`, not `html`
- `text` — a real, distinct 4th format (confirmed in `script_config.py`'s
  `OUTPUT_FORMATS` list and the frontend's own `TextOutput.js`), not an
  alias for `terminal` and not a mistake to avoid. Renders as plain text
  with **no ANSI escape-code interpretation at all** - a script that emits
  colour codes will show the raw escape sequences as literal garbage
  characters instead of colour, and inline images aren't supported (logs a
  console warning if attempted). Use it when output is genuinely plain
  text that must never be misread as ANSI - `terminal` is still the right
  default for anything colour-coded.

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

**Linking to another runner from an `html_iframe` page.** The page can
open any other script: the output is a same-origin iframe with no
sandbox, so a link with `target="_top"` navigates the whole Script-Server
page. Use the runner's `name`, URL-encoded:

```python
from urllib.parse import quote
link = f'<a href="/#/{quote(name)}" target="_top">Import statements</a>'
# A Settings runner ("placement": "settings") lives on the admin page:
admin = f'<a href="/admin.html#/settings/{quote(name)}" target="_top">Secrets Manager</a>'
```

Without `target="_top"` the link tries to load inside the iframe and
fails without any message. Use this for "Next action" links, e.g. from a
category's Overview to the runner that fixes a missing source. Settings
links only work for admins.

**Progress indicators in html_iframe** (CSS spinners never self-terminate):
1. Emit `<span class="spinner" id="spin-x"></span>` with the phase label
2. Do the work
3. On success emit `<script>document.getElementById('spin-x').className='done';</script>`
4. Define `.done::after { content: '✓'; color: green; }` in the page `<style>`

**iOS/iPadOS note:** `html_iframe` renders correctly on desktop; on
iOS/iPadOS avoid relying on copy-paste from rendered HTML output — use
`terminal` format or plain code blocks for anything the user needs to copy.

-----

## Language Choice: Lua vs Python

**Use Lua for:** single-endpoint HTTP calls to local services, file
operations/text processing, ANSI terminal output, runner-generator
scripts (read/patch/write JSON), lightweight automation.

**Use Python for:** multiple external HTTPS APIs with JSON bodies,
substantial HTML output, dispatching across provider SDKs, ecosystem
libraries.

### Which Python: write for 3.9 (Script Server 2 is 3.9, 3 is 3.12)

Script Server 2 runs **Python 3.9**; Script Server 3 runs **Python 3.12**
from 3.2.0 (3.9.25 and 3.12.16 today). While both are in use, a script must
run on both, so write for 3.9, and avoid the modules 3.12 removed.
Newer syntax fails on 3.9, often only when the line runs, so a quick test on
a newer Python passes and the NAS breaks. Found 2026-11-26: AI Overview
(ss_ollama_llm_experience) stopped at load with
`TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'`.

| Newer feature | Fails on 3.9 | Write instead |
|---|---|---|
| `def f(x: str \| None = None)` (3.10) | at import: `TypeError ... for \|` | `from __future__ import annotations` as the first statement, or `Optional[str]` |
| `isinstance(x, int \| str)` (3.10) | at run time | `isinstance(x, (int, str))` |
| `match`/`case` (3.10) | `SyntaxError` | `if`/`elif` |
| `f"{d["key"]}"`, same quotes inside (3.12) | `SyntaxError` | `f"{d['key']}"` |
| `import tomllib` (3.11) | `ModuleNotFoundError` | `json`, or install `tomli` |
| `zip(..., strict=True)` (3.10), `datetime.UTC` (3.11) | at run time | omit `strict`; `timezone.utc` |

And for Script Server 3 (3.12):
- **Removed modules:** `distutils`, `imp`, `asyncore`, `asynchat`, `smtpd`.
  Use `shutil`/`sysconfig`, `importlib`, `asyncio`.
- **Invalid escapes now warn in your output:** `"\d+"` prints
  `SyntaxWarning: invalid escape sequence '\d'` on every run of the script
  you run directly (it isn't cached). Write regexes as raw strings, `r"\d+"`.
- **Packages a script installs for itself** live per Python version
  (`/app/data/.deps/python/lib/python3.12`), so on v3 the first run installs
  them again. The try/except pattern (Self-Installing Dependencies) does
  that by itself.
- **The image's packages are pinned to the same major versions on both:**
  pandas 2, PyMuPDF 1, Pillow 11. Code written against those works on v2
  and v3.

Checked on the images: every row above and both fixes in the first row,
the escape warning, and a per-user `pip install` on 3.12. The `from
__future__` line only helps annotations; `X | Y` outside one (in
`isinstance`, or a type alias) still fails. `python3 -m py_compile`
catches the syntax rows only, so run the script once under 3.9
(`docker run --rm -v "$PWD:/w" python:3.9-slim python3 /w/x.py`), and
under 3.12 to see any warnings, before you push.

**Playwright works for scripts from 3.2.0.** Before, its browser was
installed under root's home and a script (run as `PUID`) failed with
`Executable doesn't exist at /tmp/.cache/ms-playwright/...`. Script
Server 2 still has that problem: launch it only on v3.

### Which Lua: Script Server 2 and 3 are both supported

Script Server 3 (image `v3`, 3.0.0+, 2026-11-22) is Script Server 2 with
Lua 5.4. They run side by side on the NAS, each with its own folders, and
your repo is imported into either, so **a script must run on both**:

| | Script Server 2 | Script Server 3 |
|---|---|---|
| plain `lua` runs | 5.1 | 5.4 (`LUA_DEFAULT=5.1` on the container switches it back) |
| `lua5.1` | yes | yes |
| `lua5.4` | no | yes |

- **First line `#!/usr/bin/env lua`**, and code that runs on 5.1 and 5.4
  (the table below). It runs as 5.1 on v2 and as 5.4 on v3.
- **Not ready for 5.4 yet? Pin it: `#!/usr/bin/env lua5.1`.** It then
  runs on 5.1 on both. That's a stopgap, so fix the code when you can.
- **Never `#!/usr/bin/env lua5.4`, or 5.4-only features**, while v2 is
  supported: v2 has no Lua 5.4.
- **Helpers loaded with `dofile`/`require`** run under whichever Lua
  loaded them, so they must work on both.
- **Check it:** `luac5.1 -p x.lua && luac5.4 -p x.lua` catches syntax.
  Run it with `lua5.1` and with `lua5.4` and compare the output. On a v3
  install, **Script Server › Tools › Lua Version Check** lists every
  installed Lua file and its repo, with what to change.

**What changed from 5.1 to 5.4, and what works on both** (checked under
5.1.5 and 5.4.6):

| In 5.1 | In 5.4 | Write instead (works on both) |
|---|---|---|
| `unpack(t)` | gone | `local unpack = table.unpack or unpack` at the top |
| `loadstring(s)` | gone | `local loadstring = loadstring or load` at the top |
| `module("x")` | gone | `local M = {} ... return M` |
| `math.pow(x, y)`, `math.mod` | gone | `x ^ y`, `math.fmod(x, y)` |
| `table.getn(t)` | gone | `#t` |
| `setfenv`/`getfenv` | gone | no common form: pin the script to `lua5.1` |
| `10/2` prints `5` | prints `5.0` | `math.floor(a / b)` when you mean a whole number |
| `("%d"):format(2.5)` gives `2` | an error | `("%d"):format(math.floor(x))` |
| numbers are all doubles | 64-bit integers too | big IDs: keep them as strings (JSON section) |

Not in 5.1, so don't use them while v2 is supported: `//`, `goto`, the
bitwise operators (`& | ~ << >>`), `<const>`/`<close>`, `utf8`,
`table.pack`/`table.move`, `math.type`/`math.tointeger`, `string.pack`,
and `load` with a string (use the `loadstring` line above).

**Modules are installed per Lua version.** A C module built for 5.1
can't load in 5.4, so v3 keeps them in separate folders.
`ensure_module.lua` 1.3.0+ installs for the version running your script.
A bare `luarocks install x` installs for plain `lua`; add
`--lua-version=5.1` for a pinned script.

-----

## Self-Installing Dependencies (Modules and Binaries)

Script-Server's own container is persistent, not recreated per run, so a
script needing a dependency it can't assume is already installed should
install it once, on first run, and reuse it from then on — not require a
human to pre-install anything, and not re-install on every single
execution (`docker run` per invocation is the wrong model here).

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
package does. Reference implementation: `ensure_binary.lua` in
`ss_movie_file_management/scripts/shared/` — a direct parallel to that
repo's own existing `ensure_module.lua` self-install pattern for missing
Lua modules (`command -v` instead of `pcall(require)`, otherwise
identical shape). Confirmed working end-to-end for real: forced `mkvtoolnix` to be absent, watched it
self-install via `apt`, confirmed the script then completed
(`ss_movie_file_management`).

**Scripts install what they need themselves, without root (Script Server
2.3.0+).** The NAS runs scripts as `PUID`, not root, and the image makes
the usual install commands work anyway, so a script needs nothing special:
- **Python:** the `pip install` pattern below installs into
  `/app/data/.deps/python` (`PIP_USER`/`PYTHONUSERBASE`), which Python
  finds automatically. It's kept when the container is recreated.
- **Lua:** `luarocks install x` installs into `/app/data/.deps/lua`
  (a `luarocks` wrapper adds `--tree`), found via `LUA_PATH`/`LUA_CPATH`
  (and `LUA_PATH_5_4`/`LUA_CPATH_5_4` on Script Server 3, which keeps 5.1
  and 5.4 modules apart). Also kept.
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

**Loading a shared Lua helper** - relative to the script, so the same file
works standalone in a sandbox and inside Script-Server (where it runs from
`working_directory`, normally `/app/scripts`), never a hard-coded
`/app/scripts/shared/...`:
```lua
local SHARED_DIR = ((arg and arg[0] or ""):match("^(.*)/") or ".") .. "/shared/"
local ensure_binary = dofile(SHARED_DIR .. "ensure_binary.lua")
```

**`ensure_module.lua` and `ensure_binary.lua` are platform files** -
Script-Server ships them in `scripts/shared/`. Load them as above; **delete
any copy your repo carries** (Import from Gitea ignores it and reports
`PLATFORM`). Python needs no helper - use the try/except pattern above.
```lua
local SHARED_DIR = ((arg and arg[0] or ""):match("^(.*)/") or ".") .. "/shared/"
local ok_b, ensure_bin = pcall(dofile, SHARED_DIR .. "ensure_binary.lua")
if ok_b then ensure_bin.ensure("mkvpropedit", "apt-get install -y mkvtoolnix") end
local ok_m, ensure_mod = pcall(dofile, SHARED_DIR .. "ensure_module.lua")
local sqlite3 = ok_m and ensure_mod.ensure("lsqlite3", "luarocks install lsqlite3") or require("lsqlite3")
```
Both exit the script with a clear `[SETUP] FAILED ...` message if the
install doesn't work.

-----

## Runner-Generator Pattern

A script can rewrite another script's runner JSON at runtime to inject
dynamic data (e.g. live API values into a `multiselect`).

- Only patch the parameters you own — leave all others untouched
- Refresh ALL dynamic parameters in a single run, not just the primary one
- After the generator runs, the user must **refresh the browser** —
  Script-Server does not hot-reload runner configs
- Use `_version` in the runner JSON to confirm the update took effect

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
- **Email is a third service (3.5.0+):** `service='email'`, or found
  automatically after Pushover and Prowl when `smtp | HOST`, `USERNAME`,
  `PASSWORD` and `TO` are set. `email={'to': 'someone@example.com'}`
  overrides the recipient. The message arrives as a small formatted email.
- **Try it first in Script Server › Tools › Send Notification**: it has
  every option on its form, and its banner shows which service is set up
  and your Pushover devices.
- Standard library only: nothing to install.

### Sending a report by email (3.5.0+)

For a polished report rather than an alert, use
`scripts/shared/email_send.py` (a platform file, standard library only).
It uses the same `smtp` secrets: port 587 with STARTTLS, or 465 for SSL
(`HOST` may be `smtp.example.com:465`).

```python
from email_send import send_email, report_html, EmailError

body = '<h2>This month</h2><table><tr><th>Account</th><th>Balance</th></tr>...</table>'
try:
    send_email('Finance: December report',
               text='December report attached.',      # the plain-text part
               html=report_html('December report', body, intro='Balances on 31 December.'),
               attachments=['/app/data/finance/december.pdf'],
               purpose='used by Monthly Report')
except EmailError as e:
    print(f'WARN report not sent: {e}', flush=True)
```

- `report_html(title, body, intro='', footer='')` wraps your HTML in an
  email-safe layout: inline styles only (email apps drop `<style>` and
  CSS classes), tables, `th`, `td` and `h2` styled for you. Keep `body`
  simple HTML: no scripts, no external CSS, images as attachments.
- Attachments up to 20 MB in all. Missing secrets are registered as `not
  set yet` placeholders with your `purpose`, like `notify_send`.
- Lua/bash: `python3 /app/scripts/shared/email_send.py --subject '...'
  --report-title '...' --html-file report.html --attach file.pdf --purpose
  '...'`.
- **The user can also email any run's output** with Script Server › Tools
  › Send Email ("The last output of a script"): an `html_iframe` page is
  sent as it looks, and terminal output as text. So a report script
  doesn't need its own email option unless it should send on a schedule.

### Alerts when a scheduled run fails (3.5.0+)

Schedules have an **If a run fails** setting that sends a notification
(Pushover, Prowl, email or all) when a run ends with a non-zero exit
code. So: **exit non-zero when the run failed**, and 0 when it did its
job, even if what it found is bad news (a service down, a price high):
report that in the output, or alert on it yourself with `notify_send`,
so the user doesn't get two alerts for one event.

-----

## Calling Ollama (local AI models)

From ss_document_file_management (2026-11-20), reproduced against the
live Ollama instance:
- **Always set `options.num_ctx`**, sized to your prompt, and
  `options.num_predict`. Ollama's default context is small (2k-4k tokens,
  depending on version). A longer prompt is **cut silently**: the
  truncation is only in Ollama's own log, and the model answers about
  part of your input.
- **Vision OCR:** render pages at about **150 dpi**, with
  `num_ctx` of at least 16384. A 300-dpi page image alone overflows a 4k
  context, and the request fails with HTTP 400.
- **glm-ocr** reads the page over and over until `num_predict` runs out.
  Use its own prompt, `Text Recognition:`, stop on `` ``` ``, and keep only
  the first reading.

```python
payload = {'model': 'glm-ocr', 'prompt': 'Text Recognition:', 'images': [page_png_b64],
           'stream': False,
           'options': {'num_ctx': 16384, 'num_predict': 4096, 'stop': ['```']}}
```

- **Ask the model what it can do: `POST /api/show` with `{"model": name}`**
  returns a `capabilities` list (`completion`, `vision`, `tools`,
  `thinking`, `audio`). Filter a model dropdown by it (only `vision`
  models for OCR), and send the `think` option only to models that list
  `thinking`. Reported from ss_ollama_llm_experience against Ollama
  0.34.2; not reproduced here (no Ollama in this sandbox).

**Consider Ollama where it earns its keep (optional).** If the NAS has
Ollama set up (its address in the Secrets Store; check which product
your sibling repos read it from, never guess), a script can
use a local model for what plain code does badly: a one-paragraph
summary at the top of a report, naming or categorising free text (a
statement line, a document title), pulling fields out of an OCR'd page,
or explaining an anomaly in words. Only where it adds enough value for
the time it takes (seconds to minutes per call on a NAS) and the result
can be checked or doesn't matter much if wrong. Keep it optional: the
script must still do its job when Ollama isn't set up or doesn't answer,
and it should say in the output what the model wrote. Never send it
secrets, and don't use it for what a rule or a lookup does exactly.

Store Ollama's address in the Secrets Store like any other service URL:
`http://<NAS IP>:11434`, not a container name (see Secrets).
Cloud AI keys are one product per provider: `anthropic`, `openai`,
`gemini`, `xai`, `deepseek`, each with `API_KEY`.

-----

## Network Scanning Scripts

A script using `nmap`, `arp-scan`, or the ARP cache to discover *real*
LAN devices needs the container running with `network_mode: host` in
`docker-compose.yml` (a deployment-level setting, not something you
configure per-script) — a normal bridge-networked container only ever
sees Docker's own virtual network. If you're writing a scanning script
and it finds nothing, this is the first thing to check with whoever
manages the Script-Server deployment.

Reference implementation: `claude/ss_network_management` on Gitea
(`network_scan.lua` collector, `network_label_device.py` editor,
`network_inventory_viewer.py` viewer, `shared/network_inventory.py` store
helper). Its fixes are worth copying into any similar scanner: drop
anything that isn't a real `xx:xx:xx:xx:xx:xx` MAC (arp-scan's summary
line parses as `5`, `ip neigh` FAILED entries as `b`), don't use a bare
comma-separated temp file when vendor names contain commas, skip ARP-cache
entries outside the scanned subnet, and never let an "Unknown Vendor"
result overwrite a vendor already known for that MAC.

-----

## Avoid

- A category without a `<Category> Overview` as its first entry (alone in
  group `Overview`), or an Overview without a visual guide (`help`) for
  the category's runners and groups
- A key script with no preload, or a read-only script with few or no
  fields that makes the user press Execute to see its result (run it as
  its own preload)
- Running a script that changes anything as its own preload: it runs on
  every page open, with no confirmation
- Writing to a user's library without a trial, a journal and a read-back of
  every file (see Writing to users' files under Storage), or trusting
  `exiftool -P` to keep the modified time exactly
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
- Claiming Script-Server has a UI for environment variables (it doesn't)
- ANSI yellow (`33`/`93`), white (`97`) or light grey (`37`) for text in
  `terminal` output — near-invisible on the light grey panel; see Terminal
  colours above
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
  runner, a more severe failure than a greyed-out dropdown
- Inventing a parallel secrets mechanism instead of using the Secrets Store
- Guessing a Secrets Store product/key name instead of confirming it
- Copying a platform file (`secrets_store.py`, `ensure_binary.lua`...) or
  another repo's helper into your repo - use the installed one, or propose
  a new platform file in the script-server session
- `check_script_permissions` - retired, delete it (see Execute Permissions)
- A group called `Admin` - use `"placement": "settings"` for real admin
  tools, a proper category/group for everything else
- Changing a script without bumping its version - Import from Gitea then
  reports it as `CHANGED` with nothing to show what's new
- Putting a category's icon in a runner, or inventing a near-duplicate
  category (`Finances`, `Film`) instead of using a default one — icons live
  only in the main repo's `conf/categories.json`
- `"placement": "settings"` on anything a regular user should be able to
  run or view — it makes the script admin-only
- Creating a grouping/topic product that bundles several unrelated
  providers under one umbrella name — one product should always be one
  real product/service, each with its own name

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
