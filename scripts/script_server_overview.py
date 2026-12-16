#!/usr/bin/env python3
# Name: script_server_overview.py
# Version: 1.1.2
# Description: Script Server Overview - the first entry of the Script Server category. What is
#              set up and what isn't (one tile per area, each step Done / Next / Needs
#              attention / Not possible yet / Later, every gap linked to what fixes it), what to
#              do next, what the run history says, and a short help tab. Read-only and quick,
#              so the runner uses this same script as its preload: the page is there as soon
#              as it opens, and Execute only refreshes it. The guide (Guide button) is
#              scripts/help/script_server_overview.md.
#
# Standalone: python3 script_server_overview.py > overview.html

import html
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
import script_server_status as status  # noqa: E402

DEBUG = os.environ.get('DEBUG', 'false').lower() == 'true'

STATE_CLASS = {
    status.DONE: 'done', status.NEXT: 'next', status.ATTENTION: 'attention',
    status.NOT_YET: 'notyet', status.LATER: 'later',
}

# The category's groups in sidebar order, what each is for, and its runners. Kept here so the
# Help tab and the guide say the same thing (the guide is the longer version).
GROUPS = [
    ('Overview', 'This page: what is set up, what to do next.', ['Script Server Overview']),
    ('Demo', 'Small examples of what a script can show. They change nothing.',
     ['Hello World', 'Progress Demo', 'Terminal Colors', 'Confirm Gate (template)', 'Download Image',
      'File Info', 'Disk Usage Chart']),
    ('Form Demos', 'The form features (fields that appear as you answer, buttons, the guide). '
                   'They change nothing and print what they received.',
     ['Form Demo: Backup', 'Form Demo: Field Types', 'Form Demo: Rules']),
    ('Tools · Dependencies', 'What is installed for scripts to use.', ['View Capabilities']),
    ('Tools · Notifications', 'Alerts to your phone, and emailed reports.', ['Send Notification', 'Send Email']),
    ('Tools · Scripts', 'The runners themselves: their files and their Lua.', ['MOTD', 'Lua Version Check']),
    ('Tools · Secrets', 'The keys and addresses scripts use.',
     ['Secrets Viewer', 'Secret Ingredients Check', 'Test a Secret']),
    ('Tools · Storage', 'The NAS folders, free space and backups.', ['Disk Usage', 'Find Duplicates', 'Backup', 'Restore a Backup']),
    ('Tools · Services', 'The services scripts talk to: do they answer, certificates, the public IP.',
     ['Service Health']),
]

WHEN = [
    ('A script says a secret is missing', 'Settings › Secrets Manager: tap the key under Needs a value, type the value',
     status.settings_link('Secrets Manager')),
    ('A service rejects a key', 'Test a Secret', status.runner_link('Test a Secret')),
    ('New scripts were pushed to Gitea', 'Settings › Import from Gitea (or the cloud button on the script)',
     status.settings_link('Import from Gitea')),
    ('Before changing anything big', 'Backup', status.runner_link('Backup')),
    ('The disk is filling up', 'Disk Usage (20 biggest folders), then Find Duplicates',
     status.runner_link('Disk Usage')),
    ('A script can\'t reach a service', 'Service Health', status.runner_link('Service Health')),
    ('Something got lost or broken by a change', 'Restore a Backup', status.runner_link('Restore a Backup')),
    ('A script fails with "not found" or "permission denied"', 'MOTD, then Disk Usage',
     status.runner_link('MOTD')),
    ('A script needs a program or package', 'View Capabilities, then Settings › Install Package',
     status.runner_link('View Capabilities')),
    ('Something should run on its own', 'Schedule it from its page; change it in Settings › Schedules',
     status.admin_link('schedules')),
    ('A scheduled run should tell you when it fails', 'Settings › Schedules: "If a run fails"',
     status.admin_link('schedules')),
    ('Someone else should see a script\'s result', 'Send Email: a script\'s last output', status.runner_link('Send Email')),
]

GLOSSARY = [
    ('Runner', 'The settings file (conf/runners/name.json) that puts a script in the sidebar with its form.'),
    ('Category, group', 'The two levels of the sidebar: Script Server › Tools · Secrets.'),
    ('Banner', 'What shows under a script\'s Execute button as soon as it opens (its preload). Here, often the result itself.'),
    ('Guide', 'The Guide button at the top of a script: a longer explanation, in tabs.'),
    ('Secret', 'A key, token or address kept in the Secrets Store, never in a script.'),
    ('Placeholder', 'A secret a script asked for that has no value yet ("not set yet").'),
    ('Platform file', 'A shared file this image keeps up to date on every start, such as notify_send.py.'),
    ('Settings tab', 'A runner on the Settings page (the cog) instead of the sidebar: admins only.'),
]


