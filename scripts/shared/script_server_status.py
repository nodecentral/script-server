#!/usr/bin/env python3
# Name: shared/script_server_status.py
# Version: 1.2.1
# Description: Works out the state of Script Server's own category for the Script Server
#              Overview, one tile per area (Secrets, Notifications, Storage, Scripts,
#              Dependencies, Settings), each step marked Done / Next / Needs attention /
#              Not possible yet / Later, with a link to the runner or Settings tab that
#              fixes it. Also the figures for the Overview's "What the data tells us" tab,
#              and the runner file check MOTD shows.
#
#              Read-only and quick (no network calls, no walking big folders): the
#              Overview runs it as its own preload, every time the page is opened.
#
# Standalone: python3 script_server_status.py    (prints the tiles as text)

import glob
import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import secrets_store  # noqa: E402  (same folder)

# Everything is read relative to this, so tests can point it at a temporary folder.
APP = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')

DONE, NEXT, ATTENTION, NOT_YET, LATER = 'Done', 'Next', 'Needs attention', 'Not possible yet', 'Later'
STATES = (ATTENTION, NEXT, NOT_YET, LATER, DONE)

BACKUP_MAX_AGE_DAYS = 30
FREE_SPACE_MIN_BYTES = 2 * 1024 ** 3
FREE_SPACE_MIN_SHARE = 0.05
HISTORY_DAYS = 30
OUTPUT_STARTED_MARKER = '>>>>>  OUTPUT STARTED <<<<<'

# Where the Overview's figures and other scripts' saved results live.
STATUS_DIR_NAME = 'script_server'

# The bind mounts a Script Server install needs. A folder that isn't its own mount is part of
# the container, so whatever is saved there goes when the container is recreated.
MOUNTS = [
    ('conf', 'runners, schedules, settings'),
    ('scripts', 'scripts'),
    ('data', 'secrets, saved data, installed packages'),
    ('logs', 'run history'),
]


def app_path(*parts):
    return os.path.join(APP, *parts)


def status_file(name):
    """A file under /app/data/script_server, where a tool saves a result the Overview shows."""
    return app_path('data', STATUS_DIR_NAME, name)


# ---------------------------------------------------------------------------------------------
# Links (open the top page, not the iframe: target="_top")

def runner_link(name):
    return '/#/' + quote(name, safe='')


def settings_link(name):
    return '/admin.html#/settings/' + quote(name, safe='')


def admin_link(page):
    return '/admin.html#/' + page


# Customisation's colours (conf/theme/appearance.json), so an html_iframe page, which can't see
# the app's theme.css, can still match it. (primary, dark, light, mode) - mode is light, dark or auto.
PRESET_COLOURS = {
    'indigo': ('#3F51B5', '#283593', '#E8EAF6'), 'blue': ('#1E88E5', '#1565C0', '#E3F2FD'),
    'teal': ('#26A69A', '#00796B', '#E0F2F1'), 'green': ('#43A047', '#2E7D32', '#E8F5E9'),
    'purple': ('#7E57C2', '#4527A0', '#EDE7F6'), 'rose': ('#D81B60', '#AD1457', '#FCE4EC'),
    'orange': ('#F4511E', '#BF360C', '#FBE9E7'), 'amber': ('#FFB300', '#FF8F00', '#FFF8E1'),
    'slate': ('#546E7A', '#37474F', '#ECEFF1'),
}


def page_colours():
    settings = read_json(app_path('conf', 'theme', 'appearance.json'), None)
    if not isinstance(settings, dict):
        # Never saved in Customisation: the seeded indigo theme.css, or upstream's teal without one
        has_theme = os.path.isfile(app_path('conf', 'theme', 'theme.css'))
        settings = {'colour': 'indigo' if has_theme else 'teal'}
    mode = settings.get('mode') if settings.get('mode') in ('light', 'dark', 'auto') else 'light'
    colour = settings.get('colour', 'indigo')
    custom = str(settings.get('custom_colour') or '')
    if colour == 'custom' and re.match(r'^#[0-9a-fA-F]{6}$', custom):
        return custom.upper(), custom.upper(), '#F5F5F5', mode
    return PRESET_COLOURS.get(colour, PRESET_COLOURS['indigo']) + (mode,)


