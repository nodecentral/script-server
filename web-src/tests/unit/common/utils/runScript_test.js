'use strict';
import {axiosInstance} from '@/common/utils/axios_utils';
import {errorText, lastLines, runScript, summaryLine} from '@/common/utils/runScript';
import {WHICH_LABELS} from '@/admin/components/tools/GiteaPage';

describe('runScript', function () {
    let calls;
    let originals;

    beforeEach(function () {
        calls = [];
        originals = {post: axiosInstance.post, get: axiosInstance.get};
        let polls = 0;
        axiosInstance.post = (url, body) => {
            calls.push(['post', url, body]);
            return Promise.resolve({data: url === 'executions/start' ? '42' : null});
        };
        axiosInstance.get = url => {
            calls.push(['get', url]);
            if (url.startsWith('executions/status/')) {
                polls += 1;
                return Promise.resolve({data: polls < 2 ? 'running' : 'finished'});
            }
            return Promise.resolve({data: {exitCode: 0, log: 'line\nSUMMARY: me/x @ abc: 2 new\n'}});
        };
    });

    afterEach(function () {
        axiosInstance.post = originals.post;
        axiosInstance.get = originals.get;
    });

    it('starts, waits, reads the log and cleans up', async function () {
        const result = await runScript('Import from Gitea', {which: 'One repo', apply: true},
            {sleepFn: () => Promise.resolve()});
        expect(result).toEqual({executionId: '42', exitCode: 0, log: 'line\nSUMMARY: me/x @ abc: 2 new\n'});
        const start = calls[0];
        expect(start[1]).toBe('executions/start');
        expect(start[2].get('__script_name')).toBe('Import from Gitea');
        expect(start[2].get('which')).toBe('One repo');
        expect(calls.filter(c => c[1] === 'executions/status/42').length).toBe(2);
        expect(calls.some(c => c[1] === 'executions/cleanup/42')).toBeTrue();
        expect(summaryLine(result.log)).toBe('me/x @ abc: 2 new');
    });

    it('describes errors and log tails', function () {
        expect(errorText({response: {data: {error: 'No token named'}}})).toBe('No token named');
        expect(errorText({response: {data: 'Bad value', statusText: 'Unprocessable'}})).toBe('Bad value');
        expect(errorText(new Error('boom'))).toBe('boom');
        expect(lastLines('a\nb\n\nc\nd\n', 2)).toBe('c / d');
    });

    it('sends the Which repos labels the runner shows', function () {
        expect(WHICH_LABELS).toEqual({one: 'One repo', installed: 'Update all installed', all: 'Install all'});
    });
});
