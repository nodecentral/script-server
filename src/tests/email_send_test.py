"""shared/email_send.py, notify_send's email channel and Send Email, against a small fake SMTP
server on localhost (no network, no real account)."""
import base64
import email
import json
import os
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from email import policy
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'shared'))
sys.path.insert(0, os.path.join(REPO, 'scripts'))

import email_send  # noqa: E402
import notify_send  # noqa: E402
import secrets_store  # noqa: E402


class FakeSmtp(socketserver.StreamRequestHandler):
    """Just enough SMTP: EHLO, AUTH PLAIN/LOGIN, MAIL, RCPT, DATA, QUIT."""

    def reply(self, line):
        self.wfile.write((line + '\r\n').encode())

    def handle(self):
        server = self.server
        self.reply('220 fake ESMTP')
        sender, rcpts = None, []
        while True:
            line = self.rfile.readline().decode().rstrip('\r\n')
            if not line:
                return
            verb = line.split(' ')[0].upper()
            if verb in ('EHLO', 'HELO'):
                self.wfile.write(b'250-fake\r\n250-AUTH PLAIN LOGIN\r\n250 SIZE 100000000\r\n')
            elif verb == 'AUTH':
                parts = line.split(' ')
                if parts[1].upper() == 'PLAIN':
                    raw = parts[2] if len(parts) > 2 else None
                    if raw is None:
                        self.reply('334 ')
                        raw = self.rfile.readline().decode().strip()
                    _z, user, password = base64.b64decode(raw).decode().split('\0')
                else:
                    self.reply('334 VXNlcm5hbWU6')
                    user = base64.b64decode(self.rfile.readline().strip()).decode()
                    self.reply('334 UGFzc3dvcmQ6')
                    password = base64.b64decode(self.rfile.readline().strip()).decode()
                if (user, password) == server.login:
                    self.reply('235 ok')
                else:
                    self.reply('535 bad credentials')
            elif verb == 'MAIL':
                sender = line
                self.reply('250 ok')
            elif verb == 'RCPT':
                rcpts.append(line.split('<', 1)[1].rstrip('>'))
                self.reply('250 ok')
            elif verb == 'DATA':
                self.reply('354 go')
                data = []
                while True:
                    chunk = self.rfile.readline()
                    if chunk in (b'.\r\n', b'.\n', b''):
                        break
                    data.append(chunk[1:] if chunk.startswith(b'..') else chunk)
                server.messages.append((sender, rcpts, b''.join(data)))
                self.reply('250 queued')
            elif verb == 'QUIT':
                self.reply('221 bye')
                return
            else:
                self.reply('250 ok')


class SmtpCase(unittest.TestCase):
    def setUp(self):
        self.server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), FakeSmtp)
        self.server.daemon_threads = True
        self.server.messages = []
        self.server.login = ('me@example.com', 'app-password')
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)

        self.tmp = tempfile.mkdtemp()
        self.secrets = {'smtp': {
            'HOST': f'127.0.0.1:{self.server.server_address[1]}',
            'USERNAME': 'me@example.com', 'PASSWORD': 'app-password', 'TO': 'you@example.com'}}
        self.registered = []

        def fake_get_secret(product, key, purpose='', register=True):
            value = self.secrets.get(product, {}).get(key)
            if value is None and register and purpose is not None:
                self.registered.append((product, key, purpose))
            return value

        for module in (email_send, notify_send):
            patcher = mock.patch.object(module, 'get_secret', fake_get_secret)
            patcher.start()
            self.addCleanup(patcher.stop)

    def parsed(self, index=-1):
        return email.message_from_bytes(self.server.messages[index][2], policy=policy.default)


class SendEmailTest(SmtpCase):
    def test_sends_html_report_with_text_part_and_attachment(self):
        path = os.path.join(self.tmp, 'week.csv')
        with open(path, 'w') as f:
            f.write('day,kwh\nMon,12\n')
        body = email_send.report_html('Weekly report', '<h2>Usage</h2><table><tr><th>Day</th>'
                                      '<td>12</td></tr></table>', intro='Week 50')
        sent = email_send.send_email('Weekly report', html=body, attachments=[path])

        self.assertEqual(['you@example.com'], sent)
        message = self.parsed()
        self.assertEqual('Weekly report', message['Subject'])
        self.assertEqual('me@example.com', message['From'])
        plain = message.get_body(('plain',)).get_content()
        self.assertIn('Usage', plain)
        self.assertNotIn('<', plain)
        rich = message.get_body(('html',)).get_content()
        self.assertIn('border-bottom', rich)   # tables styled inline
        names = [part.get_filename() for part in message.iter_attachments()]
        self.assertEqual(['week.csv'], names)

    def test_to_overrides_stored_recipient(self):
        sent = email_send.send_email('Hi', text='hello', to='a@x.com, b@x.com')
        self.assertEqual(['a@x.com', 'b@x.com'], sent)
        self.assertEqual(['a@x.com', 'b@x.com'], self.server.messages[-1][1])

    def test_from_secret_wins_over_username(self):
        self.secrets['smtp']['FROM'] = 'reports@example.com'
        email_send.send_email('Hi', text='hello')
        self.assertEqual('reports@example.com', self.parsed()['From'])

    def test_wrong_password_names_app_passwords(self):
        self.secrets['smtp']['PASSWORD'] = 'wrong'
        with self.assertRaises(email_send.EmailError) as caught:
            email_send.send_email('Hi', text='hello')
        self.assertIn('app password', str(caught.exception))
        self.assertEqual([], self.server.messages)

    def test_missing_settings_registers_placeholders(self):
        del self.secrets['smtp']
        with self.assertRaises(email_send.EmailError) as caught:
            email_send.send_email('Hi', text='hello', purpose='used by a test')
        self.assertIn('smtp | HOST', str(caught.exception))
        self.assertEqual({('smtp', k, 'used by a test') for k in email_send.REQUIRED},
                         set(self.registered))

    def test_check_login_sends_nothing(self):
        self.assertIn('accepted the login', email_send.check_login(self.secrets['smtp']))
        self.assertEqual([], self.server.messages)

    def test_missing_attachment_is_refused_before_connecting(self):
        with self.assertRaises(email_send.EmailError):
            email_send.send_email('Hi', text='x', attachments=[os.path.join(self.tmp, 'nope')])
        self.assertEqual([], self.server.messages)


