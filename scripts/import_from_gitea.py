#!/usr/bin/env python3
# Name: import_from_gitea.py
# Version: 5.4.0
# Description: Clones a Gitea repo (expected to have its own top-level
#              scripts/ and runners/ folders) and mirrors scripts/ into
#              /app/scripts and runners/ into /app/conf/runners: existing
#              files are overwritten with the latest version, and files
#              that were imported from this same source before but no
#              longer exist upstream are removed - so a rename/delete in
#              Gitea is reflected here too. Only files this exact source
#              previously placed are ever candidates for removal (tracked
#              in /app/data/gitea_import_state.json) - nothing else under
#              scripts/ or conf/runners/ is touched. Dry-run by default -
#              pass --apply to actually write files. Run standalone
#              (./import_from_gitea.py --repo someowner/somerepo --apply)
#              or from Script-Server.
#
#              No "Gitea URL" field either: both the URL and its token(s)
#              live in the Secrets Store's "gitea" product (key URL, plus
#              one or more token keys), set via Secrets Manager - see
#              gitea_client.resolve_gitea_url()/resolve_gitea_token(). An
#              explicit manually entered "token" field still overrides the
#              stored token for a one-off run; if more than one token is
#              stored the "Gitea Token" dropdown must pick which one.
#
#              No separate "owner" field either: the Repo dropdown lists
#              live "owner/repo" values straight from Gitea's own
#              /user/repos API for whichever token is in play, so the owner
#              never needs typing - see gitea_client.list_user_repos().
#              Manual Repo (also owner/repo) is the fallback for a public
#              repo with no token, where the dropdown can't be populated
#              live.
#              5.1.0: the report lists every file with its installed and
#              Gitea version (runner "_version" / script "# Version:" header),
#              the time of the last commit that changed it, and a status
#              (NEW / UPDATE / CHANGED / SAME / OLDER / REMOVED) - OLDER flags
#              a stale branch before you apply it. Each import records the
#              commit, its time and how to repeat the import in the state
#              file, which is what the script header's one-tap "update from
#              Gitea" button (admins only) re-runs.
#              5.2.0: a file this repo stopped shipping is KEPT (not deleted)
#              while another imported repo still ships the same file - so
#              one repo retiring a shared file (e.g. a byte-identical
#              helper several repos carry) can't remove it from the others.
#              Version lines may have spaces before the colon
#              ("Version     : 1.0.0") and are looked for in the first 16 KB.
#              5.3.0: Script-Server's own platform files (tools/PLATFORM_FILES,
#              e.g. scripts/shared/secrets_store.py, ensure_binary.lua) are never
#              overwritten or deleted by an import - a repo still carrying a copy
#              gets a PLATFORM row telling it to delete that copy.
#              5.4.0: cross-repo clashes are caught before anything is copied. Every
#              repo lands in the same /app/scripts and /app/conf/runners, so a file
#              another imported repo ships (with different content), a file the image
#              itself ships, or a runner whose "name" another runner file already uses
#              (Script-Server finds a runner by name, not by file) is a CLASH and is not
#              copied. "Take over from" lets a repo that replaces another one (a split
#              or a rename) take that repo's clashing files. An OLDER file is no longer
#              copied either, unless "Allow older" is ticked. Found 2026-12-21: a stale
#              ss_finance_management overwrote 236 newer files of ss_banking_management
#              and ss_investment_management with its old copies.

import argparse
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
from gitea_client import GiteaApiError, list_gitea_tokens, resolve_gitea_token, resolve_gitea_url  # noqa: E402
from secrets_store import AUTO_SENTINEL  # noqa: E402

try:
    from gitea_client import format_time  # noqa: E402
except ImportError:
    # An older scripts/shared/gitea_client.py (pre-v2.1) - e.g. a v1 instance sharing this
    # scripts folder put its own copy back on start. Everything still works, times included.
    def format_time(value):
        if not value:
            return ''
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone()
        except ValueError:
            return ''
        return parsed.strftime('%d %b %Y %H:%M')

STATE_PATH = '/app/data/gitea_import_state.json'

DEBUG = os.environ.get('DEBUG', 'false') == 'true'


def log_debug(msg):
    if DEBUG:
        print(f'DEBUG: {msg}', flush=True)


def load_state():
    if not os.path.exists(STATE_PATH):
        return {}
    with open(STATE_PATH) as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp_path = STATE_PATH + '.tmp'
    with open(tmp_path, 'w') as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp_path, STATE_PATH)


