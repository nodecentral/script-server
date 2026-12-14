"""The admin Schedules tab's service calls (3.3.0): list, edit, pause, delete, run now."""
import json
import os
from datetime import timedelta

from scheduling import scheduling_job
from scheduling.schedule_service import ScheduleNotFoundException, InvalidScheduleException
from tests.scheduling.schedule_service_test import ScheduleServiceTestCase, create_job, mocked_now
from utils import file_utils


class ScheduleAdminTest(ScheduleServiceTestCase):
    def create(self, **kwargs):
        prototype = create_job(**kwargs)
        return self.schedule_service.create_job(
            prototype.script_name,
            prototype.parameter_values,
            prototype.schedule.as_serializable_dict(),
            prototype.user)

    def test_list_soonest_first(self):
        later = self.create(repeatable=False, start_datetime=mocked_now + timedelta(hours=5))
        sooner = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=5))

        ids = [job.id for job, _ in self.schedule_service.list_jobs()]
        self.assertEqual([sooner, later], ids)

        next_times = [next_time for _, next_time in self.schedule_service.list_jobs()]
        self.assertEqual(mocked_now + timedelta(minutes=5), next_times[0])

    def test_list_paused_and_finished_last(self):
        paused = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))
        self.schedule_service.update_job(paused, None, None, False)
        active = self.create(repeatable=False, start_datetime=mocked_now + timedelta(hours=1))

        listed = self.schedule_service.list_jobs()
        self.assertEqual([active, paused], [job.id for job, _ in listed])
        self.assertIsNone(listed[1][1])

    def test_pause_is_saved_and_cancels_the_queued_run(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))
        queued_event = self.scheduler_mock.enterabs.return_value

        self.schedule_service.update_job(job_id, None, None, False)

        self.scheduler_mock.cancel.assert_called_with(queued_event)
        job = self.schedule_service.get_job(job_id)
        self.assertFalse(job.enabled)
        saved = self.read_saved(job_id)
        self.assertIs(False, saved['enabled'])
        self.assertFalse(scheduling_job.from_dict(saved).enabled)

    def test_resume(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))
        self.schedule_service.update_job(job_id, None, None, False)
        calls_before = self.scheduler_mock.enterabs.call_count

        self.schedule_service.update_job(job_id, None, None, True)

        self.assertEqual(calls_before + 1, self.scheduler_mock.enterabs.call_count)
        self.assertNotIn('enabled', self.read_saved(job_id))

    def test_old_queued_run_skipped_after_edit(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))
        old_job = self.schedule_service.get_job(job_id)
        old_path = self.schedule_service._jobs[job_id]['path']

        self.schedule_service.update_job(job_id, None, None, True)
        self.schedule_service._execute_job(old_job, old_path)

        self.execution_service.start_script.assert_not_called()

    def test_paused_job_does_not_run(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))
        job = self.schedule_service.update_job(job_id, None, None, False)

        self.schedule_service._execute_job(job, self.schedule_service._jobs[job_id]['path'])

        self.execution_service.start_script.assert_not_called()

    def test_edit_values_and_timing(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))

        job = self.schedule_service.update_job(
            job_id,
            {'p1': 'new', 'param_2': ['world']},
            {'repeatable': True, 'start_datetime': '2020-07-25T08:00:00.000000Z',
             'repeat_unit': 'days', 'repeat_period': 2},
            None)

        self.assertEqual({'p1': 'new', 'param_2': ['world']}, job.parameter_values)
        self.assertEqual('days', job.schedule.repeat_unit)
        self.assertEqual(0, job.schedule.executions_count)
        self.assertEqual(job_id, job.id)
        saved = self.read_saved(job_id)
        self.assertEqual({'p1': 'new', 'param_2': ['world']}, saved['parameter_values'])
        self.assertEqual(1, len(os.listdir(self.schedules_folder())))

    def test_edit_keeps_run_count(self):
        job_id = self.create(repeatable=True, executions_count=4)

        job = self.schedule_service.update_job(
            job_id, None,
            {'repeatable': True, 'start_datetime': '2020-07-25T08:00:00.000000Z',
             'repeat_unit': 'hours', 'repeat_period': 1},
            None)

        self.assertEqual(4, job.schedule.executions_count)

    def test_edit_rejects_past_one_off(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))

        self.assertRaisesRegex(InvalidScheduleException, 'has passed', self.schedule_service.update_job, job_id,
                               None, {'repeatable': False, 'start_datetime': '2020-07-24T10:00:00.000000Z'}, None)

    def test_edit_rejects_invalid_value(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))

        with self.assertRaises(Exception):
            self.schedule_service.update_job(job_id, {'param_2': ['not-a-choice']}, None, None)
        self.assertEqual({'p1': 987, 'param_2': ['hello', 'world']},
                         self.schedule_service.get_job(job_id).parameter_values)

    def test_delete(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))

        self.schedule_service.delete_job(job_id)

        self.assertEqual([], os.listdir(self.schedules_folder()))
        self.assertEqual([], self.schedule_service.list_jobs())
        self.assertRaises(ScheduleNotFoundException, self.schedule_service.get_job, job_id)
        self.scheduler_mock.cancel.assert_called()

    def test_run_now(self):
        job_id = self.create(repeatable=False, start_datetime=mocked_now + timedelta(minutes=1))

        self.schedule_service.run_now(job_id)

        self.execution_service.start_script.assert_called_once()
        self.assertTrue(self.schedule_service.next_run_time(self.schedule_service.get_job(job_id)))

    def test_unknown_job(self):
        self.assertRaises(ScheduleNotFoundException, self.schedule_service.update_job, '99', None, None, False)
        self.assertRaises(ScheduleNotFoundException, self.schedule_service.delete_job, '99')

    def schedules_folder(self):
        from tests import test_utils
        return os.path.join(test_utils.temp_folder, 'schedules')

    def read_saved(self, job_id):
        path = self.schedule_service._jobs[str(job_id)]['path']
        return json.loads(file_utils.read_file(path))
