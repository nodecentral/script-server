# Roadmap

Local planning doc for enhancements to this fork. Not upstream-facing — see `CLAUDE.md` for
AI-facing conventions/guidance (this file is *what we're building*, that one is *how to build it*).

Each item is tagged by effort class, since that's the main thing that changes how risky/quick a
change is in this repo:

- **Admin script** — a matched-pair runner + script under `conf/runners/` + `scripts/`. No changes
  to script-server's own source. Low risk, fast to build and test, easily reverted.
- **Core change** — editing script-server's own Python/Vue source (`src/`, `web-src/`). Requires a
  frontend rebuild, is harder to test without a live browser, and is a bigger, riskier change than
  anything shipped so far in this fork.
- **Config only** — already supported by script-server, just needs setting up.

-----

## Done

- Self-contained multi-stage Docker build + `docker-compose.yml` for NAS deployment
- Example "Admin" runners: Hello World, File Info, Disk Usage, Import from Gitea, Terminal
  Colors, Progress Demo, Confirm Gate, Download Image, Disk Usage Chart
- Persistent MAC-keyed device inventory pattern (collector + editor + viewer over a JSON store) —
  the Network Scanner / Device Labelling / Device Inventory examples have **moved to
  `claude/ss_network_management`** (`network_scan.lua`, `network_label_device.py`,
  `network_inventory_viewer.py`, `shared/network_inventory.py`), with fixes there for junk MACs
  (`5` from arp-scan's summary line, `b` from FAILED neigh entries), comma vendors splitting the
  CSV, off-subnet ARP entries, and known vendors overwritten by "Unknown Vendor". The old copies
  were removed from this repo and the image, since fill-if-missing seeding otherwise re-created
  them on every start and both sets showed in the UI.
- `network_mode: host` + `cap_add: [NET_RAW, NET_ADMIN]` for real LAN scanning (kept in
  `docker-compose.yml` for `ss_network_management`'s scanner)
- **Backups** — `backup.sh`: tars `conf/` + `scripts/` (+ optional `data/`) to a downloadable
  tarball under `/app/data/backups`, correctly excluding its own backups folder from the archive.
- **Notifications** — `notify.py`: Pushover/Prowl via their public HTTP APIs. Field names/POST
  structure verified against a local mock server; **actual delivery not verified** (no live
  Pushover/Prowl credentials available) - confirm on first real run.
- **Package/capability library (runtime-install only)** — `conf/capabilities.json` manifest
  (preinstalled vs optional apt/pip packages) + `install_package.py` (installs selected extras via
  apt/pip, records to `/app/data/installed_extras.json`) + `view_capabilities.py` (shows
  preinstalled / available / runtime-installed status). Verified with real installs (`jq`, `psutil`,
  etc.), not just argument parsing. **Scope cut from the original idea**: this only covers the
  ephemeral runtime-install half - it does *not* regenerate `tools/Dockerfile` to bake a choice in
  permanently. That's still open, see Planned below.
- **Script Ingredients Check / MOTD** — `scripts/motd.py` audits every runner under
  `conf/runners/` for missing script/preload files, rendered as a themed collapsible HTML table;
  `scripts/preload/motd.py` is a genuinely separate preload script showing live system stats,
  proving out the `scripts/preload/<name>` convention documented in `CLAUDE.md`.
- **Core change: fix Copy/Download for `html_iframe` output** — first real edit to script-server's
  own frontend source (`web-src/`), not just an Admin script. Full root-cause + fix details logged
  in `CLAUDE.md` under "Core Changes (Fork Divergence from Upstream)". **Verified on the real NAS
  instance**: Download on MOTD's `html_iframe` output now saves a genuine, reopenable `.html` file
  (confirmed by inspecting the actual downloaded file), not an empty/plain-text one.
- **Secrets Store** — categorized JSON store (`/app/data/secrets.json`, `{category: {key: {value,
  updated_at}}}`) for API keys/tokens shared across scripts (finance, paperless, etc.), replacing
  the old "one flat env var per secret" gap called out in the Ideas/Backlog item below. Shared
  module `scripts/shared/secrets_store.py` (importable by Python scripts, CLI-callable by
  Lua/bash), **Secrets Manager** (set/update/delete, values never echoed back) and **Secrets
  Viewer** (`html_iframe`, themed, category/key/last-set only — never values). Documented in
  `CLAUDE.md`. Plaintext on disk (chmod 600) by design — not an encrypted vault; see CLAUDE.md's
  security note. Verified end-to-end (set/get/update/delete/dropdown/rendered viewer, including
  confirming no raw value ever appears in viewer output) in the dev sandbox.
- **Known Integrations checklist + wire up `notify.py`** — `secrets_store.KNOWN_INTEGRATIONS` lists
  category/key pairs a script consumes (or expects to), shown as selectable `not set yet` rows in
  Secrets Manager's dropdown and as a **Not Yet Configured** section in Secrets Viewer, so a missing
  credential is visible before a script fails on it. `notify.py` (Send Notification) now actually
  calls `get_secret('pushover'/'prowl', 'TOKEN'/'USER_KEY')` as a fallback when the runner
  parameter is left blank, with an explicit CLI value still overriding — first real script wired to
  the store, not just a standalone feature. `paperless` (`URL`/`TOKEN`) added as an explicit
  placeholder ahead of any real consuming script. **`finance` (e.g. `FINNHUB_API_KEY`) deliberately
  NOT added**: no finance script exists in this repo or in what's been imported to the NAS so far
  (only `ss_music_file_management` has been imported per the Gitea import state) — the real key
  name(s) that repo's finance script(s) actually expect are unconfirmed, and guessing would be
  worse than leaving it open (see CLAUDE.md's "never guess a category/key name" note). Verified
  end-to-end in the dev sandbox: dropdown/placeholder-list transitions correctly as entries are
  set, and `notify.py`'s credential resolution (store fallback, CLI override, clean failure with
  neither) all confirmed with the real functions monkeypatched out to avoid live network calls.
- **Multi-token support for Import from Gitea** — a `gitea` category was added to
  `KNOWN_INTEGRATIONS` (default key `TOKEN`), and a new `secrets_store.py dropdown-category
  <category>` subcommand lets a runner offer a second dropdown scoped to just one category (for
  when, unlike most categories, more than one differently-named key legitimately coexists there -
  e.g. a different Gitea token per repo). `import_from_gitea.py`'s `resolve_gitea_token()`: an
  explicit manual token always wins; with nothing stored, assumes a public repo; with exactly one
  stored token, auto-selects it silently; with more than one, refuses to guess and requires an
  explicit pick from the new "Gitea Token" dropdown. The chosen source (never the value) is printed
  in the run output for transparency. Documented as the reference pattern for any future
  multi-value-per-category case in `CLAUDE.md`. Verified end-to-end in the dev sandbox: all five
  resolution paths (none/one/many stored, explicit override, unknown key) behave correctly.
- **Secrets Manager UX fix: real confusion, real cause** — a user picked a known-but-unset
  suggested entry (e.g. Prowl's `TOKEN`) straight from the dropdown and still felt like they had to
  fill in a separate "new category" field, since it was sitting right there on the form. Root cause
  confirmed against the actual script-server source: this version has no conditional field
  visibility, so `new_category`/`new_key` always showed regardless of what was picked in `entry`.
  Fixed within that real constraint rather than assuming a feature that doesn't exist: merged
  `new_category`/`new_key` into one `new_entry` field (`category/KEY`), and changed the sentinel
  itself from `-- new entry --` to `+ CREATE NEW ENTRY (fill in New Entry field below:
  category/KEY)` so the instruction lives in the option you actually see, not a separate field
  description easy to skip past. Verified end-to-end: picking a suggested entry directly (leaving
  New Entry blank) resolves correctly, exactly reproducing and then fixing the reported scenario.
- **Fix Import from Gitea's "Gitea Token" dropdown always failing** — real bug hit immediately
  after adding a `gitea.TOKEN` value: `dropdown-category` prints `"KEY | last set <date>"`, but
  `resolve_gitea_token()` passed the entire selected line to `get_secret()` as the key instead of
  just `KEY`, so picking the token from the dropdown always reported it as not found even though it
  was set. Fixed by parsing out the key portion before the `|`, same pattern already used in
  Secrets Manager's own `parse_entry()`. Verified by reproducing the exact reported error string
  (`"TOKEN | last set 2026-09-06 22:06:26"`) and confirming it now resolves correctly.
- **Fix `motd.py` false-positive missing-script reports for relative `working_directory`** —
  Gitea-imported runners (e.g. the Music group) use a relative `working_directory` (`"scripts"`)
  rather than this repo's own `"/app/scripts"` convention, which `motd.py`'s existence check
  resolved against its own process cwd instead of Script-Server's actual root, wrongly flagging
  real, runnable scripts as missing. Fixed by resolving relative `working_directory` (and preload
  paths) against `/app`. **Verified on the real NAS instance**: after the fix, the Script Ingredients
  Check correctly reports "24 runner(s) across 2 group(s). All script/preload files present." for
  the actual Music-group runners imported from `ss_music_file_management`.
- **Core change: slim auto-hide sidebar rail (desktop)** — closes the "Auto-hide left sidebar"
  Ideas/Backlog item below. `AppLayout.vue`/`MainAppSidebar.vue`/`MainApp.vue`: a persistent 56px
  rail (single toggle icon) replaces the fixed 300px sidebar by default above the mobile
  breakpoint, expanding to a temporary overlay on click and snapping back on navigation or a
  click outside - reusing the collapse mechanism that already existed for mobile rather than
  building a new one. A pin toggle reverts to the original always-docked behaviour, remembered in
  `localStorage`. Full root-cause-free design writeup in `CLAUDE.md`'s Core Changes section.
  **Verified**: `vue-cli-service build` compiles cleanly; the exact CSS/JS state logic was checked
  visually via a standalone Playwright-driven mock (all four states: collapsed, expanded overlay,
  collapse-on-outside-click, pinned open) since no live backend was available in this environment
  to run the real app end-to-end. **Needs a live-browser check on the real NAS instance** before
  being considered fully verified - a static mock can't catch genuine Vue/router integration bugs.
- **Fix invalid Material Icons names breaking the sidebar header** — exactly the live-browser bug
  the entry above was waiting on, reported on the real NAS instance: `push_pin` and
  `keyboard_double_arrow_left` don't exist in this project's bundled icon font (predates Google's
  newer Material Symbols set), silently consuming real width in the header row without ever
  showing visibly broken text, squeezing the server name down to one letter and displacing the
  admin/GitHub link. Confirmed directly against the installed font's codepoints file, not assumed.
  Fixed with `lock_open`/`lock` (confirmed valid and correctly-sized via a real-font Playwright
  render) plus defensive fixed-size CSS on the toggle button so a bad icon name degrades small
  instead of blowing out the row again. Verified no other invalid icon name exists anywhere else
  in the codebase via a one-line cross-check against the codepoints file (documented in
  `CLAUDE.md`, reusable for any future icon addition).
- **Diagnosed and resolved: admin cog not showing at all** — separate from the icon-name bug above
  and not caused by any sidebar code. `conf/conf.json` genuinely never existed on the real NAS
  instance, so the default admin check (`access.admin_users` = `127.0.0.1`/`::1` only) correctly
  denied admin rights to a LAN-only iPad session, both before and after the sidebar work - traced
  through `server_conf.py`/`web/server.py`/`auth/identification.py` to confirm, not assumed. Real
  procedural lesson along the way: `docker compose up -d` alone did NOT pick up a fresh
  `conf/conf.json` on the actual NAS - it's a no-op for a bind-mounted file's content changing
  under an already-running container. `docker compose restart script-server` was required, and the
  startup warning log line (`Any user is allowed to access admin page...`) is the real confirmation
  a config change took effect, not just running the restart command. Both corrected in `CLAUDE.md`'s
  "Admin Access Without Auth Configured" section. Resolved and confirmed on the real instance -
  cog now shows.
- **Secrets Manager preload banner** — shows what's already in the store (via Secrets Viewer,
  including the Not Yet Configured checklist) before you make any change, so you're never guessing
  what's already set. Reuses `scripts/secrets_viewer.py` directly as the `preload_script` rather
  than duplicating its rendering logic into a new file - documented as a fourth preload pattern
  ("another runner's own script, pointed at directly") in `CLAUDE.md`, alongside the existing
  inline/self-referential/standalone-file cases. Verified the script runs cleanly standalone with
  no arguments and no stdin (required for preload compatibility) via a simulated subprocess
  invocation.
- **Secrets Manager: unmasked value field + rich confirmation view** — two real usability
  complaints fixed together. (1) The value field was `secure: true`, making it hard to proofread
  and triggering iOS/iPadOS Safari's password-save prompt; removed the flag entirely, trading away
  Script-Server's own execution-history redaction for a plain, readable input - a conscious,
  documented trade-off (see `CLAUDE.md`'s "The `secure` flag is one setting for two different
  things"), not a silent gap, consistent with this fork's existing home-lab trust posture. (2) A
  bare "Set X (N characters)" terminal line replaced with a themed confirmation banner (green for
  success, red for errors, both still exit-code-correct) followed by the full up-to-date store -
  `secrets_viewer.py` refactored to expose a reusable `render_body()`, called directly by
  `secrets_manager.py` after every action so the result and the next entry to set are both visible
  without leaving the page. Verified end-to-end: successful set, successful delete, and all error
  paths (bad new-entry format, missing value, delete-not-found, no entry selected) all render the
  correct banner with the correct exit code; confirmed standalone Secrets Viewer still works
  unchanged after the refactor; screenshotted the full rendered output via Playwright.
- **Import from Gitea overhaul: preload readiness check, live repo dropdown, no URL/owner fields**
  — new shared `scripts/shared/gitea_client.py` (Gitea API client + URL/token resolution) and
  `scripts/preload/import_from_gitea.py`. Both the Gitea URL and its token(s) now live in the
  Secrets Store's `gitea` category (`URL` key alongside one or more token keys) instead of runner
  form fields - motivated directly by preload scripts receiving no parameter context at all, so a
  form-typed URL could never reach the preload banner anyway; storing it means the preload, both
  dropdowns, and the main script always resolve the identical, current value. The banner checks
  both are set and, when exactly one token is stored, actually connects and reports success (as
  whom, how many repos) or the real failure reason. The Repo dropdown lists live `owner/repo`
  options straight from Gitea's own `/user/repos` API for whichever token is in play (paginated,
  handles 50+ repos) - answers a direct question about whether a separate owner/username field is
  even needed: no, since a token already identifies one account, `owner/repo` values come
  pre-resolved from the API itself. A Manual Repo field (`owner/repo`) is the sole fallback, only
  used when the dropdown can't populate live (public repo, no token). `RESERVED_GITEA_KEYS`
  excludes `URL` from ever being offered as a fake token candidate in the multi-token
  picker/dropdown - a real category-design edge case now documented in `CLAUDE.md` as a reusable
  pattern for any future "category holds more than just tokens" case. Verified extensively against
  a real local mock Gitea HTTP server (not just unit-tested in isolation): authenticated/
  unauthenticated requests, pagination across multiple pages of repos, unreachable-host and
  invalid-token error messages, all four preload states (no URL, no token, ambiguous multi-token,
  working single-token connection), the dropdown CLI's sentinel-vs-real-value distinction
  (including the critical edge case of an error message itself containing URL slashes, which must
  never be mistaken for a real `owner/repo` selection), and a full clone-and-sync run against a
  real local git repository with the URL/owner/repo entirely resolved from the Secrets Store.
- **Fix: Import from Gitea failed to load at all on the real NAS instance** — real bug caught
  immediately on first live use, not in the dev sandbox testing above (a live Script-Server
  instance enforces a validation rule a standalone script test can't reproduce). Server log showed
  `Unsupported parameter "token" of type "secure" in values.script!` - Script-Server hard-refuses
  to load any runner where a `secure`/`constant`/`no_value` parameter is referenced in another
  parameter's `values.script`, confirmed in `parameter_config.py`'s `validate_parameter_dependencies`.
  The live Repo dropdown had substituted `${token}` (the manual secure token field) alongside
  `${token_key}`. Fixed by dropping `${token}` from the dropdown entirely - the manual token field
  now only drives the actual import step, not the live listing, with both the field description and
  `dropdown-repos`'s own no-token message saying so explicitly. Re-scanned every runner JSON in the
  repo for the same pattern (secure/constant/no_value param referenced in another param's
  `values.script`) - no other instance found. Documented as a hard platform rule in `CLAUDE.md`,
  including the fix pattern (resolve secrets server-side inside the dropdown script itself, driven
  only by a plain field like `token_key` that picks a *name*, never a secret value).
- **Cross-repo convention drift: caught and addressed** — a dry-run import from a new work stream
  (`ss_document_file_management`) surfaced two real problems at once: a `check_script_permissions`
  filename collision with an already-imported runner from a different repo, and a completely
  independent secrets mechanism (`scripts/shared/secrets.py` + a gitignored `paperless.env`
  dotenv file) built with no awareness that `paperless.URL`/`TOKEN` were already reserved
  placeholders in this repo's own Secrets Store. Added a new "For Claude Sessions Working In Other
  Gitea Repos" section at the top of `CLAUDE.md` - the canonical, single source of truth other
  work streams are now expected to fetch (raw GitHub URL) before writing anything destined for
  import here, with the highest-stakes rules (Secrets Store only, filename collisions, Matched
  Pair) called out explicitly using this exact incident as the cautionary example. The
  `ss_document_file_management` script itself still needs migrating to `secrets_store.get_secret()`
  - that's a change to a different repo, outside this session's access; flagged for whoever
  picks up that repo next.
- **`SCRIPTING.md` — focused scripting-only doc for other Gitea repos' Claude sessions** —
  follow-up to the cross-repo pointer above, after measuring `CLAUDE.md` at 1219 lines / ~13.7K
  tokens and confirming most of that (sidebar/theme/Vue internals, admin-auth internals) is
  irrelevant to a session whose whole job is writing one script + runner pair. `SCRIPTING.md` is
  a ~550-line trim covering everything actually needed to author a compliant pair - parameter
  types, dynamic dropdowns (including the hard `secure`-in-`values.script` rule), Secrets Store
  usage, output formats, preload scripts, the Matched Pair rule - and deliberately excludes
  Admin Access and Core Changes (Fork Divergence). Carries a "Learning & Sharing" section at both
  the top and bottom (bookended on purpose) explaining the human-mediated relay loop back to this
  repo, using the `ss_document_file_management` secrets-divergence incident as the cautionary
  example. `CLAUDE.md`'s own cross-repo section now points other-repo sessions at `SCRIPTING.md`
  first, keeping `CLAUDE.md` itself as the fuller reference. The two files need to be kept in
  sync by hand going forward - each carries a note saying so.
- **First real-world relay of the Learning & Sharing loop** — the `⚙ LEARNING DETECTED` format
  in `SCRIPTING.md` worked end-to-end for the first time: a `ss_document_file_management` session
  (its first script built against `SCRIPTING.md` v1.0.0) flagged three findings, relayed here by
  the user, all folded in:
  1. `secrets_store.py`'s `KNOWN_INTEGRATIONS` entries for `paperless.URL`/`paperless.TOKEN` were
     stale ("placeholder, no consuming script yet") now that `paperless_metrics_dashboard.py`
     actually calls `get_secret()` for both - descriptions corrected to name the real consumer.
  2. The Matched Pair filename-collision warning didn't distinguish a genuine collision from a
     deliberate, byte-for-byte identical generic admin script shared across sibling repos (now
     confirmed real: `check_script_permissions.sh`/`.json` ships identically from
     `ss_finance_management`, `ss_health_management`, and `ss_document_file_management`) - added
     an explicit exception to both `CLAUDE.md` and `SCRIPTING.md`: the warning is about divergent
     content sharing a name, not shared content sharing a name.
  3. A repo can independently re-derive `SCRIPTING.md`'s own explanations into a local README
     instead of linking to it (`ss_document_file_management` briefly had two such READMEs, since
     removed) - same drift risk as a parallel secrets mechanism, and just as likely to happen
     independently across sibling repos since each is built by a separate, context-isolated
     session. Extended `SCRIPTING.md`'s "don't invent a parallel doc/mechanism/convention" line to
     name this case explicitly. Both docs bumped (`CLAUDE.md` 1.26.0, `SCRIPTING.md` 1.1.0).
- **Second relay batch - one correction, one confirmation** — two more findings came back from
  sibling sessions; this time one of them was itself wrong, which is exactly what the relay loop
  is for:
  1. A `ss_...` session reported that Python's `print()` defaults to block-buffering under
     Script-Server and proposed adding `sys.stdout.reconfigure(line_buffering=True)` to every
     Python script. Checked against the actual source before accepting: `src/execution/
     process_base.py`'s `prepare_env_variables()` (used by both the popen and pty execution
     paths) already forces `PYTHONUNBUFFERED=1` into every script's environment, which fully
     unbuffers Python's stdout - bare `print()` already streams live, no fix needed. Declined the
     suggested change and instead corrected `SCRIPTING.md`'s "Script Requirements" section to
     state this explicitly, scoping the real flush requirement to Lua/bash (which have no such
     automatic override) - heading off every other repo re-deriving the same unnecessary
     boilerplate independently.
  2. A `ss_movie_file_management` session asked (medium confidence, correctly flagged as needing
     human confirmation rather than guessed at) whether "Import from Gitea" is a real working
     native feature, since its own hand-rolled `sync_gitea_repos.sh` (cp -a + diff -rq puller,
     unconfirmed/never run for real) would be redundant if so. Confirmed: yes, real, native,
     already in production use (extensively tested this session against a mock Gitea server and a
     live NAS run) - and does more than the hand-rolled version (Secrets Store-driven URL/token
     resolution, live repo dropdown, removes files no longer present upstream). `SCRIPTING.md`'s
     Platform Overview no longer just implies this parenthetically; it says so outright and tells
     a repo with its own puller to retire it. Bumped to 1.2.0.
- **Fix: iPad Safari silently re-cased a typed Secrets Manager value** — real bug hit live on the
  NAS: typing `EOHD` into the "New Entry" text field posted as `Eohd`, no error, no visible sign
  it happened. Root cause confirmed in `web-src/src/common/components/textfield.vue` - the
  `<input>` set no `autocapitalize`/`autocorrect`/`spellcheck` attributes, so every plain-text
  parameter fell back to iOS/iPadOS Safari's defaults (`autocapitalize="sentences"` + autocorrect
  on), which can silently re-case or "correct" a short all-caps token a human typed on purpose
  (category names, key fragments, hostnames). Different field type and different mechanism from
  the earlier masked-field/password-manager issue - same root cause class (an iOS Safari default
  nobody had turned off). Fixed by adding `autocapitalize="off" autocorrect="off"
  spellcheck="false"` to the input - applies to every plain-text parameter across every runner, no
  case where the browser's default was ever wanted. **Needs a live-iPad check on the real NAS
  instance** before considered fully verified - `vue-cli-service build` wasn't run in this
  environment (static attribute change, no `node_modules` installed here).
- **Added 8 `finance` category entries to `KNOWN_INTEGRATIONS`** — `EOD_API_KEY` (used by
  Portfolio Setup/Update Prices in `ss_finance_management` for price fallback when FT
  Markets/Yahoo fail) plus 7 reserved-for-now placeholders (`FMP_API_KEY`, `FRED_API_KEY`,
  `ALPH_API_KEY`, `MKTSTACK_API_KEY`, `FINNHUB_API_KEY`, `COINAPI_API_KEY`, `TIINGO_API_KEY`),
  each explicitly marked as having no consuming script yet so they don't look silently configured.
  Requested directly by the user ahead of upcoming `ss_finance_management` scripts.
- **Secrets Manager: fixed the New Entry field, again, for a different reason than last time** -
  direct user feedback: the merged `category/KEY` text field (see the cross-repo-drift entry
  above) was now the confusing part - no way to tell category and key apart, and no way to reuse
  an existing category without retyping it from memory (risking a silent `Finance` vs `finance`
  duplicate). Fixed without adding a second always-visible field (still the real constraint - see
  the same earlier entry): `secrets_store.py`'s `dropdown-entries` now also emits one
  `+ ADD NEW KEY TO <category>` sentinel per category already in the store, so picking an existing
  category happens in the dropdown, not a text field - `New Entry` then only needs the bare `KEY`
  name. Brand new category still goes through `New Entry` as `category/KEY`, now behind its own
  clearer sentinel (`+ CREATE NEW ENTRY IN A NEW CATEGORY`). Added
  `category_from_add_key_sentinel()` to `secrets_store.py` and taught `secrets_manager.py`'s
  `parse_entry()` the new case, with its own validation errors (blank key, or a `/` typed out of
  habit when it's not needed). Verified standalone: all 3 successful paths (add-to-existing,
  brand-new-category, pick-existing-entry) plus both new error paths return exactly the expected
  result - **still needs a live-NAS check through the real UI/preload banner**.
  `secrets_manager.py` -> 1.3.0, `conf/runners/secrets_manager.json` -> 1.4.0, `CLAUDE.md` ->
  1.28.0.
- **Secrets Manager: "Category" renamed to "Product," and the underlying data model actually
  fixed to earn that rename** - more direct user feedback, and this time the fix from the prior
  entry was itself part of the problem. Two complaints: (1) "Category" read as a product name for
  `gitea`/`paperless`/etc. but not for `finance`, which secretly grouped eight unrelated
  providers under one name; (2) the sentinel-based "+ ADD NEW KEY TO X" flow from the prior entry
  still errored with a confusing "must be in the form category/KEY" message when a user picked
  the wrong sentinel, because two genuinely different concepts (product name, key name) were
  still being packed into other flows as a single string. Root-caused properly this time instead
  of patching around it again: split `finance` into one product per provider (`eod`, `fmp`,
  `fred`, `alphavantage`, `marketstack`, `finnhub`, `coinapi`, `tiingo`, each holding just
  `API_KEY`), which let "Category" become an honest, accurate rename to "Product" everywhere -
  UI labels, runner descriptions, `secrets_store.py`'s own function names
  (`get_secret`/`set_secret`/`delete_secret(product, key)`, `list_products()`,
  `list_product_keys()`), and every consumer (`gitea_client.py`, `import_from_gitea.py`, its
  preload). The now-unnecessary "+ ADD NEW KEY TO `<category>`" per-category sentinel mechanism
  was deleted entirely (simpler than adding a fourth field to keep patching it) in favor of a
  single `+ CREATE NEW ENTRY` sentinel paired with two always-visible fields: **New Product**
  (`editable_list` type - autocomplete-suggests every existing product via
  `secrets_store.py list-products`, but still accepts a typed new one) and **New Key** (plain
  text). `category/KEY`-as-one-string parsing is gone completely - no more slash format to get
  wrong. `CLAUDE.md`'s Secrets Store section now carries the full three-round history of this
  field's design (see "Real confusion, three times") so a future redesign doesn't re-walk the
  same dead ends. Verified standalone: all `parse_entry()` paths (new entry with existing
  product, new entry with brand new product, picking a real/suggested entry, both blank-field
  error cases) return exactly the expected result - **still needs a live-NAS check**, and
  `editable_list`'s autocomplete behavior specifically hasn't been visually confirmed in a real
  browser. `secrets_manager.py` -> 1.4.0, `conf/runners/secrets_manager.json` -> 1.5.0,
  `secrets_viewer.py`/`secrets_viewer.json` -> 1.4.0, `import_from_gitea.json` -> 4.1.1,
  `CLAUDE.md` -> 1.29.0, `SCRIPTING.md` -> 1.3.0. **Real cost, not free**: the already-built
  `Portfolio Setup/Update Prices` script in `ss_finance_management` calls
  `get_secret('finance', 'EOD_API_KEY')` and needs updating to `get_secret('eod', 'API_KEY')` -
  a change to a different repo, outside this session's access (see In Progress below).
- **Three follow-ups from the same round of feedback, all built** — per-secret descriptions,
  data-file-backed known integrations, and a Secret Ingredients Check scanner:
  1. **Per-secret description field** - `secrets.json` entries can now carry a `description`
     alongside `value`/`updated_at`. `set_secret(product, key, value, description='')` only
     overwrites the stored description when a non-empty one is passed, so updating just the value
     via Secrets Manager's new optional Description field never silently wipes an existing one.
     Secrets Viewer's per-product table gained a Description column (truncated with a hover
     title, matching MOTD's own `.desc` styling - reused those exact CSS rules).
  2. **`KNOWN_INTEGRATIONS` moved from a hardcoded Python list to checked-in data** -
     `conf/secrets_defaults.json` (15 entries, same product/key/description content as before).
     Resolved the merge-strategy question flagged as open last time by not needing a merge at
     all: `secrets_store.load_known_integrations()` reads the file live on every call, exactly
     mirroring how the old Python constant was already read live - the checklist and
     `/app/data/secrets.json` (the real values) stay two entirely separate files, so a `git pull`
     that adds a new placeholder can never touch, let alone clobber, a real stored value. Simpler
     than the "copy defaults into the store" idea originally floated, and avoids that idea's
     first-run/re-seeding problem entirely by not doing it.
  3. **Secret Ingredients Check** (`scripts/secret_ingredients_check.py` +
     `conf/runners/secret_ingredients_check.json`) - a standalone Admin script (option (b) from
     the two considered last time; the Import-from-Gitea-hook option (a) is still open, see
     Planned/Ideas below), mirroring `motd.py`'s Script Ingredients Check pattern exactly
     (themed collapsible HTML, `output_format html_iframe`). Regex-scans every `.py`/`.sh`/`.lua`
     file under `scripts/` for `get_secret('product', 'key')` and `secrets_store.py get product
     key` calls, cross-checks the referenced product/key pairs against what's actually
     configured, and reports two groups: **Referenced but Not Configured** (the main ask - a
     secret a script expects that isn't set) and **Set but Never Referenced** (the "wider quality
     checks" extension the user flagged as a later idea, included now since the same scan already
     has both lists in hand). Explicitly labeled best-effort in its own output - a static regex
     scan cannot resolve a product/key built from a variable at runtime, so results are a floor
     on real issues, not an exhaustive guarantee.

     **Real bug caught during verification, not shipped:** an early version's regexes matched
     across newlines, so this script's own multi-line header comment (documenting the very
     patterns being matched) was picked up as a false "reference" - confirmed by actually running
     it against this repo's real `scripts/` folder before calling it done, not just eyeballing
     the code. Fixed by scanning line-by-line instead of over whole file contents, adding a
     `VALID_TOKEN_RE` filter (a real product/key is always a plain identifier - anything matching
     `<product>`-style placeholder text or containing `$`/`<`/`>` is a doc string or an
     unresolvable shell variable, not a real finding), and excluding the scanner's own file from
     the scan entirely (its docstring will always contain literal example call syntax needed to
     document the patterns, which is indistinguishable from a real call at the regex level - not
     worth trying to out-clever with an even smarter regex). Verified clean afterward against a
     controlled temp store: real references in `notify.py` and `gitea_client.py` correctly
     flagged as missing, a deliberately-set-but-unreferenced test secret correctly landed in the
     "unused" group, and zero false positives remained.

     **Scope note:** only the standalone on-demand script was built. The "run automatically
     whenever something is added or updated" framing from the original ask isn't realistic as a
     true file-watcher (Script-Server has none) - hooking this into Import from Gitea's own apply
     step, so it runs at the actual point in this fork's workflow where scripts change, is still
     open and tracked under Planned below.
  `secrets_manager.py` -> 1.5.0, `secrets_manager.json` -> 1.6.0, `secrets_viewer.py` -> 1.5.0,
  `secret_ingredients_check.py`/`.json` -> 1.0.0 (new).
- **Three learnings relayed and checked, two folded in, one flagged as contested rather than
  guessed at:**
  1. **Confirmed:** a top-level `"env": [...]` runner JSON block is not a recognized field.
     Checked directly against `script_config.py`'s actual recognized-fields list - nothing named
     `env` appears anywhere in it, consistent with the platform's documented "ignores unknown
     fields" behavior. Documented in both `CLAUDE.md` and `SCRIPTING.md`'s Script Requirements
     and Avoid sections: declare a DEBUG toggle as a normal `parameters` entry instead.
  2. **Confirmed, but the suggested fix was wrong:** `output_format: "text"` is real, not a typo
     or an alias for `terminal` - checked `script_config.py`'s `OUTPUT_FORMATS` list (it's a
     genuine 4th value) and the frontend's `TextOutput.js` vs `TerminalOutput.js` (a bare
     `<code>` element with zero ANSI interpretation, versus a full ANSI-aware terminal emulator -
     a real, meaningful behavioral difference, not just cosmetic). Documented accurately in both
     docs' Output Formats sections instead of either of the two options originally proposed
     (alias vs. avoid-list) - neither was right.
  3. **Contested against this repo's own history - not written into either doc.** The relayed
     learning claims a bare `pip install X` fails with "externally-managed-environment" (PEP
     668) inside Script-Server's own container, needing a `--break-system-packages` fallback.
     But `scripts/install_package.py` already does a bare `pip install` (no such flag) and is
     recorded above as "verified with real installs (jq, psutil, etc.)" with no mention of this
     failure. Neither account says explicitly whether it ran against the real NAS container vs. a
     dev/build sandbox, so the two could be describing genuinely different environments rather
     than one being simply wrong - not resolved from this session alone. Needs a live check
     (`docker exec` into the actual running container, try a bare `pip install` for a package not
     already present) before either doc says anything about this one way or the other.
