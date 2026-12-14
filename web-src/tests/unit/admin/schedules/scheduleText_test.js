'use strict';

import {
    describeEnd,
    describeRelative,
    describeRepeat,
    fromLocalInput,
    toLocalInput
} from '@/admin/components/schedules/scheduleText';

describe('Test schedule descriptions', function () {
    it('Test once', function () {
        expect(describeRepeat({repeatable: false})).toEqual('Once');
        expect(describeEnd({repeatable: false})).toEqual('');
    });

    it('Test every 15 minutes has no time of day', function () {
        expect(describeRepeat({repeatable: true, repeatPeriod: 15, repeatUnit: 'minutes',
            startDatetime: '2026-12-14T10:00:00Z'})).toEqual('Every 15 minutes');
    });

    it('Test every week, days in week order', function () {
        const text = describeRepeat({repeatable: true, repeatPeriod: 1, repeatUnit: 'weeks',
            weekDays: ['Thursday', 'monday']});
        expect(text).toEqual('Every week on Mon, Thu');
    });

    it('Test every 2 days mentions the time', function () {
        expect(describeRepeat({repeatable: true, repeatPeriod: 2, repeatUnit: 'days',
            startDatetime: '2026-12-14T10:00:00Z'})).toMatch(/^Every 2 days at /);
    });

    it('Test ends', function () {
        expect(describeEnd({repeatable: true, endOption: 'never'})).toEqual('Never ends');
        expect(describeEnd({repeatable: true, endOption: 'max_executions', endArg: 1})).toEqual('Ends after 1 run');
        expect(describeEnd({repeatable: true, endOption: 'max_executions', endArg: 5})).toEqual('Ends after 5 runs');
    });

    it('Test relative time', function () {
        const now = new Date('2026-12-14T10:00:00Z');
        expect(describeRelative('2026-12-14T10:00:20Z', now)).toEqual('due now');
        expect(describeRelative('2026-12-14T10:20:00Z', now)).toEqual('in 20 min');
        expect(describeRelative('2026-12-14T13:00:00Z', now)).toEqual('in 3 hours');
        expect(describeRelative('2026-12-17T10:00:00Z', now)).toEqual('in 3 days');
    });

    it('Test datetime-local round trip', function () {
        const iso = '2026-12-14T17:41:00.000Z';
        expect(fromLocalInput(toLocalInput(iso))).toEqual(iso);
        expect(fromLocalInput('')).toBeNull();
        expect(toLocalInput(null)).toEqual('');
    });
});
