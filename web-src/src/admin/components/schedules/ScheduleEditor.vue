<template>
  <div class="schedule-editor-backdrop" @click.self="$emit('close')">
    <div aria-modal="true" class="schedule-editor" role="dialog">
      <div class="schedule-editor-header">
        <span class="schedule-editor-title">Edit schedule{{ scriptName ? ': ' + scriptName : '' }}</span>
        <button class="schedule-editor-close" title="Close" type="button" @click="$emit('close')">
          <i class="material-icons">close</i>
        </button>
      </div>

      <div v-if="loading" class="schedule-editor-body">Loading…</div>
      <div v-else-if="loadError" class="schedule-editor-body schedule-editor-error">{{ loadError }}</div>

      <div v-else class="schedule-editor-body">
        <h6 class="editor-heading">When</h6>

        <div class="editor-row">
          <div class="choice-buttons">
            <button :class="{selected: !timing.repeatable}" type="button" @click="timing.repeatable = false">Once</button>
            <button :class="{selected: timing.repeatable}" type="button" @click="timing.repeatable = true">Repeat</button>
          </div>
          <label class="editor-check">
            <input v-model="enabled" class="filled-in" type="checkbox">
            <span>Active (untick to pause)</span>
          </label>
        </div>

        <div class="editor-row">
          <label class="editor-label" for="schedule-start">{{ timing.repeatable ? 'Starting' : 'Run at' }}</label>
          <input id="schedule-start" v-model="timing.start" class="editor-input" type="datetime-local">
        </div>

        <template v-if="timing.repeatable">
          <div class="editor-row">
            <span class="editor-label">Every</span>
            <input v-model.number="timing.repeatPeriod" aria-label="Repeat every" class="editor-input editor-number"
                   min="1" type="number">
            <select v-model="timing.repeatUnit" aria-label="Unit" class="browser-default editor-select">
              <option value="minutes">minutes</option>
              <option value="hours">hours</option>
              <option value="days">days</option>
              <option value="weeks">weeks</option>
              <option value="months">months</option>
            </select>
          </div>

          <div v-if="timing.repeatUnit === 'weeks'" class="editor-row">
            <span class="editor-label">On</span>
            <div class="day-chips">
              <button v-for="day in days" :key="day" :class="{selected: timing.weekDays.includes(day)}"
                      class="day-chip" type="button" @click="toggleDay(day)">
                {{ day.slice(0, 3) }}
              </button>
            </div>
          </div>

          <div class="editor-row">
            <span class="editor-label">Ends</span>
            <select v-model="timing.endOption" aria-label="Ends" class="browser-default editor-select">
              <option value="never">never</option>
              <option value="end_datetime">on a date</option>
              <option value="max_executions">after a number of runs</option>
            </select>
            <input v-if="timing.endOption === 'end_datetime'" v-model="timing.endDatetime" aria-label="End date"
                   class="editor-input" type="datetime-local">
            <template v-if="timing.endOption === 'max_executions'">
              <input v-model.number="timing.maxExecutions" aria-label="Number of runs"
                     class="editor-input editor-number" min="1" type="number">
              <span class="editor-note">runs (ran {{ executionsCount }} so far)</span>
            </template>
          </div>
        </template>

        <div class="editor-row">
          <label class="editor-label" for="schedule-alert">If a run fails</label>
          <select id="schedule-alert" v-model="alertOnFailure" class="browser-default editor-select">
            <option v-for="option in alertOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
          </select>
        </div>

        <h6 class="editor-heading">Values</h6>
        <div v-if="formError" class="schedule-editor-error">{{ formError }} The values can't be changed.</div>
        <div v-else-if="!visibleParameters.length" class="editor-note">This script has nothing to fill in.</div>

        <div v-for="parameter in visibleParameters" :key="parameter.name" class="editor-field">
          <label :for="fieldId(parameter)" class="editor-field-label">
            {{ labelOf(parameter) }}
          </label>

          <label v-if="parameter.withoutValue" class="editor-check">
            <input :id="fieldId(parameter)" :checked="isTrue(values[parameter.name])" class="filled-in"
                   type="checkbox" @change="setValue(parameter, $event.target.checked)">
            <span>{{ parameter.description || 'On' }}</span>
          </label>

          <select v-else-if="parameter.type === 'list'" :id="fieldId(parameter)"
                  :value="values[parameter.name]" class="browser-default editor-select editor-wide"
                  @change="setValue(parameter, $event.target.value)">
            <option v-if="!parameter.required" value="">(none)</option>
            <option v-if="isMissing(parameter)" :value="values[parameter.name]">
              {{ values[parameter.name] }} (no longer offered)
            </option>
            <option v-for="choice in parameter.values || []" :key="choice" :value="choice">{{ choice }}</option>
          </select>

          <div v-else-if="parameter.type === 'multiselect'" :id="fieldId(parameter)" class="editor-multi">
            <label v-for="choice in multiChoices(parameter)" :key="choice" class="editor-check">
              <input :checked="asArray(values[parameter.name]).includes(choice)" class="filled-in" type="checkbox"
                     @change="toggleMulti(parameter, choice, $event.target.checked)">
              <span>{{ choice }}</span>
            </label>
          </div>

          <textarea v-else-if="parameter.type === 'multiline_text'" :id="fieldId(parameter)"
                    :value="values[parameter.name]" class="editor-textarea" rows="3"
                    @input="setValue(parameter, $event.target.value)"></textarea>

          <span v-else-if="parameter.type === 'file_upload'" class="editor-note">
            An uploaded file can't be changed here: make a new schedule from the script.
          </span>

          <template v-else>
            <input :id="fieldId(parameter)" :list="parameter.type === 'editable_list' ? fieldId(parameter) + '-list' : null"
                   :placeholder="parameter.placeholder || ''"
                   :type="parameter.type === 'int' ? 'number' : (parameter.secure ? 'password' : 'text')"
                   :value="values[parameter.name]" autocapitalize="off" autocorrect="off"
                   class="editor-input editor-wide" spellcheck="false"
                   @input="setValue(parameter, $event.target.value)">
            <datalist v-if="parameter.type === 'editable_list'" :id="fieldId(parameter) + '-list'">
              <option v-for="choice in parameter.values || []" :key="choice" :value="choice"/>
            </datalist>
          </template>

          <span v-if="parameter.hint" class="editor-hint">{{ parameter.hint }}</span>
        </div>
      </div>

      <div class="schedule-editor-footer">
        <span v-if="saveError" class="schedule-editor-error">{{ saveError }}</span>
        <button class="btn-flat" type="button" @click="$emit('close')">Cancel</button>
        <button :disabled="loading || !!loadError || saving" class="btn" type="button" @click="save">Save</button>
      </div>
    </div>
  </div>
