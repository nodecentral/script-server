#!/usr/bin/env python3
# Shared helper (not a standalone Script-Server script): prints one optional
# package per line, "name | description | type", for use as a dynamic
# "multiselect" parameter's values.script. Name/description lead since
# they're what matters when picking a package; type (apt/pip) trails since
# it's just install-mechanism detail. Usage: list_optional_packages.py
# --json (3.6.0): every package, optional and in the image, with whether it's installed now,
# for the Install Package page. "value" is the line Install Package's form takes.

import json
import os
import shutil
import subprocess
import sys

APP_ROOT = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
MANIFEST_PATH = os.path.join(APP_ROOT, 'conf', 'capabilities.json')
INSTALLED_PATH = os.path.join(APP_ROOT, 'data', 'installed_extras.json')


def _load(path):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def installed_now(kind, name):
    """True/False, or None when it can't be told (no dpkg-query, say)."""
    if kind == 'pip':
        try:
            from importlib import metadata
            metadata.version(name)
            return True
        except Exception:
            return False
    if kind == 'apt' and shutil.which('dpkg-query'):
        result = subprocess.run(['dpkg-query', '-W', '-f=${Status}', name],
                                capture_output=True, text=True)
        return result.returncode == 0 and 'install ok installed' in result.stdout
    return None


def page_data():
    manifest = _load(MANIFEST_PATH)
    recorded = _load(INSTALLED_PATH)
    packages = []
    for section, optional in (('optional', True), ('preinstalled', False)):
        for kind, entries in (manifest.get(section) or {}).items():
            for pkg in entries or []:
                name = pkg.get('name')
                if not name:
                    continue
                record = recorded.get(f'{kind}:{name}') or {}
                packages.append({
                    'name': name, 'kind': kind, 'description': pkg.get('description', ''),
                    'icon': pkg.get('icon') or '', 'optional': optional,
                    'installed': True if not optional else installed_now(kind, name),
                    'installed_at': record.get('installed_at'),
                    'kept': kind != 'apt',
                    'value': f"{name} | {pkg.get('description', '')} | {kind}" if optional else None,
                })
    return {'packages': packages}


def main():
    if '--json' in sys.argv[1:]:
        print(json.dumps(page_data()))
        return
    with open(MANIFEST_PATH) as f:
        manifest = json.load(f)

    optional = manifest.get('optional', {})

    for pkg in optional.get('apt', []):
        print(f"{pkg['name']} | {pkg.get('description', '')} | apt")

    for pkg in optional.get('pip', []):
        print(f"{pkg['name']} | {pkg.get('description', '')} | pip")


if __name__ == '__main__':
    main()
