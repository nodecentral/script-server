#!/usr/bin/env python3
# Name: service_health.py
# Version: 1.0.1
# Description: Checks that the services Script Server's scripts rely on answer: every URL stored in
#              the Secrets Store (gitea | URL, paperless | URL, ...) plus any typed in, how long each
#              took, and for https how many days its certificate has left. Optionally checks the
#              NAS's public IP address and says when it changed. Saves the result in
#              /app/data/script_server/service_health.json for the Script Server Overview, and with
#              --alert sends a notification (shared/notify_send.py) only when something changed: a
#              service went down or came back, a certificate is near expiry, the public IP moved.
#              Schedule it hourly with alerts on. --preload (the runner's banner) shows the last
#              saved result and re-checks the stored URLs, saving and sending nothing.
#              Standard library, plus openssl for an untrusted (self-signed) certificate's date.
#              Run standalone: ./service_health.py [--urls "http://10.0.0.41:8777, ..."]
#              [--public-ip yes|no] [--alert yes|no] [--preload]

import argparse
import concurrent.futures
import json
import os
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlsplit

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
import secrets_store  # noqa: E402

DEBUG = os.environ.get('DEBUG', 'false').lower() == 'true'
APP = os.environ.get('SCRIPT_SERVER_APP_ROOT', '/app')
STATE_FILE = os.path.join(APP, 'data', 'script_server', 'service_health.json')
TIMEOUT = 5
CERT_WARN_DAYS = 14
CERT_ALERT_STEPS = (14, 7, 3, 1)
PUBLIC_IP_URL = 'https://api.ipify.org'
PURPOSE = 'used by Service Health alerts'

BOLD_BLUE, GREEN, RED, MAGENTA, CYAN, GREY, RESET = (
    '\033[1;34m', '\033[1;32m', '\033[1;31m', '\033[1;35m', '\033[36m', '\033[90m', '\033[0m')


def debug(message):
    if DEBUG:
        print(f'[{datetime.now():%Y-%m-%d %H:%M:%S}] DEBUG: {message}', flush=True)


def say(text=''):
    print(text, flush=True)


def now_utc():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------------------------
# What to check

def stored_urls():
    """[(name, url)] for every set secret whose key is URL or ends in _URL. URLs are not secret."""
    found = []
    store = secrets_store.load_store()
    for product in sorted(store):
        keys = store[product] if isinstance(store[product], dict) else {}
        for key in sorted(keys):
            if key != 'URL' and not key.endswith('_URL'):
                continue
            entry = keys[key]
            value = (entry.get('value') if isinstance(entry, dict) else entry) or ''
            value = str(value).strip()
            if value.startswith(('http://', 'https://')):
                found.append((product if key == 'URL' else f'{product} {key}', value))
    return found


def typed_urls(text):
    found = []
    for part in (text or '').replace('\n', ',').replace(' ', ',').split(','):
        part = part.strip()
        if not part:
            continue
        if not part.startswith(('http://', 'https://')):
            part = 'http://' + part
        found.append((urlsplit(part).netloc or part, part))
    return found


# ---------------------------------------------------------------------------------------------
# Checks

def cert_days_left(host, port, now=None):
    """(days left, trusted) for a TLS server's certificate, or (None, None) if it can't be read."""
    now = now or now_utc()
    try:
        context = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=TIMEOUT) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                not_after = tls.getpeercert()['notAfter']
        expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), timezone.utc)
        return (expires - now).days, True
    except ssl.SSLError as e:
        debug(f'{host}:{port} not trusted ({e}), reading the date anyway')
    except (OSError, KeyError, ValueError) as e:
        debug(f'{host}:{port} certificate: {e}')
        return None, None
    # Untrusted (self-signed, a LAN name): Python only hands over the raw certificate, so openssl
    # reads its date.
    try:
        context = ssl._create_unverified_context()
        with socket.create_connection((host, port), timeout=TIMEOUT) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(True)
        result = subprocess.run(['openssl', 'x509', '-noout', '-enddate'], input=ssl.DER_cert_to_PEM_cert(der),
                                capture_output=True, text=True, timeout=TIMEOUT)
        not_after = result.stdout.strip().split('=', 1)[1]
        expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), timezone.utc)
        return (expires - now).days, False
    except (OSError, IndexError, ValueError, subprocess.SubprocessError) as e:
        debug(f'{host}:{port} untrusted certificate: {e}')
        return None, False