</template>

<script>
import {axiosInstance} from '@/common/utils/axios_utils';
import {parameterLabel} from '@/common/utils/parameterLabel';
import {computeHidden, filterVisibleValues} from '@/main-app/utils/visibility';
import {DAY_NAMES, fromLocalInput, toLocalInput} from './scheduleText';
import {FAILURE_ALERT_OPTIONS} from '@/common/utils/failureAlert';

function errorText(e) {
  return (e.response && (e.response.statusText || e.response.data)) || e.message || 'Failed';
}

export default {
  name: 'ScheduleEditor',

  props: {
    scheduleId: {type: String, required: true}
  },

  data() {
    return {
      loading: true,
      loadError: null,
      formError: null,
      saving: false,
      saveError: null,
      scriptName: null,
      enabled: true,
      alertOnFailure: '',
      alertOptions: FAILURE_ALERT_OPTIONS,
      executionsCount: 0,
      timing: null,
      parameters: [],
      values: {},
      days: DAY_NAMES
    };
  },

  computed: {
    hidden() {
      return computeHidden(this.parameters, this.values);
    },
    visibleParameters() {
      return this.parameters.filter(parameter => !this.hidden.has(parameter.name));
    }
  },

  async mounted() {
    document.addEventListener('keydown', this.onKey);
    try {
      const response = await axiosInstance.get('admin/schedules/' + encodeURIComponent(this.scheduleId));
      const {schedule, form} = response.data;
      this.scriptName = schedule.scriptName;
      this.enabled = schedule.enabled;
      this.alertOnFailure = schedule.alertOnFailure || '';
      this.executionsCount = schedule.schedule.executionsCount || 0;
      this.timing = this.readTiming(schedule.schedule);
      this.parameters = form.parameters || [];
      this.values = {...(schedule.parameterValues || {}), ...(form.values || {})};
      this.formError = form.error || null;
      this.fillDefaults();
    } catch (e) {
      this.loadError = 'Could not load the schedule: ' + errorText(e);
    } finally {
      this.loading = false;
    }
  },

  beforeDestroy() {
    document.removeEventListener('keydown', this.onKey);
    clearTimeout(this.refreshTimer);
  },

  methods: {
    onKey(event) {
      if (event.key === 'Escape') {
        this.$emit('close');
      }
    },

    readTiming(schedule) {
      const weekDays = (schedule.weekDays || []).map(day => day.toLowerCase());
      return {
        repeatable: !!schedule.repeatable,
        start: toLocalInput(schedule.startDatetime),
        repeatPeriod: schedule.repeatPeriod || 1,
        repeatUnit: schedule.repeatUnit || 'days',
        weekDays: weekDays.length ? weekDays : [DAY_NAMES[(new Date().getDay() + 6) % 7]],
        endOption: schedule.endOption || 'never',
        endDatetime: schedule.endOption === 'end_datetime' ? toLocalInput(schedule.endArg) : '',
        maxExecutions: schedule.endOption === 'max_executions' ? schedule.endArg : 1
      };
    },

    toggleDay(day) {
      const days = this.timing.weekDays;
      this.timing.weekDays = days.includes(day) ? days.filter(d => d !== day) : [...days, day];
    },

    fieldId(parameter) {
      return 'schedule-field-' + this.parameters.indexOf(parameter);
    },

    labelOf(parameter) {
      return parameterLabel(parameter);
    },

    isTrue(value) {
      return value === true || value === 'true';
    },

    asArray(value) {
      if (Array.isArray(value)) {
        return value;
      }
      return (value === null || value === undefined || value === '') ? [] : [value];
    },

    isMissing(parameter) {
      const value = this.values[parameter.name];
      return value !== null && value !== undefined && value !== ''
          && !(parameter.values || []).includes(value);
    },

    multiChoices(parameter) {
      const choices = [...(parameter.values || [])];
      this.asArray(this.values[parameter.name]).forEach(value => {
        if (!choices.includes(value)) {
          choices.push(value);
        }
      });
      return choices;
    },

    toggleMulti(parameter, choice, checked) {
      const current = this.asArray(this.values[parameter.name]).filter(value => value !== choice);
      this.setValue(parameter, checked ? [...current, choice] : current);
    },

    // A field with no stored value (added to the runner later, or never sent) starts at its default,
    // as it would on the script's own form. Returns whether anything was filled in.
    fillDefaults() {
      let filled = false;
      for (const parameter of this.parameters) {
        const value = this.values[parameter.name];
        const empty = value === undefined || value === null || value === ''
            || (Array.isArray(value) && !value.length);
        const hasDefault = parameter.default !== undefined && parameter.default !== null && parameter.default !== '';
        if (empty && hasDefault && !(parameter.name in this.values)) {
          this.$set(this.values, parameter.name, parameter.default);
          filled = true;
        }
      }
      return filled;
    },

    setValue(parameter, value) {
      this.$set(this.values, parameter.name, value);
      this.saveError = null;
      this.scheduleRefresh();
    },

    // Dependent dropdowns: ask the server for the choices that follow the new values
    scheduleRefresh() {
      clearTimeout(this.refreshTimer);
      this.refreshTimer = setTimeout(this.refreshForm, 400);
    },

    async refreshForm() {
      if (this.formError) {
        return;
      }
      const sent = {...this.values};
      try {
        const response = await axiosInstance.post(
            'admin/schedules/' + encodeURIComponent(this.scheduleId) + '/form', {parameterValues: sent});
        if (JSON.stringify(sent) === JSON.stringify(this.values)) {
          this.parameters = response.data.parameters || [];
          if (this.fillDefaults()) {
            this.scheduleRefresh();
          }
        }
      } catch (e) {
        // Keep the current choices; Save reports anything that is wrong
      }
    },

    buildSchedule() {
      const timing = this.timing;
      const start = fromLocalInput(timing.start);
      if (!start) {
        throw new Error('Pick a start date and time');
      }
      const schedule = {
        repeatable: timing.repeatable,
        startDatetime: start,
        endOption: 'never',
        endArg: null,
        repeatUnit: timing.repeatUnit,
        repeatPeriod: timing.repeatPeriod,
        weekDays: timing.weekDays
      };
      if (timing.repeatable) {
        if (!(timing.repeatPeriod >= 1)) {
          throw new Error('"Every" should be 1 or more');
        }
        if (timing.repeatUnit === 'weeks' && !timing.weekDays.length) {
          throw new Error('Pick at least one day of the week');
        }
        if (timing.endOption === 'end_datetime') {
          const end = fromLocalInput(timing.endDatetime);
          if (!end) {
            throw new Error('Pick the end date and time');
          }
          schedule.endOption = 'end_datetime';
          schedule.endArg = end;
        } else if (timing.endOption === 'max_executions') {
          if (!(timing.maxExecutions >= 1)) {
            throw new Error('The number of runs should be 1 or more');
          }
          schedule.endOption = 'max_executions';
          schedule.endArg = timing.maxExecutions;
        }
      }
      return schedule;
    },

    async save() {
      this.saveError = null;
      let schedule;
      try {
        schedule = this.buildSchedule();
      } catch (e) {
        this.saveError = e.message;
        return;
      }

      const body = {schedule, enabled: this.enabled, alertOnFailure: this.alertOnFailure};
      if (!this.formError) {
        body.parameterValues = filterVisibleValues(this.parameters, this.values);
      }

      this.saving = true;
      try {
        await axiosInstance.put('admin/schedules/' + encodeURIComponent(this.scheduleId), body);
        this.$emit('saved');
      } catch (e) {
        this.saveError = errorText(e);
      } finally {
        this.saving = false;
      }
    }
  }
}
</script>

