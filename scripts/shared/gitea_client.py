#!/usr/bin/env python3
# Shared module (not a standalone Script-Server script): Gitea API client + URL/token
# resolution, used by Import from Gitea's main script, its preload banner, and the live
# "repo"/"token" dropdowns.
#
# Both the Gitea URL and its token(s) live in the Secrets Store's "gitea" product (matching
# the paperless URL+TOKEN pattern) rather than as runner form fields - preload scripts get no
# parameter context at all (see CLAUDE.md), so a URL typed into the form could never reach the
# preload banner anyway; storing it means the preload, the dropdowns, and the main script all
# resolve the exact same value with no risk of drifting from a stale runner-JSON default.
# RESERVED_GITEA_KEYS marks key names under that product that are NOT tokens (currently just
# "URL") so the multi-token picker/dropdown never treats them as one.
#
# Token resolution: an explicit manually entered token always wins. Otherwise looks at the
# "gitea" product - if exactly one token is stored there it's auto-selected, if more than one
# a token_key must be given (see dropdown-tokens below - the runner's default for it comes from
# default-token, which pre-selects the most recently set one), and if none are stored, no token is
# used (public repo assumed - any Gitea API call that actually needs auth then fails with a
# clear message rather than a confusing generic one).
#
# API calls use Gitea's token auth header: `Authorization: token <token>`. Every failure mode
# (network unreachable, bad token, wrong URL, non-JSON response) is normalized into
# GiteaApiError with a message meant to be shown directly to a user - callers should never need
# to catch raw `requests` exceptions.
#
# Script Server repos (3.5.1): a repo is one if it has a top-level runners/ folder, the same rule
# the import itself applies. script_server_repos() asks Gitea's contents API, in parallel, and
# keeps each answer in /app/data/script_server/gitea_repo_kinds.json until the repo is pushed to
# again, so the banner and the Repo dropdown only pay for repos that changed. An answer Gitea
# couldn't give (None) counts as a Script Server repo: never hide a repo on a failed check.

import concurrent.futures
import json
import os
import sys
from datetime import datetime
from urllib.parse import quote

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secrets_store import AUTO_SENTINEL, get_secret, list_product_keys  # noqa: E402

REQUEST_TIMEOUT_SECONDS = 10
REPOS_PAGE_SIZE = 50
REPOS_MAX_PAGES = 20  # safety cap - 1000 repos is far beyond any real personal Gitea instance

RESERVED_GITEA_KEYS = {'URL'}
APP_ROOT = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
REPO_KINDS_PATH = os.path.join(APP_ROOT, 'data', 'script_server', 'gitea_repo_kinds.json')
# Which stored token is the default when there are several (a key NAME, never a token)
SETTINGS_PATH = os.path.join(APP_ROOT, 'data', 'script_server', 'gitea.json')
IMPORT_STATE_PATH = os.path.join(APP_ROOT, 'data', 'gitea_import_state.json')
REPO_INFO_VERSION = 2  # bump to re-read every repo's runners after changing what's cached
MAX_RUNNERS_READ = 40


class GiteaApiError(Exception):
    pass


def resolve_gitea_url():
    """Returns the configured Gitea base URL (no trailing slash). Raises GiteaApiError if
    none is set - the "gitea" product's reserved "URL" key, via Secrets Manager."""
    url = get_secret('gitea', 'URL', 'the Gitea instance Import from Gitea imports from')
    if not url:
        raise GiteaApiError('No Gitea URL configured - tap "gitea | URL" in Secrets Manager (under '
                             'Needs a value) and type it (e.g. http://10.0.0.41:3011).')
    return url.rstrip('/')


def list_gitea_tokens():
    """Keys under the "gitea" product that are actual tokens - excludes the reserved URL
    entry, so it's never offered as a fake "token" candidate."""
    return [(key, updated_at) for key, updated_at in list_product_keys('gitea')
            if key not in RESERVED_GITEA_KEYS]


def token_dropdown_line(key, updated_at):
    """The exact text dropdown-tokens prints for one stored token - also what default-token
    prints, since a list parameter's default has to match one of its values exactly."""
    return f'{key} | last set {updated_at}'


def most_recent_gitea_token():
    """(key, updated_at) of the most recently set token, or None if none is stored.
    updated_at is the Secrets Store's ISO timestamp, so string order is time order."""
    tokens = list_gitea_tokens()
    if not tokens:
        return None
    return max(tokens, key=lambda t: (t[1] or '', t[0]))