def check_url(name, url):
    """Any HTTP answer below 500 means the service is up: a login page or 401 still answers."""
    result = {'name': name, 'url': url, 'ok': False, 'status': None, 'ms': None, 'error': '',
              'cert_days': None, 'cert_trusted': None}
    parts = urlsplit(url)
    started = time.monotonic()
    context = ssl._create_unverified_context() if parts.scheme == 'https' else None
    request = urllib.request.Request(url, headers={'User-Agent': 'script-server-service-health'})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=context) as response:
            result['status'] = response.status
    except urllib.error.HTTPError as e:
        result['status'] = e.code
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, 'reason', e)
        result['error'] = str(reason) or type(reason).__name__
    result['ms'] = int((time.monotonic() - started) * 1000)
    if result['status'] is not None:
        result['ok'] = result['status'] < 500
        if not result['ok']:
            result['error'] = f'HTTP {result["status"]}'
    if parts.scheme == 'https' and parts.hostname:
        result['cert_days'], result['cert_trusted'] = cert_days_left(parts.hostname, parts.port or 443)
    return result


def check_all(services):
    if not services:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(services))) as pool:
        return list(pool.map(lambda s: check_url(*s), services))


def public_ip():
    try:
        with urllib.request.urlopen(PUBLIC_IP_URL, timeout=TIMEOUT) as response:
            text = response.read(100).decode('ascii', 'replace').strip()
        return text if text and all(c in '0123456789abcdef.:' for c in text.lower()) else None
    except (urllib.error.URLError, OSError, ValueError) as e:
        debug(f'public IP: {e}')
        return None


# ---------------------------------------------------------------------------------------------
# State and alerts

def load_state():
    try:
        with open(STATE_FILE, encoding='utf-8') as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    tmp = STATE_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_FILE)


def cert_step(days):
    """The smallest alert step a certificate has reached (14, 7, 3, 1 days), or None."""
    if days is None:
        return None
    reached = [step for step in CERT_ALERT_STEPS if days <= step]
    return min(reached) if reached else None


def changes(previous, results, ip, now):
    """What changed since the last saved run, as alert lines; also returns the new state."""
    before = {s['url']: s for s in previous.get('services', []) if isinstance(s, dict)}
    lines = []
    for result in results:
        old = before.get(result['url'])
        if not result['ok'] and (old is None or old.get('ok')):
            lines.append(f'DOWN {result["name"]}: {result["error"]} ({result["url"]})')
        elif result['ok'] and old is not None and not old.get('ok'):
            lines.append(f'BACK UP {result["name"]} ({result["url"]})')
        step = cert_step(result['cert_days'])
        old_step = old.get('cert_alert_step') if old else None
        result['cert_alert_step'] = step
        if step is not None and (old_step is None or step < old_step):
            when = 'has expired' if result['cert_days'] < 0 else f'expires in {result["cert_days"]} days'
            lines.append(f'CERTIFICATE {result["name"]} {when} ({result["url"]})')
    state = {'checked_at': now.isoformat(timespec='seconds'), 'services': results}
    state.update({k: previous[k] for k in ('public_ip', 'public_ip_since', 'previous_ip') if k in previous})
    if ip:
        if previous.get('public_ip') and previous['public_ip'] != ip:
            lines.append(f'PUBLIC IP changed from {previous["public_ip"]} to {ip}')
            state['previous_ip'] = previous['public_ip']
            state['public_ip_since'] = now.isoformat(timespec='seconds')
        elif not previous.get('public_ip'):
            state['public_ip_since'] = now.isoformat(timespec='seconds')
        state['public_ip'] = ip
    return lines, state


def send_alert(lines):
    try:
        from notify_send import send, NotifyError
    except ImportError as e:
        say(f'{MAGENTA}WARN{RESET} alert not sent: {e}')
        return
    try:
        services = send('Script Server: service health', '\n'.join(lines), priority=1, purpose=PURPOSE)
        say(f'{GREEN}OK{RESET} alert sent through {", ".join(services)}')
    except NotifyError as e:
        say(f'{MAGENTA}WARN{RESET} alert not sent: {e}')


# ---------------------------------------------------------------------------------------------
# Report

