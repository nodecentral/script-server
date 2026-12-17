<template>
  <div :id="id" class="script-view">
    <ScriptLoadingText v-if="loading && !scriptConfig" :loading="loading" :script="selectedScript"/>
    <div v-show="!formFolded && (scriptSummary || scriptDescription)" class="script-description-block">
      <p v-if="scriptSummary" class="script-summary">{{ scriptSummary }}</p>
      <p v-show="scriptDescription && (!scriptSummary || descriptionOpen)"
         ref="description"
         :class="{clamped: !descriptionOpen && !scriptSummary}"
         class="script-description"
         v-html="formattedDescription"/>
      <button v-if="showDescriptionToggle" class="description-toggle" type="button"
              @click="descriptionOpen = !descriptionOpen">
        {{ descriptionOpen ? 'Less' : 'More' }}
      </button>
    </div>
    <div v-if="preloadOutput && preloadCollapsed && !showLog && !hasErrors && !hideExecutionControls"
         class="preload-toggle-bar">
      <button :aria-expanded="preloadOpen ? 'true' : 'false'" class="preload-toggle" type="button"
              @click="preloadOpen = !preloadOpen">
        <i class="material-icons">{{ preloadOpen ? 'expand_more' : 'chevron_right' }}</i>
        <span class="preload-toggle-text">{{ preloadSummaryText }}</span>
        <span class="preload-toggle-action">{{ preloadOpen ? 'Hide' : 'Show' }}</span>
      </button>
    </div>
    <button v-if="formFolded" class="run-summary" type="button" @click="unfoldForm">
      <span class="run-summary-label">{{ foldedByRun ? 'Ran with' : 'Ready to run with' }}</span>
      <span class="run-summary-chips">
        <span v-for="chip in runSummaryChips" :key="chip.name" class="run-summary-chip">{{ chip.text }}</span>
        <span v-if="runSummaryChips.length === 0" class="run-summary-chip">no values</span>
      </span>
      <span class="run-summary-edit"><i class="material-icons">edit</i><span
          class="run-summary-edit-text">{{ foldedByRun ? 'Edit the form' : 'Change' }}</span></span>
    </button>
    <div v-show="!formFolded" class="parameters-holder"
         @change="markTouched" @click="markTouched" @focusin="markTouched" @input="markTouched">
      <ScriptParametersView ref="parametersView"/>
    </div>
    <div class="actions-panel">
      <button :disabled="!enableExecuteButton || scheduleMode"
              class="button-execute btn"
              v-bind:class="{ disabled: !enableExecuteButton }"
              @click="executeScript">
        Execute
      </button>
      <button v-if="showClearButton"
              :disabled="!enableClearButton"
              class="button-clear btn-flat"
              title="Clear the form: back to its defaults, with its lists filled in again"
              type="button"
              @click="clearForm">
        <i class="material-icons">clear_all</i><span class="button-clear-text">Clear form</span>
      </button>
      <button :disabled="!enableStopButton"
              class="button-stop btn"
              v-bind:class="{
                    disabled: !enableStopButton,
                    'red lighten-1': !killEnabled,
                    'red darken-3': killEnabled}"
              @click="stopScript">
        {{ stopButtonLabel }}
      </button>
      <div v-if="schedulable" class="button-gap"></div>
      <ScheduleButton v-if="schedulable" :disabled="!enableScheduleButton" @click="openSchedule"/>
    </div>
    <div v-if="nextStepHint && !formFolded && !hideExecutionControls" class="next-step-hint">{{ nextStepHint }}</div>
    <LogPanel v-show="showLog && !hasErrors && !hideExecutionControls" ref="logPanel" :outputFormat="outputFormat"/>
    <LogPanel v-if="preloadOutput && (!preloadCollapsed || preloadOpen) && !showLog && !hasErrors && !hideExecutionControls"
              ref="preloadOutputPanel"
              fit-content
              :output-format="preloadOutputFormat"/>
    <div v-if="hasErrors" v-show="!hideExecutionControls" class="validation-panel">
      <h6 class="header">Validation failed. Errors list:</h6>
      <ul class="validation-errors-list">
        <li v-for="error in shownErrors">{{ error }}</li>
      </ul>
    </div>
    <div v-if="downloadableFiles && (downloadableFiles.length > 0) && !scheduleMode" v-show="!hideExecutionControls"
         class="files-download-panel">
      <a v-for="file in downloadableFiles"
         :download="file.filename"
         :href="file.url"
         class="waves-effect btn-flat"
         target="_blank">
        {{ file.filename }}
        <i class="material-icons right">file_download</i>
      </a>
    </div>
    <div v-if="inputPromptText" v-show="!hideExecutionControls" class="script-input-panel input-field">
      <label :for="'inputField-' + id" class="script-input-label">{{ inputPromptText }}</label>
      <input :id="'inputField-' + id" ref="inputField"
             class="script-input-field"
             type="text"
             v-on:keyup="inputKeyUpHandler">
    </div>
    <ScriptViewScheduleHolder v-if="!hideExecutionControls"
                              ref="scheduleHolder"
                              :scriptConfigComponentsHeight="scriptConfigComponentsHeight"
                              @close="scheduleMode = false"/>
  </div>
