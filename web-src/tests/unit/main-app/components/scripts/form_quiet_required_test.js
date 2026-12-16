'use strict';

import {mount} from '@vue/test-utils';
import ParameterField from '@/main-app/components/scripts/ParameterField.vue';
import ScriptParametersView from '@/main-app/components/scripts/script-parameters-view.vue';
import LogPanel from '@/common/components/log_panel';

// 3.7.0: "required" stays quiet until the field was left or Execute was pressed
describe('Test quiet required', function () {
    const isQuiet = ScriptParametersView.methods.isQuietRequired;

    function state(overrides) {
        return Object.assign({errorsRevealed: false, touchedFields: [], parameterErrors: {name: 'required'}}, overrides);
    }

    it('is quiet for an untouched required field', function () {
        expect(isQuiet.call(state(), {name: 'name'})).toBeTrue();
    });

    it('shows once the field was left', function () {
        expect(isQuiet.call(state({touchedFields: ['name']}), {name: 'name'})).toBeFalse();
    });

    it('shows after a failed Execute', function () {
        expect(isQuiet.call(state({errorsRevealed: true}), {name: 'name'})).toBeFalse();
    });

    it('never hides other errors', function () {
        expect(isQuiet.call(state({parameterErrors: {name: 'Obsolete value'}}), {name: 'name'})).toBeFalse();
        expect(isQuiet.call(state({parameterErrors: {}}), {name: 'name'})).toBeFalse();
    });

    it('ParameterField marks itself', function () {
        const field = mount(ParameterField, {propsData: {parameter: {name: 'x'}, quietRequired: true}});
        expect(field.classes()).toContain('quiet-required');
        field.destroy();
    });
});

describe('Test log panel fit content', function () {
    it('only the banner panel fits its content', function () {
        const banner = mount(LogPanel, {propsData: {fitContent: true}});
        const output = mount(LogPanel, {propsData: {}});
        expect(banner.classes()).toContain('fit-content');
        expect(output.classes()).not.toContain('fit-content');
        banner.destroy();
        output.destroy();
    });
});