class Step:
    def __init__(self, state, title, detail='', link=None, link_text=None):
        self.state = state
        self.title = title
        self.detail = detail
        self.link = link
        self.link_text = link_text

    def as_dict(self):
        return {'state': self.state, 'title': self.title, 'detail': self.detail,
                'link': self.link, 'link_text': self.link_text}


class Tile:
    def __init__(self, name, purpose, group=None):
        self.name = name
        self.purpose = purpose
        self.group = group  # the "Tools · <area>" group holding this area's runners, if any
        self.steps = []

    def add(self, *args, **kwargs):
        self.steps.append(Step(*args, **kwargs))

    @property
    def state(self):
        """The tile's headline: its worst step."""
        states = [step.state for step in self.steps]
        for state in (ATTENTION, NEXT, NOT_YET):
            if state in states:
                return state
        return DONE


# ---------------------------------------------------------------------------------------------
# Small readers

def read_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def parse_time(text):
    """An ISO time (with or without a zone) as an aware datetime, or None."""
    if not text:
        return None
    try:
        value = datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def age_text(when, now=None):
    if when is None:
        return 'unknown'
    now = now or datetime.now(timezone.utc)
    seconds = max(0, (now - when).total_seconds())
    if seconds < 3600:
        return f'{int(seconds // 60)} min ago'
    if seconds < 86400:
        return f'{int(seconds // 3600)} h ago'
    days = int(seconds // 86400)
    return '1 day ago' if days == 1 else f'{days} days ago'


def size_text(n):
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if abs(n) < 1024 or unit == 'TB':
            return f'{n:.0f} {unit}' if unit in ('B', 'KB') else f'{n:.1f} {unit}'
        n /= 1024


def plural(n, word, words=None):
    return f'{n} {word if n == 1 else (words or word + "s")}'


def mount_points():
    """Paths that are mount points, from /proc/self/mountinfo (empty when it can't be read)."""
    points = set()
    try:
        with open('/proc/self/mountinfo') as f:
            for line in f:
                parts = line.split()
                if len(parts) > 4:
                    points.add(parts[4].replace('\\040', ' '))
    except OSError:
        pass
    return points


# ---------------------------------------------------------------------------------------------
# Runners

def load_runners():
    """(filename, config or None) for every runner file, sorted by name."""
    folder = app_path('conf', 'runners')
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith('.json'))
    except OSError:
        return []
    return [(name, read_json(os.path.join(folder, name))) for name in names]


INTERPRETERS = re.compile(r'^(python[0-9.]*|bash|sh|lua[0-9.]*|node|perl|ruby|env)$')


def _script_file(command, working_directory=''):
    """The file a command string runs: its first word, or the first word after an interpreter,
    so 'python3 /app/scripts/x.py --flag' gives /app/scripts/x.py. None for an inline command
    such as "echo '...'"."""
    words = str(command or '').split()
    while words and (INTERPRETERS.match(os.path.basename(words[0])) or words[0].startswith('-')):
        words = words[1:]
    if not words:
        return None
    word = words[0]
    if not (word.startswith('/') or re.search(r'\.(py|sh|lua|pl|rb|js|md)$', word)):
        return None
    if os.path.isabs(word):
        return _in_app(word)
    base = _in_app(working_directory) if working_directory else APP
    if not os.path.isabs(base):
        base = app_path(base)
    return os.path.join(base, word)


def _in_app(path):
    """Runners name /app/...; read it under APP, so a relocated root (tests) checks its own files."""
    if APP != '/app' and (path == '/app' or path.startswith('/app/')):
        return APP + path[len('/app'):]
    return path


