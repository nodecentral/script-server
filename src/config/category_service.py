"""
Sidebar categories - the top level of the user view's Category > Group > Script hierarchy.

A runner names its category with a plain `"category": "Finance"` field. Everything about how a
category LOOKS (its icon, its position in the rail) lives in one central file,
conf/categories.json, so scripts imported from different Gitea repos into the same category can
never disagree about its icon.

conf/categories.json is user content (seeded fill-if-missing by the Docker entrypoint, never
overwritten by an image upgrade), and this service also writes to it: whenever a runner uses a
category the file doesn't know yet - a script created through the admin form, a runner arriving
via Import from Gitea, a file copied in by hand - the category is appended the next time the script
list is loaded. It gets the icon the image's own copy of categories.json has for it, if any (3.1.0;
before, a category the image knew, like Energy, still arrived on an older install with the generic
icon), else the default icon. An admin can then change it, in the file or in Settings >
Customisation (admin_view/save_admin, 3.3.0). Loading the script list never changes or removes an
existing entry; only save_admin, the admin's own edit, does.

Category names match case-insensitively ("finance" in a runner lands in "Finance"), and the
spelling in categories.json is the one shown, so a casing slip in one repo doesn't split a
category in two.
"""

import json
import logging
import os
import re
import shutil
import threading
from typing import Iterable, List, Optional

LOGGER = logging.getLogger('script_server.category_service')

CATEGORIES_FILE = 'categories.json'

# Material Icons ligature names - checked against the bundled material-design-icons@3.0.1 font
# (see CLAUDE.md's note on invalid icon names). Any icon value that isn't a lowercase ligature
# name is rendered as plain text instead, which is how "£" works for Finance.
FALLBACK_DEFAULT_ICON = 'label'
FALLBACK_UNCATEGORISED = {'name': 'Uncategorised', 'icon': 'label_outline'}


def _normalize_name(name):
    if name is None:
        return None
    name = str(name).strip()
    return name if name else None


def _serialize(content):
    """json.dumps(indent=2), except each entry of the 'categories' list stays on one line - the
    hand-edited layout the file ships with, so an automatic append doesn't reflow the whole file
    and the git/NAS diff shows just the added line."""
    lines = ['{']
    items = list(content.items())
    for index, (key, value) in enumerate(items):
        comma = ',' if index < len(items) - 1 else ''
        key_json = json.dumps(key, ensure_ascii=False)
        if (key == 'categories') and isinstance(value, list) and value:
            entries = [json.dumps(entry, ensure_ascii=False) for entry in value]
            lines.append('  ' + key_json + ': [')
            lines.extend('    ' + entry + (',' if i < len(entries) - 1 else '') for i, entry in enumerate(entries))
            lines.append('  ]' + comma)
        else:
            value_json = json.dumps(value, ensure_ascii=False, indent=2).replace('\n', '\n  ')
            lines.append('  ' + key_json + ': ' + value_json + comma)
    lines.append('}')
    return '\n'.join(lines) + '\n'


LIGATURE = re.compile(r'^[a-z0-9_]+$')   # the sidebar's rule (isLigatureIcon in categories.js)


class InvalidCategoriesException(Exception):
    pass


