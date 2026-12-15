'use strict';
import {describeLastRun, pickLastRun} from '@/main-app/components/scripts/LastRunButton';

describe('LastRunButton helpers', function () {
    const records = [
        {id: '1', script: 'Disk Usage Chart', startTime: '2026-12-14T10:00:00Z', exitCode: 0, status: 'finished'},
        {id: '2', script: 'Disk Usage', startTime: '2026-12-14T09:00:00Z', exitCode: 0, status: 'finished'},
        {id: '3', script: 'Disk Usage', startTime: '2026-12-14T11:00:00Z', exitCode: 2, status: 'finished'}
    ];

    it('picks the newest run of exactly this script', function () {
        expect(pickLastRun(records, 'Disk Usage').id).toBe('3');
    });

    it('returns null when the script has no run', function () {
        expect(pickLastRun(records, 'MOTD')).toBeNull();
        expect(pickLastRun(undefined, 'MOTD')).toBeNull();
    });

    it('describes a failed run', function () {
        const text = describeLastRun(records[2], new Date('2026-12-14T12:00:00Z'));
        expect(text).toContain('failed (exit code 2)');
    });

    it('describes an OK and a running run', function () {
        expect(describeLastRun(records[1])).toContain('finished OK');
        expect(describeLastRun({startTime: '2026-12-14T11:00:00Z', status: 'running'})).toContain('still running');
    });
});