def _load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def default_gitea_token():
    """(key, updated_at) of the token used when none is picked: the one set as default (Import
    from Gitea's page), while it's still stored; else the most recently set. None if none."""
    tokens = list_gitea_tokens()
    if not tokens:
        return None
    chosen = _load_json(SETTINGS_PATH).get('default_token')
    for token in tokens:
        if token[0] == chosen:
            return token
    return max(tokens, key=lambda t: (t[1] or '', t[0]))


def set_default_token(key):
    if key not in [k for k, _ in list_gitea_tokens()]:
        raise GiteaApiError(f'gitea.{key} is not a stored Gitea token.')
    settings = _load_json(SETTINGS_PATH)
    settings['default_token'] = key
    _save_json(SETTINGS_PATH, settings)


def resolve_gitea_token(explicit_token, token_key):
    """Returns (token, source_description) - source_description is for logging/display only,
    never the token value itself. Raises GiteaApiError if the caller must resolve ambiguity
    (more than one token stored, none picked) or named a key that isn't actually stored."""
    if explicit_token:
        return explicit_token, 'the manually entered token field'

    stored = list_gitea_tokens()

    if token_key and token_key != AUTO_SENTINEL:
        # dropdown-tokens prints "KEY | last set <date>" - the selected value is that whole
        # line, not just the key, so pull the key back out before looking it up.
        key = token_key.split('|')[0].strip()
        # register=False: a miss here is a stale dropdown pick, not a secret any script needs.
        value = get_secret('gitea', key, register=False)
        if value is None:
            raise GiteaApiError(f'No stored Gitea token found for gitea.{key} - check Secrets Manager.')
        return value, f'gitea.{key} (Secrets Store)'

    if len(stored) == 1:
        key = stored[0][0]
        return get_secret('gitea', key), f'gitea.{key} (Secrets Store, auto-selected - only one stored)'

    if len(stored) > 1:
        # Several stored: the default one (set on Import from Gitea's page, else the newest)
        key = default_gitea_token()[0]
        return get_secret('gitea', key), f'gitea.{key} (Secrets Store, the default of {len(stored)} tokens)'

    return '', 'none (public repo assumed)'


def api_get(gitea_url, token, path):
    """GET <gitea_url>/api/v1<path>, authenticated if a token is given. Raises GiteaApiError
    with a clear, user-facing message on any failure - never raises a raw requests exception."""
    url = gitea_url.rstrip('/') + '/api/v1' + path
    headers = {'Authorization': f'token {token}'} if token else {}
    try:
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.exceptions.ConnectionError:
        raise GiteaApiError(f'Could not reach {gitea_url} - check the URL and that this Gitea '
                             'instance is reachable from the container.')
    except requests.exceptions.Timeout:
        raise GiteaApiError(f'{gitea_url} did not respond within {REQUEST_TIMEOUT_SECONDS}s.')
    except requests.exceptions.RequestException as e:
        raise GiteaApiError(f'Request to {gitea_url} failed: {e}')

    if response.status_code == 401:
        raise GiteaApiError('Gitea rejected the token (401 Unauthorized) - it may be invalid, '
                             'expired, or revoked.')
    if response.status_code == 403:
        raise GiteaApiError('Gitea denied access (403 Forbidden) - the token may be missing '
                             'required scopes.')
    if response.status_code == 404:
        raise GiteaApiError(f'Not found (404) at {path} - check the Gitea URL is correct.')
    if not response.ok:
        raise GiteaApiError(f'Gitea returned HTTP {response.status_code} for {path}.')

    try:
        return response.json()
    except ValueError:
        raise GiteaApiError(f'Gitea returned a non-JSON response for {path} - is the URL '
                             'actually a Gitea instance?')


def get_authenticated_user(gitea_url, token):
    """Returns the username the token authenticates as. Requires a token."""
    if not token:
        raise GiteaApiError('No token available to identify the authenticated user.')
    data = api_get(gitea_url, token, '/user')
    username = data.get('login')
    if not username:
        raise GiteaApiError('Gitea did not return a username for this token.')
    return username


def list_user_repos(gitea_url, token):
    """Returns a sorted list of 'owner/repo' full names accessible to this token - the user's
    own repos plus any orgs it belongs to. Requires a token. This is what lets Import from
    Gitea's repo dropdown skip a separate "owner" field entirely: each entry already carries
    its real owner exactly as Gitea itself resolves it for that token, not a guess."""
    if not token:
        raise GiteaApiError('No token available to list repos.')

    repos = []
    for page in range(1, REPOS_MAX_PAGES + 1):
        data = api_get(gitea_url, token, f'/user/repos?limit={REPOS_PAGE_SIZE}&page={page}')
        if not data:
            break
        repos.extend(data)
        if len(data) < REPOS_PAGE_SIZE:
            break

    return sorted({repo['full_name'] for repo in repos if repo.get('full_name')})