def codepoints_file():
    """The icon font's list of icon names: copied into the image by the Dockerfile, or the web
    build's node_modules when running from a checkout. None if neither exists."""
    candidates = [
        os.path.join(os.environ.get('DEFAULTS_DIR', '/app/defaults'), 'material-icons-codepoints'),
        os.path.join(os.path.dirname(__file__), '..', '..', 'web-src', 'node_modules',
                     'material-design-icons', 'iconfont', 'codepoints'),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def known_icon_names():
    path = codepoints_file()
    if path is None:
        return None
    with open(path, encoding='utf-8') as f:
        return {line.split()[0] for line in f if line.strip()}


def check_icon(icon, names=None):
    """A Material Icons name the font has, or one or two characters (e.g. £ or an emoji)."""
    icon = _normalize_name(icon)
    if icon is None:
        raise InvalidCategoriesException('An icon is empty')
    if LIGATURE.match(icon):
        if (names is not None) and (icon not in names):
            raise InvalidCategoriesException('"' + icon + '" is not in the icon font, so it would show blank')
    elif len(icon) > 2:
        raise InvalidCategoriesException('"' + icon + '" is text, and only one character fits the icon box')
    return icon


def default_categories_file():
    """The image's own copy of categories.json (the entrypoint's DEFAULTS_DIR, /app/defaults)."""
    return os.path.join(os.environ.get('DEFAULTS_DIR', '/app/defaults'), 'conf', CATEGORIES_FILE)


def _read_known_icons(path) -> dict:
    """{lowercased name: icon} from a categories.json; {} if it's missing or unreadable."""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = json.load(f)
        icons = {}
        for entry in content.get('categories') or []:
            name = _normalize_name(entry.get('name')) if isinstance(entry, dict) else None
            icon = _normalize_name(entry.get('icon')) if name else None
            if icon:
                icons.setdefault(name.lower(), icon)
        return icons
    except Exception:
        return {}


class CategoryService:
    def __init__(self, conf_folder, defaults_file=None):
        self._path = os.path.join(conf_folder, CATEGORIES_FILE)
        self._defaults_file = defaults_file
        self._lock = threading.Lock()

    def _read_file(self) -> Optional[dict]:
        if not os.path.exists(self._path):
            return None

        try:
            with open(self._path, 'r', encoding='utf-8') as f:
                content = json.load(f)
            if not isinstance(content, dict):
                raise ValueError('top level must be a JSON object')
            return content
        except Exception:
            LOGGER.exception('Cannot read ' + self._path + ', using built-in category defaults')
            return None

    def _write_file(self, content):
        try:
            tmp_path = self._path + '.tmp'
            with open(tmp_path, 'w', encoding='utf-8') as f:
                f.write(_serialize(content))
            os.replace(tmp_path, self._path)
            return True
        except Exception:
            LOGGER.exception('Cannot update ' + self._path + ' with newly used categories')
            return False

    def resolve(self, used_categories: Iterable[Optional[str]]):
        """
        Makes sure every category in used_categories has an entry in categories.json (appending
        missing ones with the default icon) and returns everything the sidebar needs:

        {
          'categories': [{'name': 'Finance', 'icon': '£'}, ...],   # in file order
          'uncategorised': {'name': 'Uncategorised', 'icon': 'label_outline'},
          'aliases': {'finance': 'Finance', ...}                     # lowercased -> display name
        }
        """
        with self._lock:
            file_content = self._read_file()
            can_write = file_content is not None or not os.path.exists(self._path)
            content = file_content if file_content is not None else {}

            categories = content.get('categories')
            if not isinstance(categories, list):
                categories = []

            valid_categories = []
            for entry in categories:
                if not isinstance(entry, dict):
                    continue
                name = _normalize_name(entry.get('name'))
                if name is None:
                    continue
                valid_categories.append(entry)

            default_icon = _normalize_name(content.get('default_icon')) or FALLBACK_DEFAULT_ICON

            uncategorised = content.get('uncategorised')
            if not isinstance(uncategorised, dict):
                uncategorised = {}
            uncategorised = {
                'name': _normalize_name(uncategorised.get('name')) or FALLBACK_UNCATEGORISED['name'],
                'icon': _normalize_name(uncategorised.get('icon')) or FALLBACK_UNCATEGORISED['icon'],
            }

            aliases = {}
            for entry in valid_categories:
                name = _normalize_name(entry['name'])
                aliases.setdefault(name.lower(), name)

            added = []
            known_icons = None
            for used in used_categories:
                name = _normalize_name(used)
                if (name is None) or (name.lower() in aliases):
                    continue
                # A runner explicitly saying "Uncategorised" just means no category
                if name.lower() == uncategorised['name'].lower():
                    continue

                if known_icons is None:
                    known_icons = _read_known_icons(self._defaults_file) if self._defaults_file else {}
                new_entry = {'name': name, 'icon': known_icons.get(name.lower(), default_icon)}
                valid_categories.append(new_entry)
                categories.append(new_entry)
                aliases[name.lower()] = name
                added.append(name + ' (icon "' + new_entry['icon'] + '")')

            if added and can_write:
                content['categories'] = categories
                if self._write_file(content):
                    LOGGER.info('Added new categories to ' + self._path + ': ' + ', '.join(added))

            result_categories = []
            for entry in valid_categories:
                result_categories.append({
                    'name': _normalize_name(entry['name']),
                    'icon': _normalize_name(entry.get('icon')) or default_icon
                })

            return {
                'categories': result_categories,
                'uncategorised': uncategorised,
                'aliases': aliases
            }

    def lookup_icons(self, names) -> dict:
        """{name: icon} for category names, without changing the file: its icon, else the
        image's own, else the default (Import from Gitea's repo cards, 3.6.0)."""
        content = self._read_file() or {}
        default_icon = _normalize_name(content.get('default_icon')) or FALLBACK_DEFAULT_ICON
        icons = {}
        for entry in content.get('categories') or []:
            if isinstance(entry, dict) and _normalize_name(entry.get('name')):
                icons.setdefault(_normalize_name(entry['name']).lower(),
                                 _normalize_name(entry.get('icon')) or default_icon)
        known = _read_known_icons(self._defaults_file) if self._defaults_file else {}
        result = {}
        for name in names:
            clean = _normalize_name(name)
            if clean:
                result[name] = icons.get(clean.lower()) or known.get(clean.lower()) or default_icon
        return result

    # --- the admin Customisation tab (3.3.0) ---

    def admin_view(self, used_categories, usage) -> dict:
        """Categories in rail order, each with the scripts using it and the image's own icon for it.
        used_categories: the category names runners give; usage: {lowercased name: [script names]}"""
        resolved = self.resolve(used_categories)
        with self._lock:
            content = self._read_file() or {}
        default_icon = _normalize_name(content.get('default_icon')) or FALLBACK_DEFAULT_ICON
        image_icons = _read_known_icons(self._defaults_file) if self._defaults_file else {}

        return {
            'categories': [{
                'name': entry['name'],
                'icon': entry['icon'],
                'scripts': sorted(usage.get(entry['name'].lower(), [])),
                'imageIcon': image_icons.get(entry['name'].lower())
            } for entry in resolved['categories']],
            'uncategorised': {**resolved['uncategorised'],
                              'scripts': sorted(usage.get(resolved['uncategorised']['name'].lower(), []))},
            'defaultIcon': default_icon
        }

    def save_admin(self, entries, usage, uncategorised_icon=None) -> None:
        """Replaces the category list (order, names, icons) with entries [{name, icon}]. A category
        still used by a script can't be removed: the next script list would only add it back."""
        if not isinstance(entries, list):
            raise InvalidCategoriesException('Categories should be a list')

        names = known_icon_names()
        new_categories = []
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise InvalidCategoriesException('Each category should be an object')
            name = _normalize_name(entry.get('name'))
            if name is None:
                raise InvalidCategoriesException('A category has no name')
            if len(name) > 40:
                raise InvalidCategoriesException('"' + name + '" is too long (40 characters at most)')
            if name.lower() in seen:
                raise InvalidCategoriesException('"' + name + '" is listed twice')
            seen.add(name.lower())
            new_categories.append({'name': name, 'icon': check_icon(entry.get('icon'), names)})

        with self._lock:
            content = self._read_file()
            if content is None:
                if os.path.exists(self._path):
                    raise InvalidCategoriesException(
                        self._path + ' is not valid JSON: fix or delete it (the image re-creates it on restart)')
                content = {}

            uncategorised_name = FALLBACK_UNCATEGORISED['name']
            if isinstance(content.get('uncategorised'), dict):
                uncategorised_name = _normalize_name(content['uncategorised'].get('name')) or uncategorised_name
            if uncategorised_name.lower() in seen:
                raise InvalidCategoriesException('"' + uncategorised_name + '" is the name for scripts with no category')

            for old in content.get('categories') or []:
                old_name = _normalize_name(old.get('name')) if isinstance(old, dict) else None
                if (old_name is None) or (old_name.lower() in seen):
                    continue
                users = usage.get(old_name.lower()) or []
                if users:
                    shown = ', '.join(sorted(users)[:5]) + (' and more' if len(users) > 5 else '')
                    raise InvalidCategoriesException(
                        '%s is used by %d script(s) (%s), so it would come straight back. Move those scripts '
                        'to another category first.' % (old_name, len(users), shown))

            content['categories'] = new_categories
            if uncategorised_icon is not None:
                uncategorised = content.get('uncategorised')
                if not isinstance(uncategorised, dict):
                    uncategorised = dict(FALLBACK_UNCATEGORISED)
                uncategorised['icon'] = check_icon(uncategorised_icon, names)
                content['uncategorised'] = uncategorised

            if os.path.exists(self._path):
                shutil.copy2(self._path, self._path + '.bak')
            if not self._write_file(content):
                raise InvalidCategoriesException('Could not write ' + self._path)

        LOGGER.info('Categories saved from the Customisation tab: ' +
                    ', '.join(c['name'] + ' (' + c['icon'] + ')' for c in new_categories))

    @staticmethod
    def canonical_name(category, resolved) -> Optional[str]:
        name = _normalize_name(category)
        if name is None:
            return None
        return resolved['aliases'].get(name.lower())


def to_external(resolved) -> dict:
    return {
        'categories': resolved['categories'],
        'uncategorised': resolved['uncategorised']
    }
