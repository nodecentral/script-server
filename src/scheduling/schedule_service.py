import copy
import json
import logging
import os
import threading

from auth.user import User
from config.config_service import ConfigService
from execution.execution_service import ExecutionService
from execution.id_generator import IdGenerator
from scheduling import failure_alert, scheduling_job
from scheduling.schedule_config import read_schedule_config, InvalidScheduleException
from scheduling.scheduler import Scheduler
from scheduling.scheduling_job import SchedulingJob
from utils import file_utils, date_utils, custom_json

SCRIPT_NAME_KEY = 'script_name'
USER_KEY = 'user'
PARAM_VALUES_KEY = 'parameter_values'

JOB_SCHEDULE_KEY = 'schedule'

LOGGER = logging.getLogger('script_server.scheduling.schedule_service')


def restore_jobs(schedules_folder):
    files = [file for file in os.listdir(schedules_folder) if file.endswith('.json')]
    files.sort()

    job_path_dict = {}
    ids = []  # list of ALL ids, including broken configs

    for file in files:
        try:
            job_path = os.path.join(schedules_folder, file)
            content = file_utils.read_file(job_path)
            job_json = custom_json.loads(content)
            ids.append(job_json['id'])

            job = scheduling_job.from_dict(job_json)

            job_path_dict[job_path] = job
        except:
            LOGGER.exception('Failed to parse schedule file: ' + file)

    return job_path_dict, ids