def age_text(text, now):
    try:
        when = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return ''
    minutes = int((now - when).total_seconds() // 60)
    if minutes < 1:
        return 'just now'
    if minutes < 60:
        return f'{minutes} min ago'
    if minutes < 48 * 60:
        return f'{minutes // 60} h ago'
    return f'{minutes // (24 * 60)} days ago'


def print_results(results):
    width = max([len(r['name']) for r in results] + [8])
    for r in results:
        if r['ok']:
            mark = f'{GREEN}OK  {RESET}'
            detail = f'HTTP {r["status"]}, {r["ms"]} ms'
        else:
            mark = f'{RED}DOWN{RESET}'
            detail = r['error']
        cert = ''
        if r['cert_days'] is not None:
            colour = RED if r['cert_days'] < CERT_WARN_DAYS else GREY
            trust = '' if r['cert_trusted'] else ', self-signed or not trusted'
            cert = f'  {colour}certificate: {r["cert_days"]} days left{trust}{RESET}'
        say(f'  {mark} {r["name"]:<{width}}  {CYAN}{r["url"]}{RESET}  {detail}{cert}')


def print_ip(state, now):
    if not state.get('public_ip'):
        return
    since = age_text(state.get('public_ip_since'), now)
    text = f'  Public IP {CYAN}{state["public_ip"]}{RESET}'
    if state.get('previous_ip'):
        text += f' (changed from {state["previous_ip"]} {since})'
    elif since:
        text += f' (the same since {since})'
    say(text)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description='Check the services scripts rely on.')
    parser.add_argument('--urls', default=os.environ.get('PARAM_URLS', ''),
                        help='more addresses to check, comma separated')
    parser.add_argument('--public-ip', default=os.environ.get('PARAM_PUBLIC_IP', 'yes'), choices=['yes', 'no'])
    parser.add_argument('--alert', default=os.environ.get('PARAM_ALERT', 'no'), choices=['yes', 'no'])
    parser.add_argument('--preload', action='store_true', help='banner: re-check stored URLs, save nothing')
    return parser.parse_args(argv)


def main(argv=None):
    global TIMEOUT
    args = parse_args(argv)
    if args.preload:
        TIMEOUT = 3  # the banner runs on every page open
    now = now_utc()
    previous = load_state()
    services = stored_urls()
    if not args.preload:
        known = {url for _, url in services}
        services += [s for s in typed_urls(args.urls) if s[1] not in known]

    say(f'{BOLD_BLUE}== Services =={RESET}')
    if not services:
        say('  No service URLs yet. Scripts store theirs in the Secrets Store (e.g. "gitea | URL"),')
        say('  or type addresses into "More addresses" below.')
    results = check_all(services)
    print_results(results)

    if args.preload:
        say()
        if previous.get('checked_at'):
            say(f'Last full check {age_text(previous["checked_at"], now)}'
                f' ({len(previous.get("services", []))} services).')
            print_ip(previous, now)
        else:
            say('Not run yet. Press Execute to check, save the result for the Overview and see the public IP.')
        say(f'{GREY}Schedule it hourly with "Alert" on to hear when something goes down.{RESET}')
        return 0

    ip = public_ip() if args.public_ip == 'yes' else None
    if args.public_ip == 'yes':
        say()
        say(f'{BOLD_BLUE}== Public IP =={RESET}')
        if ip is None:
            say(f'  {MAGENTA}WARN{RESET} could not reach {PUBLIC_IP_URL}')
    lines, state = changes(previous, results, ip, now)
    if ip:
        print_ip(state, now)
    if not ip and args.public_ip == 'no':
        state.pop('public_ip', None)
        state.pop('public_ip_since', None)
        state.pop('previous_ip', None)
    try:
        save_state(state)
    except OSError as e:
        say(f'{MAGENTA}WARN{RESET} result not saved for the Overview: {e}')

    say()
    if lines:
        say(f'{BOLD_BLUE}== Changed since the last check =={RESET}')
        for line in lines:
            say(f'  {line}')
        if args.alert == 'yes':
            send_alert(lines)
    else:
        say('Nothing changed since the last check.')
    # A service being down is the report's news, not the script failing: exit 0, so a schedule's
    # failed-run alert doesn't repeat the alert above.
    return 0


if __name__ == '__main__':
    sys.exit(main())