def list_files(root):
    if not os.path.isdir(root):
        return []
    result = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            result.append(os.path.relpath(full, root))
    return sorted(result)


# "Version: 1.2.0" in any comment style (# -- //), also "Version     : 1.2.0"
VERSION_PATTERN = re.compile(r'Version\s*:\s*v?([0-9]+(?:\.[0-9]+)*)')
VERSION_SEARCH_BYTES = 16384

STATUS_ORDER = ['CLASH', 'OLDER', 'PLATFORM', 'TAKEOVER', 'NEW', 'UPDATE', 'CHANGED', 'REMOVED', 'KEPT',
                'SAME']
SUMMARY_LABELS = {'CLASH': 'clash (not copied)', 'OLDER': 'older',
                  'PLATFORM': 'skipped (Script-Server platform file - delete it from the repo)',
                  'TAKEOVER': 'taken over', 'NEW': 'new', 'UPDATE': 'updated', 'CHANGED': 'changed',
                  'REMOVED': 'removed', 'KEPT': 'kept (another repo ships it)', 'SAME': 'unchanged'}
# Statuses whose file is copied on apply (OLDER only with allow_older)
COPIED_STATUSES = {'NEW', 'UPDATE', 'CHANGED', 'TAKEOVER'}
NO_TAKEOVER = '-- none --'

# Every repo installs into these same two folders
SCRIPTS_DEST = '/app/scripts'
RUNNERS_DEST = '/app/conf/runners'
# Where the image keeps its own copies, in the clone's layout (scripts/, runners/)
DEFAULTS_ROOT = '/app/defaults'

# The image's list of files it owns and refreshes on every start (see tools/PLATFORM_FILES).
PLATFORM_MANIFEST = os.path.join(DEFAULTS_ROOT, 'PLATFORM_FILES')


def platform_files(category):
    """Relative paths under scripts/ (or runners/) that Script-Server itself ships. Empty when
    run outside the image (no manifest) - then there's nothing to protect."""
    try:
        with open(PLATFORM_MANIFEST) as f:
            lines = [line.strip() for line in f]
    except OSError:
        return set()
    prefix = category + '/'
    return {line[len(prefix):] for line in lines
            if line and not line.startswith('#') and line.startswith(prefix)}


def read_version(path):
    """A runner's "_version", or a script's "Version: x.y.z" header line - None if neither."""
    if not os.path.isfile(path):
        return None
    try:
        if path.endswith('.json'):
            with open(path, encoding='utf-8') as f:
                value = json.load(f).get('_version')
            return str(value) if value else None
        with open(path, encoding='utf-8', errors='replace') as f:
            head = f.read(VERSION_SEARCH_BYTES)
    except (OSError, ValueError, AttributeError):
        return None
    match = VERSION_PATTERN.search(head)
    return match.group(1) if match else None


def version_tuple(version):
    try:
        return tuple(int(part) for part in version.split('.'))
    except (AttributeError, ValueError):
        return None


def file_status(src_path, dest_path, gitea_version, installed_version):
    if not os.path.exists(dest_path):
        return 'NEW'
    if filecmp.cmp(src_path, dest_path, shallow=False):
        return 'SAME'
    new, old = version_tuple(gitea_version), version_tuple(installed_version)
    if new and old:
        if new > old:
            return 'UPDATE'
        if new < old:
            return 'OLDER'
    return 'CHANGED'


def last_commit_time(clone_dir, repo_relpath):
    result = subprocess.run(['git', '-C', clone_dir, 'log', '-1', '--format=%cI', '--', repo_relpath],
                            capture_output=True, text=True)
    return format_time(result.stdout.strip()) if result.returncode == 0 else ''


def runner_name(path):
    """The name Script-Server knows a runner by: its "name", else the file name (as
    script_config._read_name does). None if the file can't be read as JSON."""
    try:
        with open(path, encoding='utf-8') as f:
            config = json.load(f)
    except (OSError, ValueError):
        return None
    name = config.get('name') if isinstance(config, dict) else None
    if not isinstance(name, str) or not name.strip():
        name = os.path.splitext(os.path.basename(path))[0]
    return name.strip()