class ScheduleService:

    def __init__(self,
                 config_service: ConfigService,
                 execution_service: ExecutionService,
                 conf_folder):
        self._schedules_folder = os.path.join(conf_folder, 'schedules')
        file_utils.prepare_folder(self._schedules_folder)

        self._config_service = config_service
        self._execution_service = execution_service

        # job id -> {'job', 'path', 'event'}: every known job, including paused and finished ones,
        # so the admin Schedules tab can list and change them (3.3.0). 'event' is the queued
        # scheduler entry, None when nothing is queued.
        self._jobs = {}
        self._jobs_lock = threading.RLock()

        (jobs, ids) = restore_jobs(self._schedules_folder)
        self._id_generator = IdGenerator(ids)

        self.scheduler = Scheduler()

        for job_path, job in jobs.items():
            self.schedule_job(job, job_path)

    def create_job(self, script_name, parameter_values, incoming_schedule_config, user: User,
                   alert_on_failure=''):
        if user is None:
            raise InvalidUserException('User id is missing')

        config_model = self._config_service.load_config_model(script_name, user, parameter_values)
        self.validate_script_config(config_model)

        schedule_config = read_schedule_config(incoming_schedule_config)

        if not schedule_config.repeatable and date_utils.is_past(schedule_config.start_datetime):
            raise InvalidScheduleException('Start date should be in the future')

        if schedule_config.end_option == 'end_datetime':
            if schedule_config.start_datetime > schedule_config.end_arg:
                raise InvalidScheduleException('End date should be after start date')

        if schedule_config.end_option == 'max_executions' and schedule_config.end_arg <= 0:
            raise InvalidScheduleException('Count should be greater than 0!')

        id = self._id_generator.next_id()

        normalized_values = {}
        for parameter_name, value_wrapper in config_model.parameter_values.items():
            if value_wrapper.user_value is not None:
                normalized_values[parameter_name] = value_wrapper.user_value

        job = SchedulingJob(id, user, schedule_config, script_name, normalized_values,
                            alert_on_failure=self._read_alert(alert_on_failure))

        job_path = self.save_job(job)

        self.schedule_job(job, job_path)

        return id

    @staticmethod
    def validate_script_config(config_model):
        if not config_model.schedulable:
            raise UnavailableScriptException(config_model.name + ' is not schedulable')

        for parameter in config_model.parameters:
            if parameter.secure:
                raise UnavailableScriptException(
                    'Script contains secure parameters (' + parameter.str_name() + '), this is not supported')

    @staticmethod
    def next_run_time(job: SchedulingJob):
        """When the job runs next, or None if it never will (paused, past one-off, ended)."""
        schedule = job.schedule

        if not job.enabled:
            return None

        if not schedule.repeatable and date_utils.is_past(schedule.start_datetime):
            return None

        if schedule.end_option == 'max_executions' and schedule.end_arg <= schedule.executions_count:
            return None

        next_datetime = schedule.get_next_time()

        if schedule.end_option == 'end_datetime':
            if next_datetime > schedule.end_arg:
                return None

        return next_datetime

    def schedule_job(self, job: SchedulingJob, job_path):
        with self._jobs_lock:
            entry = self._jobs.get(job.id)
            if (entry is not None) and (entry['job'] is not job):
                # replaced by an edit (or deleted and re-created) since this run was queued
                return

            if entry is None:
                entry = {'job': job, 'path': job_path, 'event': None}
                self._jobs[job.id] = entry
            entry['path'] = job_path
            entry['event'] = None

            next_datetime = self.next_run_time(job)
            if next_datetime is None:
                return

            LOGGER.info(
                'Scheduling ' + job.get_log_name() + ' at ' + next_datetime.astimezone(tz=None).strftime('%H:%M, %d %B %Y'))

            entry['event'] = self.scheduler.schedule(next_datetime, self._execute_job, (job, job_path))

    def _execute_job(self, job: SchedulingJob, job_path):
        with self._jobs_lock:
            entry = self._jobs.get(job.id)
            if (entry is not None) and (entry['job'] is not job):
                LOGGER.info(job.get_log_name() + ' was changed, skipping its old run')
                return
            if not job.enabled:
                LOGGER.info(job.get_log_name() + ' is paused, skipping execution')
                return

        LOGGER.info('Executing ' + job.get_log_name())

        if not os.path.exists(job_path):
            LOGGER.info(job.get_log_name() + ' was removed, skipping execution')
            return

        script_name = job.script_name
        parameter_values = job.parameter_values
        user = job.user

        try:
            config = self._config_service.load_config_model(script_name, user, parameter_values)
            self.validate_script_config(config)

            execution_id = self._execution_service.start_script(config, user)
            LOGGER.info('Started script #' + str(execution_id) + ' for ' + job.get_log_name())

            # before the auto cleanup below, which forgets the execution and its exit code
            self._alert_when_failed(job, execution_id)

            if config.scheduling_auto_cleanup:
                def cleanup():
                    self._execution_service.cleanup_execution(execution_id, user)

                self._execution_service.add_finish_listener(cleanup, execution_id)

            if job.schedule.repeatable:
                job.schedule.executions_count += 1

                self.save_job(job)

        except Exception as e:
            LOGGER.exception('Failed to execute ' + job.get_log_name())
            failure_alert.send_failure_alert(job, error=e)

        self.schedule_job(job, job_path)

    def _alert_when_failed(self, job, execution_id):
        if not job.alert_on_failure:
            return

        def check():
            exit_code = self._execution_service.get_exit_code(execution_id)
            if exit_code != 0:
                LOGGER.info(job.get_log_name() + ' run #' + str(execution_id) + ' failed ('
                            + str(exit_code) + '), sending an alert')
                failure_alert.send_failure_alert(job, exit_code=exit_code)

        self._execution_service.add_finish_listener(check, execution_id)

    def save_job(self, job: SchedulingJob):
        user = job.user
        script_name = job.script_name

        filename = file_utils.to_filename('%s_%s_%s.json' % (script_name, user.get_audit_name(), job.id))
        path = os.path.join(self._schedules_folder, filename)
        file_utils.write_file(
            path,
            json.dumps(job.as_serializable_dict(), indent=2))

        return path

    # --- the admin Schedules tab (3.3.0) ---

    def list_jobs(self):
        """Every known job with when it runs next, soonest first; paused and finished ones last."""
        with self._jobs_lock:
            entries = [(entry['job'], entry['path']) for entry in self._jobs.values()]

        result = []
        for job, path in entries:
            if not os.path.exists(path):
                continue
            try:
                next_time = self.next_run_time(job)
            except Exception:
                LOGGER.exception('Cannot work out the next run of ' + job.get_log_name())
                next_time = None
            result.append((job, next_time))

        def sort_key(item):
            job, next_time = item
            if next_time is not None:
                return 0, next_time.timestamp(), job.script_name
            return (1 if job.enabled else 2), 0, job.script_name

        return sorted(result, key=sort_key)

    def get_job(self, job_id):
        with self._jobs_lock:
            entry = self._jobs.get(str(job_id))
            if (entry is None) or (not os.path.exists(entry['path'])):
                raise ScheduleNotFoundException('Schedule #' + str(job_id) + ' no longer exists')
            return entry['job']

    @staticmethod
    def _read_alert(value):
        try:
            return failure_alert.normalize_alert(value)
        except ValueError as e:
            raise InvalidScheduleException(str(e))

    def update_job(self, job_id, parameter_values, incoming_schedule_config, enabled,
                   alert_on_failure=None):
        """Replaces a job's values, timing and paused state, keeping its id, owner and run count."""
        old_job = self.get_job(job_id)

        if parameter_values is None:
            normalized_values = copy.deepcopy(old_job.parameter_values)
        else:
            config_model = self._config_service.load_config_model(old_job.script_name, old_job.user, parameter_values)
            if config_model is None:
                raise UnavailableScriptException('Script "' + old_job.script_name + '" no longer exists')
            self.validate_script_config(config_model)

            normalized_values = {}
            for parameter_name, value_wrapper in config_model.parameter_values.items():
                if value_wrapper.user_value is not None:
                    normalized_values[parameter_name] = value_wrapper.user_value

        if incoming_schedule_config is None:
            schedule_config = copy.deepcopy(old_job.schedule)
        else:
            schedule_config = read_schedule_config(incoming_schedule_config)
            if schedule_config.repeatable:
                if incoming_schedule_config.get('executions_count') is None:
                    schedule_config.executions_count = old_job.schedule.executions_count or 0

            if schedule_config.end_option == 'end_datetime':
                if schedule_config.start_datetime > schedule_config.end_arg:
                    raise InvalidScheduleException('End date should be after start date')
            if (schedule_config.end_option == 'max_executions') and (schedule_config.end_arg <= 0):
                raise InvalidScheduleException('Count should be greater than 0!')

        enabled = old_job.enabled if enabled is None else bool(enabled)
        if enabled and (not schedule_config.repeatable) and date_utils.is_past(schedule_config.start_datetime):
            raise InvalidScheduleException('That time has passed: pick a time in the future')

        alert = old_job.alert_on_failure if alert_on_failure is None else self._read_alert(alert_on_failure)
        new_job = SchedulingJob(old_job.id, old_job.user, schedule_config, old_job.script_name,
                                normalized_values, enabled, alert)

        with self._jobs_lock:
            old_entry = self._jobs.get(old_job.id)
            if old_entry is not None:
                self.scheduler.cancel(old_entry['event'])
                del self._jobs[old_job.id]

            job_path = self.save_job(new_job)
            if (old_entry is not None) and (old_entry['path'] != job_path) and os.path.exists(old_entry['path']):
                os.remove(old_entry['path'])

            self.schedule_job(new_job, job_path)

        LOGGER.info('Updated ' + new_job.get_log_name() + ('' if enabled else ' (paused)'))
        return new_job

    def delete_job(self, job_id):
        with self._jobs_lock:
            job = self.get_job(job_id)
            entry = self._jobs.pop(job.id)
            self.scheduler.cancel(entry['event'])
            if os.path.exists(entry['path']):
                os.remove(entry['path'])

        LOGGER.info('Deleted ' + job.get_log_name())

    def run_now(self, job_id):
        """Starts the job's script once, now, as its owner; its schedule is unchanged."""
        job = self.get_job(job_id)

        config = self._config_service.load_config_model(job.script_name, job.user, job.parameter_values)
        if config is None:
            raise UnavailableScriptException('Script "' + job.script_name + '" no longer exists')
        self.validate_script_config(config)

        execution_id = self._execution_service.start_script(config, job.user)
        LOGGER.info('Started script #' + str(execution_id) + ' for ' + job.get_log_name() + ' (run now)')
        self._alert_when_failed(job, execution_id)
        return execution_id

    def stop(self):
        self.scheduler.stop()


class InvalidUserException(Exception):
    def __init__(self, message) -> None:
        super().__init__(message)


class ScheduleNotFoundException(Exception):
    def __init__(self, message) -> None:
        super().__init__(message)


class UnavailableScriptException(Exception):
    def __init__(self, message) -> None:
        super().__init__(message)
