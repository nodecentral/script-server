# Form Demo: Rules

## Rules

A field with `visible_if` is shown only when its rule matches the fields **above** it. Each field's hint on this form shows its own rule.

| Rule | Shown when |
|---|---|
| `{"colour": "blue"}` | Colour is Blue |
| `{"colour": ["red", "green"]}` | Colour is Red or Green |
| `{"colour": {"not": "red"}}` | Colour isn't Red (empty counts as not Red) |
| `{"note": {"empty": false}}` | Note is filled in |
| `{"colour": "blue", "shade": "dark"}` | both match |
| `{"any": [{...}, {...}]}` | either matches |

Rules use the values the script receives (`red`), not the labels on the buttons (`Red`).

A tick box counts as `true` or `false`. In a multiselect, the rule matches if any ticked value matches.

## Hidden fields

- A hidden field **isn't sent**: no `PARAM_...` variable and no `--flag`. The script prints `not sent (hidden)` for each one.
- A hidden field that is **required** doesn't stop Execute.
- A hidden field counts as empty for the rules below it, so **Dark blue extra** disappears as soon as Colour isn't Blue, even if Shade was Dark.

## Dropdown scripts

**File** lists the folder picked in **Folder**, using a script. While File is hidden, changing Folder doesn't run that script. It runs once File is shown again (Colour: Green).

## Writing your own

See *Presenting the form* in `SCRIPTING.md`. Runners using these fields still load on an older Script Server: it ignores the new fields and shows every field.