def installed_runner_names(dest_root, skip):
    """{name: relpath} of the installed runner files, leaving out the paths in skip (the files
    this import replaces or removes)."""
    names = {}
    for rel in list_files(dest_root):
        if rel in skip or not rel.lower().endswith('.json'):
            continue
        name = runner_name(os.path.join(dest_root, rel))
        if name is not None:
            names.setdefault(name, rel)
    return names


def sync_category(clone_dir, category, dest_root, label, apply_changes, previous_files, other_sources=None,
                  take_over_from=None, allow_older=False):
    """Reports (and with apply_changes, mirrors) one top-level folder of the clone.

    other_sources: {relpath: 'owner/repo'} for files OTHER imported repos ship in this same
    folder. A file this repo dropped but another still ships is KEPT, not deleted; a file this
    repo ships that another one does too, with different content, is a CLASH and not copied -
    unless that repo is take_over_from, when it's TAKEOVER and copied.

    Returns (recorded_files, status_counts, taken_over). recorded_files are the files this repo
    now owns (what the state file records): every file except a skipped one it didn't own
    before. taken_over: the relpaths taken from take_over_from."""
    src_root = os.path.join(clone_dir, category)
    current_files = list_files(src_root)
    other_sources = other_sources or {}
    protected = platform_files(category)
    repo_copies_of_platform = [rel for rel in current_files if rel in protected]
    current_files = [rel for rel in current_files if rel not in protected]
    previous_files = [rel for rel in previous_files if rel not in protected]
    dropped_files = sorted(set(previous_files) - set(current_files))
    stale_files = [rel for rel in dropped_files if rel not in other_sources]
    kept_files = [rel for rel in dropped_files if rel in other_sources]
    counts = {}

    if not current_files and not dropped_files and not repo_copies_of_platform:
        print(f'{label}: nothing found upstream')
        print()
        return current_files, counts, []

    # Runner names: Script-Server finds a runner by its name, so two files with one name clash
    # wherever they are. Compared with every installed runner this import doesn't replace or remove.
    names_in_use = {}
    if category == 'runners':
        names_in_use = installed_runner_names(dest_root, set(current_files) | set(stale_files))

    rows = []
    to_copy = []
    taken_over = []
    incoming_names = {}
    for rel in current_files:
        src_path = os.path.join(src_root, rel)
        dest_path = os.path.join(dest_root, rel)
        gitea_version = read_version(src_path)
        installed_version = read_version(dest_path)
        status = file_status(src_path, dest_path, gitea_version, installed_version)
        note = last_commit_time(clone_dir, os.path.join(category, rel))
        owner = other_sources.get(rel)

        name = runner_name(src_path) if category == 'runners' and rel.lower().endswith('.json') else None
        if name is not None and name in names_in_use:
            other_rel = names_in_use[name]
            status = 'CLASH'
            note = (f'runner name "{name}" is already used by {other_rel} '
                    f'({other_sources.get(other_rel) or "not imported from Gitea"})')
        elif name is not None and name in incoming_names:
            status = 'CLASH'
            note = f'runner name "{name}" is also used by {incoming_names[name]} in this repo'
        elif status != 'SAME' and os.path.exists(os.path.join(DEFAULTS_ROOT, category, rel)):
            status = 'CLASH'
            note = 'Script-Server itself ships this file - rename yours'
        elif owner and status != 'SAME':
            if owner == take_over_from and (status != 'OLDER' or allow_older):
                status = 'TAKEOVER'
                note = f'taken over from {owner}'
                taken_over.append(rel)
            elif owner == take_over_from:
                note = f'would be taken over from {owner}, but it is older - tick Allow older'
            else:
                status = 'CLASH'
                note = f'also shipped by {owner}'
        elif owner:
            note = f'{note}  (identical copy also shipped by {owner})'.strip()
        if name is not None:
            incoming_names.setdefault(name, rel)

        if status in COPIED_STATUSES or (status == 'OLDER' and allow_older):
            to_copy.append(rel)
        rows.append((status, rel, installed_version, gitea_version, note))
    for rel in stale_files:
        rows.append(('REMOVED', rel, read_version(os.path.join(dest_root, rel)), None, ''))
    for rel in repo_copies_of_platform:
        rows.append(('PLATFORM', rel, read_version(os.path.join(dest_root, rel)),
                     read_version(os.path.join(src_root, rel)), 'Script-Server ships this - delete it from the repo'))
    for rel in kept_files:
        rows.append(('KEPT', rel, read_version(os.path.join(dest_root, rel)), None,
                     f'still shipped by {other_sources[rel]}'))

    rows.sort(key=lambda r: (STATUS_ORDER.index(r[0]), r[1].lower()))
    for row in rows:
        counts[row[0]] = counts.get(row[0], 0) + 1

    name_width = max(len(r[1]) for r in rows)
    print(f'{label}: {len(current_files)} file(s) upstream')
    print(f'    {"STATUS":<8} {"FILE":<{name_width}}  {"INSTALLED -> GITEA":<22} LAST CHANGED IN GITEA / NOTE')
    for status, rel, installed_version, gitea_version, changed in rows:
        versions = f'{installed_version or "-"} -> {gitea_version or "-"}'
        print(f'    {status:<8} {rel:<{name_width}}  {versions:<22} {changed}')
    if counts.get('CLASH'):
        print(f'    CLASH: {counts["CLASH"]} file(s) are NOT copied - every repo shares one scripts/ and '
              'one conf/runners/ folder, so copying them would replace another repo\'s file or runner. '
              'Rename them in this repo, or delete them from the other repo and re-import that one. '
              'If this repo replaces the other (a split or a rename), pick it in "Take over from".')
    if counts.get('PLATFORM'):
        print(f'    NOTE: {counts["PLATFORM"]} file(s) are Script-Server platform files - the installed copy '
              'is kept and the repo\'s copy ignored. Delete them from the repo.')
    if counts.get('OLDER'):
        action = 'copied anyway (Allow older is ticked)' if allow_older else \
            'NOT copied - tick "Allow older" to install them anyway'
        print(f'    WARNING: {counts["OLDER"]} file(s) in Gitea have a LOWER version than what is '
              f'installed - is this the right branch? They are {action}.')

    if apply_changes:
        for rel in to_copy:
            src_path = os.path.join(src_root, rel)
            dest_path = os.path.join(dest_root, rel)
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            shutil.copy2(src_path, dest_path)

        for rel in stale_files:
            dest_path = os.path.join(dest_root, rel)
            if os.path.exists(dest_path):
                os.remove(dest_path)
                log_debug(f'Removed stale file: {dest_path}')

        print(f'{label}: synced to {dest_root}')

    print()
    skipped = {r[1] for r in rows if r[0] in ('CLASH', 'OLDER')} - set(to_copy)
    recorded = [rel for rel in current_files if rel not in skipped or rel in previous_files]
    return recorded, counts, taken_over