</template>

<script>

import LogPanel from '@/common/components/log_panel'
import {deepCloneObject, forEachKeyValue, isEmptyObject, isEmptyString, isNull} from '@/common/utils/common';
import ScheduleButton from '@/main-app/components/scripts/ScheduleButton';
import ScriptLoadingText from '@/main-app/components/scripts/ScriptLoadingText';
import ScriptViewScheduleHolder from '@/main-app/components/scripts/ScriptViewScheduleHolder';
import DOMPurify from 'dompurify';
import {marked} from 'marked';
import {mapActions, mapGetters, mapState} from 'vuex'
import {STATUS_DISCONNECTED, STATUS_ERROR, STATUS_EXECUTING, STATUS_FINISHED} from '../../store/scriptExecutor';
import ScriptParametersView from './script-parameters-view'

export default {
  data: function () {
    return {
      id: null,
      everStarted: false,
      shownErrors: [],
      nextLogIndex: 0,
      lastInlineImages: {},
      scheduleMode: false,
      scriptConfigComponentsHeight: 0,
      // 3.3.0 presentation state
      descriptionOpen: false,
      descriptionOverflows: false,
      preloadOpen: false,
      formFoldedByRun: false,
      // 3.6.0: a form with nothing to fill in opens folded, until the user changes it
      formTouched: false,
      // 3.7.0 clear_after_execute: the run started here clears the form when it ends
      clearWhenFinished: false
    }
  },

  props: {
    hideExecutionControls: Boolean
  },

  mounted: function () {
    this.id = 'script-panel-' + this._uid;
  },

  components: {
    ScriptLoadingText,
    LogPanel,
    ScriptParametersView,
    ScheduleButton,
    ScriptViewScheduleHolder
  },

  computed: {
    ...mapState('scriptConfig', {
      scriptDescription: state => state.scriptConfig ? state.scriptConfig.description : '',
      loading: 'loading',
      scriptConfig: 'scriptConfig',
      outputFormat: state => state.scriptConfig ? state.scriptConfig.outputFormat : undefined,
      preloadOutput: state => state.preloadScript?.['output'],
      preloadOutputFormat: state => state.preloadScript?.['format']
    }),
    ...mapState('scriptSetup', {
      parameterErrors: 'errors',
      parameterValues: 'parameterValues'
    }),
    ...mapState('scriptConfig', {
      configParameters: 'parameters'
    }),
    ...mapGetters('scriptSetup', ['hiddenParameters', 'visibleErrors']),

    scriptSummary() {
      return this.scriptConfig ? this.scriptConfig.summary : null;
    },

    showDescriptionToggle() {
      if (isEmptyString(this.scriptDescription)) {
        return false;
      }
      return !!this.scriptSummary || this.descriptionOverflows || this.descriptionOpen;
    },

    preloadCollapsed() {
      return !!(this.scriptConfig && this.scriptConfig.preloadCollapsed);
    },

    preloadSummaryText() {
      const text = firstTextLine(this.preloadOutput, this.preloadOutputFormat);
      return text || 'Details';
    },

    // Execute folds the form so the output gets the room (fold_on_execute, default on)
    foldedByRun() {
      if (!this.formFoldedByRun || !this.showLog || this.hasErrors || this.hideExecutionControls) {
        return false;
      }
      return !(this.scriptConfig && this.scriptConfig.foldOnExecute === false);
    },

    visibleParameterCount() {
      const hidden = this.hiddenParameters || [];
      return (this.configParameters || []).filter(p => !hidden.includes(p.name)).length;
    },

    // Every visible field has a usable value (its defaults are enough to run)
    formReady() {
      if (!this.scriptConfig || this.loading || this.visibleParameterCount === 0) {
        return false;
      }
      const errors = this.visibleErrors || {};
      return !Object.keys(errors).some(name => !!errors[name]);
    },

    // fold_when_ready (default on): open folded while nothing needs filling in, so the
    // banner and the output keep the screen (a phone above all). It opens by itself as
    // soon as a field needs an answer, and stays open once the user changes anything.
    foldedWhenReady() {
      if (this.formTouched || this.showLog || this.hasErrors || this.hideExecutionControls
          || this.scheduleMode || !this.formReady) {
        return false;
      }
      return !(this.scriptConfig && this.scriptConfig.foldWhenReady === false);
    },

    formFolded() {
      return this.foldedByRun || this.foldedWhenReady;
    },

    // 3.7.0: back to the form as it opened, without reloading the page
    showClearButton() {
      return !!this.scriptConfig && !this.hideExecutionControls && this.visibleParameterCount > 0;
    },

    enableClearButton() {
      return !this.loading && this.status !== STATUS_EXECUTING;
    },

    runSummaryChips() {
      const hidden = this.hiddenParameters || [];
      const chips = [];
      for (const parameter of (this.configParameters || [])) {
        if (hidden.includes(parameter.name)) {
          continue;
        }
        const text = chipValue(parameter, (this.parameterValues || {})[parameter.name]);
        if (text === null) {
          continue;
        }
        chips.push({name: parameter.name, text: (parameter.label || parameter.name) + ': ' + text});
      }
      return chips;
    },

    nextStepHint() {
      const errors = this.visibleErrors || {};
      for (const parameter of (this.configParameters || [])) {
        const error = errors[parameter.name];
        if (error) {
          const label = parameter.label || parameter.name;
          return error === 'required' ? 'Next: fill in ' + label : label + ': ' + error;
        }
      }
      return null;
    },
    ...mapState('executions', {
      currentExecutor: 'currentExecutor'
    }),
    ...mapState('scripts', ['selectedScript']),

    hasErrors: function () {
      return !isNull(this.shownErrors) && (this.shownErrors.length > 0);
    },

    formattedDescription: function () {
      if (isEmptyString(this.scriptDescription)) {
        return '';
      }

      const descriptionHtml = DOMPurify.sanitize(marked.parse(this.scriptDescription, {gfm: true, breaks: true}));
      const paragraphRemoval = document.createElement('div');
      paragraphRemoval.innerHTML = descriptionHtml.trim();

      for (var i = 0; i < paragraphRemoval.childNodes.length; i++) {
        var child = paragraphRemoval.childNodes[i];
        if (child.tagName === 'P') {
          i += child.childNodes.length - 1;

          while (child.childNodes.length > 0) {
            paragraphRemoval.insertBefore(child.firstChild, child);
          }

          paragraphRemoval.removeChild(child);
        }
      }

      return paragraphRemoval.innerHTML;
    },

    enableExecuteButton() {
      if (this.scheduleMode) {
        return false;
      }

      if (this.hideExecutionControls) {
        return false;
      }

      if (this.loading) {
        return false;
      }

      if (isNull(this.currentExecutor)) {
        return true;
      }

      return this.currentExecutor.state.status === STATUS_FINISHED
          || this.currentExecutor.state.status === STATUS_DISCONNECTED
          || this.currentExecutor.state.status === STATUS_ERROR;
    },

    enableScheduleButton() {
      if (this.hideExecutionControls) {
        return false;
      }

      if (this.loading) {
        return false;
      }

      if (isNull(this.currentExecutor)) {
        return true;
      }

      return this.currentExecutor.state.status === STATUS_FINISHED
          || this.currentExecutor.state.status === STATUS_DISCONNECTED
          || this.currentExecutor.state.status === STATUS_ERROR;
    },

    enableStopButton() {
      return this.status === STATUS_EXECUTING;
    },

    stopButtonLabel() {
      if (this.status === STATUS_EXECUTING) {
        if (this.killEnabled) {
          return 'Kill';
        }

        if (!isNull(this.killEnabledTimeout)) {
          return 'Stop (' + this.killEnabledTimeout + ')';
        }
      }

      return 'Stop';
    },

    status() {
      return isNull(this.currentExecutor) ? null : this.currentExecutor.state.status;
    },

    showLog() {
      return !isNull(this.currentExecutor) && !this.scheduleMode;
    },

    downloadableFiles() {
      if (!this.currentExecutor) {
        return [];
      }

      return this.currentExecutor.state.downloadableFiles;
    },

    inlineImages() {
      if (!this.currentExecutor) {
        return {};
      }

      return this.currentExecutor.state.inlineImages;
    },

    inputPromptText() {
      if (this.status !== STATUS_EXECUTING) {
        return null;
      }

      return this.currentExecutor.state.inputPromptText;
    },

    logChunks() {
      if (!this.currentExecutor) {
        return [];
      }

      return this.currentExecutor.state.logChunks;
    },

    killEnabled() {
      return !isNull(this.currentExecutor) && this.currentExecutor.state.killEnabled;
    },

    killEnabledTimeout() {
      return isNull(this.currentExecutor) ? null : this.currentExecutor.state.killTimeoutSec;
    },

    schedulable() {
      return this.scriptConfig && this.scriptConfig.schedulable;
    }
  },

  methods: {
    inputKeyUpHandler: function (event) {
      if (event.keyCode === 13) {
        const inputField = this.$refs.inputField;

        this.sendUserInput(inputField.value);

        inputField.value = '';
      }
    },

    validatePreExecution: function () {
      this.shownErrors = [];

      // only fields the user can see: a hidden field is not sent, so its error doesn't matter
      const errors = this.visibleErrors || {};
      if (!isEmptyObject(errors)) {
        const labels = {};
        for (const parameter of (this.configParameters || [])) {
          labels[parameter.name] = parameter.label || parameter.name;
        }
        forEachKeyValue(errors, (paramName, error) => {
          this.shownErrors.push((labels[paramName] || paramName) + ': ' + error);
        });
        // fields untouched so far now show their "required" too
        if (this.$refs.parametersView && this.$refs.parametersView.revealErrors) {
          this.$refs.parametersView.revealErrors();
        }
        return false;
      }

      return true;
    },

    executeScript: function () {
      if (!this.validatePreExecution()) {
        return;
      }

      this.startExecution();
      this.formFoldedByRun = true;
      this.clearWhenFinished = !!(this.scriptConfig && this.scriptConfig.clearAfterExecute);
      this.descriptionOpen = false;
    },

    // only the user's own events: a dropdown filling itself in doesn't count
    markTouched(event) {
      if (!event || event.isTrusted) {
        this.formTouched = true;
      }
    },

    // Clear form: every field back to its default and every list filled in again (the
    // same reload as opening the runner), while the last run's output stays on screen
    clearForm() {
      this.formFoldedByRun = false;
      this.formTouched = false;
      this.shownErrors = [];
      if (this.$refs.parametersView && this.$refs.parametersView.resetFeedback) {
        this.$refs.parametersView.resetFeedback();
      }
      this.$store.dispatch('resetScript');
    },

    unfoldForm() {
      this.formFoldedByRun = false;
      this.formTouched = true;
    },

    measureDescription() {
      this.$nextTick(() => {
        const element = this.$refs.description;
        if (!element || this.descriptionOpen || this.scriptSummary) {
          return;
        }
        this.descriptionOverflows = element.scrollHeight > element.clientHeight + 2;
      });
    },

    openSchedule: function () {
      if (!this.validatePreExecution()) {
        return;
      }

      this.$refs.scheduleHolder.open();
      this.scheduleMode = true;
    },

    ...mapActions('executions', {
      startExecution: 'startExecution'
    }),

    stopScript() {
      if (isNull(this.currentExecutor)) {
        return;
      }

      if (this.killEnabled) {
        this.$store.dispatch('executions/' + this.currentExecutor.state.id + '/killExecution');
      } else {
        this.$store.dispatch('executions/' + this.currentExecutor.state.id + '/stopExecution');
      }
    },

    sendUserInput(value) {
      if (isNull(this.currentExecutor)) {
        return;
      }

      this.$store.dispatch('executions/' + this.currentExecutor.state.id + '/sendUserInput', value);
    },

    setLog: function (text) {
      this.$refs.logPanel.setLog(text);
    },

    appendLog: function (text) {
      this.$refs.logPanel.appendLog(text);
    },


  },

  watch: {
    inputPromptText: function (value) {
      if (isNull(value) && isNull(this.$refs.inputField)) {
        return;
      }

      var fieldUpdater = function () {
        this.$refs.inputField.value = '';
        if (!isNull(value)) {
          this.$refs.inputField.focus();
        }
      }.bind(this);

      if (this.$refs.inputField) {
        fieldUpdater();
      } else {
        this.$nextTick(fieldUpdater);
      }
    },

    logChunks: {
      immediate: true,
      handler(newValue, oldValue) {
        const updateLog = () => {
          if (isNull(newValue)) {
            this.setLog('');
            this.nextLogIndex = 0;

            return;
          }

          if (newValue !== oldValue) {
            this.setLog('');
            this.nextLogIndex = 0;
          }

          for (; this.nextLogIndex < newValue.length; this.nextLogIndex++) {
            const logChunk = newValue[this.nextLogIndex];

            this.appendLog(logChunk);
          }
        }

        if (isNull(this.$refs.logPanel)) {
          this.$nextTick(updateLog);
        } else {
          updateLog();
        }
      }
    },

    preloadOutput: {
      handler(newValue, _) {
        this.$nextTick(() => {
          if (this.$refs.preloadOutputPanel) {
            this.$refs.preloadOutputPanel.setLog(newValue);
          }
        })
      }
    },

    inlineImages: {
      handler(newValue, oldValue) {
        const logPanel = this.$refs.logPanel;

        forEachKeyValue(this.lastInlineImages, (key, value) => {
          if (!newValue.hasOwnProperty(key)) {
            logPanel.removeInlineImage(key);
          } else if (value !== newValue[key]) {
            logPanel.setInlineImage(key, value);
          }
        });

        forEachKeyValue(newValue, (key, value) => {
          if (!this.lastInlineImages.hasOwnProperty(key)) {
            logPanel.setInlineImage(key, value);
          }
        });

        this.lastInlineImages = deepCloneObject(newValue);
      }
    },

    formattedDescription() {
      this.measureDescription();
    },

    selectedScript() {
      this.clearWhenFinished = false;
      this.formFoldedByRun = false;
      this.formTouched = false;
      this.descriptionOpen = false;
      this.preloadOpen = false;
    },

    currentExecutor(newExecutor) {
      if (isNull(newExecutor)) {
        this.formFoldedByRun = false;
        this.clearWhenFinished = false;
      }
    },

    scriptConfig: {
      immediate: true,
      handler() {
        this.shownErrors = []

        this.$nextTick(() => {
          // 200 is a rough height for headers,buttons, description, etc.
          const otherElemsHeight = 200;

          if (isNull(this.$refs.parametersView)) {
            this.scriptConfigComponentsHeight = otherElemsHeight;
            return;
          }

          const paramHeight = this.$refs.parametersView.$el.clientHeight;

          this.scriptConfigComponentsHeight = paramHeight + otherElemsHeight;
        })
      }
    },

    status: {
      handler(newStatus) {
        if (newStatus === STATUS_FINISHED) {
          this.$store.dispatch('executions/' + this.currentExecutor.state.id + '/cleanup');
          if (this.clearWhenFinished) {
            this.clearWhenFinished = false;
            this.clearForm();
          }
        }
      }
    }
  }
}

