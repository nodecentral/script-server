# Form Presentation: design proposal (next version)

Status: **built in 3.3.0** (2026-12-14). What was built, file by file, is CLAUDE.md's Core
Changes entry for 3.3.0; the rules for runner authors are SCRIPTING.md's "Presenting the form".
This file is kept as the design record. Where it differs from the build: the evaluator is
`visibility.evaluate()`, not `is_visible()`, and only dropdown scripts that use `${...}` wait
while their field is hidden (one with no `${...}` still runs when the form loads), and a folded
banner shows its first line of text (a `<summary>` isn't looked for). Mockups are on the
"Script Server form redesign" design canvas: Today, Proposed
(interactive) and Proposed runner fields.

## The problems

Checked against the 3.2.1 source, using Secrets Manager as the worst case:

1. **The description takes the screen.** `script-view.vue` renders all of
   `description` as Markdown above everything else. Then comes the preload
   banner, which is always fully expanded. On an iPad, Execute is below the
   fold before you've filled in anything.
2. **Every field always shows.** There's no conditional visibility, so a
   field another choice makes irrelevant still looks like a required next
   step. This was the root of rounds 1–5 of Secrets Manager's "Real
   confusion" in CLAUDE.md, and the reason for SCRIPTING.md's
   `N/A (not used for this action)` sentinel workaround.
3. **Labels are variable names, and help is hover-only.** The label is the
   parameter's `name` (so `new_product`, `DEBUG`). Its `description` is
   only a `title=` tooltip (`textfield.vue` line 2), which an iPad never
   shows. That's the only device this install is used from.
4. **There's nowhere for real instructions.** Anything longer than a
   sentence goes into `description`, which makes problem 1 worse.

## The proposal

Every new field is optional, and the existing ones keep their behaviour.
Script Server ignores fields it doesn't know (see `_version`), so a runner
that uses these still works on an older install. There every field shows,
as today. That's why the existing rule stays: **a script ignores fields
its chosen action doesn't use.**

### Runner level

| Field | Effect |
|---|---|
| `summary` | The one line under the title. If it's missing, the first sentence of `description` is used. The full `description` sits behind **More**. |
| `help` | Path to a Markdown guide, relative to `scripts/`: `help/<name>.md`, with pictures in `help/<name>/`. Shown as a **Guide** button in the header that slides a panel over the form. `##` headings become tabs. |
| `preload_script.collapsed` | The banner shows one status line (its first line, or a `<summary>`) until tapped. |
| `sections` | `[{id, title, collapsed}]`. Gives titled groups of fields. A collapsed **Advanced** section is where DEBUG goes. |

### Parameter level

| Field | Effect |
|---|---|
| `label` | The caption shown. Defaults to `name`, so `PARAM_<NAME>` and `${name}` substitution are unchanged. |
| `hint` | A short line under the field, always visible. |
| `description` | Opens in an **(i)** popover on tap, the main way on iPad/tablet, which is the focus. The hover tooltip stays too, for desktop and other platforms. |
| `placeholder` | Grey example text inside an empty box. |
| `help_anchor` | The guide section the (i) popover's "Open in guide" goes to. |
| `section` | The `sections` id the field belongs to. |
| `visible_if` | A declarative rule (below). If it's false, the field is hidden. |
| `ui.style: "buttons"` | A short `list` drawn as a segmented button row instead of a dropdown. |

Required fields get a `*`.

### `visible_if`: a rule, not code

```json
"visible_if": {"action": "set"}                    // equals
"visible_if": {"action": ["set", "rotate"]}        // any of
"visible_if": {"entry": {"not": "+ CREATE NEW ENTRY"}}
"visible_if": {"note": {"empty": false}}
"visible_if": {"action": "set", "mode": "manual"}  // all keys must match
"visible_if": {"any": [{"a": "x"}, {"b": "y"}]}    // either
```

- Keys are parameter `name`s, compared with the value as a string. A
  multiselect matches if any picked value matches.
- A field may only depend on fields that come before it. That rules out
  cycles, and the rules can be evaluated top to bottom in one pass.
- There's no JavaScript expression language, so that **the server can
  evaluate exactly the same rule** (one small evaluator in Python and one
  in JS, with shared test cases in a JSON fixture).

### The form grows as you choose (progressive disclosure)

The user's decision: a form starts with only the fields known to be needed
first, and grows from there as choices need more. One set of choices may
need many fields, another only a few. In practice:

- **Visibility cascades.** A field whose controlling field is itself hidden
  is hidden too, because a hidden field counts as empty. So a chain
  (Action → Mode → Target folder) opens one level at a time.
- **A controlling field starts empty** (no `default`, or a "Choose…"
  first option), so its dependents start hidden. With a default, they
  show from the start. That's the runner author's choice for each field.
- **Fields appear in place, below what caused them**, and nothing above
  them moves. The new field is scrolled into view and briefly
  highlighted, so on an iPad it's clear what just appeared.
- **The sticky bar says what's next** ("Next: choose an Action",
  "Fill in Value, then Execute"). Execute stays disabled until every
  visible required field is filled.
