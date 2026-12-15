#!/usr/bin/env python3
# Shared module (not a standalone Script-Server script): a single categorized
# JSON store for API keys/tokens needed by other scripts - e.g. a "gitea"
# product holding a TOKEN, a "paperless" product holding a TOKEN - so
# unrelated scripts don't need to share one flat namespace of env vars.
#
# Terminology: a "product" is the service/product the secret belongs to
# (gitea, paperless, pushover, adobe...) and a "key" is the specific
# credential within it (TOKEN, URL, API_KEY...). Each product should be one
# real product/service - if you're tempted to create a grouping/topic
# product (e.g. an old "finance" product that held eight unrelated
# providers' keys), don't: give each provider its own product instead, one
# key each, so "product" always means exactly what it says. See ROADMAP.md's
# entry on this rename for why - a prior version of this store had a
# "finance" grouping and it caused real confusion.
#
# Consuming a secret from a Python script running under Script-Server:
#   import sys
#   sys.path.insert(0, '/app/scripts/shared')
#   from secrets_store import get_secret
#   api_key = get_secret('finnhub', 'API_KEY', 'used by Portfolio Prices')
#
# Consuming a secret from Lua/bash (or anything that can shell out):
#   python3 /app/scripts/shared/secrets_store.py get finnhub API_KEY "used by Portfolio Prices"
#   ... get sonarr API_KEY "used by X" --test-url '{URL}/api/v3/system/status' \
#       --test-header 'X-Api-Key: {API_KEY}'      (optional, see "Test spec" below)
# prints just the raw value to stdout (nothing else), exit code 1 if unset (and
# registers a placeholder, same as get_secret() - the purpose argument is optional) -
# same "shell out to a Python helper" pattern used for JSON in Lua elsewhere
# in this repo (see CLAUDE.md's "Lua has no JSON library" note).
#
# Storage: /app/data/secrets.json, plaintext, chmod 600 best-effort after
# every write. This is the same risk tier as a Docker environment block or a
# plain .env file already sitting on the NAS filesystem - not encrypted at
# rest. See CLAUDE.md's Secrets Store section before treating this as a
# vault for anything more sensitive than a home-lab API key/token.
#
# This module is also used directly as a dynamic dropdown's values.script:
# - `dropdown-entries` for Secrets Manager (conf/runners/secrets_manager.json)
# - `list-products` for Secrets Manager's "New Product" field (editable_list -
#   suggests existing products but still accepts a typed new one)
# - `dropdown-product <product>` for a runner that needs to let the user pick
#   among several stored keys for one product, e.g. Import from Gitea picking
#   which stored "gitea" token to use when more than one exists
#   (see conf/runners/import_from_gitea.json)
#
# Every script that consumes a secret owns preparing for it itself - there is no
# centralized scanner that guesses what a script needs from its source. Two
# per-script layers, both built on get_secret():
# - get_secret(product, key, purpose) self-registers a placeholder on a miss
#   (DISCOVERED_PATH below), so the missing secret shows up in Secrets
#   Manager's dropdown and Secrets Viewer's "Not Yet Configured" list, ready
#   for a value - the script's own request is what puts it there, so it's
#   always tied to a real, installed script asking for it.
# - missing_secret_banner_html() in the script's preload shows a banner naming
#   the exact "product | KEY" entry to pick from Secrets Manager's dropdown,
#   with a link that opens Secrets Manager (and registers the placeholder too,
#   since it goes through get_secret()) - before the script is even run.
#   Reference: scripts/preload/import_from_gitea.py.
# The workflow is always: placeholder written -> user picks it from the Entry
# dropdown -> types the value. Nothing a script shows ever sends the user to
# "+ CREATE NEW ENTRY" - that sentinel is only for ad hoc secrets no script
# asks for (see CLAUDE.md, "Real confusion", round 4).
#
# Test spec (3.5.0): a script that registers a secret should also say how to try it, so
# Secrets Viewer's Test button and Test a Secret can check it without code of their own:
#   get_secret('sonarr', 'API_KEY', 'used by Media Scan',
#              test={'url': '{URL}/api/v3/system/status', 'headers': {'X-Api-Key': '{API_KEY}'}})
# {KEY} is replaced by that key of the same product (URL-encoded inside the query string). One
# read-only GET: a 2xx answer means it works, 401/403 means the key was refused. Optional
# 'expect': text the reply must contain. conf/secrets_defaults.json entries may carry the same
# "test" object. Never put a real value in a spec - only {KEY} placeholders.

