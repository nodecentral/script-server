# SCRIPTING-SCRIPT.md — Scripts and Their Output

Version: 3.3.0
Last updated: 2026-12-24

Part of the Script-Server scripting conventions. Start with
`SCRIPTING.md`, "Scope first": if the task stays in the script half, this
file is the only one of the two halves you need, and `SCRIPTING-RUNNER.md` stays
closed. Every change also needs `SCRIPTING.md`'s Matched Pair Rule (how
to bump versions). Each `##` section stands on its own: list them with
`grep -n '^## ' SCRIPTING-SCRIPT.md` and read only the ones your task needs.

This file is the **script** half: the code in `scripts/` and what it
shows. How it receives its fields, secrets, where it keeps data and how it
writes to people's files, output formats and colours, what an Overview
page shows, which Python and Lua to write for, installing dependencies,
notifications and Ollama. Once a runner's form is settled, most changes
need only this file and `SCRIPTING.md`. Adding or changing a field, a
dropdown, a banner or the guide needs `SCRIPTING-RUNNER.md` too.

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
  field (see Matched Pair Rule in `SCRIPTING.md`), so a script relying on it for a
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
- **A parameter's `name` is its key, and its label unless the runner sets
  `"label"`** (Script Server 3.3.0+; older servers show the `name`), so
  make it readable: `"Current category"`. Every run of characters that
  aren't letters, digits or `_` becomes one `_`, then upper case:
  `PARAM_CURRENT_CATEGORY`. Another field's script refers to it as
  `${Current category}`. A `label` can change without breaking either.
- **A field hidden by `visible_if` isn't sent at all** (3.3.0+): no
  `PARAM_X`, no `--x`, even if it has a default. Read every field with a
  fallback, and ignore fields the chosen action doesn't use. The rules are
  in `SCRIPTING-RUNNER.md`, `visible_if`.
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

   **Never invent a parallel secrets mechanism** (a local `.env` file, a
   custom `secrets.py` helper, etc.) — this has already happened once
   (a `paperless_metrics_dashboard.py` script arrived with its own
   dotenv-based secrets, unaware `paperless.URL`/`paperless.TOKEN` were
   already reserved in the shared store). Check whether your service's
   product already exists (ask, or read `conf/secrets_defaults.json` -
   checked-in data, not a Python file) before building anything of your
   own.

   **Setting a secret, via Secrets Manager (a runner in the main
   script-server repo, not something you edit here):** open Secrets
   Manager and pick the entry from the Entry dropdown - a set entry to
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
   learning anyway (see Learning & Sharing in `SCRIPTING.md`) if it deserves a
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

## Writing to users' files: assured, but not painful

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
- A new script still needs its execute bit (Execute Permissions in `SCRIPTING.md`).
- Reference: ss_photo_file_management `scripts/shared/photo_write.lua`.

-----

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

## What an Overview page shows

