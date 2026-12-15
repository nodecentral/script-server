"""Alerts for scheduled runs that fail (3.5.0).

A schedule's `alert_on_failure` names where to send the alert: '' (off), 'auto' (the first
notification service set up: Pushover, Prowl, then email), 'pushover', 'prowl', 'email' or
'all'. The alert is sent by the platform script scripts/shared/notify_send.py, in a background
thread, so the scheduler never waits for a slow service and the server needs no secrets code
of its own."""
import logging
import os
import subprocess
import sys
import threading

LOGGER = logging.getLogger('script_server.scheduling.failure_alert')

ALERT_SERVICES = ('auto', 'pushover', 'prowl', 'email', 'all')
TIMEOUT_SECONDS = 90


def normalize_alert(value):
    """'' when off; otherwise one of ALERT_SERVICES. True (from an older client) means 'auto'."""
    if value is True:
        return 'auto'
    if not value:
        return ''
    value = str(value).strip().lower()
    if value not in ALERT_SERVICES:
        raise ValueError('alert_on_failure must be one of: ' + ', '.join(ALERT_SERVICES))
    return value


def notify_script_path():
    return os.path.abspath(os.path.join('scripts', 'shared', 'notify_send.py'))


def failure_message(job, exit_code=None, error=None):
    if error is not None:
        reason = 'could not start: ' + str(error)
    else:
        reason = 'finished with exit code ' + str(exit_code)
    return ('Scheduled run of "' + job.script_name + '" ' + reason
            + '. Open Script Server > History for its output.')


def send_failure_alert(job, exit_code=None, error=None, wait=False):
    service = getattr(job, 'alert_on_failure', '')
    if not service:
        return None
    script = notify_script_path()
    if not os.path.exists(script):
        LOGGER.warning('Cannot alert for ' + job.get_log_name() + ': ' + script + ' is missing')
        return None

    command = [sys.executable, '-s', script,
               '--title', 'Script Server: ' + job.script_name + ' failed',
               '--message', failure_message(job, exit_code, error),
               '--priority', '1',
               '--purpose', 'failed-run alerts from Schedules']
    if service != 'auto':
        command += ['--service', service]

    def run():
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
            if result.returncode == 0:
                LOGGER.info('Failure alert for ' + job.get_log_name() + ': ' + result.stdout.strip())
            else:
                LOGGER.warning('Failure alert for ' + job.get_log_name() + ' not sent: '
                               + (result.stderr or result.stdout).strip())
        except Exception:
            LOGGER.exception('Failure alert for ' + job.get_log_name() + ' not sent')

    if wait:
        run()
        return None
    thread = threading.Thread(target=run, name='failure-alert-' + str(job.id), daemon=True)
    thread.start()
    return thread
