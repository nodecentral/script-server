#!/usr/bin/env python3
# Name: import_from_gitea.py
# Version: 5.5.0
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
#              5.4.0: --which installed re-imports every repo imported before (each
#              with its own branch and token), --which all imports every repo the
#              token can see that has a runners/ folder (new ones from their default
#              branch). One repo failing doesn't stop the others; the last line sums
#              them all up.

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

# SCRIPT_SERVER_APP_ROOT moves /app, for tests
APP = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
STATE_PATH = os.path.join(APP, 'data', 'gitea_import_state.json')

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

STATUS_ORDER = ['OLDER', 'PLATFORM', 'NEW', 'UPDATE', 'CHANGED', 'REMOVED', 'KEPT', 'SAME']
SUMMARY_LABELS = {'OLDER': 'older', 'PLATFORM': 'skipped (Script-Server platform file - delete it from the repo)',
                  'NEW': 'new', 'UPDATE': 'updated', 'CHANGED': 'changed', 'REMOVED': 'removed',
                  'KEPT': 'kept (another repo ships it)', 'SAME': 'unchanged'}

# The image's list of files it owns and refreshes on every start (see tools/PLATFORM_FILES).
PLATFORM_MANIFEST = os.path.join(APP, 'defaults', 'PLATFORM_FILES')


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


def sync_category(clone_dir, category, dest_root, label, apply_changes, previous_files, other_sources=None):
    """other_sources: {relpath: 'owner/repo'} for files OTHER imported repos ship in this same
    folder - a file this repo dropped but another still ships is kept, not deleted."""
    """Reports (and with apply_changes, mirrors) one top-level folder of the clone. Returns
    (current_files, status_counts)."""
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
        return current_files, counts

    rows = []
    for rel in current_files:
        src_path = os.path.join(src_root, rel)
        dest_path = os.path.join(dest_root, rel)
        gitea_version = read_version(src_path)
        installed_version = read_version(dest_path)
        status = file_status(src_path, dest_path, gitea_version, installed_version)
        rows.append((status, rel, installed_version, gitea_version,
                     last_commit_time(clone_dir, os.path.join(category, rel))))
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
    print(f'    {"STATUS":<8} {"FILE":<{name_width}}  {"INSTALLED -> GITEA":<22} LAST CHANGED IN GITEA')
    for status, rel, installed_version, gitea_version, changed in rows:
        versions = f'{installed_version or "-"} -> {gitea_version or "-"}'
        print(f'    {status:<8} {rel:<{name_width}}  {versions:<22} {changed}')
    if counts.get('PLATFORM'):
        print(f'    NOTE: {counts["PLATFORM"]} file(s) are Script-Server platform files - the installed copy '
              'is kept and the repo\'s copy ignored. Delete them from the repo.')
    if counts.get('OLDER'):
        print(f'    WARNING: {counts["OLDER"]} file(s) in Gitea have a LOWER version than what is '
              'installed - is this the right branch?')

    if apply_changes:
        for rel in current_files:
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
    return current_files, counts


def files_of_other_sources(state, source_key, category):
    """{relpath: 'owner/repo'} for every file other recorded imports placed in this folder."""
    result = {}
    for key, entry in state.items():
        if key == source_key or not isinstance(entry, dict):
            continue
        _url, _, rest = key.partition('|')
        name = rest.replace('|', '/')
        for rel in entry.get(category) or []:
            result.setdefault(rel, name)
    return result


class ImportFailed(Exception):
    """One repo's import can't go on; the message says why."""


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
        print(result.stderr.replace(token, '***') if token else result.stderr, file=sys.stderr)
        if 'could not read Username' in result.stderr or 'Authentication failed' in result.stderr:
            raise ImportFailed('This repo needs a Gitea access token - pick "gitea | TOKEN" from Secrets '
                               'Manager\'s Entry dropdown and set it, or fill in One-off token under Advanced '
                               '(Gitea > Settings > Applications > Generate New Token, needs read '
                               'access to the repo).')
        raise ImportFailed('Clone failed - check the URL, branch, credentials, and that this Gitea '
                           'instance is reachable from the container.')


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
            print('"Or type owner/repo" must be in the form owner/repo, e.g. someuser/somerepo.',
                  file=sys.stderr)
            sys.exit(1)
        owner, _, repo = manual.partition('/')
        return owner.strip(), repo.strip()

    print('No repo selected - pick one from the Repo dropdown above (needs a working Gitea '
          'token), or type it in "Or type owner/repo" under Advanced.', file=sys.stderr)
    sys.exit(1)