import html
import json
import os
import sys
import time

# SCRIPT_SERVER_APP_ROOT moves /app (tests run scripts against a temporary one)
APP_ROOT = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
STORE_PATH = os.path.join(APP_ROOT, 'data', 'secrets.json')

# Since v2.0.0 Secrets Manager is a placement=settings runner: it lives in admin.html's Settings
# tab bar (route /settings/<encodeURIComponent(name)>), no longer in the user view's sidebar -
# its runner "name" is literally "Secrets Manager". Script-Server's router can also pre-fill form
# fields from a query string ("predefinedParameters"); links built here deliberately don't use
# that - see secrets_manager_link().
SECRETS_MANAGER_HASH = 'Secrets%20Manager'
SECRETS_MANAGER_PAGE = 'admin.html#/settings/'

# The "expected secrets" checklist - product/key/description entries this fork already has (or
# expects to have) a consuming script for, so Secrets Manager's dropdown and Secrets Viewer can
# surface them BEFORE a value is ever set. Shipped as checked-in DATA (this file, not code) so
# it's visible/diffable in git and editable without touching secrets_store.py - deliberately kept
# separate from /app/data/secrets.json (the real, gitignored, NAS-local values) so a fresh git
# pull can add new known integrations without ever touching or clobbering real stored values.
# Add an entry here whenever a script is wired to call get_secret() for a product/key that isn't
# in this list yet.
KNOWN_INTEGRATIONS_PATH = os.path.join(APP_ROOT, 'conf', 'secrets_defaults.json')

# Placeholders self-registered at runtime by get_secret() on a miss - {product: {key:
# {first_seen, requested_by: {script: purpose}}}}. NAS-local and gitignored, alongside
# secrets.json, rather than written into conf/secrets_defaults.json: that file is checked into
# git and hand-curated, so a later git pull/deploy of it would silently wipe any entry
# auto-written there. Holds no secret values at all (names + purpose text only) - the only thing
# that needs protecting is a value, and values only ever live in STORE_PATH.
DISCOVERED_PATH = os.path.join(APP_ROOT, 'data', 'secrets_discovered.json')

# Deliberately loud and self-explanatory, not just "-- new entry --": Script-Server has no way to
# hide the New Product/New Key fields unless this exact sentinel is picked, so the dropdown option
# itself has to carry the instruction rather than relying on a field description the user may not
# read. New Product is an editable_list (see list-products below) so an existing product can be
# picked instead of retyped - this sentinel covers both "add a key to an existing product" and
# "create a brand new product", since either way the two fields below are just Product + Key now.
NEW_ENTRY_SENTINEL = '+ CREATE NEW ENTRY (fill in New Product + New Key below)'

# Sentinel for a dropdown scoped to one product (see list_product_keys/dropdown-product) - means
# "don't pick a specific stored key, let the caller decide" (e.g. Import from Gitea falls back to
# a manually entered token, or auto-selects if exactly one is stored under that product).
AUTO_SENTINEL = '-- auto (manual token field, or the only stored one) --'


def load_store():
    if not os.path.exists(STORE_PATH):
        return {}
    with open(STORE_PATH) as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def save_store(store):
    os.makedirs(os.path.dirname(STORE_PATH), exist_ok=True)
    tmp_path = STORE_PATH + '.tmp'
    with open(tmp_path, 'w') as f:
        json.dump(store, f, indent=2, sort_keys=True)
    os.replace(tmp_path, STORE_PATH)
    try:
        os.chmod(STORE_PATH, 0o600)
    except OSError:
        pass  # best-effort - same QNAP bind-mount chmod caveat as elsewhere in this repo


