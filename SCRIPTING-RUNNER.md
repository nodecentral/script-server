# SCRIPTING-RUNNER.md — Runners and Their Forms

Version: 3.3.0
Last updated: 2026-12-24

Part of the Script-Server scripting conventions. Start with
`SCRIPTING.md`, "Scope first": if the task stays in the runner half, this
file is the only one of the two halves you need, and `SCRIPTING-SCRIPT.md` stays
closed. Every change also needs `SCRIPTING.md`'s Matched Pair Rule (how
to bump versions). Each `##` section stands on its own: list them with
`grep -n '^## ' SCRIPTING-RUNNER.md` and read only the ones your task needs.

This file is the **runner** half: the `name.json` file in `runners/` and
the form it draws. Where a script shows up, its fields, dropdowns and their
helper scripts, the 3.3.0 form (labels, hints, sections, `visible_if`, the
guide), file pickers, preload banners and generated runners. You need it
when adding a runner or changing what its form asks. A change to what a
script does or shows needs `SCRIPTING-SCRIPT.md` instead.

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
  category (see "What an Overview runner should contain", next).
  Don't number or prefix group names (`(0) Overview`) to force an order;
  that text shows in the sidebar.

-----

## What an Overview runner should contain

**Required for every repo's category** (strongly recommended core
requirement, the user's call, 2026-11-22): if your repo adds scripts to a
category, it ships that category's Overview. It sets the scene: **what is
needed**, **how far it has got**, and **what has been found so far**, with
a tab per area; the detail is in `Reports`. Proven in ss_health_management (Health Overview, 2026-11-15),
whose first live run caught a data folder that wasn't mounted, an export
left unimported and files nobody had filed, and worked out in
ss_finance_management's Finance Overview. Reference: health's
`scripts/health_overview.py`, `preload/health_overview.py` and
`shared/health_status.py`.