def files_of_other_sources(state, source_key, category):
    """{relpath: 'owner/repo'} for every file other recorded imports placed in this folder."""
    result = {}
    for key, entry in state.items():
        if key == source_key or not isinstance(entry, dict):
            continue
        name = source_name(key)
        for rel in entry.get(category) or []:
            result.setdefault(rel, name)
    return result


def source_name(source_key):
    _url, _, rest = source_key.partition('|')
    return rest.replace('|', '/')


def imported_sources(state):
    """{'owner/repo': state key} of every recorded import."""
    return {source_name(key): key for key, entry in state.items() if isinstance(entry, dict)}


def release_files(state, source_key, category, files):
    """Takes files out of another source's record, after this import took them over - so that
    repo dropping them later doesn't delete them, and re-importing it reports a CLASH."""
    entry = state.get(source_key)
    if isinstance(entry, dict) and entry.get(category):
        entry[category] = [rel for rel in entry[category] if rel not in set(files)]


def head_commit(clone_dir):
    """(short sha, ISO commit time, subject) of the cloned branch's head."""
    result = subprocess.run(['git', '-C', clone_dir, 'log', '-1', '--format=%h%x09%cI%x09%s'],
                            capture_output=True, text=True)
    parts = result.stdout.strip().split('\t', 2) if result.returncode == 0 else []
    return tuple(parts) if len(parts) == 3 else ('', '', '')