<style scoped>
.schedule-editor-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 24px 12px;
  background: rgba(0, 0, 0, 0.45);
  overflow-y: auto;
}

.schedule-editor {
  width: 100%;
  max-width: 640px;
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - 48px);
  border-radius: 10px;
  background: var(--background-color);
  color: var(--font-color-main);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.35);
}

.schedule-editor-header {
  display: flex;
  align-items: center;
  padding: 12px 12px 12px 20px;
  border-bottom: 1px solid var(--separator-color);
}

.schedule-editor-title {
  flex: 1 1 auto;
  font-size: 1.2em;
  font-weight: 500;
}

.schedule-editor-close {
  border: none;
  background: none;
  color: var(--font-color-medium);
  cursor: pointer;
  padding: 6px;
}

.schedule-editor-body {
  flex: 1 1 auto;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  padding: 8px 20px 16px;
}

.schedule-editor-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 16px;
  border-top: 1px solid var(--separator-color);
}

.schedule-editor-footer .schedule-editor-error {
  flex: 1 1 100%;
}

.schedule-editor-footer .btn {
  background-color: var(--primary-color);
}

.schedule-editor-footer .btn-flat {
  color: var(--primary-color);
}

.schedule-editor-error {
  color: #D32F2F;
  white-space: pre-wrap;
}