def runner_file_check():
    """One entry per runner: where it shows, and whether its script, preload and guide exist."""
    entries = []
    for filename, config in load_runners():
        if not isinstance(config, dict):
            entries.append({'runner_file': filename, 'name': filename, 'where': '(invalid JSON)',
                            'description': 'This runner file is not valid JSON, so it is not listed.',
                            'files': [], 'ok': False})
            continue
        if str(config.get('placement') or '').lower() == 'settings':
            where = 'Settings (admin)'
        else:
            where = ' › '.join(p for p in (config.get('category'), config.get('group')) if p) or 'Uncategorised'
        workdir = config.get('working_directory') or ''
        files = []
        script = _script_file(config.get('script_path'), workdir)
        files.append(('script', config.get('script_path') or '', script and os.path.isfile(script)))
        preload = (config.get('preload_script') or {}).get('script')
        if preload:
            path = _script_file(preload, workdir)
            files.append(('preload', os.path.basename(path) if path else '(inline command)',
                          None if path is None else os.path.isfile(path)))
        if config.get('help'):
            path = _script_file(config['help'], workdir) or os.path.join(
                workdir if os.path.isabs(workdir) else app_path(workdir), config['help'])
            files.append(('guide', config['help'], os.path.isfile(path)))
        entries.append({'runner_file': filename, 'name': config.get('name', filename), 'where': where,
                        'description': config.get('description', ''), 'files': files,
                        'ok': all(exists is not False for _, _, exists in files)})
    return entries


# ---------------------------------------------------------------------------------------------
# The tiles

def secrets_tile():
    tile = Tile('Secrets', 'Keys and addresses scripts need, kept in one store.', 'Tools · Secrets')
    store = secrets_store.load_store()
    count = sum(len(keys) for keys in store.values())
    placeholders = secrets_store.list_known_placeholders()
    requested = [p for p in placeholders if p[3] == 'requested']

    if count:
        tile.add(DONE, f'{plural(count, "secret")} set, for {plural(len(store), "service")}',
                 'Values are never shown, only which ones are set.',
                 runner_link('Secrets Viewer'), 'See them in Secrets Viewer')
    elif requested:
        tile.add(NEXT, 'No secrets set yet', 'Scripts below are asking for some.')
    else:
        tile.add(DONE, 'No secrets set, and no script has asked for one yet')

    if requested:
        names = ', '.join(secrets_store.dropdown_entry_label(p, k) for p, k, _, _ in requested[:4])
        more = f' and {len(requested) - 4} more' if len(requested) > 4 else ''
        tile.add(NEXT, f'{plural(len(requested), "secret")} a script asked for, not set yet',
                 f'Tap each in Secrets Manager (under Needs a value) and type its value: {names}{more}.',
                 settings_link('Secrets Manager'), 'Open Secrets Manager')
    elif count:
        tile.add(DONE, 'Every secret a script asked for is set')

    if count:
        tile.add(DONE, 'Check the keys still work whenever a service complains',
                 'Test a Secret tries each one against its service.',
                 runner_link('Test a Secret'), 'Open Test a Secret')
    return tile