def clone_repo(gitea_url, owner, repo, branch, token, clone_dir):
    if token:
        scheme, _, rest = gitea_url.partition('://')
        clone_url = f'{scheme}://{token}@{rest}/{owner}/{repo}.git'
    else:
        clone_url = f'{gitea_url}/{owner}/{repo}.git'

    print(f'Cloning {gitea_url}/{owner}/{repo}.git (branch: {branch}) ...')
    result = subprocess.run(
        # No --depth 1: the report's per-file "last changed" needs the branch history. These
        # repos are small; history for one branch is cheap.
        ['git', 'clone', '--branch', branch, '--single-branch', clone_url, clone_dir],
        capture_output=True, text=True,
    )
    log_debug(f'git clone stdout={result.stdout!r} stderr={result.stderr!r}')

    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        if 'could not read Username' in result.stderr or 'Authentication failed' in result.stderr:
            print('This repo needs a Gitea access token - pick "gitea | TOKEN" from Secrets '
                  'Manager\'s Entry dropdown and set it, or fill in the manual "token" field directly '
                  '(Gitea > Settings > Applications > Generate New Token, needs read '
                  'access to the repo).', file=sys.stderr)
        else:
            print('Clone failed - check the URL, branch, credentials, and that this Gitea '
                  'instance is reachable from the container.', file=sys.stderr)
        sys.exit(1)


def resolve_owner_repo(repo_selection, manual_repo):
    """Repo dropdown values are real 'owner/repo' selections; sentinel/error lines from
    gitea_client's dropdown-repos all start with '--' (e.g. "-- could not fetch repos: ... --",
    which can itself contain '/' from a URL in the error text - so detect sentinels by that
    prefix, not by the presence of a slash). Falls back to Manual Repo (also owner/repo) when
    the dropdown couldn't be populated - the case a public, tokenless repo needs, since there's
    no token to list live repos with."""
    selection = (repo_selection or '').strip()
    if selection and not selection.startswith('--'):
        if '/' not in selection:
            print(f'Selected repo {selection!r} is not in owner/repo form - unexpected dropdown '
                  f'value.', file=sys.stderr)
            sys.exit(1)
        owner, _, repo = selection.partition('/')
        return owner.strip(), repo.strip()

    manual = (manual_repo or '').strip()
    if manual:
        if '/' not in manual:
            print('Manual Repo must be in the form owner/repo, e.g. someuser/somerepo.',
                  file=sys.stderr)
            sys.exit(1)
        owner, _, repo = manual.partition('/')
        return owner.strip(), repo.strip()

    print('No repo selected - pick one from the Repo dropdown above (needs a working Gitea '
          'token), or fill in Manual Repo (owner/repo) directly.', file=sys.stderr)
    sys.exit(1)