.editor-heading {
  margin: 16px 0 8px;
  font-weight: 500;
  color: var(--primary-color);
}

.editor-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  margin: 10px 0;
}

.editor-label {
  flex: 0 0 70px;
  color: var(--font-color-medium);
}

.schedule-editor .editor-input {
  height: 2.4em;
  margin: 0;
  width: auto;
}

.schedule-editor .editor-number {
  width: 5em;
}

.schedule-editor .editor-wide {
  width: 100%;
}

.editor-select {
  height: 2.4em;
  border: 1px solid var(--outline-color);
  border-radius: 4px;
  background: var(--background-color);
  color: var(--font-color-main);
  padding: 0 6px;
  width: auto;
}

.editor-textarea {
  width: 100%;
  min-height: 4em;
  border: 1px solid var(--outline-color);
  border-radius: 4px;
  background: var(--background-color);
  color: var(--font-color-main);
  padding: 6px;
}

.editor-check span {
  color: var(--font-color-main);
}

.editor-note, .editor-hint {
  font-size: 0.9em;
  color: var(--font-color-medium);
}

.editor-hint {
  display: block;
  margin-top: 2px;
}

.editor-field {
  margin: 14px 0;
}

.editor-field-label {
  display: block;
  margin-bottom: 4px;
  font-size: 0.9em;
  color: var(--font-color-medium);
}

.editor-multi {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.day-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.day-chip {
  min-width: 48px;
  min-height: 36px;
  border-radius: 18px;
  border: 1px solid var(--outline-color);
  background: none;
  color: var(--font-color-main);
  text-transform: capitalize;
  cursor: pointer;
}

.day-chip.selected {
  background: var(--primary-color);
  border-color: var(--primary-color);
  color: var(--font-on-primary-color-main);
}

.choice-buttons {
  display: inline-flex;
  border: 1px solid var(--outline-color);
  border-radius: 8px;
  overflow: hidden;
}

.choice-buttons button {
  min-height: 36px;
  padding: 0 16px;
  border: none;
  border-right: 1px solid var(--outline-color);
  background: none;
  color: var(--font-color-main);
  cursor: pointer;
}

.choice-buttons button:last-child {
  border-right: none;
}

.choice-buttons button.selected {
  background: var(--primary-color);
  color: var(--font-on-primary-color-main);
}
</style>
