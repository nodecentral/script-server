#!/usr/bin/env python3
# Name: secrets_manager.py
# Version: 2.1.0
# Description: Sets, updates, or deletes an entry in the categorized secrets
#              store (/app/data/secrets.json via scripts/shared/secrets_store.py)
#              - e.g. product "gitea" holding TOKEN, product "finnhub" holding
#              API_KEY. Pick an existing or suggested entry from the dropdown
#              (populated live by secrets_store.py) - that alone is enough,
#              product/key come from the selection itself. To create a new
#              entry (a new key under an existing product, or a brand new
#              product), pick "+ CREATE NEW ENTRY" and fill in New Product
#              (an existing product from the list, or type a new one, e.g.
#              Adobe) and New Key (e.g. API_KEY) - both are needed together,
#              in the same run as the Value. Description is optional free
#              text (what this secret is for / how it's used) - leave it
#              blank on an update and whatever was there before is kept, so
#              re-setting just the value never silently wipes a description
#              out. Deleting a "not set yet" entry that a script registered
#              itself (get_secret() on a miss) removes that placeholder - it
#              comes back if a script still asks for it. Deleting a set
#              secret leaves any placeholder alone, so a script that still
#              needs it keeps showing as "not set yet". Values are never echoed back - only a character count
#              confirms what was set. After every run (success or error) this
#              re-renders the current store (same view as Secrets Viewer) so
#              the result is immediately visible and the next entry can be
#              set right away without navigating anywhere. Run standalone
#              (./secrets_manager.py --entry
#              "+ CREATE NEW ENTRY (fill in New Product + New Key below)"
#              --new_product finnhub --new_key API_KEY --value secret123
#              --description "Used by X for Y") or from Script-Server.
#              2.1.0: --show (the form's Show field) narrows the Entry list to what still
#              needs a value or what's set; --show new creates an entry from New Product and
#              New Key, with no Entry pick needed.

import argparse
import html
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
from secrets_store import NEW_ENTRY_SENTINEL, delete_secret, remove_placeholder, set_secret  # noqa: E402
import secrets_viewer  # noqa: E402


def parse_entry(entry, new_product, new_key, show='all'):
    if show == 'new' or entry == NEW_ENTRY_SENTINEL:
        product = (new_product or '').strip()
        key = (new_key or '').strip()
        if not product or not key:
            return None, None, ('New Product and New Key are both required to create a new '
                                 'entry (e.g. Product: finnhub, Key: API_KEY).')
        return product, key, None

    if entry.startswith('--'):
        return None, None, 'Nothing to pick in this list - choose another Show option.'
    parts = [p.strip() for p in entry.split('|')]
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return None, None, f'Could not parse selected entry: {entry!r}'
    return parts[0], parts[1], None


def render_result(success, message):
    print(secrets_viewer.STYLE)
    banner_class = 'action-banner' if success else 'action-banner error'
    print(getattr(secrets_viewer, 'TEST_STYLE', ''))
    print(f'<div class="{banner_class}">{html.escape(message)}</div>')
    secrets_viewer.render_body()
    print(getattr(secrets_viewer, 'TEST_SCRIPT', ''))


def fail(message):
    render_result(False, message)
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--show', default=os.environ.get('PARAM_SHOW', 'all'),
                        choices=['all', 'not_set', 'set', 'new'])
    parser.add_argument('--entry', default=os.environ.get('PARAM_ENTRY', ''))
    parser.add_argument('--new_product', default=os.environ.get('PARAM_NEW_PRODUCT', ''))
    parser.add_argument('--new_key', default=os.environ.get('PARAM_NEW_KEY', ''))
    parser.add_argument('--action', default=os.environ.get('PARAM_ACTION', 'set'))
    parser.add_argument('--value', default=os.environ.get('PARAM_VALUE', ''))
    parser.add_argument('--description', default=os.environ.get('PARAM_DESCRIPTION', ''))
    args = parser.parse_args()

    if not args.entry and args.show != 'new':
        fail('No entry selected.')
        return

    product, key, error = parse_entry(args.entry, args.new_product, args.new_key, args.show)
    if error:
        fail(error)
        return

    if args.action == 'delete':
        if delete_secret(product, key):
            render_result(True, f'Deleted {product}.{key}')
        elif remove_placeholder(product, key):
            render_result(True, f'Removed placeholder {product}.{key} - it will come back if a '
                                'script still asks for it.')
        else:
            fail(f'No secret or script-registered placeholder found for {product}.{key} - nothing '
                 'to delete. (A placeholder from conf/secrets_defaults.json can only be removed by '
                 'editing that file.)')
        return

    if not args.value:
        fail('A value is required when action is "Set / Update value".')
        return

    set_secret(product, key, args.value, args.description)
    render_result(True, f'Set {product}.{key} ({len(args.value)} characters)')


if __name__ == '__main__':
    main()