def load_known_integrations():
    """Returns (product, key, description) tuples from the checked-in defaults file
    (KNOWN_INTEGRATIONS_PATH) - the "expected secrets" checklist. Missing/unreadable file is
    treated as an empty checklist, not an error - this file is optional data, never required for
    the store itself to work."""
    if not os.path.exists(KNOWN_INTEGRATIONS_PATH):
        return []
    with open(KNOWN_INTEGRATIONS_PATH) as f:
        try:
            entries = json.load(f)
        except json.JSONDecodeError:
            return []
    return [
        (entry['product'], entry['key'], entry.get('description', ''))
        for entry in entries
        if 'product' in entry and 'key' in entry
    ]


def get_secret(product, key, purpose='', register=True, test=None):
    """Returns the raw secret value, or None if the product/key doesn't exist.

    On a miss, also self-registers a placeholder (see register_placeholder()) so the secret shows
    up in Secrets Manager/Viewer ready to be filled in - pass a short purpose (what it's needed
    for) so whoever fills it in knows why. Pass register=False only for a lookup that isn't a real
    requirement, e.g. resolving a key the user just picked from a dropdown of existing keys (a miss
    there means a stale pick, not a secret any script needs).

    test: optional test spec (see "Test spec" in the header), recorded with the placeholder - or,
    for a secret that is already set, recorded once so its Test button appears."""
    store = load_store()
    entry = store.get(product, {}).get(key)
    value = entry.get('value') if entry else None
    if value is None and register:
        register_placeholder(product, key, purpose, test=test)
    elif test and register:
        record_test_spec(product, key, test)
    return value


def valid_test_spec(spec):
    """The spec cleaned up ({'url', 'headers', 'expect'}), or None if it isn't usable."""
    if not isinstance(spec, dict):
        return None
    url = spec.get('url')
    if not isinstance(url, str) or not (url.startswith(('http://', 'https://', '{'))):
        return None
    headers = spec.get('headers') or {}
    if not isinstance(headers, dict) or not all(isinstance(v, str) for v in headers.values()):
        return None
    result = {'url': url, 'headers': {str(k): v for k, v in headers.items()}}
    if isinstance(spec.get('expect'), str) and spec['expect']:
        result['expect'] = spec['expect']
    return result


def record_test_spec(product, key, test):
    """Stores a test spec next to the placeholder record (only when it changed). Never raises."""
    try:
        spec = valid_test_spec(test)
        if spec is None:
            return
        discovered = load_discovered()
        entry = discovered.setdefault(product, {}).setdefault(key, {})
        if entry.get('test') == spec:
            return
        entry['test'] = spec
        _save_discovered(discovered)
    except Exception:
        pass


def test_spec(product):
    """The test spec for a product, from conf/secrets_defaults.json first, then from what a
    script registered; None when nobody said how to test it."""
    if os.path.exists(KNOWN_INTEGRATIONS_PATH):
        try:
            with open(KNOWN_INTEGRATIONS_PATH) as f:
                for entry in json.load(f):
                    if entry.get('product') == product and valid_test_spec(entry.get('test')):
                        return valid_test_spec(entry['test'])
        except (OSError, ValueError, AttributeError):
            pass
    for _key, record in sorted(load_discovered().get(product, {}).items()):
        spec = valid_test_spec(record.get('test')) if isinstance(record, dict) else None
        if spec:
            return spec
    return None


def test_spec_keys(spec):
    """The keys a spec uses, in order: '{URL}/x?k={API_KEY}' -> ['URL', 'API_KEY']."""
    import re
    text = spec['url'] + ' ' + ' '.join(spec.get('headers', {}).values())
    keys = []
    for key in re.findall(r'\{([A-Za-z0-9_]+)\}', text):
        if key not in keys:
            keys.append(key)
    return keys


