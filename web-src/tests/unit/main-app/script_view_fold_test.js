'use strict';
import ScriptView from '@/main-app/components/scripts/script-view';
import {shallowMount} from '@vue/test-utils';
import Vuex from 'vuex';
import {attachToDocument, createScriptServerTestVue, vueTicks} from '../test_utils';

const localVue = createScriptServerTestVue();
localVue.use(Vuex);

function createStore({errors = {}, hidden = [], parameters, config = {}, loading = false} = {}) {
    return new Vuex.Store({
        modules: {
            scriptConfig: {
                namespaced: true,
                state: {
                    scriptConfig: Object.assign({description: '', summary: 'One line'}, config),
                    parameters: parameters || [{name: 'folder', label: 'Folder'}],
                    loading
                }
            },
            scriptSetup: {
                namespaced: true,
                state: {errors, parameterValues: {folder: '/data'}},
                getters: {
                    hiddenParameters: () => hidden,
                    visibleErrors: state => state.errors
                }
            },
            executions: {namespaced: true, state: {currentExecutor: null}},
            scripts: {namespaced: true, state: {selectedScript: 'x'}}
        }
    });
}

const LOG_PANEL_STUB = {
    template: '<div class="log-panel-stub"/>',
    methods: {
        setLog() {
        }, appendLog() {
        }, setInlineImage() {
        }, removeInlineImage() {
        }
    }
};

describe('Test ScriptView fold when ready (fold_when_ready)', function () {
    let view;

    function mountWith(options) {
        view = shallowMount(ScriptView, {
            attachTo: attachToDocument(), store: createStore(options), localVue,
            stubs: {LogPanel: LOG_PANEL_STUB}
        });
        return vueTicks();
    }

    afterEach(function () {
        if (view) {
            view.destroy();
            view = null;
        }
    });

    it('folds a form whose defaults are enough', async function () {
        await mountWith();
        expect(view.vm.formFolded).toBeTrue();
        expect(view.find('.run-summary-label').text()).toBe('Ready to run with');
        expect(view.find('.run-summary').text()).toContain('Folder: /data');
        expect(view.find('.script-description-block').element.style.display).toBe('none');
    });

    it('opens a form that needs an answer', async function () {
        await mountWith({errors: {folder: 'required'}});
        expect(view.vm.formFolded).toBeFalse();
        expect(view.find('.run-summary').exists()).toBeFalse();
    });

    it('opens by itself when a field starts to need an answer', async function () {
        await mountWith();
        view.vm.$store.state.scriptSetup.errors = {folder: 'required'};
        await vueTicks();
        expect(view.vm.formFolded).toBeFalse();
    });

    it('stays open once the user taps Change', async function () {
        await mountWith();
        await view.find('.run-summary').trigger('click');
        expect(view.vm.formFolded).toBeFalse();
        view.vm.$store.state.scriptSetup.errors = {};
        await vueTicks();
        expect(view.vm.formFolded).toBeFalse();
    });

    it('ignores events the page made itself', async function () {
        await mountWith({errors: {folder: 'required'}});
        view.find('.parameters-holder').element.dispatchEvent(new Event('change', {bubbles: true}));
        view.vm.$store.state.scriptSetup.errors = {};
        await vueTicks();
        expect(view.vm.formFolded).toBeTrue();
    });

    it('does not fold with fold_when_ready false', async function () {
        await mountWith({config: {foldWhenReady: false}});
        expect(view.vm.formFolded).toBeFalse();
    });

    it('does not fold a form with no visible fields', async function () {
        await mountWith({hidden: ['folder']});
        expect(view.vm.formFolded).toBeFalse();
    });

    it('does not fold while loading', async function () {
        await mountWith({loading: true});
        expect(view.vm.formFolded).toBeFalse();
    });
});