def notifications_tile():
    tile = Tile('Notifications', 'Lets scripts alert you, and email reports.', 'Tools · Notifications')
    get = secrets_store.get_secret
    pushover = get('pushover', 'TOKEN', register=False) and get('pushover', 'USER_KEY', register=False)
    prowl = get('prowl', 'TOKEN', register=False)
    email = all(get('smtp', key, register=False) for key in ('HOST', 'USERNAME', 'PASSWORD', 'TO'))
    services = [name for name, ok in (('Pushover', pushover), ('Prowl', prowl)) if ok]
    if services:
        tile.add(DONE, f'{" and ".join(services)} set up',
                 'Scripts send through it with the shared notify_send helper.',
                 runner_link('Send Notification'), 'Send a test')
    elif email:
        tile.add(DONE, 'Alerts go by email (no phone service set up)',
                 'For alerts on your phone, set Pushover or Prowl in Secrets Manager.',
                 runner_link('Send Notification'), 'Send a test')
    else:
        tile.add(NEXT, 'No notification service set up',
                 'Scripts can\'t alert you. Set "pushover | TOKEN" and "pushover | USER_KEY", or '
                 '"prowl | TOKEN", or the "smtp" entries for email, in Secrets Manager, then send a '
                 'test from Send Notification.',
                 settings_link('Secrets Manager'), 'Open Secrets Manager')

    if email:
        tile.add(DONE, 'Email set up: scripts can send reports',
                 'Send Email sends a message or any script\'s last output.',
                 runner_link('Send Email'), 'Open Send Email')
    else:
        tile.add(LATER, 'Email not set up',
                 'Only needed to email reports: set "smtp | HOST", "USERNAME", "PASSWORD" and "TO" '
                 'in Secrets Manager.', settings_link('Secrets Manager'), 'Open Secrets Manager')

    jobs = [j for j in schedules() if j.get('enabled') is not False]
    alerting = [j for j in jobs if j.get('alert_on_failure')]
    if jobs and not alerting and (services or email):
        tile.add(NEXT, f'None of your {plural(len(jobs), "schedule")} alert you when a run fails',
                 'Open a schedule and choose "If a run fails: Alert me".',
                 admin_link('schedules'), 'Open Schedules')
    elif alerting:
        tile.add(DONE, f'{len(alerting)} of {plural(len(jobs), "schedule")} alert you when a run fails',
                 '', admin_link('schedules'), 'Open Schedules')
    return tile


def failed_runs(now=None, days=7):
    """{script: failed runs} in the last `days`, from the execution logs."""
    history = run_history(now, days)
    return {script: entry[1] for script, entry in history.items() if entry[1]}


BACKUP_NAME = re.compile(r'^script-server-backup_(\d{8}_\d{6})(?:-(\d+))?\.tar\.gz(\.enc)?$')


def newest_backup():
    """The newest backup (plain .tar.gz or encrypted .tar.gz.enc, see shared/backup_files.py)."""
    folder = app_path('data', 'backups')
    try:
        names = [n for n in os.listdir(folder) if BACKUP_NAME.match(n)]
    except OSError:
        return None
    if not names:
        return None
    newest = max(names, key=lambda n: (BACKUP_NAME.match(n).group(1), int(BACKUP_NAME.match(n).group(2) or 0)))
    path = os.path.join(folder, newest)
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return {'file': newest, 'path': path, 'size': stat.st_size, 'count': len(names),
            'encrypted': newest.endswith('.enc'), 'checksum': os.path.exists(path + '.sha256'),
            'time': datetime.fromtimestamp(stat.st_mtime, timezone.utc)}