Every repo's category starts with a `<Category> Overview` runner; how that
runner is set up (its group, name, banner and guide) is in
`SCRIPTING-RUNNER.md`, "What an Overview runner should contain". This is
what its page shows. **It sets the scene: what this part of life needs, how
far it has got, and what has been found so far** (the user's design,
2026-12-24, from ss_banking_management's Banking Overview). It never goes
into detail. That is what the three layers are for:

| Layer | Answers |
|---|---|
| **Overview** | What is needed, what is done, what has been found, what next |
| **Reports** | The detail behind each figure |
| **`Tools · <area>`** | The runners that get each area to its goal |

Worked examples: ss_banking_management (`banking_overview.py`, the
original), and ss_audiobook_file_management for a media library
(`audiobook_overview.py`; `shared/audiobook_html.py`'s `overview()` draws
the whole page from a list of areas: copy it under your repo's prefix).

1. **The first tab is `Summary`:**
   - **the goal**, one or two sentences: what this category is for and what
     finished looks like;
   - **the scale** in four to six figures (books, authors, hours; accounts,
     transactions);
   - **a tile per area**: its headline figure, how many of its steps are
     done, its state, and the next step with a link. Tapping a tile opens
     its tab;
   - **what to do next**: every step that needs attention, then every next
     step, about six at most. Each line says the problem (`5 folders it
     doesn't know`), not the goal it misses;
   - **what has been found so far**, one short table of the things
     themselves (banks, authors, providers).
2. **Then one tab per area**, in the order they are worked through, named for
   the subject (`Savings`, `Books & authors`), not for the tool. Each has its
   steps, a chart or short table at most, and links to its reports and
   tools. A list of every item belongs in a report.
3. **Each step is a goal** ("Every file can be read") in one of five states:

   | State | Means |
   |---|---|
   | `Done` | set up and current |
   | `Next` | the next step to take, and it can be taken now |
   | `Needs attention` | was working, now isn't: stale data, a missing folder or secret, a failed last run |
   | `Not possible yet` | waiting on something that doesn't exist (say what) |
   | `Later` | waiting on an earlier step, or optional |

   What a step checks: each folder the area uses (create it if missing
   and allowed; if it can't be created, say why, e.g. not mounted, see
   Storage), each secret (presence only, through `get_secret()`, never the
   value), each package, each data source's freshness and its coverage by
   month, so gaps show.
4. **Every gap links to the runner that fixes it** (`target="_top"`, see
   "Linking to another runner from an `html_iframe` page" under Output
   Formats), or says plainly that the fix isn't built yet. Never a gap
   with no way forward.
5. **Other tabs only when needed:** an `Inbox` while files wait for a
   decision; `Setup` where there is a lot to connect.
6. **No Help tab, and no "What the data tells us" tab.** Which runner to use
   when, what each figure means and the glossary are in the guide, which
   slides out from the Guide (?) button. (Until 3.2.0 this section asked for
   both as tabs. An Overview that has them is due the change, not wrong.)
7. **Count things the way the reports do.** Import the report's own check or
   its limits, so the Overview never says 3 where the report says 4.
8. **It draws itself as the page opens** (the runner half:
   `SCRIPTING-RUNNER.md`, "The Overview is always its own preload"), so it is
   read-only, makes no network calls and takes a second or two. Draw it from
   what is saved (the catalogue, the last run's results), not by walking a
   library: a cold disk can take a minute. If a fuller look is worth having,
   leave it out with `--preload`, do it on Execute, and say so in the step
   (`Press Execute to look for photos added since`).
9. **Work belongs to a tool, not the page.** Where the same script also files
   and imports what is waiting (a mode, off by default, run by its own
   runner), stream the progress (a spinner, then ✓ or ✗ per step, see Output
   Formats), then draw the page with a "Just processed" summary.

The tabs are the page's own HTML/JS; Script-Server has no tab feature for
output. Never block: a missing source is a next step, not a failed run.
The page must also make sense before anything has been run.

-----

## Pages that draw themselves on opening

For an Overview or a report that runs as its own preload:

- **Exit 0 when there is nothing to show yet.** It runs before the first scan
  or import. Print a page that says so and links to the runner to start with.
  A non-zero exit shows "The banner script failed".
- **Open on data an older version saved.** After an update the page runs
  before the next scan does. Check that a new column, table or file is there
  before using it, and offer "scan again" as a `Next` step.
- **Write nothing**, not even as a side effect: a helper that "brings things up
  to date first" is a write. A cache is fine. Test it by comparing every file
  in the data folder before and after (ss_banking_management's
  `tools/page_open_check.py` does this for every runner).

-----

## Media libraries: the same Overview, and what a scan records

For films, TV, music, photos, audiobooks and publications (from
ss_audiobook_file_management, 2026-12-24).

- **The same areas in the same order**, in the subject's own words: the items
  and who made them (films; books and authors; albums and artists), the files
  (do they open, how good are they), the details (metadata), the app that
  serves them, extra copies. Leave out what doesn't apply.
- **A second form of the same item is its own area.** An audiobook with an
  ebook beside it gets an `Ebooks` tab, a figure in the scale and a column in
  the "found so far" table. Say how items split (listen and read, listen only,
  read only). Having one form is a choice: mark it `Next` and say it is fine if
  intended, never `Needs attention`.
- **Record every file type the scan uses to find an item.** If a `.mobi` makes a
  folder a book, list the `.mobi`. Keep one list of types, matching the app that
  serves the library.
- **Check each file is what its name says** during the scan: not empty, and its
  first bytes fit its type (`ebook_problem()` in `audiobook_scan.py`). Say in
  the guide that this doesn't find damage further in.

-----

## Language Choice: Lua vs Python

**Use Lua for:** single-endpoint HTTP calls to local services, file
operations/text processing, ANSI terminal output, runner-generator
scripts (read/patch/write JSON), lightweight automation.

**Use Python for:** multiple external HTTPS APIs with JSON bodies,
substantial HTML output, dispatching across provider SDKs, ecosystem
libraries.

-----

## Which Python: write for 3.9 (Script Server 2 is 3.9, 3 is 3.12)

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

-----

## Which Lua: Script Server 2 and 3 are both supported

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
package does. Use the platform file `ensure_binary.lua` (below), the
parallel of `ensure_module.lua` for Lua modules (`command -v` instead of
`pcall(require)`, otherwise the same shape). Both started in
ss_movie_file_management, where this was confirmed end to end: with
`mkvtoolnix` removed, the script installed it through `apt` and then
completed.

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

## Sending a notification from your script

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

## Avoid (scripts)

- Writing to a user's library without a trial, a journal and a read-back of
  every file (see Writing to users' files), or trusting
  `exiftool -P` to keep the modified time exactly
- A bare `require("cjson")` (or any JSON module) in Lua: nothing installs it.
  Use `dkjson` through `ensure_module.lua` (see Persistent State)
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
- Inventing a parallel secrets mechanism instead of using the Secrets Store
- Guessing a Secrets Store product/key name instead of confirming it
- Creating a grouping/topic product that bundles several unrelated
  providers under one umbrella name — one product should always be one
  real product/service, each with its own name