- **Values are kept in the browser while hidden.** Switching back fills
  them in again, but a hidden value is never sent.
- Because the cascade depends on the order of the fields, `visible_if` may
  only refer to fields above. Load fails with a clear error otherwise.

### On Execute, the form folds and the output takes over

Today (3.2.1) the form stays fully open, and the output appears below
Execute, where the banner was. On a long form you have to scroll to find it.
Proposed:

- **Execute folds the form** into one "Ran with" line: a chip for each
  value that was sent (secure values show as `••••`, hidden fields aren't
  listed). The summary line, description and banner fold too. The output
  panel gets the freed height and scrolls into view.
- **Tap the line (or Edit the form)** to open the form again with the same
  values. The output stays below it.
- **While it runs**, the sticky bar has Stop. The `your input >>` box
  stays with the output, which is where your attention is.
- **When it finishes**, the form stays folded, and the bar offers
  **Run again** (same values) and **Edit**. A validation error never folds
  the form: it stays open with the faulty field marked.
- Switching between execution tabs keeps each tab's state: folded for a
  run, open for a new form.
- `script-view.vue` already measures the space the form takes
  (`scriptConfigComponentsHeight`) to size the log panel. Folding shrinks
  that, so the log grows without new layout code.

### What "hidden" means for a run

This is the part that needs to be right on the server, not just in the UI:

- **The value isn't sent:** no `PARAM_X` and no `--x`, as for a field
  that was never touched. A script sees "absent", not "blank". SCRIPTING.md
  already explains the difference.
- **It isn't validated**, so a hidden `required` field never blocks Execute.
  A stale pick in a hidden dropdown doesn't cause a "should be in [...]"
  error either.
- **Its values and default scripts don't run** on Execute. This also helps
  the slow-dropdown problem (2.8.0).
- **The server evaluates the rules again** on Execute, on Add Schedule and
  when a schedule fires (`ConfigModel.set_all_param_values`). A crafted
  request can't send a hidden field, and schedules behave the same as the
  form.
- Parameter History and "use these parameters" restore values first and
  then evaluate visibility, so hidden fields stay hidden.

### The guide (help file)

- `scripts/help/<name>.md`, same base name as the script and runner. The
  Matched Pair becomes a matched set: a guide is optional, but if there is
  one, it ships and is versioned with the pair.
- It's served by a new `GET /scripts/<name>/help` (Markdown) and
  `.../help/<file>` (pictures). Both are restricted to `scripts/help/<name>/`,
  with the same access check as the script (`_can_access_script`).
  It's rendered with the `marked` + `DOMPurify` already used for the
  changelog.
- Import from Gitea copies `scripts/help/` like `scripts/preload/`.
  Name collisions follow the existing flat-namespace rules.