def list_user_repo_details(gitea_url, token):
    """Like list_user_repos(), but with what the Import from Gitea banner shows per repo:
    [{'full_name', 'updated_at' (datetime or None), 'default_branch'}], most recently updated
    first. Gitea's repo updated_at moves on every push, so it answers "is this the latest?"."""
    if not token:
        raise GiteaApiError('No token available to list repos.')

    repos = {}
    for page in range(1, REPOS_MAX_PAGES + 1):
        data = api_get(gitea_url, token, f'/user/repos?limit={REPOS_PAGE_SIZE}&page={page}')
        if not data:
            break
        for repo in data:
            full_name = repo.get('full_name')
            if full_name:
                repos[full_name] = {
                    'full_name': full_name,
                    'updated_at': parse_gitea_time(repo.get('updated_at')),
                    'default_branch': repo.get('default_branch') or 'main',
                    'description': (repo.get('description') or '').strip(),
                }
        if len(data) < REPOS_PAGE_SIZE:
            break

    return sorted(repos.values(),
                  key=lambda r: r['updated_at'].timestamp() if r['updated_at'] else 0,
                  reverse=True)


def _repo_api_url(gitea_url, full_name, path):
    owner, _sep, repo = full_name.partition('/')
    return f'{gitea_url.rstrip("/")}/api/v1/repos/{quote(owner, safe="")}/{quote(repo, safe="")}/{path}'


def _get(url, token):
    headers = {'Authorization': f'token {token}'} if token else {}
    return requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)


def has_runners_folder(gitea_url, token, full_name, branch):
    """True if the repo has a top-level runners/ folder on that branch, False if not, None if
    Gitea couldn't say (unreachable, refused)."""
    listing = _runners_listing(gitea_url, token, full_name, branch)
    return listing if listing is None else listing is not False


def _runners_listing(gitea_url, token, full_name, branch):
    """The runners/ folder's entries (a list), False if there's no such folder, None if Gitea
    couldn't say."""
    url = _repo_api_url(gitea_url, full_name, f'contents/runners?ref={quote(branch or "", safe="")}')
    try:
        response = _get(url, token)
    except requests.exceptions.RequestException:
        return None
    if response.status_code == 404:
        return False  # no such folder (or an empty repo)
    if not response.ok:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, list) else False  # a file called "runners" is a dict


def repo_info(gitea_url, token, full_name, branch):
    """What a repo offers Script Server, read from its runners/ folder: {'runners': bool,
    'category', 'categories', 'runner_count', 'summary'}; None if Gitea couldn't say.
    category is the one most of its runners use; summary is its Overview runner's summary."""
    listing = _runners_listing(gitea_url, token, full_name, branch)
    if listing is None:
        return None
    if listing is False:
        return {'runners': False}
    names = sorted(e.get('name') for e in listing
                   if e.get('type') == 'file' and str(e.get('name', '')).endswith('.json'))
    counts, summary = {}, ''
    for name in names[:MAX_RUNNERS_READ]:
        url = _repo_api_url(gitea_url, full_name,
                            f'raw/runners/{quote(name)}?ref={quote(branch or "", safe="")}')
        try:
            response = _get(url, token)
            runner = response.json() if response.ok else None
        except (requests.exceptions.RequestException, ValueError):
            runner = None
        if not isinstance(runner, dict):
            continue
        category = str(runner.get('category') or '').strip()
        if category:
            counts[category] = counts.get(category, 0) + 1
        is_overview = (str(runner.get('group') or '').strip().lower() == 'overview'
                       or str(runner.get('name') or '').endswith(' Overview'))
        if is_overview and not summary:
            summary = str(runner.get('summary') or '').strip() or _first_sentence(runner.get('description'))
    ordered = sorted(counts, key=lambda c: (-counts[c], c.lower()))
    return {'runners': True, 'category': ordered[0] if ordered else '', 'categories': ordered,
            'runner_count': len(names), 'summary': summary}


def _first_sentence(text):
    text = ' '.join(str(text or '').split())
    if not text:
        return ''
    end = text.find('. ')
    return text if end < 0 else text[:end + 1]


def _load_repo_kinds():
    return _load_json(REPO_KINDS_PATH)


def _save_repo_kinds(kinds):
    try:
        _save_json(REPO_KINDS_PATH, kinds)
    except OSError:
        pass  # only a cache: the next call checks again