function chipValue(parameter, value) {
  if (isNull(value) || value === '' || (Array.isArray(value) && value.length === 0)) {
    return null;
  }
  if (parameter.secure) {
    return '••••';
  }
  if (parameter.withoutValue) {
    return (value === true || value === 'true') ? 'yes' : null;
  }
  let text = Array.isArray(value) ? value.join(', ') : String(value);
  if (text.length > 40) {
    text = text.substring(0, 39) + '…';
  }
  return text;
}

function firstTextLine(output, format) {
  if (isEmptyString(output)) {
    return '';
  }
  let text = output;
  if (format === 'html' || format === 'html_iframe') {
    const doc = new DOMParser().parseFromString(output, 'text/html');
    doc.querySelectorAll('style, script, title').forEach(e => e.remove());
    text = doc.body ? (doc.body.innerText || doc.body.textContent || '') : '';
  } else {
    // terminal output: drop ANSI codes
    text = text.replace(/\u001b\[[0-9;]*m/g, '');
  }
  const line = text.split('\n').map(l => l.trim()).find(l => l.length > 0) || '';
  return line.length > 120 ? line.substring(0, 119) + '…' : line;
}
</script>

<style scoped>

.script-view {
  display: flex;
  flex-direction: column;
  flex: 1 1 0;


  /* (firefox)
      we have to specify min-size explicitly, because by default it's content size.
      It means, that when child content is larger than parent, it will grow out of parent
      See https://drafts.csswg.org/css-flexbox/#min-size-auto
      and https://bugzilla.mozilla.org/show_bug.cgi?id=1114904
  */
  min-height: 0;
}

.actions-panel,
.files-download-panel {
  flex: 0 0 content;
}

.script-description,
.script-loading-text {
  margin: 0;
}

.script-description-block {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.script-summary {
  margin: 0;
  font-size: 1.05rem;
}

/* long descriptions fold to 3 lines; More opens the rest */
.script-description.clamped {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.description-toggle,
.preload-toggle,
.run-summary {
  border: 0;
  background: none;
  cursor: pointer;
  font: inherit;
}

.description-toggle {
  padding: 2px 0;
  min-height: 32px;
  color: var(--primary-color);
}

.preload-toggle-bar {
  margin-top: 8px;
}

.preload-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 6px 12px;
  border-radius: 6px;
  background: var(--surface-color);
  text-align: left;
}

.preload-toggle-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.preload-toggle-action,
.run-summary-edit {
  color: var(--primary-color);
}

.run-summary {
  margin-top: 12px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  min-height: 44px;
  border: 1px solid var(--separator-color, rgba(0, 0, 0, 0.12));
  border-radius: 6px;
  text-align: left;
}

.run-summary-label {
  color: var(--font-color-medium);
}

.run-summary-chip {
  padding: 3px 10px;
  border-radius: 14px;
  background: var(--background-color-high-emphasis);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.run-summary-chips {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

/* a phone: one line, so the banner and the output keep the screen */
@media (max-width: 600px) {
  .run-summary {
    flex-wrap: nowrap;
  }

  .run-summary-chips {
    flex-wrap: nowrap;
    overflow: hidden;
    -webkit-mask-image: linear-gradient(to right, black 85%, transparent);
    mask-image: linear-gradient(to right, black 85%, transparent);
  }

  .run-summary-chip {
    flex-shrink: 0;
  }

  .run-summary-label {
    white-space: nowrap;
  }

  .run-summary-edit-text {
    display: none;
  }
}

.run-summary-edit {
  display: flex;
  align-items: center;
  gap: 4px;
}

.run-summary-edit i {
  font-size: 18px;
}

.next-step-hint {
  margin-top: 4px;
  font-size: 0.85rem;
  color: var(--font-color-medium);
}

.actions-panel {
  margin-top: 8px;
  display: flex;

  /* 3.3.0: on a long form, Execute stays on screen */
  position: sticky;
  bottom: 0;
  z-index: 5;
  padding: 8px 0;
  background: var(--background-color);
}

.actions-panel > .button-gap {
  flex: 3 1 1px;
}

.button-execute {
  flex: 4 1 312px;
}

.button-clear {
  margin-left: 8px;
  flex: 0 0 auto;
  padding: 0 12px;
  display: flex;
  align-items: center;
  color: var(--primary-color);
  text-transform: none;
}

.button-clear i {
  margin-right: 4px;
}

.button-clear[disabled] {
  background: none !important;
}

/* a phone: the icon only, so Execute keeps its width */
@media (max-width: 600px) {
  .button-clear-text {
    display: none;
  }

  .button-clear i {
    margin-right: 0;
  }
}

.button-stop {
  margin-left: 16px;
  flex: 1 1 104px;
  color: var(--font-on-primary-color-main)
}

.schedule-button {
  margin-left: 32px;
  flex: 1 0 auto;
}

.script-input-panel {
  margin-top: 20px;
  margin-bottom: 0;
}

.script-input-panel input[type=text] {
  margin: 0;
  width: 100%;
  height: 1.5em;
  font-size: 1rem;
}

.script-input-panel > label {
  transform: translateY(-30%);
  margin-left: 2px;
}

.script-input-panel.input-field > label.active {
  color: var(--primary-color);
  transform: translateY(-70%) scale(0.8);
}

.validation-panel {
  overflow-y: auto;
  flex: 1;

  margin: 20px 0 8px;
}

.validation-panel .header {
  padding-left: 0;
}

.validation-errors-list {
  margin-left: 12px;
  margin-top: 8px;
}

.validation-errors-list li {
  color: #F44336;
}

.files-download-panel {
  margin-top: 12px;
}

.files-download-panel a {
  color: var(--primary-color);
  padding-left: 16px;
  padding-right: 16px;
  margin-right: 8px;
  text-transform: none;
}

.files-download-panel a > i {
  margin-left: 8px;
  vertical-align: middle;
  font-size: 1.5em;
  line-height: 2em;
}

.script-view >>> .log-panel {
  margin-top: 12px;
}

</style>