def fix_permissions():
    fixed_any = False
    failed = False
    for dirpath, _dirnames, filenames in os.walk(os.path.join(APP, 'scripts')):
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


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument('--which', default=os.environ.get('PARAM_WHICH', 'one') or 'one',
                        choices=['one', 'installed', 'all'],
                        help='one: --repo/--manual_repo; installed: every repo imported before; '
                             'all: every repo the token can see that has a runners/ folder')
    parser.add_argument('--repo', default=os.environ.get('PARAM_REPO', ''))
    parser.add_argument('--manual_repo', default=os.environ.get('PARAM_MANUAL_REPO', ''))
    parser.add_argument('--branch', default=os.environ.get('PARAM_BRANCH', ''))
    parser.add_argument('--token-key', default=os.environ.get('PARAM_TOKEN_KEY', ''))
    parser.add_argument('--apply', action='store_true', default=os.environ.get('PARAM_APPLY') == 'true')
    return parser.parse_args()


def import_repo(gitea_url, owner, repo, branch, token_key, explicit_token, apply_changes,
                require_runners=False):
    """Imports (or dry-runs) one repo. Returns the SUMMARY text; raises ImportFailed."""
    source_key = f'{gitea_url}|{owner}|{repo}'
    state = load_state()
    previous = state.get(source_key, {'scripts': [], 'runners': []})

    # A repeat import (the one-tap update button) asks for the "auto" token: reuse the stored
    # token this source was imported with last time, if it's still stored, rather than failing
    # when several tokens exist.
    stored_keys = {key for key, _ in list_gitea_tokens()}
    if (not explicit_token) and (not token_key or token_key == AUTO_SENTINEL) \
            and previous.get('token_key') in stored_keys:
        token_key = previous['token_key']

    try:
        token, token_source = resolve_gitea_token(explicit_token, token_key)
    except GiteaApiError as e:
        raise ImportFailed(str(e))

    log_debug(f'url={gitea_url} owner={owner} repo={repo} branch={branch} apply={apply_changes}')
    print(f'Gitea token: {token_source}')

    with tempfile.TemporaryDirectory() as clone_dir:
        clone_repo(gitea_url, owner, repo, branch, token, clone_dir)
        if require_runners and not os.path.isdir(os.path.join(clone_dir, 'runners')):
            return None
        commit, commit_iso, subject = head_commit(clone_dir)
        print(f'Gitea:     {owner}/{repo} @ {branch}, commit {commit} ({format_time(commit_iso)}) '
              f'"{subject}"')
        if previous.get('commit'):
            same = ' - same commit, nothing new in Gitea' if previous['commit'] == commit else ''
            print(f'Installed: commit {previous["commit"]} ({format_time(previous.get("commit_time"))}), '
                  f'imported {format_time(previous.get("imported_at"))}{same}')
        print()

        scripts_files, script_counts = sync_category(
            clone_dir, 'scripts', os.path.join(APP, 'scripts'), 'scripts/',
            apply_changes, previous.get('scripts', []), files_of_other_sources(state, source_key, 'scripts'))
        runners_files, runner_counts = sync_category(
            clone_dir, 'runners', os.path.join(APP, 'conf', 'runners'), 'runners/',
            apply_changes, previous.get('runners', []), files_of_other_sources(state, source_key, 'runners'))

    totals = {}
    for counts in (script_counts, runner_counts):
        for status, count in counts.items():
            totals[status] = totals.get(status, 0) + count
    summary = ', '.join(f'{totals[status]} {SUMMARY_LABELS[status]}' for status in STATUS_ORDER if totals.get(status))

    if apply_changes:
        state = load_state()   # another repo of an "all" run may have saved since
        state[source_key] = {
            'scripts': scripts_files,
            'runners': runners_files,
            'url': gitea_url,
            'owner': owner,
            'repo': repo,
            'branch': branch,
            'commit': commit,
            'commit_time': commit_iso,
            'imported_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            # Key NAME only (never the token) - see the repeat-import note above
            'token_key': token_key.split('|')[0].strip()
            if token_key and token_key != AUTO_SENTINEL else previous.get('token_key'),
            # Exactly what to send to re-run this import (the script header's update button)
            'update_parameters': {
                'manual_repo': f'{owner}/{repo}',
                'branch': branch,
                'token_key': AUTO_SENTINEL,
                'apply': True,
            },
        }
        save_state(state)

    return f'{owner}/{repo} @ {commit} ({format_time(commit_iso)}): {summary or "no files"}'


def installed_sources(gitea_url):
    """[(owner, repo, branch, token_key)] for every repo imported before from this Gitea."""
    sources = []
    for source in load_state().values():
        if not isinstance(source, dict) or not source.get('repo'):
            continue
        if (source.get('url') or '').rstrip('/') != gitea_url.rstrip('/'):
            continue
        sources.append((source.get('owner'), source['repo'], source.get('branch') or 'main',
                        source.get('token_key') or AUTO_SENTINEL))
    return sorted(sources)


