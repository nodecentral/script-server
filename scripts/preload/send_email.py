#!/usr/bin/env python3
# Name: preload/send_email.py
# Version: 1.0.0
# Description: preload_script for conf/runners/send_email.json - says whether email is set up
#              (the smtp entries in the Secrets Store) and where mail goes by default. Each
#              missing entry is registered as a placeholder in Secrets Manager. Read-only, no
#              network: Test a Secret's Email check is the one that logs in.

import html
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
from secrets_store import get_secret, missing_secrets_banner_html  # noqa: E402

PURPOSE = 'used by Send Email and email reports'
KEYS = ['HOST', 'USERNAME', 'PASSWORD', 'TO']


def main():
    banner = missing_secrets_banner_html([('smtp', key, PURPOSE) for key in KEYS])
    if banner:
        print(banner)
        return
    host = get_secret('smtp', 'HOST', register=False)
    to = get_secret('smtp', 'TO', register=False)
    sender = get_secret('smtp', 'FROM', register=False) or get_secret('smtp', 'USERNAME', register=False)
    print(f'<p>Email is set up: sending through <b>{html.escape(host)}</b> as '
          f'<b>{html.escape(sender)}</b>. Mail goes to <b>{html.escape(to)}</b> unless you fill in '
          'To. To check the password without sending anything, run Test a Secret with Email '
          'and "Only check the keys".</p>')


if __name__ == '__main__':
    main()
