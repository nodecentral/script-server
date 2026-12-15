#!/usr/bin/env python3
# Name: form_demo_fields.py
# Version: 1.0.1
# Description: Form demo (Script Server 3.3.0): every kind of input with a label, hint,
#              placeholder and (i) description. Prints what it received and changes nothing.
#              Run standalone: ./form_demo_fields.py
import os
import re
import sys

FIELDS = ['TITLE', 'COUNT', 'SIZE', 'TAGS', 'URGENT', 'REASON', 'NOTES', 'COLOUR', 'HOST', 'FILE', 'EXTRA_TAG_NOTE']


def own_version():
    with open(os.path.abspath(__file__), encoding='utf-8') as f:
        for line in f:
            match = re.match(r'#\s*Version\s*:\s*(\S+)', line)
            if match:
                return match.group(1)
    return '?'


def main():
    print(f'\033[1;34mForm Demo: Field Types {own_version()}\033[0m  \033[90m(changes nothing)\033[0m', flush=True)
    print('', flush=True)
    not_sent = []
    for name in FIELDS:
        value = os.environ.get('PARAM_' + name)
        if value is None:
            not_sent.append(name.lower())
        else:
            print(f'  \033[1;32mOK\033[0m  \033[36mPARAM_{name}\033[0m={value!r}', flush=True)
    print('', flush=True)
    print('\033[90mNot sent:\033[0m ' + (', '.join(not_sent) or 'nothing'), flush=True)
    print('\033[90mArguments:\033[0m ' + (' '.join(sys.argv[1:]) or '(none)'), flush=True)


if __name__ == '__main__':
    main()