def storage_tile(now=None):
    now = now or datetime.now(timezone.utc)
    tile = Tile('Storage', 'The NAS folders Script Server keeps everything in.', 'Tools · Storage')
    points = mount_points()

    problems, unmounted = [], []
    for name, holds in MOUNTS:
        path = app_path(name)
        if not os.path.isdir(path):
            problems.append(f'{path} is missing')
        elif not os.access(path, os.W_OK):
            problems.append(f'{path} can\'t be written to (check the NAS folder\'s owner matches PUID)')
        elif points and os.path.realpath(path) not in points:
            unmounted.append(f'{path} ({holds})')
    if problems:
        tile.add(ATTENTION, 'A folder is missing or read-only', '; '.join(problems) + '.',
                 runner_link('Disk Usage'), 'Check in Disk Usage')
    elif unmounted:
        tile.add(ATTENTION, 'Not every folder is on the NAS',
                 'These are inside the container, so they are lost when it is recreated: '
                 + ', '.join(unmounted) + '. Add a bind mount for each in the compose file.',
                 runner_link('Disk Usage'), 'Check in Disk Usage')
    else:
        tile.add(DONE, 'conf, scripts, data and logs are all on the NAS')

    try:
        usage = os.statvfs(app_path('data'))
        free, total = usage.f_frsize * usage.f_bavail, usage.f_frsize * usage.f_blocks
    except OSError:
        free = total = 0
    if total:
        text = f'{size_text(free)} free of {size_text(total)}'
        if free < FREE_SPACE_MIN_BYTES or free < total * FREE_SPACE_MIN_SHARE:
            tile.add(ATTENTION, 'Running out of space: ' + text,
                     'Scripts and backups fail when the disk is full.',
                     runner_link('Disk Usage'), 'See what uses it')
        else:
            tile.add(DONE, text)

    backup = newest_backup()
    if backup is None:
        tile.add(NEXT, 'No backup yet', 'Backup saves conf and scripts (and data if you ask) as one file.',
                 runner_link('Backup'), 'Make a backup')
    elif (now - backup['time']).days > BACKUP_MAX_AGE_DAYS:
        tile.add(NEXT, f'Last backup {age_text(backup["time"], now)}',
                 f'Older than {BACKUP_MAX_AGE_DAYS} days.', runner_link('Backup'), 'Make a new one')
    else:
        tile.add(DONE, f'Last backup {age_text(backup["time"], now)} ({size_text(backup["size"])})')
    if backup is not None and not backup['encrypted'] and not secrets_store.get_secret('backup', 'PASSWORD', register=False):
        tile.add(LATER, 'Backups are not encrypted',
                 'A backup with data includes secrets.json in plain text. Set "backup | PASSWORD" in '
                 'Secrets Manager and new backups are encrypted.', settings_link('Secrets Manager'),
                 'Open Secrets Manager')
    return tile


def lua_check_summary():
    return read_json(status_file('lua_version_check.json'))


def scripts_tile(now=None):
    now = now or datetime.now(timezone.utc)
    tile = Tile('Scripts', 'The runners in the sidebar, and where they came from.', 'Tools · Scripts')
    entries = runner_file_check()
    broken = [e for e in entries if not e['ok']]
    if broken:
        tile.add(ATTENTION, f'{plural(len(broken), "runner")} with a missing or broken file',
                 ', '.join(e['name'] for e in broken[:5]) + ('…' if len(broken) > 5 else '') + '.',
                 runner_link('MOTD'), 'See which files in MOTD')
    else:
        tile.add(DONE, f'All {plural(len(entries), "runner")} have their files')

    state = read_json(app_path('data', 'gitea_import_state.json'), {}) or {}
    sources = [s for s in state.values() if isinstance(s, dict) and s.get('repo')]
    gitea_ready = (secrets_store.get_secret('gitea', 'URL', register=False)
                   and any(k != 'URL' for k in secrets_store.load_store().get('gitea', {})))
    if sources:
        newest = max((parse_time(s.get('imported_at')) for s in sources), default=None, key=lambda t: t or now)
        tile.add(DONE, f'{plural(len(sources), "repo")} imported from Gitea, newest {age_text(newest, now)}',
                 'Each imported script\'s header has an update button. Import from Gitea shows '
                 'which repos have newer changes.',
                 settings_link('Import from Gitea'), 'Open Import from Gitea')
    elif gitea_ready:
        tile.add(NEXT, 'Nothing imported from Gitea yet', 'Gitea is set up: import a repo of scripts.',
                 settings_link('Import from Gitea'), 'Open Import from Gitea')
    else:
        tile.add(LATER, 'Importing scripts from Gitea isn\'t set up',
                 'Only needed if you keep scripts in Gitea: set "gitea | URL" and a token in Secrets Manager.',
                 settings_link('Secrets Manager'), 'Open Secrets Manager')

    failed = failed_runs(now)
    if failed:
        names = sorted(failed, key=lambda n: -failed[n])
        tile.add(ATTENTION, f'{plural(sum(failed.values()), "run")} failed in the last 7 days',
                 ', '.join(f'{n} ({failed[n]})' for n in names[:5]) + ('…' if len(names) > 5 else '')
                 + '. The page icon next to a script\'s name opens its last run.',
                 '/#/history', 'Open History')

    summary = lua_check_summary()
    checked = parse_time((summary or {}).get('checked_at'))
    if not summary:
        tile.add(NEXT, 'Lua scripts not checked yet', 'Checks every Lua file runs on Lua 5.1 and 5.4.',
                 runner_link('Lua Version Check'), 'Open Lua Version Check')
    elif summary.get('fix'):
        tile.add(ATTENTION, f'{plural(summary["fix"], "Lua file")} to fix for Lua 5.4 (checked {age_text(checked, now)})',
                 'Fix them in the repo they came from and re-import.',
                 runner_link('Lua Version Check'), 'See which')
    else:
        extra = f', {summary["check"]} to look at' if summary.get('check') else ''
        tile.add(DONE, f'{plural(summary.get("total", 0), "Lua file")} run on Lua 5.1 and 5.4{extra} '
                       f'(checked {age_text(checked, now)})',
                 '', runner_link('Lua Version Check'), 'Check again')
    return tile