class HelpersTest(unittest.TestCase):
    def test_split_host(self):
        self.assertEqual(('smtp.gmail.com', 587), email_send.split_host('smtp.gmail.com'))
        self.assertEqual(('smtp.gmail.com', 465), email_send.split_host('smtps://smtp.gmail.com:465/'))

    def test_html_to_text(self):
        text = email_send.html_to_text('<style>x{}</style><h2>A &amp; B</h2><ul><li>one</li></ul>')
        self.assertEqual('A & B\n- one', text)


class NotifyEmailChannelTest(SmtpCase):
    def test_email_is_a_notification_service(self):
        sent = notify_send.send('Backup failed', 'exit code 2', url='http://nas/', service='email')
        self.assertEqual(['email'], sent)
        message = self.parsed()
        self.assertEqual('Backup failed', message['Subject'])
        self.assertIn('http://nas/', message.get_body(('plain',)).get_content())

    def test_auto_uses_email_when_it_is_the_only_one_set_up(self):
        self.assertEqual(['email'], notify_send.send('T', 'm'))

    def test_email_to_option(self):
        notify_send.send('T', 'm', service='email', email={'to': 'other@example.com'})
        self.assertEqual(['other@example.com'], self.server.messages[-1][1])


class SendEmailRunnerTest(SmtpCase):
    """scripts/send_email.py: a script's last output, from a fake /app/logs."""

    def setUp(self):
        super().setUp()
        self.app = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.app, 'logs', 'processes'))
        import script_server_status
        patcher = mock.patch.object(script_server_status, 'APP', self.app)
        patcher.start()
        self.addCleanup(patcher.stop)
        import send_email
        self.module = send_email

    def write_log(self, name, script, start, fmt, output, exit_code='0'):
        with open(os.path.join(self.app, 'logs', 'processes', name), 'w') as f:
            f.write(f'id:1\nuser_name:me\nscript:{script}\nstart_time:{start}\n'
                    f'output_format:{fmt}\nexit_code:{exit_code}\n>>>>>  OUTPUT STARTED <<<<<\n{output}')

    def test_dropdown_lists_most_recent_first(self):
        self.write_log('a.log', 'Disk Usage', 1000, 'terminal', 'x')
        self.write_log('b.log', 'MOTD', 2000, 'html_iframe', '<p>x</p>')
        self.write_log('c.log', 'Send Email', 3000, 'terminal', 'x')
        self.assertEqual(['MOTD', 'Disk Usage'], self.module.script_choices())

    def test_terminal_output_is_cleaned_and_wrapped(self):
        self.write_log('a.log', 'Disk Usage', 1000, 'terminal', 'old')
        self.write_log('b.log', 'Disk Usage', 5000, 'terminal', '\x1b[1;31mERROR\x1b[0m disk <full>', '2')
        subject, body, attachment, _intro = self.module.output_as_email('Disk Usage')
        self.assertIn('failed (exit code 2)', subject)
        self.assertIn('ERROR disk &lt;full&gt;', body)
        self.assertNotIn('\x1b', body)
        self.assertIsNone(attachment)

    def test_html_page_is_sent_as_is_and_attached(self):
        self.write_log('b.log', 'MOTD', 5000, 'html_iframe', '<html><body><b>Up</b></body></html>')
        with mock.patch.object(sys, 'argv', ['send_email.py', '--what', 'last_output', '--script', 'MOTD']):
            self.assertEqual(0, self.module.main())
        message = self.parsed()
        self.assertIn('<b>Up</b>', message.get_body(('html',)).get_content())
        self.assertEqual(['MOTD.html'], [p.get_filename() for p in message.iter_attachments()])

    def test_runner_lists_its_script_and_fields(self):
        with open(os.path.join(REPO, 'conf', 'runners', 'send_email.json'), encoding='utf-8') as f:
            runner = json.load(f)
        names = {p['name'] for p in runner['parameters']}
        self.assertEqual({'what', 'script', 'subject', 'message', 'layout', 'to', 'attachment'}, names)
        out = subprocess.run([sys.executable, os.path.join(REPO, 'scripts', 'send_email.py'), '--scripts'],
                             capture_output=True, text=True, env=dict(os.environ, SCRIPT_SERVER_APP_ROOT=self.app))
        self.assertEqual(0, out.returncode)


if __name__ == '__main__':
    unittest.main()
