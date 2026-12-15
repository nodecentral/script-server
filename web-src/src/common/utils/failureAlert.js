// Where a schedule sends an alert when a run fails (3.5.0). The values are notify_send.py's
// services; '' is off. Shared by the schedule dialog and the admin Schedules editor.
export const FAILURE_ALERT_OPTIONS = [
    {value: '', label: 'No alert'},
    {value: 'auto', label: 'Alert me (whichever is set up)'},
    {value: 'pushover', label: 'Alert via Pushover'},
    {value: 'prowl', label: 'Alert via Prowl'},
    {value: 'email', label: 'Alert by email'},
    {value: 'all', label: 'Alert via everything set up'}
];

export function failureAlertText(value) {
    const option = FAILURE_ALERT_OPTIONS.find(o => o.value === (value || ''));
    return option ? option.label : value;
}
