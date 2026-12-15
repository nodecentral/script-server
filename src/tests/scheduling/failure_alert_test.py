"""Alerts for failed scheduled runs (3.5.0)."""
import json
import os
from datetime import timedelta
from unittest import mock

from scheduling import failure_alert, scheduling_job
from scheduling.schedule_service import InvalidScheduleException
from tests.scheduling.schedule_service_test import ScheduleServiceTestCase, create_job, mocked_now


class FailureAlertTest(ScheduleServiceTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(failure_alert, 'send_failure_alert')
        self.send_alert = patcher.start()
        self.addCleanup(patcher.stop)
        self.finish_callbacks = []
        self.execution_service.add_finish_listener.side_effect = \
            lambda callback, execution_id=None: self.finish_callbacks.append(callback)

    def create(self, alert=''):
        prototype = create_job(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))
        return self.schedule_service.create_job(prototype.script_name, prototype.parameter_values,
                                                prototype.schedule.as_serializable_dict(),
                                                prototype.user, alert)

    def run_job(self, job_id, exit_code):
        job = self.schedule_service.get_job(job_id)
        self.execution_service.get_exit_code.return_value = exit_code
        self.schedule_service._execute_job(job, self.schedule_service._jobs[job_id]['path'])
        for callback in self.finish_callbacks:
            callback()
        return job

    def saved(self, job_id):
        with open(self.schedule_service._jobs[job_id]['path']) as f:
            return json.load(f)

    def test_alert_saved_only_when_on(self):
        on = self.create('email')
        off = self.create()
        self.assertEqual('email', self.saved(on)['alert_on_failure'])
        self.assertNotIn('alert_on_failure', self.saved(off))
        self.assertEqual('email', scheduling_job.from_dict(self.saved(on)).alert_on_failure)

    def test_failed_run_sends_alert(self):
        job = self.run_job(self.create('auto'), 3)
        self.send_alert.assert_called_once_with(job, exit_code=3)

    def test_successful_run_sends_nothing(self):
        self.run_job(self.create('auto'), 0)
        self.send_alert.assert_not_called()

    def test_no_alert_when_off(self):
        self.run_job(self.create(), 3)
        self.send_alert.assert_not_called()
        self.assertEqual([], self.finish_callbacks)

    def test_alert_checked_before_cleanup(self):
        job_id = self.create('auto')
        listeners = []
        self.execution_service.add_finish_listener.side_effect = \
            lambda callback, execution_id=None: listeners.append(callback)
        job = self.schedule_service.get_job(job_id)
        self.schedule_service._execute_job(job, self.schedule_service._jobs[job_id]['path'])
        self.assertGreaterEqual(len(listeners), 1)
        self.assertEqual('check', listeners[0].__name__)

    def test_start_failure_sends_alert(self):
        job_id = self.create('pushover')
        job = self.schedule_service.get_job(job_id)
        self.execution_service.start_script.side_effect = RuntimeError('boom')
        self.schedule_service._execute_job(job, self.schedule_service._jobs[job_id]['path'])
        args, kwargs = self.send_alert.call_args
        self.assertIs(job, args[0])
        self.assertEqual('boom', str(kwargs['error']))

    def test_edit_keeps_or_changes_alert(self):
        job_id = self.create('email')
        self.assertEqual('email', self.schedule_service.update_job(job_id, None, None, None).alert_on_failure)
        self.assertEqual('', self.schedule_service.update_job(job_id, None, None, None, '').alert_on_failure)
        self.assertNotIn('alert_on_failure', self.saved(job_id))

    def test_unknown_service_refused(self):
        with self.assertRaises(InvalidScheduleException):
            self.create('carrier-pigeon')

    def test_run_now_alerts_too(self):
        job_id = self.create('auto')
        self.execution_service.get_exit_code.return_value = 1
        self.schedule_service.run_now(job_id)
        for callback in self.finish_callbacks:
            callback()
        self.send_alert.assert_called_once()


class SendFailureAlertTest(ScheduleServiceTestCase):
    def test_command_names_service_and_script(self):
        job = create_job()
        job.alert_on_failure = 'email'
        with mock.patch.object(failure_alert.subprocess, 'run') as run, \
                mock.patch.object(failure_alert.os.path, 'exists', return_value=True):
            run.return_value = mock.Mock(returncode=0, stdout='Sent via email', stderr='')
            failure_alert.send_failure_alert(job, exit_code=2, wait=True)
        command = run.call_args[0][0]
        self.assertIn('notify_send.py', command[2])
        self.assertEqual('email', command[command.index('--service') + 1])
        message = command[command.index('--message') + 1]
        self.assertIn(job.script_name, message)
        self.assertIn('exit code 2', message)

    def test_off_does_nothing(self):
        job = create_job()
        with mock.patch.object(failure_alert.subprocess, 'run') as run:
            self.assertIsNone(failure_alert.send_failure_alert(job, exit_code=2, wait=True))
        run.assert_not_called()

    def test_normalize(self):
        self.assertEqual('auto', failure_alert.normalize_alert(True))
        self.assertEqual('', failure_alert.normalize_alert(None))
        self.assertEqual('all', failure_alert.normalize_alert(' ALL '))
