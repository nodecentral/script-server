#!/usr/bin/env python3
# Name: form_demo_rules.py
# Version: 1.0.1
# Description: Form demo (Script Server 3.3.0): one field for each kind of visible_if rule, with
#              the rule written in the field's hint. Prints what it received and changes nothing.
#              Run standalone: ./form_demo_rules.py
import os
import re

FIELDS = ['COLOUR', 'SHADE', 'WARM_NOTE', 'NOT_RED', 'NOTE', 'NOTE_PUBLIC', 'DARK_BLUE', 'EITHER', 'FOLDER', 'FILE']


def own_version():
    with open(os.path.abspath(__file__), encoding='utf-8') as f:
        for line in f:
            match = re.match(r'#\s*Version\s*:\s*(\S+)', line)
            if match:
                return match.group(1)
    return '?'


def main():
    print(f'\033[1;34mForm Demo: Rules {own_version()}\033[0m  \033[90m(changes nothing)\033[0m', flush=True)
    print('', flush=True)
    for name in FIELDS:
        value = os.environ.get('PARAM_' + name)
        if value is None:
            print(f'  \033[90m--  {name.lower():<12} not sent (hidden, or left empty)\033[0m', flush=True)
        else:
            print(f'  \033[1;32mOK\033[0m  {name.lower():<12} \033[36m{value!r}\033[0m', flush=True)


if __name__ == '__main__':
    main()