def repo_infos(gitea_url, token, repos):
    """{full_name: repo_info() or None} for repos from list_user_repo_details(), cached per repo
    until its updated_at or default branch moves. A failed check (None) isn't cached."""
    kinds = _load_repo_kinds()
    base = gitea_url.rstrip('/')
    result, to_check = {}, []
    for repo in repos:
        stamp = repo['updated_at'].isoformat() if repo.get('updated_at') else ''
        key = f'{base}|{repo["full_name"]}'
        cached = kinds.get(key)
        if isinstance(cached, dict) and cached.get('updated_at') == stamp \
                and cached.get('branch') == repo['default_branch'] \
                and cached.get('version') == REPO_INFO_VERSION and isinstance(cached.get('info'), dict):
            result[repo['full_name']] = cached['info']
        else:
            to_check.append((key, repo, stamp))
    if to_check:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(to_check))) as pool:
            answers = list(pool.map(
                lambda item: repo_info(gitea_url, token, item[1]['full_name'],
                                       item[1]['default_branch']), to_check))
        for (key, repo, stamp), answer in zip(to_check, answers):
            result[repo['full_name']] = answer
            if answer is not None:
                kinds[key] = {'updated_at': stamp, 'branch': repo['default_branch'],
                              'version': REPO_INFO_VERSION, 'info': answer}
        _save_repo_kinds(kinds)
    return result


def script_server_repos(gitea_url, token, repos):
    """{full_name: True|False|None}: does each repo have a runners/ folder on its default
    branch? None when Gitea couldn't say. Cached, see repo_infos()."""
    return {name: (info['runners'] if info else None)
            for name, info in repo_infos(gitea_url, token, repos).items()}


def load_import_state(gitea_url):
    """{'owner/repo': state entry} for repos imported from this Gitea (gitea_import_state.json,
    written by Import from Gitea)."""
    result = {}
    for source_key, entry in _load_json(IMPORT_STATE_PATH).items():
        url, _, rest = source_key.partition('|')
        owner, _, repo = rest.partition('|')
        if url.rstrip('/') == gitea_url.rstrip('/') and isinstance(entry, dict):
            result[f'{owner}/{repo}'] = entry
    return result


def import_status(repo, entry):
    """'new' (not imported), 'newer' (Gitea has changes since, or imported before tracking) or
    'current'."""
    if entry is None:
        return 'new'
    imported = parse_gitea_time(entry.get('imported_at'))
    if imported is None or (repo.get('updated_at') and repo['updated_at'] > imported):
        return 'newer'
    return 'current'


def page_data():
    """Everything Import from Gitea's page shows, as one dict (gitea_client.py page-json). Never
    a token value: tokens are listed by key name."""
    data = {'url': None, 'user': None, 'tokens': [], 'default_token': None, 'repos': [],
            'other': [], 'error': None,
            # the Gitea token field's "use the default" value, which the page sends to the runner
            'auto_token_value': AUTO_SENTINEL}
    try:
        gitea_url = resolve_gitea_url()
    except GiteaApiError as e:
        data['error'] = {'kind': 'url', 'message': str(e), 'entry': 'gitea | URL'}
        return data
    data['url'] = gitea_url
    data['tokens'] = [{'key': k, 'updated_at': u} for k, u in list_gitea_tokens()]
    default = default_gitea_token()
    if not default:
        get_secret('gitea', 'TOKEN', 'needed to list and import repos from Gitea')  # placeholder
        data['error'] = {'kind': 'token', 'entry': 'gitea | TOKEN',
                         'message': 'No Gitea token is stored yet.'}
        return data
    data['default_token'] = default[0]
    token = get_secret('gitea', default[0], register=False) or ''
    try:
        data['user'] = get_authenticated_user(gitea_url, token)
        repos = list_user_repo_details(gitea_url, token)
    except GiteaApiError as e:
        data['error'] = {'kind': 'connect', 'message': str(e)}
        return data
    infos = repo_infos(gitea_url, token, repos)
    installed = load_import_state(gitea_url)
    for repo in repos:
        name = repo['full_name']
        info = infos.get(name)
        entry = installed.get(name)
        if info is not None and info.get('runners') is False and entry is None:
            data['other'].append(name)
            continue
        info = info or {}
        data['repos'].append({
            'full_name': name,
            'description': repo.get('description') or '',
            'updated_at': repo['updated_at'].isoformat() if repo.get('updated_at') else None,
            'default_branch': repo['default_branch'],
            'category': info.get('category') or '',
            'categories': info.get('categories') or [],
            'runner_count': info.get('runner_count'),
            'summary': info.get('summary') or '',
            'check_failed': not info,
            'status': import_status(repo, entry),
            'installed': None if entry is None else {
                'branch': entry.get('branch'), 'commit': entry.get('commit'),
                'imported_at': entry.get('imported_at'),
                'files': len(entry.get('scripts') or []) + len(entry.get('runners') or [])},
        })
    data['other'].sort()
    return data


