#!/usr/bin/env python3
# Name: shared/email_send.py
# Version: 1.0.1
# Description: Send an email from any script: a plain message, or a polished HTML report with
#              attachments. Uses the SMTP account in the Secrets Store (product "smtp").
#              Platform file (tools/PLATFORM_FILES): shipped by Script-Server and refreshed on
#              every start, so don't copy it into a sibling repo. Standard library only.
#
# Secrets (tap each in Secrets Manager, under Needs a value, and type its value):
#   smtp | HOST      server and port, e.g. smtp.gmail.com:587 (587 = STARTTLS, 465 = SSL,
#                    anything else plain, with STARTTLS if the server offers it)
#   smtp | USERNAME  the login, usually your address
#   smtp | PASSWORD  the password; for Gmail / iCloud / Outlook an app password
#   smtp | TO        where mail goes when a script names nobody (commas for several)
#   smtp | FROM      optional: the sender address, when it differs from USERNAME
#
# Python:
#   sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
#   from email_send import send_email, report_html, EmailError
#   body = report_html('Weekly energy report', '<p>Usage was <b>12% lower</b>.</p>',
#                      intro='Week 50', footer='Sent by Energy Report')
#   try:
#       send_email('Weekly energy report', html=body, attachments=['/app/data/energy/week.csv'],
#                  purpose='used by Energy Report')
#   except EmailError as e:
#       print(f'WARN report not emailed: {e}', flush=True)
#
#   text= is the plain-text part (made from the HTML when left out); to= overrides smtp.TO.
#   Mail clients ignore <style> blocks and scripts, so report_html() puts the styling inline
#   on its own wrapper; keep your own markup simple (p, h2, table, ul, b, a, img with https).
#
# Lua / bash (exit code 0 sent, 1 not sent; the reason goes to stderr):
#   python3 /app/scripts/shared/email_send.py --subject 'Backup done' --text 'All good' \
#       [--html-file report.html] [--report-title 'Title'] [--attach file ...] [--to a@b.c] \
#       [--purpose 'used by My Script']
#
# Nothing set up: the missing secrets are registered as "not set yet" placeholders in Secrets
# Manager (with the purpose given), and EmailError says which entries to pick there.

import argparse
import html as html_lib
import mimetypes
import os
import re
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secrets_store import dropdown_entry_label, get_secret  # noqa: E402

PRODUCT = 'smtp'
REQUIRED = ['HOST', 'USERNAME', 'PASSWORD', 'TO']
TIMEOUT_SECONDS = 30
MAX_ATTACHMENTS_MB = 20


class EmailError(Exception):
    pass


def settings(purpose='', register=True):
    """The SMTP settings as a dict, or raise EmailError naming the entries still to set."""
    values = {key: get_secret(PRODUCT, key, register=False) for key in REQUIRED}
    missing = [key for key, value in values.items() if not value]
    if missing:
        if register:
            for key in missing:
                get_secret(PRODUCT, key, purpose or 'email from scripts')
        raise EmailError('email is not set up - in Secrets Manager, tap '
                         + ' / '.join(f'"{dropdown_entry_label(PRODUCT, k)}"' for k in missing)
                         + ' (under Needs a value) and type the value')
    values['FROM'] = get_secret(PRODUCT, 'FROM', register=False) or values['USERNAME']
    return values


def is_configured():
    try:
        settings(register=False)
        return True
    except EmailError:
        return False


def split_host(host):
    """'smtp.example.com:587' -> ('smtp.example.com', 587). No port means 587."""
    host = (host or '').strip()
    host = re.sub(r'^smtps?://', '', host).rstrip('/')
    name, _sep, port = host.rpartition(':')
    if name and port.isdigit():
        return name, int(port)
    return host, 587


def recipients(value):
    return [a.strip() for a in re.split(r'[,;\s]+', value or '') if a.strip()]