def deps_counts():
    """How many Python packages and Lua modules scripts installed for themselves
    (/app/data/.deps, laid out by pip --user and luarocks --tree)."""
    deps = app_path('data', '.deps')
    python = len(glob.glob(os.path.join(deps, 'python', 'lib', 'python*', 'site-packages', '*.dist-info')))
    lua = len({os.path.basename(p) for p in glob.glob(os.path.join(deps, 'lua', 'lib', 'luarocks', 'rocks-*', '*'))
               if os.path.isdir(p)})
    return python, lua


def dependencies_tile():
    tile = Tile('Dependencies', 'Programs and packages scripts need, installed as they ask.',
                'Tools · Dependencies')
    tile.add(DONE, 'Built into the image: Python, Lua 5.1 and 5.4, and the usual tools',
             '', runner_link('View Capabilities'), 'See the full list')
    python, lua = deps_counts()
    if python or lua:
        tile.add(DONE, f'Scripts installed {plural(python, "Python package")} and {plural(lua, "Lua module")}',
                 'Kept in /app/data/.deps, so they survive the container being recreated.')
    else:
        tile.add(DONE, 'No script has needed to install anything yet')
    if os.path.exists('/etc/sudoers.d/script-server-apt') or os.geteuid() == 0:
        tile.add(DONE, 'Scripts can install programs they need (apt-get)',
                 'Programs are reinstalled after the container is recreated, the next time a script asks.')
    else:
        tile.add(NOT_YET, 'Scripts can\'t install programs (apt-get)',
                 'The container has ALLOW_APT=false, or runs an image older than 2.3.0. Scripts that need '
                 'a program fail until it is allowed, or ask Install Package.',
                 settings_link('Install Package'), 'Open Install Package')
    return tile


def schedules():
    folder = app_path('conf', 'schedules')
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith('.json'))
    except OSError:
        return []
    jobs = []
    for name in names:
        job = read_json(os.path.join(folder, name))
        if isinstance(job, dict):
            jobs.append(job)
    return jobs