def default_branch(gitea_url, token, full_name):
    """The repo's default branch, or None if Gitea can't say."""
    owner, _sep, repo = full_name.partition('/')
    try:
        data = api_get(gitea_url, token, f'/repos/{quote(owner, safe="")}/{quote(repo, safe="")}')
    except GiteaApiError:
        return None
    return data.get('default_branch') or None


def parse_gitea_time(value):
    """Gitea/git ISO-8601 timestamp ('2026-11-11T14:02:33Z' or with an offset) -> aware
    datetime in the container's local time zone (TZ from the compose file), or None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone()
    except ValueError:
        return None


def format_time(value):
    """'11 Nov 2026 14:02' (local time) for a datetime or ISO string; '' if unknown."""
    if isinstance(value, str):
        value = parse_gitea_time(value)
    return value.strftime('%d %b %Y %H:%M') if value else ''


def _cmd_dropdown_repos(args):
    # Only token_key, never an explicit manually-typed token: Script-Server hard-refuses to load
    # any runner where a "secure" parameter is referenced in another parameter's values.script
    # (raises "Unsupported parameter ... of type secure in values.script!" at config-load time,
    # confirmed on a real instance - not a runtime issue, the whole script fails to open). The
    # manual token field can still drive the actual import/clone step, just not this dropdown.
    if len(args) != 1:
        print('-- usage: dropdown-repos <token_key> --')
        return

    token_key = args[0]
    try:
        gitea_url = resolve_gitea_url()
        token, _source = resolve_gitea_token('', token_key)
        if not token:
            print('-- no Gitea token available - add one via Secrets Manager (a manually typed '
                  'token cannot drive this dropdown, only the actual import) --')
            return
        details = list_user_repo_details(gitea_url, token)
    except GiteaApiError as e:
        print(f'-- could not fetch repos: {e} --')
        return

    # Only Script Server repos (a runners/ folder; see script_server_repos above). A repo whose
    # check failed stays listed.
    kinds = script_server_repos(gitea_url, token, details)
    repos = sorted(r['full_name'] for r in details if kinds.get(r['full_name']) is not False)
    if not repos:
        print('-- no Script Server repos (with a runners/ folder) found for this token --')
        return

    for full_name in repos:
        print(full_name)


def _cmd_dropdown_tokens(_args):
    print(AUTO_SENTINEL)
    for key, updated_at in list_gitea_tokens():
        print(token_dropdown_line(key, updated_at))


def _cmd_page_json(_args):
    print(json.dumps(page_data()))


def _cmd_set_default_token(args):
    if len(args) != 1:
        print('Usage: gitea_client.py set-default-token <KEY>', file=sys.stderr)
        sys.exit(1)
    try:
        set_default_token(args[0])
    except GiteaApiError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
    print(json.dumps({'default_token': args[0]}))


def _cmd_default_token(_args):
    # The "Gitea Token" field's default (runner: "default": {"script": ...}): pre-selects the
    # stored token - the most recently set one if there are several - so the Repo dropdown fills
    # in straight away instead of waiting for a pick. Nothing stored -> the auto sentinel.
    # 3.6.0: the default token (set on Import from Gitea's page), else the newest
    default = default_gitea_token()
    print(token_dropdown_line(*default) if default else AUTO_SENTINEL)


def main():
    if len(sys.argv) < 2:
        print('Usage: gitea_client.py <dropdown-repos|dropdown-tokens|default-token|page-json|'
              'set-default-token KEY> [args...]',
              file=sys.stderr)
        sys.exit(1)

    command, rest = sys.argv[1], sys.argv[2:]
    commands = {
        'dropdown-repos': _cmd_dropdown_repos,
        'dropdown-tokens': _cmd_dropdown_tokens,
        'default-token': _cmd_default_token,
        'page-json': _cmd_page_json,
        'set-default-token': _cmd_set_default_token,
    }
    if command not in commands:
        print(f'Unknown command: {command}', file=sys.stderr)
        sys.exit(1)

    commands[command](rest)


if __name__ == '__main__':
    main()
