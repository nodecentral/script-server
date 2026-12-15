#!/usr/bin/env python3
# Name: send_email.py
# Version: 1.0.0
# Description: Send Email - sends an email through the SMTP account in the Secrets Store:
#              either a message you type, or the last output of any script, laid out as a
#              report (an HTML page stays as it was; terminal output is shown as text, without
#              colour codes, and also attached as an .html file you can open in a browser).
#              Optional attachment. The sending is shared/email_send.py (a platform file),
#              which other scripts import to send their own reports.
#              Run standalone or from Script-Server:
#                  python3 send_email.py --what message --subject Hi --message 'Hello'
#                  python3 send_email.py --what last_output --script 'Disk Usage'
#                  python3 send_email.py --scripts     (the dropdown's lines)

import argparse
import html
import os
import re
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shared'))
from email_send import EmailError, report_html, send_email  # noqa: E402
from script_server_status import last_runs, read_run_log  # noqa: E402

OK = '\033[1;32m'
ERR = '\033[1;31m'
DIM = '\033[90m'
RESET = '\033[0m'
NO_RUNS = '-- no runs logged yet'
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07')


def env(name, default=''):
    return os.environ.get('PARAM_' + name.upper(), default)


def own_version():
    with open(__file__, encoding='utf-8') as f:
        m = re.search(r'Version\s*:\s*([0-9][^\s]*)', f.read(4096))
    return m.group(1) if m else 'unknown'


def script_choices():
    """Scripts with a logged run, most recently run first (the Script dropdown)."""
    runs = last_runs()
    names = sorted(runs, key=lambda name: runs[name][0][0], reverse=True)
    return [name for name in names if name != 'Send Email'] or [NO_RUNS]


def output_as_email(script):
    """(subject, html body, attachment path or None) for the script's last run."""
    runs = last_runs().get(script)
    if not runs:
        raise EmailError(f'"{script}" has no logged run yet - run it first')
    started, path, _fields = runs[0]
    fields, output = read_run_log(path)
    when = started.astimezone().strftime('%d %b %Y %H:%M')
    exit_code = (fields or {}).get('exit_code', '')
    state = 'finished OK' if exit_code == '0' else f'failed (exit code {exit_code})' if exit_code else 'unfinished'
    intro = f'Run on {when}, {state}'
    subject = f'{script}: {intro.lower()}'
    footer = f'Sent by Send Email {own_version()} from Script Server'

    output_format = (fields or {}).get('output_format', 'terminal')
    if output_format == 'html_iframe' and '<' in output:
        # A full page: send it as it is (mail clients keep a <style> in the head well enough),
        # and attach it too, so it can be opened in a browser exactly as on screen.
        attachment = os.path.join(tempfile.mkdtemp(prefix='send_email_'),
                                  re.sub(r'[^\w.-]+', '_', script) + '.html')
        with open(attachment, 'w', encoding='utf-8') as f:
            f.write(output)
        return subject, output, attachment, intro
    text = ANSI.sub('', output).strip() or '(no output)'
    if output_format == 'html':
        body = text
    else:
        body = ('<pre style="white-space:pre-wrap;font:13px/1.45 Menlo,Consolas,monospace;'
                f'background:#f5f5f5;padding:12px;border-radius:6px;margin:0">{html.escape(text)}</pre>')
    return subject, report_html(script, body, intro=intro, footer=footer), None, intro


def parse_args():
    p = argparse.ArgumentParser(description='Send an email: a message, or a script\'s last output.')
    p.add_argument('--scripts', action='store_true', help='print the Script dropdown lines and exit')
    p.add_argument('--what', default=env('what', 'message'), choices=['message', 'last_output'])
    p.add_argument('--script', default=env('script'))
    p.add_argument('--to', default=env('to'))
    p.add_argument('--subject', default=env('subject', 'Message from Script Server'))
    p.add_argument('--message', default=env('message'))
    p.add_argument('--layout', default=env('layout', 'report'), choices=['report', 'plain'])
    p.add_argument('--attach', default=env('attachment'), help='a file to attach')
    return p.parse_args()


def main():
    args = parse_args()
    if args.scripts:
        print('\n'.join(script_choices()), flush=True)
        return 0

    attachments = [args.attach] if args.attach else []
    try:
        if args.what == 'last_output':
            if not args.script or args.script == NO_RUNS:
                raise EmailError('pick the script whose last output to send')
            subject, body, extra, intro = output_as_email(args.script)
            if extra:
                attachments.append(extra)
            print(f'Sending the last output of {args.script} ({intro}).', flush=True)
            sent = send_email(subject, html=body, attachments=attachments, to=args.to or None,
                              purpose='used by Send Email')
        else:
            if not args.message.strip():
                raise EmailError('type a message to send')
            if args.layout == 'report':
                paragraphs = ''.join(f'<p>{html.escape(p).replace(chr(10), "<br>")}</p>'
                                     for p in re.split(r'\n\s*\n', args.message.strip()))
                body = report_html(args.subject, paragraphs,
                                   intro=datetime.now().strftime('%d %b %Y %H:%M'),
                                   footer='Sent from Script Server')
                sent = send_email(args.subject, text=args.message, html=body,
                                  attachments=attachments, to=args.to or None,
                                  purpose='used by Send Email')
            else:
                sent = send_email(args.subject, text=args.message, attachments=attachments,
                                  to=args.to or None, purpose='used by Send Email')
    except EmailError as e:
        print(f'{ERR}ERROR{RESET} Not sent: {e}', file=sys.stderr, flush=True)
        return 1
    print(f'{OK}OK{RESET}    Sent to {", ".join(sent)}'
          + (f' {DIM}with {len(attachments)} attachment(s){RESET}' if attachments else ''), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