def settings_tile():
    tile = Tile('Settings', 'Who can change things, what runs on its own, and how it looks.')
    conf = read_json(app_path('conf', 'conf.json'), {}) or {}
    admins = ((conf.get('access') or {}).get('admin_users')) if isinstance(conf, dict) else None
    if admins:
        who = 'any device on the network' if '*' in admins else ', '.join(str(a) for a in admins)
        tile.add(DONE, 'Admin access: ' + who, 'Admins see the Settings page (the cog).')
    else:
        tile.add(NEXT, 'Only the NAS itself has admin access',
                 'There is no screen for this yet: add "access": {"admin_users": ["*"]} (or your iPad\'s '
                 'address) to conf/conf.json and restart the container.')

    runner_names = {c.get('name') for _, c in load_runners() if isinstance(c, dict)}
    jobs = schedules()
    orphaned = [j for j in jobs if (j.get('script_name') or '') not in runner_names]
    paused = [j for j in jobs if j.get('enabled') is False]
    if orphaned:
        tile.add(ATTENTION, f'{plural(len(orphaned), "schedule")} for a script that no longer exists',
                 ', '.join(sorted({j.get("script_name") or "?" for j in orphaned})) + '. Delete or change them.',
                 admin_link('schedules'), 'Open Schedules')
    elif jobs:
        extra = f', {len(paused)} paused' if paused else ''
        tile.add(DONE, f'{plural(len(jobs), "schedule")}{extra}', '', admin_link('schedules'), 'Open Schedules')
    else:
        tile.add(DONE, 'Nothing scheduled', 'Any script can be scheduled from its own page.')

    theme = app_path('conf', 'theme', 'theme.css')
    try:
        with open(theme, encoding='utf-8') as f:
            first = f.readline()
    except OSError:
        first = None
    if first is None:
        tile.add(DONE, 'Colours: the built-in look', '', admin_link('customisation'), 'Customise')
    elif 'Customisation' in first:
        tile.add(DONE, 'Colours and icon set in Customisation', '', admin_link('customisation'), 'Change them')
    else:
        tile.add(DONE, 'Colours from a hand-edited theme.css',
                 'Saving in Customisation replaces it (a copy is kept as theme.css.bak).',
                 admin_link('customisation'), 'Open Customisation')
    return tile


def services_tile(now=None):
    """Service Health's last saved check (service_health.py writes it)."""
    now = now or datetime.now(timezone.utc)
    tile = Tile('Services', 'The services your scripts talk to: do they answer?', 'Tools · Services')
    state = read_json(status_file('service_health.json'))
    if not isinstance(state, dict) or not state.get('checked_at'):
        tile.add(NEXT, 'Services not checked yet',
                 'Service Health checks every URL in the Secrets Store, and certificates.',
                 runner_link('Service Health'), 'Check them')
        return tile
    checked = parse_time(state['checked_at'])
    when = age_text(checked, now) if checked else 'at an unknown time'
    services = [s for s in state.get('services', []) if isinstance(s, dict)]
    down = [s for s in services if not s.get('ok')]
    expiring = [s for s in services if isinstance(s.get('cert_days'), int) and s['cert_days'] < 14]
    if down:
        tile.add(ATTENTION, f'{plural(len(down), "service")} not answering ({when})',
                 '; '.join(f'{s.get("name")}: {s.get("error") or "no answer"}' for s in down) + '.',
                 runner_link('Service Health'), 'Check again')
    elif services:
        tile.add(DONE, f'{plural(len(services), "service")} answering ({when})')
    else:
        tile.add(LATER, 'No service URLs to check',
                 'Scripts store theirs in the Secrets Store (e.g. "gitea | URL"); you can also type addresses in.',
                 runner_link('Service Health'), 'Open Service Health')
    for s in expiring:
        text = 'has expired' if s['cert_days'] < 0 else f'expires in {plural(s["cert_days"], "day")}'
        tile.add(ATTENTION, f'{s.get("name")}: certificate {text}', s.get('url', ''),
                 runner_link('Service Health'), 'Check again')
    if state.get('public_ip'):
        detail = ''
        if state.get('previous_ip') and state.get('public_ip_since'):
            since = parse_time(state['public_ip_since'])
            detail = f'Changed from {state["previous_ip"]} {age_text(since, now) if since else ""}.'.replace(' .', '.')
        tile.add(DONE, f'Public IP {state["public_ip"]}', detail)
    scheduled = any(job.get('script_name') == 'Service Health' and job.get('enabled', True) for job in schedules())
    if not scheduled:
        tile.add(LATER, 'Not checked on a schedule',
                 'Schedule Service Health hourly with Alert on, to hear when something goes down.',
                 runner_link('Service Health'), 'Schedule it')
    return tile


def collect(now=None):
    return [secrets_tile(), notifications_tile(), storage_tile(now), services_tile(now), scripts_tile(now),
            dependencies_tile(), settings_tile()]