def html_to_text(markup):
    """A readable plain-text part from HTML, for mail clients that don't show HTML."""
    text = re.sub(r'(?is)<(script|style|head)\b.*?</\1>', '', markup)
    text = re.sub(r'(?i)<br\s*/?>', '\n', text)
    text = re.sub(r'(?i)</(p|div|h[1-6]|tr|li|table)>', '\n', text)
    text = re.sub(r'(?i)<li\b[^>]*>', '- ', text)
    text = re.sub(r'(?i)</t[dh]>', '  ', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = html_lib.unescape(text)
    text = re.sub(r'[ \t]+\n', '\n', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def report_html(title, body, intro='', footer='', accent='#3949ab'):
    """Wraps body (your HTML) in a clean email layout with inline styles, which mail clients
    keep (they drop <style> blocks). Tables in body get borders and padding added."""
    e = html_lib.escape
    styled = re.sub(r'(?i)<table(?![^>]*style=)',
                    '<table style="border-collapse:collapse;width:100%;font-size:14px;margin:8px 0"', body)
    styled = re.sub(r'(?i)<th(?![^>]*style=)(?=[\s>])',
                    '<th style="text-align:left;padding:6px 8px;border-bottom:2px solid #c5cae9;'
                    'background:#e8eaf6"', styled)
    styled = re.sub(r'(?i)<td(?![^>]*style=)(?=[\s>])',
                    '<td style="padding:6px 8px;border-bottom:1px solid #eeeeee"', styled)
    styled = re.sub(r'(?i)<h2(?![^>]*style=)(?=[\s>])',
                    f'<h2 style="font-size:17px;color:{accent};margin:20px 0 8px"', styled)
    return (
        '<!DOCTYPE html><html><body style="margin:0;padding:0;background:#f4f5fa">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background:#f4f5fa;padding:16px 0"><tr><td align="center">'
        '<table role="presentation" width="640" cellpadding="0" cellspacing="0" '
        'style="max-width:640px;width:100%;background:#ffffff;border-radius:8px;'
        'font-family:Roboto,-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#212121">'
        f'<tr><td style="background:{accent};color:#ffffff;padding:18px 24px;border-radius:8px 8px 0 0">'
        f'<div style="font-size:20px;font-weight:500">{e(title)}</div>'
        + (f'<div style="font-size:13px;opacity:.85;margin-top:4px">{e(intro)}</div>' if intro else '')
        + '</td></tr>'
        f'<tr><td style="padding:16px 24px;font-size:14px;line-height:1.5">{styled}</td></tr>'
        + (f'<tr><td style="padding:12px 24px;font-size:12px;color:#757575;'
           f'border-top:1px solid #eeeeee">{e(footer)}</td></tr>' if footer else '')
        + '</table></td></tr></table></body></html>')


def build_message(subject, text='', html='', attachments=(), to=None, sender=''):
    if not (text or html):
        raise EmailError('nothing to send: give a text or an HTML body')
    message = EmailMessage()
    message['Subject'] = subject or 'Script-Server'
    message['From'] = sender
    message['To'] = ', '.join(to)
    message['Date'] = formatdate(localtime=True)
    message['Message-ID'] = make_msgid(domain='script-server.local')
    message.set_content(text or html_to_text(html))
    if html:
        message.add_alternative(html, subtype='html')

    total = 0
    for path in attachments or ():
        if not os.path.isfile(path):
            raise EmailError(f'attachment not found: {path}')
        total += os.path.getsize(path)
        if total > MAX_ATTACHMENTS_MB * 1024 * 1024:
            raise EmailError(f'attachments are over {MAX_ATTACHMENTS_MB} MB, more than most '
                             'mail servers accept')
        kind, _enc = mimetypes.guess_type(path)
        maintype, subtype = (kind or 'application/octet-stream').split('/', 1)
        with open(path, 'rb') as f:
            message.add_attachment(f.read(), maintype=maintype, subtype=subtype,
                                   filename=os.path.basename(path))
    return message


def _connect(host, port):
    context = ssl.create_default_context()
    if port == 465:
        return smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_SECONDS, context=context)
    server = smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
    server.ehlo()
    if server.has_extn('starttls'):
        server.starttls(context=context)
        server.ehlo()
    elif port == 587:
        server.quit()
        raise EmailError(f'{host}:{port} does not offer STARTTLS, so the password would be sent '
                         'unencrypted; use port 465 or check the host')
    return server


def check_login(values):
    """Connects and logs in without sending anything. Returns the server's greeting."""
    host, port = split_host(values['HOST'])
    try:
        server = _connect(host, port)
        try:
            server.login(values['USERNAME'], values['PASSWORD'])
            return f'{host}:{port} accepted the login'
        finally:
            server.quit()
    except smtplib.SMTPAuthenticationError as e:
        raise EmailError(f'{host} rejected the username or password ({e.smtp_code}); '
                         'Gmail, iCloud and Outlook need an app password')
    except (smtplib.SMTPException, OSError) as e:
        raise EmailError(f'could not talk to {host}:{port}: {e}')


def send_email(subject, text='', html='', attachments=(), to=None, purpose=''):
    """Sends one email and returns the list of recipients. Raises EmailError on any failure."""
    values = settings(purpose)
    to_list = recipients(to) if isinstance(to, str) else list(to or []) or recipients(values['TO'])
    if not to_list:
        raise EmailError('no recipient: set "smtp | TO" in Secrets Manager or pass to=')
    message = build_message(subject, text, html, attachments, to_list, values['FROM'])
    host, port = split_host(values['HOST'])
    try:
        server = _connect(host, port)
        try:
            server.login(values['USERNAME'], values['PASSWORD'])
            refused = server.send_message(message)
        finally:
            try:
                server.quit()
            except smtplib.SMTPException:
                pass
    except smtplib.SMTPAuthenticationError as e:
        raise EmailError(f'{host} rejected the username or password ({e.smtp_code}); '
                         'Gmail, iCloud and Outlook need an app password')
    except (smtplib.SMTPException, OSError) as e:
        raise EmailError(f'could not send through {host}:{port}: {e}')
    sent = [a for a in to_list if a not in (refused or {})]
    if not sent:
        raise EmailError('the server refused every recipient: ' + ', '.join(refused))
    return sent


def main():
    parser = argparse.ArgumentParser(description='Send an email through the SMTP account in the Secrets Store.')
    parser.add_argument('--subject', default='Script-Server')
    parser.add_argument('--text', default='', help='plain-text body')
    parser.add_argument('--html-file', default='', help='HTML body from this file')
    parser.add_argument('--report-title', default='',
                        help='wrap the body in the report layout with this title')
    parser.add_argument('--attach', action='append', default=[], help='file to attach (repeatable)')
    parser.add_argument('--to', default='', help='recipients, comma-separated (default: smtp.TO)')
    parser.add_argument('--purpose', default='', help='why email is needed, shown in Secrets Manager')
    args = parser.parse_args()

    body = ''
    if args.html_file:
        with open(args.html_file, encoding='utf-8') as f:
            body = f.read()
    if args.report_title:
        inner = body or '<p>' + html_lib.escape(args.text).replace('\n', '<br>') + '</p>'
        body = report_html(args.report_title, inner)
    try:
        sent = send_email(args.subject, args.text, body, args.attach, args.to or None, args.purpose)
    except EmailError as e:
        print(f'Not sent: {e}', file=sys.stderr, flush=True)
        sys.exit(1)
    print('Sent to ' + ', '.join(sent), flush=True)


if __name__ == '__main__':
    main()
