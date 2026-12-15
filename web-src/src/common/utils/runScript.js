// Runs a script through the normal executions API, as if Execute were pressed on its form, and
// waits for it: the run is in History like any other. Used by the admin tool pages (3.6.0).
import {axiosInstance} from '@/common/utils/axios_utils';
import {parametersToFormData} from '@/main-app/store/mainStoreHelper';
import get from 'lodash/get';

const POLL_INTERVAL_MS = 1000;
const MAX_WAIT_MS = 15 * 60 * 1000;

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

export function errorText(e) {
    const data = get(e, 'response.data');
    if (data && typeof data === 'object' && data.error) {
        return data.error;
    }
    if (typeof data === 'string' && data.trim()) {
        return data.trim();
    }
    return get(e, 'response.statusText') || get(e, 'message') || String(e);
}

export function summaryLine(log) {
    const line = (log || '').split('\n').reverse().find(l => l.startsWith('SUMMARY:'));
    return line ? line.substring('SUMMARY:'.length).trim() : null;
}

export function lastLines(log, count = 3) {
    return (log || '').trim().split('\n').filter(l => l.trim()).slice(-count).join(' / ');
}

// -> {executionId, exitCode, log}; throws when the run can't start or never finishes
export async function runScript(scriptName, parameters, {sleepFn = sleep} = {}) {
    const formData = parametersToFormData(parameters || {});
    formData.append('__script_name', scriptName);
    const {data: executionId} = await axiosInstance.post('executions/start', formData);
    try {
        const startedAt = Date.now();
        for (; ;) {
            await sleepFn(POLL_INTERVAL_MS);
            const {data: status} = await axiosInstance.get('executions/status/' + executionId);
            if (status === 'finished') {
                break;
            }
            if (Date.now() - startedAt > MAX_WAIT_MS) {
                throw new Error('still running after 15 minutes - see Logs');
            }
        }
        const {data: execution} = await axiosInstance.get('history/execution_log/long/' + executionId);
        return {executionId, exitCode: execution.exitCode, log: execution.log || ''};
    } finally {
        axiosInstance.post('executions/cleanup/' + executionId).catch(() => null);
    }
}

export function logLink(executionId) {
    return '#/logs/' + encodeURIComponent(executionId);
}