def log_debug(message):
    if DEBUG:
        print(f'<!-- DEBUG {datetime.now():%Y-%m-%d %H:%M:%S} {html.escape(message)} -->', flush=True)


def e(text):
    return html.escape(str(text))


def link(href, text):
    return f'<a href="{e(href)}" target="_top">{e(text)}</a>'


def chip(state):
    return f'<span class="chip {STATE_CLASS[state]}">{e(state)}</span>'


def render_step(step, tile_name=None):
    where = f'<span class="where">{e(tile_name)}</span> ' if tile_name else ''
    detail = f'<div class="detail">{e(step.detail)}</div>' if step.detail else ''
    action = f'<div class="action">{link(step.link, step.link_text or "Open")} ›</div>' if step.link else ''
    return (f'<li class="step">{chip(step.state)}<div class="body">'
            f'<div class="title">{where}{e(step.title)}</div>{detail}{action}</div></li>')


def render_status(tiles, actions):
    if actions:
        items = ''.join(render_step(step, tile.name) for tile, step in actions)
        todo = f'<section class="todo"><h2>Next actions</h2><ol class="steps">{items}</ol></section>'
    else:
        todo = '<section class="todo all-done"><h2>Nothing to do</h2><p>Everything is set up.</p></section>'

    cards = []
    for tile in tiles:
        group = (f'<div class="group">Its tools are in the group {e(tile.group)}</div>' if tile.group
                 else '<div class="group">Changed on the Settings page (the cog)</div>')
        steps = ''.join(render_step(step) for step in tile.steps)
        cards.append(f'<article class="tile {STATE_CLASS[tile.state]}"><header><h3>{e(tile.name)}</h3>'
                     f'{chip(tile.state)}</header><p class="purpose">{e(tile.purpose)}</p>'
                     f'<ul class="steps">{steps}</ul>{group}</article>')
    return todo + '<section class="tiles">' + ''.join(cards) + '</section>'


def render_data(facts, now):
    runs = facts['runs']
    total = sum(r[0] for r in runs.values())
    failed = sum(r[1] for r in runs.values())
    parts = ['<section class="figures">',
             figure(total, f'runs in the last {status.HISTORY_DAYS} days'),
             figure(failed, 'of them failed', 'attention' if failed else ''),
             figure(len(runs), 'different scripts run'),
             figure(facts['schedules'], 'schedules'),
             figure(facts['secrets_set'], 'secrets set'),
             figure(facts['secrets_waiting'], 'secrets not set yet'),
             '</section>']

    if runs:
        rows = sorted(runs.items(), key=lambda kv: (-kv[1][0], kv[0].lower()))
        body = ''.join(
            f'<tr><td>{link(status.runner_link(name), name)}</td><td class="num">{r[0]}</td>'
            f'<td class="num{" bad" if r[1] else ""}">{r[1]}</td><td>{e(status.age_text(r[2], now))}</td></tr>'
            for name, r in rows[:12])
        parts.append(f'<h2>Most used</h2><table><thead><tr><th>Script</th><th class="num">Runs</th>'
                     f'<th class="num">Failed</th><th>Last run</th></tr></thead><tbody>{body}</tbody></table>')
        failing = [(n, r) for n, r in rows if r[1] and r[1] == r[0]]
        if failing:
            names = ', '.join(link(status.runner_link(n), n) for n, _ in failing[:6])
            parts.append(f'<p class="note attention-text">Failed every time it ran: {names}. '
                         f'Open it and look at the History tab for the error.</p>')
    else:
        parts.append(f'<p class="note">No runs in the last {status.HISTORY_DAYS} days.</p>')

    biggest = max((n for _, n in facts['by_category']), default=1)
    bars = ''.join(
        f'<tr><td>{e(name)}</td><td class="bar"><span style="width:{max(4, round(100 * n / biggest))}%"></span></td>'
        f'<td class="num">{n}</td></tr>' for name, n in facts['by_category'])
    parts.append(f'<h2>Scripts per category</h2><table class="bars"><tbody>{bars}</tbody></table>'
                 f'<p class="note">Plus {status.plural(facts["settings_tabs"], "Settings tab")}.</p>')

    backup = facts['backup']
    if backup:
        parts.append(f'<p class="note">Newest backup: {e(backup["file"])}, {e(status.size_text(backup["size"]))}, '
                     f'{e(status.age_text(backup["time"], now))} ({status.plural(backup["count"], "backup")} kept '
                     f'in /app/data/backups).</p>')
    return ''.join(parts)


