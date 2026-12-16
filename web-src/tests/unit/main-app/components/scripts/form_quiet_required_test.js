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

// 3.7.0: the (i) follows the label's text, not the corner of a wide field
describe('Test info button placement', function () {
    function mountField(labelHtml) {
        return mount(ParameterField, {
            attachTo: document.body,
            propsData: {parameter: {name: 'mode', description: 'More about it'}},
            slots: {default: labelHtml}
        });
    }

    it('sits right after a wide field\'s label', async function () {
        const field = mountField('<div class="button-group-field" style="width: 900px">'
            + '<span class="button-group-label" style="display: block">What to do</span></div>');
        field.vm.placeInfo();
        await field.vm.$nextTick();
        const button = field.find('.parameter-info-button').element;
        const left = parseInt(button.style.left, 10);
        expect(left).toBeGreaterThan(20);
        expect(left).toBeLessThan(200);
        field.destroy();
    });

    it('stays in the corner when there is no label', async function () {
        const field = mountField('<div class="something-else">x</div>');
        field.vm.placeInfo();
        await field.vm.$nextTick();
        expect(field.find('.parameter-info-button').element.style.left).toBe('');
        field.destroy();
    });

    it('opens its popover under the button', async function () {
        const field = mountField('<div class="button-group-field" style="width: 900px">'
            + '<span class="button-group-label" style="display: block">What to do</span></div>');
        field.vm.placeInfo();
        await field.vm.$nextTick();
        await field.find('.parameter-info-button').trigger('click');
        await field.vm.$nextTick();
        await field.vm.$nextTick();
        const popover = field.find('.parameter-info-popover').element;
        expect(parseInt(popover.style.left, 10)).toBeLessThan(200);
        field.destroy();
    });
});