def next_actions(tiles):
    """Every Needs attention step, then every Next step, as (tile, step)."""
    found = []
    for wanted in (ATTENTION, NEXT):
        for tile in tiles:
            found += [(tile, step) for step in tile.steps if step.state == wanted]
    return found


# ---------------------------------------------------------------------------------------------
# What the data tells us

def run_history(now=None, days=HISTORY_DAYS):
    """Runs in the last `days`, from the execution logs' headers: {script: [runs, failed, last]}."""
    now = now or datetime.now(timezone.utc)
    folder = app_path('logs', 'processes')
    cutoff = now.timestamp() - days * 86400
    result = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return result
    for name in names:
        path = os.path.join(folder, name)
        try:
            if os.path.getmtime(path) < cutoff:
                continue
            with open(path, encoding='utf-8', errors='replace') as f:
                header = f.read(4096).split(OUTPUT_STARTED_MARKER, 1)[0]
        except OSError:
            continue
        fields = dict(re.findall(r'^(\w+):(.*)$', header, re.M))
        script = fields.get('script')
        if not script:
            continue
        try:
            started = datetime.fromtimestamp(int(fields.get('start_time', '0')) / 1000, timezone.utc)
        except ValueError:
            started = None
        if started is not None and started.timestamp() < cutoff:
            continue
        entry = result.setdefault(script, [0, 0, None])
        entry[0] += 1
        exit_code = fields.get('exit_code', '').strip()
        if exit_code not in ('', '0'):
            entry[1] += 1
        if started and (entry[2] is None or started > entry[2]):
            entry[2] = started
    return result


def read_run_log(path):
    """(header fields, output text) of one execution log, or (None, '') if unreadable."""
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            content = f.read()
    except OSError:
        return None, ''
    header, _sep, output = content.partition(OUTPUT_STARTED_MARKER)
    fields = {k: v.strip() for k, v in re.findall(r'^(\w+):(.*)$', header, re.M)}
    return fields, output.lstrip('\n')


def last_runs(limit_per_script=1):
    """{script name: [(start time, log path, fields), ...]} newest first, from the logs."""
    folder = app_path('logs', 'processes')
    result = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return result
    for name in names:
        path = os.path.join(folder, name)
        try:
            with open(path, encoding='utf-8', errors='replace') as f:
                header = f.read(4096).split(OUTPUT_STARTED_MARKER, 1)[0]
        except OSError:
            continue
        fields = {k: v.strip() for k, v in re.findall(r'^(\w+):(.*)$', header, re.M)}
        if not fields.get('script'):
            continue
        try:
            started = datetime.fromtimestamp(int(fields.get('start_time', '0')) / 1000, timezone.utc)
        except ValueError:
            continue
        result.setdefault(fields['script'], []).append((started, path, fields))
    for script, runs in result.items():
        runs.sort(key=lambda run: run[0], reverse=True)
        del runs[limit_per_script:]
    return result


def facts(now=None):
    now = now or datetime.now(timezone.utc)
    by_category = {}
    settings_tabs = 0
    for _, config in load_runners():
        if not isinstance(config, dict):
            continue
        if str(config.get('placement') or '').lower() == 'settings':
            settings_tabs += 1
            continue
        category = config.get('category') or 'Uncategorised'
        by_category[category] = by_category.get(category, 0) + 1

    try:
        version = open(app_path('version.txt'), encoding='utf-8').read().strip()
    except OSError:
        version = 'unknown'

    store = secrets_store.load_store()
    return {
        'version': version,
        'by_category': sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0].lower())),
        'settings_tabs': settings_tabs,
        'runs': run_history(now),
        'secrets_set': sum(len(k) for k in store.values()),
        'secrets_waiting': len(secrets_store.list_known_placeholders()),
        'schedules': len(schedules()),
        'backup': newest_backup(),
    }


def main():
    for tile in collect():
        print(f'{tile.name}: {tile.state}')
        for step in tile.steps:
            print(f'  [{step.state}] {step.title}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