def figure(value, label, cls=''):
    return f'<div class="figure {cls}"><b>{e(value)}</b><span>{e(label)}</span></div>'


def render_help():
    groups = ''.join(
        f'<tr><td><b>{e(name)}</b></td><td>{e(purpose)}<div class="runners">'
        f'{", ".join(link(status.runner_link(r), r) for r in runners)}</div></td></tr>'
        for name, purpose, runners in GROUPS)
    when = ''.join(f'<tr><td>{e(situation)}</td><td>{link(href, what)}</td></tr>' for situation, what, href in WHEN)
    glossary = ''.join(f'<dt>{e(term)}</dt><dd>{e(text)}</dd>' for term, text in GLOSSARY)
    return (
        '<p class="note">For the full picture, with a diagram, press <b>Guide</b> at the top of this page.</p>'
        f'<h2>The groups</h2><table><tbody>{groups}</tbody></table>'
        '<p class="note">On the Settings page (the cog, admins only): Import from Gitea, Install Package, '
        'Secrets Manager, Schedules and Customisation.</p>'
        f'<h2>What to run when</h2><table><tbody>{when}</tbody></table>'
        f'<h2>Glossary</h2><dl>{glossary}</dl>')


def style(primary, dark, light, mode):
    dark_block = '''
      body { background: #1e1e1e; color: #e6e6e6; }
        .tile, .todo, table, .figure { background: #2a2a2a; border-color: #3a3a3a; }
      .purpose, .detail, .note, .group, th, .figure span, dd { color: #b0b0b0; }
      td, th { border-color: #3a3a3a; }
      .tabs button { color: #ccc; }
      a { color: #9fa8ff; }
    '''
    if mode == 'dark':
        dark_css = dark_block
    elif mode == 'auto':
        dark_css = '@media (prefers-color-scheme: dark) {' + dark_block + '}'
    else:
        dark_css = ''
    return f'''<style>
  :root {{ --primary: {primary}; --primary-dark: {dark}; --primary-light: {light}; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 12px; font: 15px/1.45 Roboto, "Helvetica Neue", Arial, sans-serif;
         color: rgba(0,0,0,.87); background: #fafafa; }}
  a {{ color: var(--primary-dark); }}
  .headline {{ font-size: 1.05rem; margin: 0 0 10px; }}
  .headline b {{ color: var(--primary-dark); }}
  .tabs {{ display: flex; gap: 4px; border-bottom: 2px solid var(--primary-light); margin-bottom: 12px;
          overflow-x: auto; }}
  .tabs button {{ font: inherit; border: 0; background: none; padding: 10px 14px; cursor: pointer;
                 color: #555; border-bottom: 3px solid transparent; margin-bottom: -2px; white-space: nowrap; }}
  .tabs button.active {{ color: var(--primary); border-bottom-color: var(--primary); font-weight: 500; }}
  .panel {{ display: none; }} .panel.active {{ display: block; }}
  h2 {{ font-size: 1rem; margin: 18px 0 8px; }}
  .todo {{ background: #fff; border: 1px solid #e0e0e0; border-left: 4px solid var(--primary);
          border-radius: 6px; padding: 4px 14px 8px; margin-bottom: 14px; }}
  .todo h2 {{ margin-top: 8px; }}
  .tiles {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 12px; }}
  .tile {{ background: #fff; border: 1px solid #e0e0e0; border-radius: 6px; padding: 10px 14px;
          border-top: 4px solid #43a047; }}
  .tile.next {{ border-top-color: var(--primary); }}
  .tile.attention {{ border-top-color: #e53935; }}
  .tile.notyet {{ border-top-color: #9e9e9e; }}
  .tile header {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .tile h3 {{ margin: 0; font-size: 1rem; }}
  .purpose, .group {{ color: #666; font-size: .85rem; margin: 4px 0 6px; }}
  .group {{ border-top: 1px solid #eee; padding-top: 6px; margin-bottom: 0; }}
  ul.steps, ol.steps {{ list-style: none; margin: 0; padding: 0; }}
  .step {{ display: flex; gap: 8px; padding: 6px 0; align-items: flex-start; }}
  .step + .step {{ border-top: 1px dashed #eee; }}
  .step .body {{ flex: 1; min-width: 0; }}
  .title {{ font-weight: 500; }}
  .where {{ color: #777; font-weight: 400; }}
  .detail {{ color: #666; font-size: .85rem; }}
  .action {{ font-size: .9rem; margin-top: 2px; }}
  .chip {{ flex: none; font-size: .72rem; font-weight: 500; border-radius: 10px; padding: 2px 8px;
          white-space: nowrap; margin-top: 2px; }}
  .chip.done {{ background: #e8f5e9; color: #2e7d32; }}
  .chip.next {{ background: var(--primary-light); color: var(--primary-dark); }}
  .chip.attention {{ background: #ffebee; color: #c62828; }}
  .chip.notyet {{ background: #eeeeee; color: #616161; }}
  .chip.later {{ background: #f5f5f5; color: #757575; }}
  .figures {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 8px; }}
  .figure {{ background: #fff; border: 1px solid #e0e0e0; border-radius: 6px; padding: 10px; }}
  .figure b {{ display: block; font-size: 1.5rem; color: var(--primary-dark); }}
  .figure.attention b {{ color: #c62828; }}
  .figure span {{ color: #666; font-size: .85rem; }}
  table {{ border-collapse: collapse; width: 100%; background: #fff; border: 1px solid #e0e0e0; }}
  th, td {{ text-align: left; padding: 7px 10px; border-bottom: 1px solid #eee; vertical-align: top; }}
  th {{ font-size: .75rem; text-transform: uppercase; color: #777; }}
  .num {{ text-align: right; }} .bad {{ color: #c62828; font-weight: 500; }}
  .bars td.bar {{ width: 60%; }} .bars .bar span {{ display: block; height: 10px; border-radius: 5px;
                                                     background: var(--primary); }}
  .runners {{ font-size: .85rem; margin-top: 2px; }}
  .note {{ color: #666; font-size: .9rem; }} .attention-text {{ color: #c62828; }}
  dt {{ font-weight: 500; margin-top: 8px; }} dd {{ margin: 0; color: #555; }}
  {dark_css}
</style>'''