def _requesting_script():
    """Best-effort name of the script asking for a secret - the running Python entry point,
    relative to /app/scripts when it lives there (e.g. "notify.py", "preload/import_from_gitea.py").
    A Lua/bash shell-out runs this module's own CLI, so the real caller isn't knowable here."""
    path = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ''
    if not path or os.path.basename(path) == 'secrets_store.py':
        return 'a Lua/bash script (via secrets_store.py get)'
    scripts_dir = '/app/scripts/'
    return path[len(scripts_dir):] if path.startswith(scripts_dir) else os.path.basename(path)


def load_discovered():
    if not os.path.exists(DISCOVERED_PATH):
        return {}
    with open(DISCOVERED_PATH) as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def _save_discovered(discovered):
    os.makedirs(os.path.dirname(DISCOVERED_PATH), exist_ok=True)
    # Per-process tmp name: preloads and dropdown scripts can call get_secret() concurrently.
    tmp_path = f'{DISCOVERED_PATH}.{os.getpid()}.tmp'
    with open(tmp_path, 'w') as f:
        json.dump(discovered, f, indent=2, sort_keys=True)
    os.replace(tmp_path, DISCOVERED_PATH)


def register_placeholder(product, key, purpose='', requested_by=None, test=None):
    """Records that a script needs product.key, so it appears as a "not set yet" entry in
    Secrets Manager/Viewer. Only writes when something is actually new (a new product/key, a new
    requesting script, or a purpose where there was none), not on every miss. Never raises -
    this runs inside get_secret(), and failing to record a placeholder (e.g. run standalone with
    no /app/data) must never break the actual lookup."""
    if test:
        record_test_spec(product, key, test)
    try:
        requested_by = requested_by or _requesting_script()
        discovered = load_discovered()
        entry = discovered.setdefault(product, {}).setdefault(key, {})
        requesters = entry.setdefault('requested_by', {})
        if requested_by in requesters and (requesters[requested_by] or not purpose):
            return
        requesters[requested_by] = purpose or ''
        entry.setdefault('first_seen', time.strftime('%Y-%m-%d %H:%M:%S'))
        _save_discovered(discovered)
    except Exception:
        pass


def remove_placeholder(product, key):
    """Removes a self-registered placeholder. Returns True if one existed. A script that still
    calls get_secret() for it will simply register it again on its next run."""
    discovered = load_discovered()
    if product in discovered and key in discovered[product]:
        del discovered[product][key]
        if not discovered[product]:
            del discovered[product]
        _save_discovered(discovered)
        return True
    return False


def secrets_manager_link():
    """URL that opens Secrets Manager with nothing pre-filled. Deliberately NOT a query-string
    deep link: an earlier version pre-selected "+ CREATE NEW ENTRY" and filled in New Product/New
    Key, which bypassed the placeholder the script had just registered and had the user create
    the entry again by hand - the wrong workflow. The placeholder is already in the Entry
    dropdown; the banner names it and the user picks it there.

    Embed it with target="_top": a preload's html_iframe output is a same-origin <iframe> with no
    router of its own, so without it the link tries (and fails) to navigate the iframe itself.

    Points at admin.html (Settings), where Secrets Manager lives since v2.0.0 - so it only works
    for admins, the same people the server lets run Secrets Manager at all."""
    return f'/{SECRETS_MANAGER_PAGE}{SECRETS_MANAGER_HASH}'


def dropdown_entry_label(product, key):
    """How product.key starts in Secrets Manager's Entry dropdown ("product | KEY | ...") - what
    a banner tells the user to pick."""
    return f'{product} | {key}'


def is_placeholder_listed(product, key):
    """True if product.key currently shows as a "not set yet" entry in Secrets Manager."""
    return any(p == product and k == key for p, k, _d, _s in list_known_placeholders())