- The panel slides over the form from the right, and over the full screen
  on a phone. It never moves the form, and Esc or a tap outside closes it.

## Compatibility: what happens to existing runners

**No runner needs redoing.** Every new field is optional. A runner that
uses none of them loads, validates and runs exactly as today, with the
same arguments and `PARAM_` variables. What changes for every runner is
only how the page looks:

| Change | Affects | Safeguard |
|---|---|---|
| Long description folds | every runner | Fold only past ~3 lines (CSS line clamp plus More), never cut at a "first sentence". Markdown lists, links and warnings mid-text would make an automatic sentence cut unreliable. `summary` is the opt-in for a hand-written line. |
| (i) popover next to fields with a `description` | every runner | Hover tooltip kept (decision 1). |
| Form folds on Execute | every runner | Tap to reopen; a validation error never folds. Opt out with `"fold_on_execute": false` if a runner needs the form left open. |
| Execute bar sticks to the bottom | every runner | Same buttons. |
| Banner folds | only `collapsed: true` | Default stays expanded. |

### Things that would bite if overlooked

1. **The admin config editor drops unknown `ui` keys.**
   `ParameterConfigForm.vue`'s `updateUiFields()` rebuilds `ui` from
   scratch (only `width_weight` and `separator_before`). Saving a runner in
   the admin editor would silently delete `ui.style: "buttons"`. Fix: merge
   into the existing `ui` object, and give the editor fields for the new
   keys. Check the same for every other new key before release.
2. **Hidden means absent, not default.** Today a field with a default
   always sends it. With `visible_if`, a hidden field sends nothing, so a
   script that reads `os.environ['PARAM_X']` (no fallback) or relies on
   argparse `required=True` breaks the first time the field is hidden.
   Opt-in only, but SCRIPTING.md must say: every field with a `visible_if`
   is read with a fallback.
3. **Older servers show every field, including required ones.** v2 and
   3.2.x ignore `visible_if` but still enforce `required`. A hidden-by-rule
   required field would then block every run there. Until every install is
   on 3.3+, sibling repos should either not combine `required` with
   `visible_if` (the script checks it instead), or keep a sentinel default.
   Import from Gitea can warn when a runner uses fields newer than the
   server (a runner `"_min_server": "3.3.0"`, or a check of known keys).
4. **Stored parameter sets.** Schedules, Parameter History, the Gitea
   one-tap update's `update_parameters` and API/curl calls may carry values
   for fields that are now hidden. The server must **drop** them silently
   (and log it), not reject the run. Otherwise updating a runner breaks an
   existing schedule.
5. **What a rule can look at.** A `secure` field can't control
   visibility (the value can't be compared, the same reason it can't go in a
   `values.script`). Load refuses it. `no_value` flags compare as
   `true`/`false`; multiselects match if any pick matches.
6. **Knock-on rules.** A `${x}` in a values script, `copy_from` or a
   template default, where `x` is hidden, sees it as empty. That's the
   existing "returns `[]` while a referenced field is empty" behaviour, so
   nothing new, but it needs a test.
7. **`include` files.** "Only refer to fields above" has to hold across
   included parameter files too; check the merged order, not each file.
8. **Accessibility.** A field that appears is announced (`aria-live`) and
   doesn't steal focus; the Guide panel traps focus and closes on Esc.
9. **Upstream sync.** These are the parts of the UI upstream changes most
   (`script-parameters-view.vue`, the inputs, `script-view.vue`). Keep the
   new behaviour in new components (`FieldLabel`, `HelpPanel`,
   `utils/visibility.js`) and keep edits to upstream files small, so the
   next patch sync applies.
10. **Docs for sibling repos.** SCRIPTING.md gets "Presenting the form"
    (minor version bump), CLAUDE.md a Core Changes entry, and the
    `N/A (not used for this action)` sentinel becomes "for pre-3.3 servers
    only".

### Testing on the demo runners