SCRIPT = '''<script>
  (function () {
    var buttons = document.querySelectorAll('.tabs button');
    function show(name) {
      buttons.forEach(function (b) { b.classList.toggle('active', b.dataset.tab === name); });
      document.querySelectorAll('.panel').forEach(function (p) { p.classList.toggle('active', p.id === name); });
      try { sessionStorage.setItem('scriptServerOverviewTab', name); } catch (e) {}
    }
    buttons.forEach(function (b) { b.addEventListener('click', function () { show(b.dataset.tab); }); });
    var saved = null;
    try { saved = sessionStorage.getItem('scriptServerOverviewTab'); } catch (e) {}
    if (saved && document.getElementById(saved)) { show(saved); }
  })();
</script>'''


def main():
    now = datetime.now(timezone.utc)
    try:
        tiles = status.collect(now)
        actions = status.next_actions(tiles)
        facts = status.facts(now)
    except Exception as error:  # the page must still say something useful
        print(f'<p style="color:#c62828;font-family:sans-serif">The overview couldn\'t be worked out: '
              f'{e(type(error).__name__)}: {e(error)}</p>', flush=True)
        return 0
    log_debug(f'{len(tiles)} tiles, {len(actions)} actions')

    attention = sum(1 for _, step in actions if step.state == status.ATTENTION)
    todo = len(actions) - attention
    summary = []
    if attention:
        summary.append(f'<b>{attention} need{"s" if attention == 1 else ""} attention</b>')
    if todo:
        summary.append(f'<b>{todo} to do</b>')
    if not summary:
        summary.append('<b>all set up</b>')
    runs = sum(r[0] for r in facts['runs'].values())
    summary.append(f'{runs} runs in the last {status.HISTORY_DAYS} days')

    primary, dark, light, mode = status.page_colours()
    print('<!DOCTYPE html><html><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width, initial-scale=1">'
          + style(primary, dark, light, mode) + '</head><body>'
          f'<p class="headline">Script Server {e(facts["version"])} · {" · ".join(summary)}</p>'
          '<nav class="tabs">'
          '<button data-tab="status" class="active">Status</button>'
          '<button data-tab="data">What the data tells us</button>'
          '<button data-tab="help">Help</button></nav>'
          f'<div class="panel active" id="status">{render_status(tiles, actions)}</div>'
          f'<div class="panel" id="data">{render_data(facts, now)}</div>'
          f'<div class="panel" id="help">{render_help()}</div>'
          + SCRIPT + '</body></html>', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
