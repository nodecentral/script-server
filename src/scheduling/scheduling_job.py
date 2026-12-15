from auth import user
from auth.user import User
from scheduling import schedule_config
from scheduling.failure_alert import normalize_alert
from scheduling.schedule_config import ScheduleConfig


class SchedulingJob:
    def __init__(self, id, user, schedule_config, script_name, parameter_values, enabled=True,
                 alert_on_failure='') -> None:
        self.id = str(id)
        self.user = user  # type: User
        self.schedule = schedule_config  # type: ScheduleConfig
        self.script_name = script_name
        self.parameter_values = parameter_values  # type: dict
        # False: paused from the admin Schedules tab (3.3.0). Kept, but never run until resumed.
        self.enabled = enabled
        # Where to send an alert when a run fails (3.5.0): '' off, or a notify_send service
        # (see scheduling/failure_alert.py).
        self.alert_on_failure = alert_on_failure or ''

    def as_serializable_dict(self):
        result = {
            'id': self.id,
            'user': self.user.as_serializable_dict(),
            'schedule': self.schedule.as_serializable_dict(),
            'script_name': self.script_name,
            'parameter_values': self.parameter_values
        }
        if not self.enabled:
            # only written when paused, so an older Script Server reads the file as before
            result['enabled'] = False
        if self.alert_on_failure:
            # only written when on; an older Script Server ignores it (and sends no alert)
            result['alert_on_failure'] = self.alert_on_failure
        return result

    def get_log_name(self):
        return 'Job#' + str(self.id) + '-' + self.script_name


def from_dict(job_as_dict):
    id = job_as_dict['id']
    parsed_user = user.from_serialized_dict(job_as_dict['user'])
    schedule = schedule_config.read_schedule_config(job_as_dict['schedule'])
    script_name = job_as_dict['script_name']
    parameter_values = job_as_dict['parameter_values']

    enabled = job_as_dict.get('enabled', True) is not False
    try:
        alert_on_failure = normalize_alert(job_as_dict.get('alert_on_failure'))
    except ValueError:
        alert_on_failure = 'auto'

    return SchedulingJob(id, parsed_user, schedule, script_name, parameter_values, enabled,
                         alert_on_failure)