def missing_secret_banner_html(product, key, purpose=''):
    """Returns an HTML snippet warning that product.key isn't configured yet - naming the exact
    "product | KEY" entry to pick from Secrets Manager's Entry dropdown, with a link that opens
    Secrets Manager - or '' if it's already set, so a caller can just do `banner = missing_secret_banner_html(...);
    if banner: print(banner)`. Every script that needs a secret should check for it this way, in
    its own preload (see CLAUDE.md/SCRIPTING.md's Secrets Store section).

    Uses inline styles for a themed warning banner under html_iframe. Under plain "html" output
    format, Script-Server's own sanitizer strips both <style> blocks AND inline style=
    attributes (confirmed in CLAUDE.md's Output Formats section) - this degrades to plain,
    unstyled text there, but the link itself still works either way. Use html_iframe if the
    styling matters, matching this fork's existing "html can't do custom CSS" convention."""
    # Goes through get_secret() on purpose, so a preload showing this banner also registers the
    # placeholder - the secret is in Secrets Manager's dropdown before the script is ever run.
    if get_secret(product, key, purpose) is not None:
        return ''
    mono = 'font-family:\'Roboto Mono\',\'Courier New\',monospace;'
    purpose_html = f' - {html.escape(purpose)}' if purpose else ''
    link = (f'<a href="{secrets_manager_link()}" target="_top" style="font-weight:500;">'
            'Open Secrets Manager (Settings)</a>')
    if is_placeholder_listed(product, key):
        action = (f'It is listed in Secrets Manager under <i>Needs a value</i> - {link}, tap '
                  f'<b style="{mono}">{html.escape(dropdown_entry_label(product, key))}</b> '
                  'and type its value.')
    else:
        # Registration never raises, so a failed write only shows up here. Don't fall back to
        # "+ CREATE NEW ENTRY" - that's the workflow this replaced; the store needs fixing.
        action = ('It could not be added to Secrets Manager\'s list automatically - check that '
                  f'<span style="{mono}">{html.escape(DISCOVERED_PATH)}</span> is writable by '
                  'Script-Server.')
    return (
        '<div style="background:#ffebee;border-left:4px solid #c62828;border-radius:2px;'
        'padding:12px 16px;font-size:0.9rem;font-family:\'Roboto\',\'Helvetica Neue\',Arial,'
        'sans-serif;">'
        f'Missing secret: <span style="{mono}">'
        f'{html.escape(product)}.{html.escape(key)}</span>{purpose_html}. {action}'
        '</div>'
    )


def missing_secrets_banner_html(requirements):
    """Convenience wrapper for a script needing more than one secret. requirements: an iterable
    of (product, key) or (product, key, purpose) tuples. Returns the concatenated HTML for every
    one NOT yet configured - '' if everything's already set."""
    parts = []
    for product, key, *rest in requirements:
        banner = missing_secret_banner_html(product, key, rest[0] if rest else '')
        if banner:
            parts.append(banner)
    return '\n'.join(parts)