- **Per-script missing-secret banner + one-click deep link into Secrets Manager** — direct user
  design decision, made after an earlier centralized-auto-discovery-scanner idea was floated and
  explicitly rejected ("having the ability to add secrets that are not part of a script seems
  strange"): every script that needs a secret should check for it itself, in its own preload -
  same principle Import from Gitea's preload already used for `gitea.URL`/`gitea.TOKEN`, now
  formalized as the platform-wide pattern rather than a one-off. `secrets_store.py` gained
  `missing_secret_banner_html(product, key, purpose='')` (returns `''` if already set, otherwise
  a themed warning with an "Add it in Secrets Manager" link) and `missing_secrets_banner_html()`
  for a script needing more than one. The link is a genuine deep link, not a plain pointer -
  confirmed directly in `web-src/src/main-app/store/scripts.js`/`store/index.js` that
  Script-Server's own router reads the page URL's query string once on load and feeds it into
  the script form as initial parameter values keyed by parameter name (a real, native mechanism,
  not built here) - so `/#/Secrets%20Manager?entry=<NEW_ENTRY_SENTINEL>&new_product=X&new_key=Y`
  lands with `+ CREATE NEW ENTRY` already selected and New Product/New Key already filled in,
  just Value left to type. Two real details that would've silently broken this without checking:
  `target="_top"` is required on the link (an `html_iframe` preload renders in a same-origin
  iframe with no router of its own - a plain link tries to navigate the iframe and fails
  silently), and the sentinel text is imported from `secrets_store.NEW_ENTRY_SENTINEL` rather
  than hardcoded, so a future sentinel wording change (already happened twice) can't silently
  break every banner using the old text. Retrofitted `scripts/preload/import_from_gitea.py` to
  use the new helper for its two generic "missing" cases (replacing hand-written banner HTML with
  no link at all), proving the pattern end-to-end rather than shipping it untested alongside a
  brand new example. Verified standalone against a controlled temp store: banner correctly empty
  once a secret is set, correct product/key/link content in both "no URL" and "URL set, no
  token" cases. Documented as the standard pattern in both `CLAUDE.md` and `SCRIPTING.md`'s
  Secrets Store sections - this is arguably the single most useful pattern for a sibling-repo
  script author, since it's the actual answer to "how do I make sure my new script's secret is
  easy to add." `secrets_store.py`, `scripts/preload/import_from_gitea.py` -> 2.1.0,
  `conf/runners/import_from_gitea.json` -> 4.2.0.
  **Superseded** - the pre-filled Create New Entry link was the wrong workflow, see the entry
  below ("Missing-secret banner: pick the placeholder, don't re-create it").
- **`get_secret()` self-registers a placeholder on a miss** (was Planned #5) — direct user design
  requirement: every script that needs a secret, whatever it is, prepares for its own `get` to
  succeed. `get_secret(product, key, purpose='', register=True)` (and the CLI's
  `get <product> <key> [purpose]`) now records a placeholder - product, key, requesting script,
  purpose; never a value - in a new NAS-local, gitignored `/app/data/secrets_discovered.json` when
  nothing is set. `list_known_placeholders()` merges it with `conf/secrets_defaults.json` (curated
  wins on a duplicate) so Secrets Manager's dropdown and Secrets Viewer's Not Yet Configured list
  (now with a Source column) show it, ready for a value. `missing_secret_banner_html()` goes
  through `get_secret()`, so a preload banner registers too - before the script is ever run.
  Writes only when something is new, per-process tmp file + atomic replace (preloads/dropdowns
  can run concurrently), never raises. `register=False` for non-requirement lookups
  (`gitea_client.resolve_gitea_token()`'s stale-dropdown-pick case). Secrets Manager's delete now
  removes a script-registered placeholder (comes back if a script still asks); deleting a *set*
  secret leaves its placeholder alone. Also: `notify.py` passes purposes and got its own preload
  (`scripts/preload/notify.py`, alternatives-aware: red banners only if neither Pushover nor Prowl
  is configured); `data/secrets.json` + `data/secrets_discovered.json` added to `.gitignore`
  (the docs already claimed `secrets.json` was ignored - it wasn't). CLAUDE.md/SCRIPTING.md
  rewritten to state the same three per-script rules (purpose-carrying `get_secret()`, preload
  banner, fail clearly on `None`) and to reconcile this with the earlier rejection of
  *static-scan* auto-placeholders. Same session fixed: Secret Ingredients Check's false positive
  (`finnhub.API_KEY` "referenced by" `secrets_store.py`'s own header comment - whole-line comments
  now skipped), its blindness to preload banner calls, and its report printing the intro/limitation
  note *below* the tables (`render_html()` returned the header but printed the groups directly); CLAUDE.md's leftover
  `get_secret('finance', 'FINNHUB_API_KEY')` examples and a truncated sentence; Secrets Viewer
  still calling the checklist "hardcoded in `secrets_store.py`". Verified standalone against a
  temp store/discovered file: registration + requester naming, no rewrite on a repeat miss,
  curated-vs-requested merge, dropdown line, set/delete/remove-placeholder via Secrets Manager's
  `main()`, Viewer rendering, CLI path, unwritable path, all three notify preload states.
  `secrets_manager.py` -> 1.6.0 / runner 1.7.0, `secrets_viewer.py` -> 1.6.0 / runner 1.5.0,
  `secret_ingredients_check.py` -> 1.1.0, `notify.py` -> 1.2.0 / runner 1.2.0,
  `preload/import_from_gitea.py` -> 2.1.1, `SCRIPTING.md` -> 1.8.0.
- **Missing-secret banner: pick the placeholder, don't re-create it** — found in the first real NAS
  test of the entry above: the banner's link pre-selected `+ CREATE NEW ENTRY` with New Product/New
  Key pre-filled, which skipped the placeholder the script's own `get_secret()` had just written
  and had the user create the same entry again by hand. User's rule, now the only documented
  flow: **a script's request writes the placeholder, it shows in Secrets Manager's Entry dropdown
  as `not set yet`, the user picks it there and sets the value.** `missing_secret_link()` replaced
  by `secrets_manager_link()` (plain `/#/Secrets%20Manager`, nothing pre-filled - the
  `predefinedParameters` mechanism is deliberately no longer used); banner now names the exact
  `product | KEY` entry to pick (`dropdown_entry_label()`), after confirming it really is listed
  (`is_placeholder_listed()`) - if registration failed it says the discovered file isn't writable
  instead of falling back to manual entry. Error messages in `notify.py`, `gitea_client.py`,
  `import_from_gitea.py` and the CLI `get` now name the entry to pick too. `+ CREATE NEW ENTRY`
  kept, documented as ad hoc only. Recorded as round 4 of CLAUDE.md's "Real confusion" history;
  SCRIPTING.md -> 1.9.0. Verified standalone: banner text/href, the named label matching a real
  `dropdown-entries` line, curated placeholder, unwritable-file wording, CLI message, notify
  preload.
- **Third relay batch - two findings, both folded in** — two more findings came back from a
  `ss_movie_file_management` session, relayed by the user:
  1. **Lua JSON libraries lose precision on large integer IDs** — `dkjson` (and, confirmed by
     reasoning not just this one case, pure-Lua JSON libs generally) decode JSON numbers as Lua
     floats/doubles, so a 64-bit value like an `mkvmerge -J` track UID
     (`17386562085573927355`) comes back as `1.7386562085574e+19`. Not mkvtoolnix-specific - any
     script on this platform parsing JSON with large integer IDs (API resource IDs, snowflake
     IDs) can hit this. Added to `SCRIPTING.md`'s "Lua has no JSON library by default" note
     (Persistent State Across Runs section): extract such an ID from the raw JSON text as a
     string rather than trusting the decoded number, or use an addressing scheme that avoids
     large integers (the session's own fix: `mkvpropedit`'s ordinal `track:aN` instead of
     `track:=<uid>`). Confirmed directly against real `mkvmerge -J` output and a real Lua
     interpreter - high confidence.
  2. **The "self-install a missing dependency" pattern generalizes from Lua modules to system
     binaries** — `ensure_module.lua` (require a module, apt/LuaRocks-install it on failure,
     retry) has a direct parallel for a missing binary (`command -v` instead of
     `pcall(require)`, otherwise identical shape): `ensure_binary.lua` in
     `ss_movie_file_management/scripts/shared/`, built for `ffmpeg`/`mkvtoolnix`, verified by
     forcing `mkvtoolnix` absent and watching it self-install via `apt`. Added as a new
     `SCRIPTING.md` section, "Self-Installing Dependencies (Modules and Binaries)", right after
     Language Choice - and, while writing it, found the equivalent **Python** module pattern
     (`try: import X; except ImportError: pip install --break-system-packages X; import X`,
     confirmed in `ss_music_file_management`) had never actually been written into either doc
     despite being used and previously flagged as a learning - both patterns documented together
     now. `SCRIPTING.md` -> 1.11.0.

- **3.7.0: skip superseded form updates, and Clear form** — from ss_banking_management and
  another sibling repo, 2026-12-17. The server skips a waiting form change when a newer one for
  the same field is right behind it (six quick multiselect ticks against a 2 s script: 12 s on
  3.6.0, 2.1 s now, same final values). Every runner with fields has a **Clear form** button next
  to Execute, and `"clear_after_execute": true` reloads the form when a run ends. Details in
  CLAUDE.md, Core Changes, 3.7.0.

## In Progress

- **Done 2026-11-12:** `check_script_permissions` retired (each `ss_*` repo deletes it);
  `ensure_module.lua`/`ensure_binary.lua` are platform files here (each repo deletes its copy).
  Import from Gitea 5.3.0 protects platform files. Remaining: the `ss_*` repos act on SCRIPTING.md
  2.2.0.
- **v2 is live (2026-11-11):** runs standalone on the NAS via QNAP Container Station
  (`deploy/container-station/`, port 5012). v1 is stopped and kept as a fallback, to be deleted
  later. Still to do: retag the image `latest`; each `ss_*` repo adopts `"category"`
  (SCRIPTING.md, "Where a Script Shows Up").
- **v2.1.0 — Gitea token pre-fill, import report with versions/dates, one-tap update from Gitea,
  `deploy/` folders + build script + runner migration** — *Core change*, same branch. See CLAUDE.md
  Core Changes 2026-11-11 (v2.1.0). Open idea: a "check every imported repo for updates" view.
- **v2.0.0 — Settings tabs + Category > Group > Script sidebar** — *Core change*, on branch
  `claude/script-server-admin-settings-5c9g5o` (master and its Docker build stay on the v1 layout
  until this merges). Built and checked locally (see CLAUDE.md Core Changes, 2026-11-11). Still to do:
  live-iPad check on the NAS; copy the updated runners onto the NAS (fill-if-missing won't);
  each `ss_*` repo adds `"category"` to its runners per SCRIPTING.md (Finance, Documents, Movies,
  Music, Photos, Health, Network...). Open question: whether a category should be able to carry
  its own description/tooltip in `categories.json`.
- **Theme the scripts' own HTML output** — *Admin script*. The v2 indigo theme recolours the app,
  but `html_iframe` output is a separate document and several scripts hard-code the old teal
  (Secrets Viewer, Secret Ingredients Check, MOTD, the import_from_gitea/motd/notify preloads).
  Option: a shared `scripts/shared/` helper that reads `/app/conf/theme/theme.css`'s
  `--primary-color` and hands scripts a palette, so output follows whatever theme is set.
- **Sync upstream bugy/script-server** — *Core change*. Done 2026-11-11, up to upstream `62bd38a`
  (paginated history, cookie hardening, header-identity secret) - see CLAUDE.md "Upstream Sync
  Status" for how to repeat it. Recheck periodically.

- **Self-seeding Docker image: a fresh install with EMPTY bind mounts works straight away** —
  `tools/Dockerfile` now also ships `conf/`, `conf/runners/`, `scripts/` and `data/` under
  `/app/defaults` (a path no bind mount covers) plus `tools/default-conf.json` as the seeded
  `conf.json` (`{"address": "0.0.0.0", "port": 5000}` - deliberately no admin wildcard), and
  `tools/docker-entrypoint.sh` (POSIX sh, `set -e`) is the new ENTRYPOINT (CMD unchanged). Two rules:
  **user content** (`conf.json`, runners, every script not in the manifest, `data/`) is
  fill-if-missing, done per file rather than a bare `cp -rn` so each seeded file is logged and a
  coreutils change to `cp -n`'s exit status can't trip `set -e`; **platform files** listed in
  `tools/PLATFORM_FILES` (`conf/logging.json`, `scripts/shared/*`, `scripts/preload/*`) are
  overwritten one file at a time, only when different, each logged - never the folder, never files
  the image doesn't ship. Nothing is deleted. `PUID`/`PGID` run the app as that user and own
  everything the script creates (mount roots the app can't write get their own owner fixed,
  non-recursively); unset = root, as before, which the Network Scanner needs. Toggles:
  `SEED_DEFAULTS`, `PLATFORM_REFRESH`, `CHMOD_SCRIPTS`. Build fails if the manifest names a file the
  image doesn't ship and prints a notice for unlisted `shared/`/`preload/` files. `.dockerignore`
  added (none existed) so runtime state on a used checkout (`conf/.htpasswd`, `data/secrets.json`,
  `__pycache__`) can't be baked into the defaults. `docker-compose.yml`'s `entrypoint:` override
  (which did `chmod -R +x /app/scripts`) had to go - it would bypass the seeding and drop CMD - so
  that chmod moved into the entrypoint. README documents the mount layout (mount `/app/conf` as a
  directory, never `conf.json` as a single file) and the fill-if-missing consequences.
  **Known consequences, documented not fixed:** upgrades don't update existing runners/scripts;
  a deleted shipped file is re-seeded; `scripts/import_from_gitea.py` and `secrets_defaults.json` are
  user content so they don't refresh (candidates for the manifest); a non-root run loses raw
  sockets and root's Playwright browser. Proposed, not built: an opt-in
  `docker-entrypoint.sh --refresh <file>` that backs up then overwrites a named user-content file.
  **Verification status: the image itself has NOT been built or run** - the dev sandbox has no
  Docker/Podman and no user namespaces. What was executed instead: the Dockerfile's COPY layout and
  its manifest-check RUN step replayed by hand from a clean tree (good manifest passes, a bogus entry
  fails); `tools/docker-entrypoint.sh` run under dash against empty simulated bind mounts (fresh
  seed, restart after edits, PUID/PGID chown + privilege drop, each env toggle, bad PUID, a blocked
  path, a symlinked user file); and the real app (built frontend, Python 3.11 not the image's 3.9)
  started via that entrypoint on the empty mounts - served the UI, listed 20 runners, and after a
  restart kept an edited `conf.json`/script while refreshing an edited platform file. **Still to do
  on a Docker host: `docker compose up -d --build` with empty host folders**, plus confirming
  `setpriv`/`cmp`/`find`/`mktemp` exist in `python:3.9-slim` (the Dockerfile now checks at build)
  and that `.dockerignore` really excludes what it should (reviewed, not exercised).

- **`copy_from`: pre-fill New Product/New Key/Description from the picked Entry** — direct user
  request: "if things are known upfront then should be pre-populated." A genuine Core (frontend)
  change, not Python/JSON like everything else in this section — `src/model/parameter_config.py`
  gained a plain, non-reactive `copy_from` attribute (read once, handed to the frontend as-is via
  `external_model.py`'s `parameter_to_external()`); `web-src/src/main-app/store/scriptSetup.js`'s
  `setParameterValue()` derives and sets any parameter that declares `copy_from: {parameter,
  segment, separator?, rest?}` targeting the one just changed (`deriveCopyFromValue()`).
  `secrets_manager.json`'s `new_product`/`new_key`/`description` now declare this against `entry`
  (segments 0/1/3). Required restructuring `secrets_store.py`'s `dropdown-entries` output to a
  clean 4-pipe-segment format (product | key | status | description) so description is a real,
  cleanly-extractable segment rather than folded into the status text.

  **Verified end-to-end in a real running instance, not just standalone/unit-tested** — the first
  time this session used that level of rigor rather than stopping at "the code compiled" or "a
  temp-store unit test passed": `npm install` + `npm run build` (with `NODE_OPTIONS=
  --openssl-legacy-provider`, needed for this Webpack 4 setup under Node 20's OpenSSL 3 - unrelated
  pre-existing issue, not caused by this change), confirmed the compiled output actually contains
  the new logic (grepped the built bundle, found it in `index.7ca74592.js`'s "index" chunk, not
  `admin.js` - the two are separate bundles), then ran the real Python/Tornado backend + built
  frontend together in a live instance (Playwright + system Chromium, both already documented as
  available for this exact purpose) against a scratch `/app/{conf,scripts,data}` (symlinked to the
  checkout). **This caught a real bug that reading the code missed**: the "clear if not enough
  segments" guard (`parts.length <= segment`) was wrong specifically for `segment: 0` - a value
  with zero occurrences of the separator still yields exactly one part, and `1 <= 0` is false, so
  New Product wasn't clearing on `+ CREATE NEW ENTRY`, it was showing the entire sentinel text.
  Fixed (`parts.length < 2 || parts.length <= segment`), rebuilt, re-verified live - picking a
  placeholder now correctly fills New Product/New Key/Description, switching to `+ CREATE NEW
  ENTRY` now correctly clears all three, and a full Set (real value, real Execute click) correctly
  wrote to `/app/data/secrets.json` and made the entry disappear from Secrets Viewer's Not Yet
  Configured list - all confirmed via screenshot, not assumed.

  **Also resolves the separate "missing-secret banner deep link" live-browser check** (previously
  its own In Progress item, now folded in here since it was verified in the same session): opened
  Send Notification with all its secrets unset, confirmed the red banners name the correct
  `product | KEY` entry, and confirmed clicking "Open Secrets Manager" genuinely navigates the
  whole app (URL bar changed to `#/Secrets%20Manager`), not just the `html_iframe` preload.

  `parameter_config.py`, `external_model.py`, `scriptSetup.js`, `secrets_store.py`,
  `secrets_manager.json` -> 1.8.0, `SCRIPTING.md` -> 1.10.0.

  **Still needs the real NAS deployment step**, separate from the verification above: this repo's
  own image needs rebuilding (`docker compose up -d --build`) to pick up the compiled frontend -
  a plain file copy (like every other change in this file) is NOT enough for a Core change. Not yet
  done/confirmed on the actual physical NAS, only in this equivalent local instance.
- **Needs a live check on the real NAS container**: does a bare `pip install X` actually fail
  with "externally-managed-environment" inside Script-Server's own image, or was that only ever
  seen in a different (dev sandbox) environment? Contradicts `install_package.py`'s own
  already-verified bare `pip install` - see the Done entry above for the full account. Resolve
  with `docker exec -it script-server pip install <some-not-yet-installed-package>` and see what
  actually happens, then update `CLAUDE.md`/`SCRIPTING.md` accordingly either way.
- **Needs a Docker rebuild + live-iPad verification**: the `textfield.vue`
  autocapitalize/autocorrect/spellcheck fix (see Done above, 2026-09-07 entry).
  Code is committed and pushed; nothing has been rebuilt or retested on the
  real NAS yet. Run `docker compose up -d --build`, then retype `EOHD` (or
  any short all-caps token) into a plain text field on the actual iPad and
  confirm it now posts unmangled.
- **Needs the same rebuild to actually appear**: the known-integration entries for `eod`, `fmp`,
  `fred`, `alphavantage`, `marketstack`, `finnhub`, `coinapi`, `tiingo`, now sourced from
  `conf/secrets_defaults.json` rather than a Python list - a plain file, picked up live on next
  read, no container restart strictly required for this one either, but confirm they show up in
  Secrets Manager's dropdown and Secrets Viewer's "Not Yet Configured" list once the file is
  actually on the NAS.
- **Needs a live-NAS check**: the per-secret Description field (Secrets Manager/Viewer) and the
  new Secret Ingredients Check runner - both verified standalone against a temp store and a
  controlled test (see Done above), neither exercised through the real UI yet. For Secret
  Ingredients Check specifically, worth running once against the real, current `scripts/` +
  `secrets.json` to see what it actually finds on this NAS - that first real run is the point of
  building it.
- **Needs a live-NAS check**: Secrets Manager's reworked New Product (`editable_list`) + New Key
  fields, replacing the old single "New Entry" text field entirely - `parse_entry()` logic
  verified standalone (see Done below), but not yet exercised through the real dropdown/preload
  banner on the NAS, and `editable_list`'s autocomplete-suggest-but-still-type-new behavior
  specifically hasn't been visually confirmed in a real browser. No rebuild needed (Python + JSON
  only, no `web-src/` touched) - just restart the container and try creating a new entry.
- **Needs a live-NAS check**: placeholder self-registration (see Done above). Confirm
  `/app/data/secrets_discovered.json` gets created and is writable by the Script-Server process,
  then open Send Notification with Pushover/Prowl unset (red banners, placeholders listed as
  `requested by a script` in Secrets Viewer) and delete one via Secrets Manager. Still open from the
  original spec: whether script-registered placeholders need
  a "promote to `conf/secrets_defaults.json`" action, or living in the discovered file is enough.
- **Cross-repo change needed, outside this session's access**: `ss_finance_management`'s
  `Portfolio Setup/Update Prices` script calls `get_secret('finance', 'EOD_API_KEY')` (the old
  grouped-category name, now removed from this store) - it needs updating to
  `get_secret('eod', 'API_KEY')` to match the Category-to-Product rework below. Flag this to
  whoever picks up that repo next; until it's updated, that script's EOD Historical Data fallback
  will silently find no secret (returns `None`, same as "never configured") rather than erroring
  loudly - worth a quick manual check there after the rename lands. With self-registration, its
  old call will now also leave a stray `finance.EOD_API_KEY` placeholder in Secrets Manager - a
  visible sign that repo still needs the update (delete it once it's done). While in there, pass a
  purpose and add the preload check, per CLAUDE.md's "Every script owns preparing for its own
  secret".

## Planned

0. **Form presentation (3.3.0, built 2026-12-14; awaiting the NAS check)**: *Core (frontend + backend)*. Summary line with
   More, a collapsible banner, real labels and hints, an (i) popover instead of the hover-only
   tooltip, sections with a folded Advanced, `visible_if` (hidden fields are not sent, not
   validated, and their dropdown scripts don't run, enforced server-side too), button-style short
   lists, a sticky Execute bar, and a Markdown guide (`scripts/help/<name>.md`) that slides over
   the form. Design and build plan in `FORM_PRESENTATION.md`; mockups on the "Script Server form
   redesign" canvas. Not started.

1. **Bake runtime-installed packages into the image permanently** — *Admin script + Dockerfile*.
   The install-at-runtime half is done (see Done above); this closes the loop so a package chosen
   via Install Package can also be added to `tools/Dockerfile` and rebuilt in, rather than staying
   ephemeral. Runner-Generator-shaped: read `installed_extras.json`, patch the Dockerfile's package
   list, prompt for a rebuild.

2. **Scheduling** — *Config/verification*. Already a built-in script-server feature
   (`src/scheduling/`, `SchedulePanel.vue`). 3.3.0 added Settings › Schedules (list in run
   order, edit, run now, pause, delete). Still to verify on the NAS: dynamic dropdowns
   re-resolving at scheduled run time, and documenting the workflow.

3. ~~**System-following theme**~~ — done in 3.3.0: Settings › Customisation › Mode ›
   Automatic (`@media (prefers-color-scheme: dark)` in the generated `theme.css`).

4. **Hook Secret Ingredients Check into Import from Gitea's apply step** — *Admin script edit*.
   Lower priority now than when this was written: the per-script preload pattern (see Done below
   - every script proactively checks its own required secret and shows a one-click "Add it" link)
   is now the primary mechanism for surfacing a missing secret, at the actual moment it matters,
   to the actual person about to run the script. This item is now purely a secondary safety net -
   catching a script that *didn't* implement its own preload check - not something closing a real
   gap on its own. Still worth doing eventually: run Secret Ingredients Check's scan as an extra
   step at the end of `import_from_gitea.py --apply` and append its findings to that run's output.

5. **Retire Script Server 2, then Lua 5.4 only** — *Docs + Dockerfile*. v3 (3.0.0) runs next to
   v2, so sibling repos write Lua that runs on 5.1 and 5.4. Once Lua Version Check is clean for
   every repo on v3 and v3 has replaced v2 on the NAS (the user's call): allow `lua5.4` lines and
   5.4-only code in SCRIPTING.md, then drop `lua5.1` and `LUA_DEFAULT` from the image. Then also
   lift the `pandas<3`, `pymupdf<2`, `pillow<12` pins (v3 moved to Python 3.12 in 3.2.0, and
   scripts no longer need to run on 3.9).

## Ideas / Backlog (need more design discussion before committing)

- **Shared read-only Paperless-ngx client (`scripts/shared/paperless_client.py`)** — *Platform
  file*. Reported 2026-12-16 (medium confidence): ss_document_file_management,
  ss_finance_management, ss_energy_management and ss_ollama_llm_experience each carry their own
  Paperless client reading `paperless | URL`/`TOKEN`. Candidate scope: connection from the Secrets
  Store, paged `get_all`, document text, metadata/checksum, thumbnail, `/documents/<id>/details`
  links, a short timeout for banners. Needs the four copies compared first; the user's call, and
  then each repo drops its own (a platform file name can't be reused, see CLAUDE.md).
  Not built in 3.7.0: this repo's session can't read those four repos, so the copies can't be
  compared from here. Next step: have each repo's session list what its client does (functions,
  endpoints, timeouts), then design the shared one here.
- **Encrypted-at-rest secrets store** — *Core-adjacent*. The plaintext categorized store (Secrets
  Manager/Viewer, see Done above) now covers the "manage multiple API keys via the Admin UI, no
  restart" need. What's still open is genuine encryption at rest: no existing vault to build on
  (`encryption_utils.py` is auth password-hashing only), and it would need real thought on key
  management and how it interacts with script-server's own auth model before writing code. Only
  worth doing if the plaintext-on-disk risk tier (same as a Docker environment block) stops being
  acceptable.
- **Form-first UI, terminal minimized** — *partly already possible* by designing runners around
  rich parameter forms (chained dropdowns, `server_file`, `html`/`html_iframe` output) rather than
  raw terminal text — Network Device Labelling/Network Scanner already lean this way. *Fully*
  hiding the terminal/log panel is a **Core change** to `web-src/` (e.g. `script-view.vue`).
- **Nested script groups (multi-level hierarchy)** — *Core change*. **Largely addressed in
  v2.0.0** by the separate `category` level (Category > Group > Script, see CLAUDE.md "Where a
  Script Shows Up"), which gives two levels without changing what `group` means. Arbitrary-depth
  groups below that are still the open part of this item. Original analysis: Confirmed in the actual code,
  not assumed: `"group"` on a runner is a single flat string, `ScriptListGroup.vue` renders
  `group.scripts` as a flat list with no recursion into child groups, and folder-based grouping
  (`group_by_folders`) collapses any nested subfolder path down to just the top-level folder name
  (`src/model/script_config.py`'s `read_short` walks up to the outermost segment only). So today
  there is genuinely one level of grouping, and the only way to cluster related scripts inside a
  group is naming them to sort adjacently (confirmed scripts sort alphabetically by name within a
  group - `web-src/src/main-app/store/scripts.js`). That's the workaround already in use: renaming
  Label Device / View Inventory to **Network Device Labelling** / **Network Device Inventory** so
  they sort next to **Network Scanner** instead of appearing unrelated. Real nested groups (e.g.
  Network > Scanner / Labelling / Inventory, collapsible per level) would need both a backend model
  change (group as a path, not a single string) and a frontend change (`ScriptListGroup.vue`
  recursing into child groups) - a genuine Core change, not a config tweak.

-----

## Notes on Core changes

The first real Core change has now shipped and been **verified on the real NAS instance**: a fix for
the log panel's Copy/Download buttons doing nothing on `html_iframe` output (found while testing
MOTD). Full write-up — root cause, exact files changed, and why — lives in `CLAUDE.md` under "Core
Changes (Fork Divergence from Upstream)", which is now the standing place to log any future edit to
script-server's own `src`/`web-src` source, so these don't get lost on a `git pull`/rebase from
upstream `bugy/script-server` and so it's clear a full image rebuild (not just a scripts/conf file
copy) is needed to pick them up.

That same MOTD testing surfaced and led to fixing a second, unrelated bug (an Admin script, not a
Core change): `motd.py` was resolving a relative `working_directory` against its own process cwd
instead of Script-Server's actual root, wrongly flagging real Gitea-imported scripts as missing.
Also verified fixed on the real NAS instance.

The "Core change" backlog items above (nested groups, hide-terminal, auto-hide sidebar) are the
next candidates. Since Playwright + Chromium are already baked into the Docker image (and available
in the dev sandbox), frontend changes can actually be visually verified with screenshots before
shipping, rather than shipped untested — worth doing before touching `web-src/` for real.
