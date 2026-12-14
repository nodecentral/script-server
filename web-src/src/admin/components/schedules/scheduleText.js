// Plain-English descriptions of a schedule, for the Schedules tab (3.3.0).

const DAY_NAMES = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

function capitalise(text) {
    return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

function singular(unit) {
    return unit.endsWith('s') ? unit.slice(0, -1) : unit;
}

export function formatDateTime(iso) {
    if (!iso) {
        return '';
    }
    const date = new Date(iso);
    if (isNaN(date.getTime())) {
        return String(iso);
    }
    return date.toLocaleString(undefined, {
        weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
    });
}

export function formatTime(iso) {
    const date = new Date(iso);
    return date.toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'});
}

export function describeRepeat(schedule) {
    if (!schedule.repeatable) {
        return 'Once';
    }
    const period = Number(schedule.repeatPeriod) || 1;
    const unit = schedule.repeatUnit || 'days';
    let text = period === 1 ? 'Every ' + singular(unit) : 'Every ' + period + ' ' + unit;

    if (unit === 'weeks' && schedule.weekDays && schedule.weekDays.length) {
        const days = [...schedule.weekDays]
            .map(day => day.toLowerCase())
            .sort((a, b) => DAY_NAMES.indexOf(a) - DAY_NAMES.indexOf(b))
            .map(day => capitalise(day.slice(0, 3)));
        text += ' on ' + days.join(', ');
    }
    if (schedule.startDatetime && unit !== 'minutes' && unit !== 'hours') {
        text += ' at ' + formatTime(schedule.startDatetime);
    }
    return text;
}

export function describeEnd(schedule) {
    if (!schedule.repeatable) {
        return '';
    }
    if (schedule.endOption === 'max_executions') {
        return 'Ends after ' + schedule.endArg + ' run' + (Number(schedule.endArg) === 1 ? '' : 's');
    }
    if (schedule.endOption === 'end_datetime') {
        return 'Ends ' + formatDateTime(schedule.endArg);
    }
    return 'Never ends';
}

export function describeRelative(iso, now = new Date()) {
    if (!iso) {
        return '';
    }
    const minutes = Math.round((new Date(iso).getTime() - now.getTime()) / 60000);
    if (minutes < 1) {
        return 'due now';
    }
    if (minutes < 60) {
        return 'in ' + minutes + ' min';
    }
    const hours = Math.round(minutes / 60);
    if (hours < 48) {
        return 'in ' + hours + ' hour' + (hours === 1 ? '' : 's');
    }
    return 'in ' + Math.round(hours / 24) + ' days';
}

// ISO string <-> the value of an <input type="datetime-local"> (local time, minutes)
export function toLocalInput(iso) {
    if (!iso) {
        return '';
    }
    const date = new Date(iso);
    if (isNaN(date.getTime())) {
        return '';
    }
    const pad = n => String(n).padStart(2, '0');
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate())
        + 'T' + pad(date.getHours()) + ':' + pad(date.getMinutes());
}

export function fromLocalInput(value) {
    if (!value) {
        return null;
    }
    const date = new Date(value);
    return isNaN(date.getTime()) ? null : date.toISOString();
}

export {DAY_NAMES};