def set_secret(product, key, value, description=''):
    """Sets/updates a secret's value. A non-empty description overwrites any existing one; an
    empty description leaves whatever was already stored untouched, so updating just the value
    never silently wipes out a description set on a previous run."""
    store = load_store()
    entry = store.setdefault(product, {}).setdefault(key, {})
    entry['value'] = value
    entry['updated_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    if description:
        entry['description'] = description
    save_store(store)


def delete_secret(product, key):
    store = load_store()
    if product in store and key in store[product]:
        del store[product][key]
        if not store[product]:
            del store[product]
        save_store(store)
        return True
    return False


def list_products():
    return sorted(load_store().keys())


def list_product_keys(product):
    """Returns (key, updated_at) tuples for all keys currently set under one product."""
    entries = load_store().get(product, {})
    return sorted(
        [(key, entry.get('updated_at', '')) for key, entry in entries.items()],
        key=lambda e: e[0].lower(),
    )


def list_known_placeholders():
    """Every secret expected but not set yet - (product, key, description, source) tuples, where
    source is 'defaults' (curated, conf/secrets_defaults.json) or 'requested' (self-registered by
    a script's get_secret() call, DISCOVERED_PATH). Curated entries win on a duplicate - their
    description is hand-written - but a script that registered itself is still named alongside."""
    store = load_store()
    discovered = load_discovered()

    def requested_by_text(product, key):
        requesters = discovered.get(product, {}).get(key, {}).get('requested_by', {}) or {}
        return '; '.join(f'{script}: {purpose}' if purpose else script
                         for script, purpose in sorted(requesters.items()))

    result, seen = [], set()
    for product, key, description in load_known_integrations():
        if (product, key) in seen:
            continue
        seen.add((product, key))
        result.append((product, key, description, 'defaults'))
    for product, keys in discovered.items():
        for key, record in keys.items():
            # a record holding only a test spec (the secret was already set) isn't a request
            if not (isinstance(record, dict) and record.get('requested_by')):
                continue
            if (product, key) not in seen:
                seen.add((product, key))
                result.append((product, key, 'requested by ' + requested_by_text(product, key),
                               'requested'))
    return [entry for entry in result if entry[1] not in store.get(entry[0], {})]


def list_entries_metadata():
    """Returns (product, key, updated_at, value_length, description) tuples - never the raw
    value. description is whatever was entered via Secrets Manager, empty string if none."""
    store = load_store()
    result = []
    for product, keys in store.items():
        for key, entry in keys.items():
            value = entry.get('value', '')
            result.append((
                product, key, entry.get('updated_at', ''), len(value), entry.get('description', ''),
            ))
    return sorted(result, key=lambda e: (e[0].lower(), e[1].lower()))


def _cmd_get(args):
    test, headers, rest = None, {}, []
    i = 0
    while i < len(args):
        if args[i] in ('--test-url', '--test-header', '--test-expect') and i + 1 < len(args):
            option, argument = args[i], args[i + 1]
            if option == '--test-url':
                test = dict(test or {}, url=argument)
            elif option == '--test-expect':
                test = dict(test or {}, expect=argument)
            else:
                name, _sep, header_value = argument.partition(':')
                headers[name.strip()] = header_value.strip()
            i += 2
            continue
        rest.append(args[i])
        i += 1
    if test is not None:
        test['headers'] = headers
    if len(rest) not in (2, 3):
        print('Usage: secrets_store.py get <product> <key> [purpose] [--test-url URL] '
              '[--test-header "Name: value"] [--test-expect TEXT]', file=sys.stderr)
        sys.exit(1)
    args = rest
    purpose = args[2] if len(args) == 3 else ''
    value = get_secret(args[0], args[1], purpose, test=test)
    if value is None:
        print(f'No secret set for {args[0]}.{args[1]} - tap "{dropdown_entry_label(args[0], args[1])}" '
              'in Secrets Manager (under Needs a value) and type its value.', file=sys.stderr)
        sys.exit(1)
    print(value, end='')


def _cmd_list_products(_args):
    for product in list_products():
        print(product)


FILTERS = ('all', 'not_set', 'set', 'new')


def _cmd_default_filter(_args):
    """Secrets Manager's Show default: what still needs a value, if anything does."""
    print('not_set' if list_known_placeholders() else 'set')


def _cmd_dropdown_entries(args):
    # Four pipe-delimited fields, always in this order, even when description is empty (a
    # trailing " | " with nothing after it) - Secrets Manager's runner JSON relies on this fixed
    # shape via "copy_from" (segment 0 = product, 1 = key, 3 = description) to pre-fill New
    # Product/New Key/Description from whichever entry is picked. Don't fold description back
    # into the status text (segment 2) the way an earlier version did - that made it unreachable
    # as a clean segment for copy_from to pick out.
    #
    # Optional filter (3.5.0, Secrets Manager's Show field): all (the default, as before),
    # not_set, set, or new (only the create sentinel).
    which = args[0] if args and args[0] in FILTERS else 'all'
    if which in ('all', 'new'):
        print(NEW_ENTRY_SENTINEL)
    if which in ('all', 'set'):
        entries = list_entries_metadata()
        for product, key, updated_at, _length, description in entries:
            print(f'{product} | {key} | ✓ set - last updated {updated_at} | {description}')
        if which == 'set' and not entries:
            print('-- nothing set yet | | | ')
    if which in ('all', 'not_set'):
        placeholders = list_known_placeholders()
        for product, key, description, _source in placeholders:
            print(f'{product} | {key} | ○ not set yet | {description}')
        if which == 'not_set' and not placeholders:
            print('-- nothing waiting for a value | | | ')


def page_data():
    """Everything the Secrets page shows, never a value: one entry per product with its keys
    (set or not), and how it can be tested (secret_test.py, beside this folder)."""
    catalogue = {}
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import secret_test
        catalogue = secret_test.catalogue()
    except Exception:  # an older or missing Test a Secret: products just have no Test button
        pass
    products = {}

    def product_entry(product):
        info = catalogue.get(product, {})
        return products.setdefault(product, {
            'product': product, 'label': info.get('label') or product,
            'group': info.get('group') or 'Other', 'icon': info.get('icon') or '🔑',
            'testable': product in catalogue, 'keys': []})

    for product, key, updated_at, length, description in list_entries_metadata():
        product_entry(product)['keys'].append({
            'key': key, 'set': True, 'updated_at': updated_at, 'length': length,
            'description': description})
    for product, key, description, source in list_known_placeholders():
        product_entry(product)['keys'].append({
            'key': key, 'set': False, 'description': description, 'source': source})
    for entry in products.values():
        entry['keys'].sort(key=lambda k: k['key'].lower())
        entry['missing'] = sum(1 for k in entry['keys'] if not k['set'])
    ordered = sorted(products.values(), key=lambda e: (e['missing'] == 0, e['group'], e['label'].lower()))
    return {'products': ordered}


def _cmd_page_json(_args):
    print(json.dumps(page_data()))


def _cmd_set_json(_args):
    """Set one secret from JSON on stdin, {product, key, value, description}: the value never
    appears on a command line."""
    try:
        body = json.load(sys.stdin)
    except ValueError:
        print('Expected JSON on stdin', file=sys.stderr)
        sys.exit(1)
    product = str(body.get('product') or '').strip()
    key = str(body.get('key') or '').strip()
    value = body.get('value')
    if not product or not key or not isinstance(value, str) or value == '':
        print('product, key and a value are needed', file=sys.stderr)
        sys.exit(1)
    if '|' in product or '|' in key:
        print('product and key cannot contain "|"', file=sys.stderr)
        sys.exit(1)
    set_secret(product, key, value, str(body.get('description') or '').strip())
    print(json.dumps({'product': product, 'key': key}))


def _cmd_delete(args):
    if len(args) != 2:
        print('Usage: secrets_store.py delete <product> <key>', file=sys.stderr)
        sys.exit(1)
    removed = delete_secret(args[0], args[1])
    if not removed:
        remove_placeholder(args[0], args[1])
    print(json.dumps({'removed': removed}))


def _cmd_dropdown_product(args):
    if len(args) != 1:
        print('Usage: secrets_store.py dropdown-product <product>', file=sys.stderr)
        sys.exit(1)
    product = args[0]
    print(AUTO_SENTINEL)
    for key, updated_at in list_product_keys(product):
        print(f'{key} | last set {updated_at}')


def main():
    if len(sys.argv) < 2:
        print('Usage: secrets_store.py <get|list-products|dropdown-entries [filter]|default-filter|'
              'dropdown-product> [args...]',
              file=sys.stderr)
        sys.exit(1)

    command, rest = sys.argv[1], sys.argv[2:]
    commands = {
        'get': _cmd_get,
        'list-products': _cmd_list_products,
        'dropdown-entries': _cmd_dropdown_entries,
        'default-filter': _cmd_default_filter,
        'dropdown-product': _cmd_dropdown_product,
        'page-json': _cmd_page_json,
        'set-json': _cmd_set_json,
        'delete': _cmd_delete,
    }
    if command not in commands:
        print(f'Unknown command: {command}', file=sys.stderr)
        sys.exit(1)

    commands[command](rest)


if __name__ == '__main__':
    main()
