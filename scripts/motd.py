#!/usr/bin/env python3
# Name: motd.py
# Version: 3.0.0
# Description: MOTD - the container's vital signs (uptime, load, memory, disk, folders) and a
#              check of every runner under conf/runners: does its script, banner (preload)
#              script and guide exist? Grouped as in the sidebar, groups with a problem open.
#              Read-only and quick, so the runner uses this same script as its banner: the
#              result is there as soon as the page opens (3.0.0; before, the banner was a
#              separate scripts/preload/motd.py with the stats only).
#
# Standalone: python3 motd.py > motd.html

import html
import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
import script_server_status as status  # noqa: E402


def e(text):
    return html.escape(str(text))


def uptime():
    try:
        with open('/proc/uptime') as f:
            seconds = int(float(f.read().split()[0]))
    except (OSError, ValueError):
        return 'unknown'
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    return (f'{days}d ' if days else '') + (f'{hours}h ' if hours or days else '') + f'{seconds // 60}m'


def load_average():
    try:
        return ', '.join(f'{x:.2f}' for x in os.getloadavg())
    except OSError:
        return 'unknown'


def memory():
    try:
        info = {}
        with open('/proc/meminfo') as f:
            for line in f:
                key, _, rest = line.partition(':')
                info[key] = int(rest.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        return 'unknown'
    total, available = info.get('MemTotal', 0), info.get('MemAvailable', 0)
    used = max(total - available, 0)
    return f'{status.size_text(used)} of {status.size_text(total)} ({used / total * 100:.0f}%)' if total else 'unknown'


def disk():
    try:
        usage = os.statvfs(status.app_path('data'))
    except OSError:
        return 'unknown', None
    total, free = usage.f_frsize * usage.f_blocks, usage.f_frsize * usage.f_bavail
    return f'{status.size_text(free)} free of {status.size_text(total)}', total and free / total


def file_cell(label, exists):
    if exists is None:
        return f'<span class="mono na">{e(label)}</span>'
    if exists:
        return f'<span class="mono">{e(label)}</span>'
    return f'<span class="mono missing">{e(label)} (missing)</span>'


def runner_rows(entries):
    rows = []
    for entry in sorted(entries, key=lambda x: x['name'].lower()):
        files = {kind: (label, exists) for kind, label, exists in entry['files']}
        cells = ''.join(f'<td>{file_cell(*files[kind]) if kind in files else "<span class=na>-</span>"}</td>'
                        for kind in ('script', 'preload', 'guide'))
        if entry['where'] == '(invalid JSON)':
            cells = '<td colspan="3" class="missing">Not valid JSON, so it isn\'t listed in the sidebar.</td>'
        rows.append(f'<tr><td><b>{e(entry["name"])}</b><div class="mono na">{e(entry["runner_file"])}</div></td>'
                    f'{cells}</tr>')
    return ''.join(rows)


def main():
    entries = status.runner_file_check()
    broken = [x for x in entries if not x['ok']]
    by_place = {}
    for entry in entries:
        by_place.setdefault(entry['where'], []).append(entry)

    disk_text, free_share = disk()
    mounts = status.storage_tile().steps[0]
    vitals = [
        ('Host', socket.gethostname(), None),
        ('Up', uptime(), None),
        ('Load', load_average(), None),
        ('Memory', memory(), None),
        ('Disk (/app/data)', disk_text, free_share is not None and free_share < status.FREE_SPACE_MIN_SHARE),
        ('Folders', mounts.title, mounts.state != status.DONE),
        ('Runners', f'{len(entries)}, ' + (f'{len(broken)} with a problem' if broken else 'all files present'),
         bool(broken)),
    ]
    vitals_html = ''.join(f'<div class="vital{" bad" if bad else ""}"><span>{e(k)}</span><b>{e(v)}</b></div>'
                          for k, v, bad in vitals)

    groups = []
    for place in sorted(by_place, key=lambda p: (p == 'Uncategorised', p.lower())):
        items = by_place[place]
        problems = sum(1 for x in items if not x['ok'])
        badge = f' <span class="missing">· {problems} with a problem</span>' if problems else ''
        groups.append(f'<details{" open" if problems else ""}><summary>{e(place)} ({len(items)}){badge}</summary>'
                      '<div class="scroll"><table><thead><tr><th>Runner</th><th>Script</th><th>Banner</th>'
                      f'<th>Guide</th></tr></thead><tbody>{runner_rows(items)}</tbody></table></div></details>')

    primary, dark, light, mode = status.page_colours()
    dark_css = ('body{background:#1e1e1e;color:#e6e6e6} details,.vital{background:#2a2a2a;border-color:#3a3a3a}'
                'td,th{border-color:#3a3a3a} .na,.vital span,.intro{color:#aaa}')
    if mode == 'auto':
        dark_css = '@media (prefers-color-scheme: dark){' + dark_css + '}'
    elif mode != 'dark':
        dark_css = ''
    print(f'''<!DOCTYPE html><html><head><meta charset="utf-8"><style>
  body {{ margin:0; padding:12px; font:15px/1.4 Roboto,"Helvetica Neue",Arial,sans-serif; color:rgba(0,0,0,.87); }}
  .vitals {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(170px,1fr)); gap:8px; margin-bottom:12px; }}
  .vital {{ border:1px solid #e0e0e0; border-top:3px solid {primary}; border-radius:6px; padding:8px 10px; }}
  .vital span {{ display:block; font-size:.8rem; color:#666; }}
  .vital.bad {{ border-top-color:#e53935; }} .vital.bad b {{ color:#c62828; }}
  .intro {{ color:#555; margin:4px 0 10px; }}
  details {{ border:1px solid #e0e0e0; border-radius:6px; margin-bottom:8px; }}
  summary {{ cursor:pointer; padding:9px 12px; font-weight:500; background:{light}; color:{dark};
            border-radius:6px; }}
  .scroll {{ overflow-x:auto; }}
  table {{ border-collapse:collapse; width:100%; }}
  th, td {{ text-align:left; padding:6px 12px; border-bottom:1px solid #eee; font-size:.88rem; vertical-align:top; }}
  th {{ font-size:.72rem; text-transform:uppercase; color:#777; }}
  .mono {{ font-family:"Roboto Mono",Menlo,monospace; font-size:.8rem; }}
  .na {{ color:#9e9e9e; }} .missing {{ color:#c62828; font-weight:500; }}
  {dark_css}
</style></head><body>
<div class="vitals">{vitals_html}</div>
<p class="intro">Every runner, as the sidebar groups them: its script, its banner script and its guide.
A missing file means that runner fails to open or run. Groups with a problem are open.</p>
{"".join(groups)}
</body></html>''', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
