'use strict';
import ScriptView from '@/main-app/components/scripts/script-view';
import {STATUS_EXECUTING, STATUS_FINISHED} from '@/main-app/store/scriptExecutor';
import {shallowMount} from '@vue/test-utils';
import Vuex from 'vuex';
import {attachToDocument, createScriptServerTestVue, vueTicks} from '../test_utils';

const localVue = createScriptServerTestVue();
localVue.use(Vuex);

function createStore({config = {}, parameters, resets} = {}) {
    return new Vuex.Store({
        modules: {
            scriptConfig: {
                namespaced: true,
                state: {
                    scriptConfig: Object.assign({name: 'x', description: '', summary: 'One line'}, config),
                    parameters: parameters || [{name: 'folder', label: 'Folder'}],
                    loading: false
                }
            },
            scriptSetup: {
                namespaced: true,
                state: {errors: {}, parameterValues: {folder: '/data'}},
                getters: {hiddenParameters: () => [], visibleErrors: state => state.errors}
            },
            executions: {
                namespaced: true,
                state: {currentExecutor: null},
                actions: {startExecution() {}},
                modules: {e1: {namespaced: true, actions: {cleanup() {}}}}
            },
            scripts: {namespaced: true, state: {selectedScript: 'x'}}
        },
        actions: {
            resetScript() {
                resets.count++;
            }
        }
    });
}

const LOG_PANEL_STUB = {
    template: '<div class="log-panel-stub"/>',
    methods: {setLog() {}, appendLog() {}, setInlineImage() {}, removeInlineImage() {}}
};

describe('Test ScriptView Clear form (3.7.0)', function () {
    let view;
    let resets;

    function mountWith(options = {}) {
        resets = {count: 0};
        view = shallowMount(ScriptView, {
            attachTo: attachToDocument(), store: createStore({...options, resets}), localVue,
            stubs: {LogPanel: LOG_PANEL_STUB}
        });
        return vueTicks();
    }

    function setExecutor(status) {
        view.vm.$store.state.executions.currentExecutor = {state: {id: 'e1', status, parameterValues: {}, inlineImages: {}, logChunks: [], downloadableFiles: [], killEnabled: false}};
    }

    afterEach(function () {
        if (view) {
            view.destroy();
            view = null;
        }
    });

    it('shows a Clear form button next to Execute', async function () {
        await mountWith();
        const button = view.find('.actions-panel .button-clear');
        expect(button.exists()).toBeTrue();
        expect(button.text()).toContain('Clear form');
    });

    it('has no button on a runner without fields', async function () {
        await mountWith({parameters: []});
        expect(view.find('.button-clear').exists()).toBeFalse();
    });

    it('reloads the form, unfolds it and keeps the output', async function () {
        await mountWith();
        view.vm.formFoldedByRun = true;
        view.vm.formTouched = true;
        await view.find('.button-clear').trigger('click');
        expect(resets.count).toBe(1);
        expect(view.vm.formFoldedByRun).toBeFalse();
        expect(view.vm.formTouched).toBeFalse();
    });

    it('is disabled while a run is going', async function () {
        await mountWith();
        setExecutor(STATUS_EXECUTING);
        await vueTicks();
        expect(view.find('.button-clear').attributes('disabled')).toBe('disabled');
    });

    it('clears by itself when a run ends, with clear_after_execute', async function () {
        await mountWith({config: {clearAfterExecute: true}});
        view.vm.executeScript();
        setExecutor(STATUS_EXECUTING);
        await vueTicks();
        expect(resets.count).toBe(0);
        setExecutor(STATUS_FINISHED);
        await vueTicks();
        expect(resets.count).toBe(1);
    });

    it('does not clear for a finished run it did not start (a tab picked)', async function () {
        await mountWith({config: {clearAfterExecute: true}});
        setExecutor(STATUS_FINISHED);
        await vueTicks();
        expect(resets.count).toBe(0);
    });

    it('leaves the form alone after a run without clear_after_execute', async function () {
        await mountWith();
        view.vm.executeScript();
        setExecutor(STATUS_EXECUTING);
        await vueTicks();
        setExecutor(STATUS_FINISHED);
        await vueTicks();
        expect(resets.count).toBe(0);
    });
});