**For the page's layout, copy ss_audiobook_file_management or
ss_banking_management** (`SCRIPTING-SCRIPT.md`, "What an Overview page
shows"). For the checks, tests and guide, Script Server's own category
(3.4.0, in `nodecentral/script-server`) is a worked example; its page
still has the older Status / What the data tells us / Help tabs.
- `scripts/script_server_overview.py` draws the page.
- `scripts/shared/script_server_status.py` works out the tiles: one
  function per tile, each step a state, title, detail and link. Read it
  for how to check folders, secrets (presence only), backups, run
  history and a result another tool saved.
- `scripts/help/script_server_overview.md` is the guide, with its flow
  picture and the HTML it is drawn from.
- `src/tests/script_server_overview_test.py` checks the layout itself:
  the Overview is alone in its group, every `Tools · <area>` group
  matches a tile, every runner is listed, and every key script has a
  banner. Copy those tests too (check the list against the guide).

One runner, group `Overview` (and nothing else in that group, so it is
the category's first entry), named `<Category> Overview`,
`output_format: html_iframe`, drawn as the page opens (**The Overview is
always its own preload**, below) and with a visual guide for the whole
category (next). What the page
itself shows (the Summary, a tab per area, the steps and their states) is
script output: `SCRIPTING-SCRIPT.md`, "What an Overview page
shows".

**A visual user guide for the whole category** (Script Server 3.3.0+,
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
- **"What the figures mean"**: how to read each figure the Overview and the
  reports show, and what counts towards it. The page shows the figures; the
  guide explains them.
- **Which runner to use when** ("a new statement arrived → Import
  statements"), under Getting started or its group's tab.
- **"Glossary"** last.

**An illustrated guide is worth considering for every category.** A row of
simple drawings, one per step with a title and a line of text (*Connect →
Scan → Look → File*), tells a newcomer more than a box diagram. Use it for
the flow picture, or beside it, and add one where a step is hard to picture
(how thousands of attachments come down to a few). Worked example:
ss_email_management, `scripts/help/email_overview/pictures.html`, small SVG
drawings screenshotted to `flow.png` and `documents.png`. **The guide is the
only place for this:** a user guide or help page that is a runner of its own
belongs in the Guide instead, and the runner is retired.

Draw the pictures as png, jpg, gif or webp (the only types served), in
`scripts/help/<category>_overview/`, e.g. an HTML or SVG drawing
screenshotted to png, and keep the drawing's source next to it so the
next change can redraw it rather than patch pixels. Keep text out of
the picture that the tab already says, and update the picture when a
group or runner is added, moved or retired.

**The Overview is always its own preload** (the user's rule, 2026-12-24).
It is a page to read, not a form to fill in, so nobody should press
Execute to see it:

```json
"preload_script": {
  "script": "python3 /app/scripts/<category>_overview.py --preload",
  "output_format": "html_iframe"
}
```

- **No fields.** A troubleshooting one (`debug`) or a rare setting is
  allowed, in a collapsed `Advanced` section, never `required`, with a
  default that suits the page opening. Set `"fold_on_execute": false` then.
- **It only looks.** Importing, sorting an inbox or updating a catalogue is
  its own runner in `Tools · <area>`. It can run the same script as a mode
  (Matched Pair Rule), with a `constant` field: `banking_overview.json`
  looks, `banking_overview_inbox.json` (`Process Banking Inbox`) has
  `Process new data` fixed at `true`. The script's own default is to look.
- **Moving work out of an Overview people schedule:** the old schedule keeps
  running, and quietly stops importing (a removed field is only logged). Say
  in the changelog and to the user that the new runner needs the schedule.
- `--preload` is for what must differ on opening, such as leaving out a slow
  look through a library; leave it off when nothing does. What the script
  does with it: `SCRIPTING-SCRIPT.md`, "What an Overview page shows".

### Groups that check and fix: `Tools · <area>`

Runners that check or repair one area (re-import, rebuild an index,
repair tags, verify a mount) go in a group named `Tools · <area>`, one
per area, matching the Overview's tile names: `Tools · Statements`,
`Tools · Prices`. The `·` is U+00B7 with a space each side. Groups
sort by name after `Overview` (`byGroupOrder`), so these sit together,
and the Overview can name the group a fix lives in. A category with only one area can use plain
`Tools`. Script Server's own category has five: `Tools · Secrets`,
`Tools · Notifications`, `Tools · Storage`, `Tools · Scripts` and
`Tools · Dependencies`, one per tile of its Overview.

### Groups that only show: `Reports`

Runners that present the category's data and change nothing (dashboards,
viewers, reports, a printable summary) go in a group named `Reports`
(`Reports · <area>` if there are many), apart from the runners that **do
something**. That way anyone can tell from the sidebar which runners are
safe to open. Each report is its own banner ("Which scripts get a
preload"), so it is already drawn when it opens. The rule is the user's
(2026-12-21, from ss_energy_management):

| Group | Holds | Banner |
|---|---|---|
| `Overview` | the `<Category> Overview` only | itself |
| `Reports` | read-only views of the data | itself |
| `Tools · <area>` | runners that write, import, notify or repair, **and the read-only steps that go with them**: a survey before an import, a preview of a change, a check of one tile's area | what it would do, the context for this run |

A preview counts as a tool, not a report. It shows a change you are about
to make, so it sits beside the runner that makes the change
(`(1) Preview` and `(2) Import` in `Tools · Bills`). Groups sort by name,
so `Reports` lists between `Overview` and the `Tools · ` groups. The
Overview guide has a tab for `Reports` like any other group.

-----

## Default categories (`conf/categories.json`)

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
- **A scheduled runner keeps its runner `name` and its list labels.** A
  schedule (`/app/conf/schedules/*.json`) stores the runner's `name` and
  each field's **label** (the `values_ui_mapping` text), not its value.
  When the schedule fires, the server checks the stored label against the
  runner's current labels. Renaming the runner, or adding or changing a
  label on one of its lists, makes every scheduled run fail. The error
  only goes to the server log, so the schedule just stops working. Checked
  in `ConfigModel`: a stored `notify`, after the label became
  `Check and notify`, fails with `has value 'notify', but should be in
  [...]`. In `schedule_service._execute_job`, a renamed runner loads as
  `None`; either failure is logged and the job is re-queued. So on a
  runner people schedule, keep the name and the labels. If you do change
  them, say so in the runner's changelog and the repo's CHANGELOG, and
  tell the user to re-create the schedule in **Settings › Schedules**.
  Parameter History re-runs store labels too.

**Field width and rows.** The form is a grid of columns at least 200px
wide (about 4-5 on an iPad in landscape, 1 on a phone). A field takes one
column unless its `ui.width_weight` says more, capped at what fits, so
`10` always means a full row. `ui.separator_before` starts a new row:
`{"type": "new_line"}`, `{"type": "line"}` for a rule above, or
`{"title": "Advanced"}` for a heading. `multiline_text` is always full
width. Long lists (merchants, paths) are much easier to read full width:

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

- A list's values must still contain the picked value when Execute
  re-runs the script, so don't put anything that changes by the second
  (times, counts) into the values themselves.
- **A script that changes what its own dropdown lists** (it files the
  ticked items, so they drop off the list) rejects an immediate re-run
  with the same ticks: `has value X, but should be in [...]`. That's
  correct, not a bug. Say in the output that the form needs a fresh pick,
  or reload the page.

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
| `"summary"` | One line under the title. The `description` then folds behind **More**. Without a summary, a description longer than three lines folds anyway. |
| `"help"` | A Markdown guide, path relative to `working_directory`, ending `.md`: `"help/my_script.md"`. Shows a **Guide** button that opens it over the form. |
| `"sections"` | `[{"id": "where", "title": "Where to"}, {"id": "adv", "title": "Advanced", "collapsed": true}]`. Headings, in this order. A collapsed one opens with a tap and shows how many fields it holds. |
| `"fold_on_execute"` | Default `true`: on Execute the form folds to a **Ran with** line of chips, so the output has the screen. `false` keeps it open (for a form you re-run with small changes). |
| `"preload_script": {..., "collapsed": true}` | The banner shows only its first line, with **Show** to open it. |

### Parameter fields

| Field | What it does |
|---|---|
| `"label"` | Text shown on the form. `name` stays the key (`PARAM_<NAME>`, `${name}`), so a label can change without breaking anything. |
| `"hint"` | A short line under the field, always visible. Keep it to one line. |
| `"description"` | Now behind an (i) button next to the field (a hover tooltip on a desktop too). Use it for the longer explanation. |
| `"placeholder"` | Grey example text in an empty text field. It's not a value: use `default` for that. |
| `"help_anchor"` | The guide tab the (i) popup's **Open in guide** link goes to: the `##` heading, lower case, spaces as `-` (`## How it works` is `how-it-works`). |
| `"section"` | A section `id` from the runner's `sections`. |
| `"visible_if"` | When the field is shown at all (below). |
| `"ui": {"style": "buttons"}` | A `list` drawn as a row of buttons. Use it for two to five short choices. |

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
- Several runners can share one guide (the category's) when they don't need
  their own: point each one's `help` at it.
- Pictures help here too: see "An illustrated guide" under What an Overview
  runner should contain.

### Writing a dynamic form

1. Lead with **What do you want to do?** as buttons, with nothing else
   shown until it's answered.
2. Show each next field only when the answer before it needs it.
3. Put rarely used options (debug, retries) in a collapsed `Advanced`
   section rather than hiding them with a rule.
4. Give every field a `label`. Put the one line a user needs in `hint`,
   and anything longer in `description` or the guide.
5. Have the script print what it received, or at least the choice it
   acted on, so a run's output explains itself.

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
other change described for Secrets Manager, which is plain Python/JSON.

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

-----

## Preload Scripts — Info Banner Before the Form

A runner can show a banner above the parameter form via a separate
command run the moment the page opens — before any parameter is set:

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

Small demos and one-off tools can skip it.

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
- It must exit 0 even when there is nothing to show yet, or the page says
  "The banner script failed" (`SCRIPTING-SCRIPT.md`, "Pages that draw
  themselves on opening").
- Catch its own errors and print a readable line (`Can't read
  /app/media/music: share not mounted?`) instead of a traceback.

Examples in Script Server's own category (3.4.0): Secrets Viewer, Secret
Ingredients Check, MOTD and View Capabilities are their own banner as
they are. Lua Version Check adds `--preload` (it saves its counts for the
Overview only on Execute). Disk Usage adds `--mounts-only` to skip its
slow tree. Backup, which writes a file, has `scripts/preload/backup.py`
listing the backups already kept instead.

-----

## Runner-Generator Pattern

A script can rewrite another script's runner JSON at runtime to inject
dynamic data (e.g. live API values into a `multiselect`).

- Only patch the parameters you own — leave all others untouched
- Refresh ALL dynamic parameters in a single run, not just the primary one
- After the generator runs, the user must **refresh the browser** —
  Script-Server does not hot-reload runner configs
- Use `_version` in the runner JSON to confirm the update took effect

-----

## Secrets on the form

A runner never holds a secret. Scripts fetch what they need from the
Secrets Store, and the user sets it in Secrets Manager: that whole
workflow, including the preload banner that names the entry to pick, is
in `SCRIPTING-SCRIPT.md`, Secrets. On the runner side only:
- A one-off value typed per run is a `"secure": true` parameter (masked,
  and hidden in history logs). It's the second choice after the Store.
- Never substitute a `secure` parameter into another field's
  `values.script` (Parameter substitution, above): the runner won't load.

-----

## Avoid (runners)

- A category without a `<Category> Overview` as its first entry (alone in
  group `Overview`), or an Overview without a visual guide (`help`) for
  the category's runners and groups
- An Overview that is a form: fields to fill in, a one-line banner instead of
  the page, or work done on Execute (give that its own runner)
- A user guide as a runner of its own: use the Guide button (`help`)
- A key script with no preload, or a read-only script with few or no
  fields that makes the user press Execute to see its result (run it as
  its own preload)
- Running a script that changes anything as its own preload: it runs on
  every page open, with no confirmation
- Renaming a runner, or changing a list's labels (`values_ui_mapping`),
  when people schedule it: existing schedules stop running and only the
  server log says why (Parameter types)
- Read-only reports mixed in with runners that change things: put them in
  `Reports`, and the tools (previews included) in `Tools · <area>`
- `"type": "select"` — use `"type": "list"`
- `"labels": []` — use `"values_ui_mapping": {}` instead
- A top-level `"env": [...]` block in the runner JSON for a DEBUG toggle
  (or anything else) — not a recognized field, silently ignored; use a
  normal `parameters` entry instead
- Folder prefix in `script_path` when `working_directory` is set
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
- A group called `Admin` - use `"placement": "settings"` for real admin
  tools, a proper category/group for everything else
- Putting a category's icon in a runner, or inventing a near-duplicate
  category (`Finances`, `Film`) instead of using a default one — icons live
  only in the main repo's `conf/categories.json`
- `"placement": "settings"` on anything a regular user should be able to
  run or view — it makes the script admin-only