def all_sources(gitea_url, token_key, explicit_token):
    """([(owner, repo, branch, token_key)], [names without runners/]) for every repo the token
    can see. Repos imported before keep their branch; new ones use Gitea's default branch.
    A repo Gitea says has no runners/ folder is left out without cloning it; one whose check
    failed stays in, and import_repo(require_runners=True) decides after cloning."""
    try:
        token, _source = resolve_gitea_token(explicit_token, token_key)
        from gitea_client import list_user_repo_details
        repos = list_user_repo_details(gitea_url, token)
    except GiteaApiError as e:
        raise ImportFailed(str(e))
    try:
        from gitea_client import script_server_repos
        kinds = script_server_repos(gitea_url, token, repos)
    except ImportError:  # an older gitea_client.py: check each repo after cloning instead
        kinds = {}
    known = {(o, r): (b, k) for o, r, b, k in installed_sources(gitea_url)}
    sources, other = [], []
    for details in repos:
        owner, _sep, repo = details['full_name'].partition('/')
        if kinds.get(details['full_name']) is False and (owner, repo) not in known:
            other.append(details['full_name'])
            continue
        branch, key = known.get((owner, repo), (details.get('default_branch') or 'main', token_key))
        sources.append((owner, repo, branch, key))
    return sorted(sources), sorted(other)


def repo_default_branch(gitea_url, owner, repo, token_key, explicit_token):
    """Gitea's default branch for a repo, for a blank Branch field; 'main' if it can't say."""
    try:
        from gitea_client import default_branch
        token, _source = resolve_gitea_token(explicit_token, token_key)
        branch = default_branch(gitea_url, token, f'{owner}/{repo}')
    except (ImportError, GiteaApiError):
        branch = None
    print(f'Branch: {branch or "main"} (the field was blank, so the repo\'s default branch)')
    return branch or 'main'


def main():
    args = parse_args()
    explicit_token = os.environ.get('GITEA_TOKEN', '')

    try:
        gitea_url = resolve_gitea_url()
    except GiteaApiError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    if args.apply:
        print('Mode: APPLY (files will be written/removed)')
    else:
        print('Mode: DRY RUN (no files will be written - pass --apply to actually import)')
    print()

    if args.which == 'one':
        owner, repo = resolve_owner_repo(args.repo, args.manual_repo)
        branch = (args.branch or '').strip() or repo_default_branch(
            gitea_url, owner, repo, args.token_key, explicit_token)
        try:
            summary = import_repo(gitea_url, owner, repo, branch, args.token_key,
                                  explicit_token, args.apply)
        except ImportFailed as e:
            print(str(e), file=sys.stderr)
            sys.exit(1)
        finish(args.apply)
        # Last line, read by the update button for its confirmation message
        print(f'SUMMARY: {summary}' + ('' if args.apply else ' (dry run)'))
        return

    try:
        if args.which == 'installed':
            sources = installed_sources(gitea_url)
            if not sources:
                print('Nothing has been imported from this Gitea yet - choose "Install all" or one repo.',
                      file=sys.stderr)
                sys.exit(1)
            print(f'Updating the {len(sources)} repo(s) imported before: '
                  + ', '.join(f'{o}/{r}' for o, r, _b, _k in sources))
        else:
            sources, other = all_sources(gitea_url, args.token_key, explicit_token)
            print(f'Importing {len(sources)} Script Server repo(s) (with a runners/ folder).')
            if other:
                print(f'Not imported, no runners/ folder: {", ".join(other)}')
    except ImportFailed as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    done, skipped, failed = [], [], []
    for owner, repo, branch, token_key in sources:
        print()
        print('=' * 72)
        print(f'{owner}/{repo} ({branch})', flush=True)
        print('=' * 72)
        try:
            summary = import_repo(gitea_url, owner, repo, branch, token_key, explicit_token,
                                  args.apply, require_runners=args.which == 'all')
        except ImportFailed as e:
            print(f'FAILED: {e}', flush=True)
            failed.append(f'{owner}/{repo}')
            continue
        if summary is None:
            print('Skipped: no runners/ folder, so nothing for Script Server.', flush=True)
            skipped.append(f'{owner}/{repo}')
            continue
        print(f'Result: {summary}', flush=True)
        done.append(summary)

    print()
    if done or not args.apply:
        finish(args.apply)
    for line in done:
        print(f'  {line}')
    parts = [f'{len(done)} repo(s) {"imported" if args.apply else "checked"}']
    if skipped:
        parts.append(f'{len(skipped)} skipped (no runners/ folder)')
    if failed:
        parts.append(f'{len(failed)} failed: ' + ', '.join(failed))
    print('SUMMARY: ' + ', '.join(parts) + ('' if args.apply else ' (dry run)'))
    if failed:
        sys.exit(1)


def finish(applied):
    if applied:
        print('Fixing execute permissions on imported scripts...')
        fix_permissions()
        print()
        print('Done. Refresh the browser to see new/updated/removed scripts - Script-Server')
        print('rereads conf/runners on each page load, no restart needed.')
    else:
        print('Dry run complete - re-run with --apply to actually sync these files.')


if __name__ == '__main__':
    main()