def fix_permissions():
    fixed_any = False
    failed = False
    for dirpath, _dirnames, filenames in os.walk('/app/scripts'):
        for name in filenames:
            if name.endswith(('.sh', '.py', '.lua')):
                path = os.path.join(dirpath, name)
                try:
                    os.chmod(path, 0o755)
                    fixed_any = True
                except OSError:
                    failed = True
    if failed:
        print('WARNING: chmod failed on some files. Some hosts (certain QNAP setups) reject', file=sys.stderr)
        print('chmod across a bind mount with "Bad address". If scripts show as greyed out,', file=sys.stderr)
        print('run this on the NAS shell directly (outside Docker):', file=sys.stderr)
        print('  chmod +x scripts/*.sh scripts/*.py scripts/*.lua scripts/shared/*', file=sys.stderr)
    return fixed_any


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', default=os.environ.get('PARAM_REPO', ''))
    parser.add_argument('--manual_repo', default=os.environ.get('PARAM_MANUAL_REPO', ''))
    parser.add_argument('--branch', default=os.environ.get('PARAM_BRANCH', 'main'))
    parser.add_argument('--token-key', default=os.environ.get('PARAM_TOKEN_KEY', ''))
    parser.add_argument('--apply', action='store_true', default=os.environ.get('PARAM_APPLY') == 'true')
    parser.add_argument('--take-over-from', default=os.environ.get('PARAM_TAKE_OVER_FROM', ''))
    parser.add_argument('--allow-older', action='store_true',
                        default=os.environ.get('PARAM_ALLOW_OLDER') == 'true')
    parser.add_argument('--list-sources', action='store_true',
                        help='print the imported repos, one per line (the Take over from dropdown)')
    args = parser.parse_args()

    if args.list_sources:
        print(NO_TAKEOVER)
        for name in sorted(imported_sources(load_state()), key=str.lower):
            print(name)
        return

    explicit_token = os.environ.get('GITEA_TOKEN', '')
    owner, repo = resolve_owner_repo(args.repo, args.manual_repo)

    try:
        gitea_url = resolve_gitea_url()
    except GiteaApiError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    source_key = f'{gitea_url}|{owner}|{repo}'
    state = load_state()
    previous = state.get(source_key, {'scripts': [], 'runners': []})
    take_over_from = (args.take_over_from or '').strip()
    if take_over_from in ('', NO_TAKEOVER, f'{owner}/{repo}'):
        take_over_from = None
    elif take_over_from not in imported_sources(state):
        print(f'Take over from: {take_over_from!r} is not an imported repo - pick one from the list.',
              file=sys.stderr)
        sys.exit(1)

    # A repeat import (the one-tap update button) asks for the "auto" token: reuse the stored
    # token this source was imported with last time, if it's still stored, rather than failing
    # when several tokens exist.
    token_key = args.token_key
    stored_keys = {key for key, _ in list_gitea_tokens()}
    if (not explicit_token) and (not token_key or token_key == AUTO_SENTINEL) \
            and previous.get('token_key') in stored_keys:
        token_key = previous['token_key']

    try:
        token, token_source = resolve_gitea_token(explicit_token, token_key)
    except GiteaApiError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    log_debug(f'url={gitea_url} owner={owner} repo={repo} branch={args.branch} apply={args.apply}')
    print(f'Gitea token: {token_source}')

    if args.apply:
        print('Mode: APPLY (files will be written/removed)')
    else:
        print('Mode: DRY RUN (no files will be written - pass --apply to actually import)')
    if take_over_from:
        print(f'Take over from: {take_over_from} (its files that this repo also ships are replaced)')
    if args.allow_older:
        print('Allow older: on (files with a lower version than installed are copied too)')
    print()

    with tempfile.TemporaryDirectory() as clone_dir:
        clone_repo(gitea_url, owner, repo, args.branch, token, clone_dir)
        commit, commit_iso, subject = head_commit(clone_dir)
        print(f'Gitea:     {owner}/{repo} @ {args.branch}, commit {commit} ({format_time(commit_iso)}) '
              f'"{subject}"')
        if previous.get('commit'):
            same = ' - same commit, nothing new in Gitea' if previous['commit'] == commit else ''
            print(f'Installed: commit {previous["commit"]} ({format_time(previous.get("commit_time"))}), '
                  f'imported {format_time(previous.get("imported_at"))}{same}')
        print()

        scripts_files, script_counts, scripts_taken = sync_category(
            clone_dir, 'scripts', SCRIPTS_DEST, 'scripts/',
            args.apply, previous.get('scripts', []), files_of_other_sources(state, source_key, 'scripts'),
            take_over_from, args.allow_older)
        runners_files, runner_counts, runners_taken = sync_category(
            clone_dir, 'runners', RUNNERS_DEST, 'runners/',
            args.apply, previous.get('runners', []), files_of_other_sources(state, source_key, 'runners'),
            take_over_from, args.allow_older)

    totals = {}
    for counts in (script_counts, runner_counts):
        for status, count in counts.items():
            totals[status] = totals.get(status, 0) + count
    summary = ', '.join(f'{totals[status]} {SUMMARY_LABELS[status]}' for status in STATUS_ORDER if totals.get(status))

    if args.apply:
        print('Fixing execute permissions on imported scripts...')
        fix_permissions()
        print()

        if take_over_from:
            other_key = imported_sources(state)[take_over_from]
            release_files(state, other_key, 'scripts', scripts_taken)
            release_files(state, other_key, 'runners', runners_taken)

        state[source_key] = {
            'scripts': scripts_files,
            'runners': runners_files,
            'url': gitea_url,
            'owner': owner,
            'repo': repo,
            'branch': args.branch,
            'commit': commit,
            'commit_time': commit_iso,
            'imported_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            # Key NAME only (never the token) - see the repeat-import note above
            'token_key': token_key.split('|')[0].strip()
            if token_key and token_key != AUTO_SENTINEL else previous.get('token_key'),
            # Exactly what to send to re-run this import (the script header's update button)
            'update_parameters': {
                'manual_repo': f'{owner}/{repo}',
                'branch': args.branch,
                'token_key': AUTO_SENTINEL,
                'apply': True,
            },
        }
        save_state(state)

        print('Done. Refresh the browser to see new/updated/removed scripts - Script-Server')
        print('rereads conf/runners on each page load, no restart needed.')
    else:
        print('Dry run complete - re-run with --apply to actually sync these files.')

    # Last line, read by the update button for its confirmation message
    print(f'SUMMARY: {owner}/{repo} @ {commit} ({format_time(commit_iso)}): {summary or "no files"}'
          + ('' if args.apply else ' (dry run)'))


if __name__ == '__main__':
    main()