The demo runners have short descriptions and 0–2 plain fields, so as
they are they test **"nothing changed"**:
- Hello World, Progress Demo, Download Image and File Info (required
  `server_file`) must run with identical `PARAM_` and args before and
  after. That's a byte-for-byte comparison of the environment and argv,
  with an automated test for each.
- Terminal Colors, Confirm Gate and Disk Usage Chart have no fields:
  check the fold-on-Execute and the stdin input box (Confirm Gate's
  prompt) with an empty form.

They don't exercise the new features, so add one runner:
- **Form Demo** (Script Server › Demo, new): the Backup example from the
  canvas as a real runner. Its script only prints what it received
  (`PARAM_` and argv) and changes nothing. It uses every new field:
  `summary`, `help` with a picture, sections, `visible_if` chains, buttons,
  a hidden required field and a secure field. It's the test bed and the
  example SCRIPTING.md points to.
- Then Hello World gets `label`/`hint` only, to show the smallest opt-in,
  and Secrets Manager is the first real conversion.

## How it would be built

**Backend (Python)**
- `src/model/parameter_config.py`: read `label`, `hint`, `placeholder`,
  `help_anchor`, `section`, `visible_if` (validated at load: unknown keys and
  forward or self references raise `ParameterLoadException` naming the
  parameter) and `ui.style`. Pass them through `parameter_to_external()`.
- `src/model/visibility.py` (new): `is_visible(rule, values)`.
- `src/model/script_config.py`: `summary`, `help`, `sections`,
  `preload_script.collapsed`. In `set_all_param_values`, drop the values of
  hidden parameters before validation and before dependent values scripts
  run. `build_command_args` and `_build_env_variables` already skip `None`.
- `src/web/server.py`: the help endpoints.
- Tests: an evaluator test (shared JSON fixture), a load-error test, a test
  that a hidden required field doesn't block, and a test that a hidden field
  is absent from env and args.

**Frontend (Vue)**
- `web-src/src/main-app/utils/visibility.js` (new, same fixture).
- `scriptSetup.js`: a `visibleParameters` getter. `parametersToFormData`
  sends only visible parameters.
- `script-parameters-view.vue`: render by section, skip hidden fields,
  and reflow the grid.
- A `FieldLabel.vue` (new) wrapping every input type: label, `*`, (i)
  popover and hint. `textfield.vue`, `combobox.vue` and the others take a
  `placeholder` and drop the `title=` tooltip.
- `ButtonGroup.vue` (new) for `ui.style: "buttons"`.
- `script-view.vue`: the summary and More, a collapsible banner, and a
  sticky Execute bar (with "N fields hidden").
- `HelpPanel.vue` (new) and a Guide button in `ScriptHeader.vue`.
- `ScriptConfigForm.vue` (admin editor): Label, Hint and Section inputs.
  `visible_if` is edited as JSON at first.

**Docs:** SCRIPTING.md gets a "Presenting the form" section, and the
`N/A (not used for this action)` sentinel pattern is replaced with
`visible_if`. CLAUDE.md gets a Core Changes entry.

**Rollout:** Secrets Manager first (it's the case that motivated all
this), then Import from Gitea, then the sibling repos as they release.

## Version

**3.3.0** (minor) is recommended. Everything is additive and opt-in, and
v3 can be updated in place. A 4.0.0 run side by side, like v2 and v3,
only makes sense if the label and description change (the tooltip moving
to (i)) is judged a visible break. It isn't for a script.

## Decisions (2026-12-14, the user's)

1. **Tooltip kept.** `description` shows on hover (desktop and other
   platforms) *and* in the (i) popover. iPad/tablet is the main target.
2. **Guides are Markdown only**, with pictures. A guide doesn't run
   anything.
3. **The form grows as you choose.** It starts with the fields needed
   first; see "The form grows as you choose" above.
4. **Execute folds the form** so the output has the focus; see "On
   Execute, the form folds" above.
