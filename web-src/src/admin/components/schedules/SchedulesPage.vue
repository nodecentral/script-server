<template>
  <div class="schedules-page">
    <div class="schedules-content">
      <div class="schedules-toolbar">
        <p class="schedules-intro">
          Everything scheduled, next to run first. Finished and paused schedules are at the bottom.
          To add a schedule, open a script and use <b>Schedule</b> next to Execute.
        </p>
        <button :disabled="loading" class="btn-flat" title="Reload" type="button" @click="load">
          <i class="material-icons">refresh</i>
        </button>
      </div>

      <div v-if="error" class="schedules-error">{{ error }}</div>
      <div v-if="loading && !schedules.length" class="schedules-empty">Loading…</div>
      <div v-else-if="!schedules.length && !error" class="schedules-empty">
        <i class="material-icons">event_available</i>
        Nothing is scheduled.
      </div>

      <ol class="schedule-cards">
        <li v-for="(schedule, index) in schedules" :key="schedule.id"
            :class="'schedule-' + schedule.status" class="schedule-card">
          <div class="schedule-order">{{ schedule.status === 'scheduled' ? index + 1 : '' }}</div>

          <div class="schedule-when">
            <template v-if="schedule.nextRun">
              <span class="schedule-relative">{{ relative(schedule.nextRun) }}</span>
              <span class="schedule-date">{{ formatDateTime(schedule.nextRun) }}</span>
            </template>
            <span v-else class="schedule-relative">{{ schedule.status === 'paused' ? 'Paused' : 'Finished' }}</span>
          </div>

          <div class="schedule-main">
            <span class="schedule-script">{{ schedule.scriptName }}</span>
            <span class="schedule-repeat">
              {{ describeRepeat(schedule.schedule) }}<template v-if="describeEnd(schedule.schedule)">
              · {{ describeEnd(schedule.schedule) }}</template>
            </span>
            <span class="schedule-details">
              <span :class="'status-' + schedule.status" class="schedule-status">{{ statusText(schedule) }}</span>
              Ran {{ schedule.schedule.executionsCount || 0 }} time{{ schedule.schedule.executionsCount === 1 ? '' : 's' }}
              · by {{ schedule.user }}
              <template v-if="schedule.alertOnFailure">
                · <i class="material-icons schedule-alert-icon" title="Sends an alert if a run fails">notifications_active</i>
                {{ alertText(schedule.alertOnFailure) }}</template>
              <template v-if="valuesSummary(schedule)"> · {{ valuesSummary(schedule) }}</template>
            </span>
          </div>

          <div class="schedule-actions">
            <button class="btn-flat" title="Edit" type="button" @click="edit(schedule)">
              <i class="material-icons">edit</i><span>Edit</span>
            </button>
            <button :disabled="busy === schedule.id" class="btn-flat" title="Run now" type="button"
                    @click="runNow(schedule)">
              <i class="material-icons">play_arrow</i><span>Run now</span>
            </button>
            <button :disabled="busy === schedule.id" :title="schedule.enabled ? 'Pause' : 'Resume'"
                    class="btn-flat" type="button" @click="togglePause(schedule)">
              <i class="material-icons">{{ schedule.enabled ? 'pause' : 'play_circle_outline' }}</i>
              <span>{{ schedule.enabled ? 'Pause' : 'Resume' }}</span>
            </button>
            <button :disabled="busy === schedule.id" class="btn-flat schedule-delete" title="Delete" type="button"
                    @click="remove(schedule)">
              <i class="material-icons">delete</i><span>Delete</span>
            </button>
          </div>
        </li>
      </ol>
    </div>

    <ScheduleEditor v-if="editing" :schedule-id="editing.id" @close="editing = null" @saved="onSaved"/>
  </div>
</template>

<script>
import {failureAlertText} from '@/common/utils/failureAlert';
import {axiosInstance} from '@/common/utils/axios_utils';
import ScheduleEditor from './ScheduleEditor';
import {describeEnd, describeRelative, describeRepeat, formatDateTime} from './scheduleText';

function errorText(e) {
  return (e.response && (e.response.statusText || e.response.data)) || e.message || 'Failed';
}

export default {
  name: 'SchedulesPage',
  components: {ScheduleEditor},

  data() {
    return {
      schedules: [],
      loading: false,
      error: null,
      busy: null,
      editing: null,
      now: new Date()
    };
  },

  mounted() {
    this.load();
    this.timer = setInterval(() => {
      this.now = new Date();
    }, 30000);
  },

  beforeDestroy() {
    clearInterval(this.timer);
  },

  methods: {
    describeRepeat,
    describeEnd,
    formatDateTime,

    relative(iso) {
      return describeRelative(iso, this.now);
    },

    alertText(value) {
      return failureAlertText(value).replace(/^Alert /, 'alerts ').replace('alerts me', 'alerts');
    },

    statusText(schedule) {
      return {scheduled: 'Scheduled', paused: 'Paused', finished: 'Finished'}[schedule.status] || schedule.status;
    },

    valuesSummary(schedule) {
      const entries = Object.entries(schedule.parameterValues || {})
          .filter(([, value]) => value !== null && value !== '' && !(Array.isArray(value) && !value.length));
      if (!entries.length) {
        return '';
      }
      const text = entries.slice(0, 3)
          .map(([name, value]) => name + ': ' + (Array.isArray(value) ? value.join(', ') : value))
          .join(', ');
      return entries.length > 3 ? text + ' …' : text;
    },

    async load() {
      this.loading = true;
      try {
        const response = await axiosInstance.get('admin/schedules');
        this.schedules = response.data.schedules;
        this.error = null;
      } catch (e) {
        this.error = 'Could not load the schedules: ' + errorText(e);
      } finally {
        this.loading = false;
        this.now = new Date();
      }
    },

    edit(schedule) {
      this.editing = schedule;
    },

    onSaved() {
      this.editing = null;
      this.load();
      M.toast({html: 'Schedule saved'});
    },

    async runNow(schedule) {
      this.busy = schedule.id;
      try {
        const response = await axiosInstance.post('admin/schedules/' + encodeURIComponent(schedule.id) + '/run');
        const link = '#/logs/' + encodeURIComponent(response.data.executionId);
        M.toast({html: 'Started ' + this.escape(schedule.scriptName) + ' &nbsp;<a href="' + link + '">View log</a>'});
      } catch (e) {
        M.toast({html: 'Could not run it: ' + this.escape(errorText(e))});
      } finally {
        this.busy = null;
      }
    },

    async togglePause(schedule) {
      this.busy = schedule.id;
      try {
        await axiosInstance.put('admin/schedules/' + encodeURIComponent(schedule.id), {enabled: !schedule.enabled});
        await this.load();
      } catch (e) {
        M.toast({html: this.escape(errorText(e))});
      } finally {
        this.busy = null;
      }
    },

    async remove(schedule) {
      if (!window.confirm('Delete the schedule for "' + schedule.scriptName + '"? This can\'t be undone.')) {
        return;
      }
      this.busy = schedule.id;
      try {
        await axiosInstance.delete('admin/schedules/' + encodeURIComponent(schedule.id));
        await this.load();
      } catch (e) {
        M.toast({html: this.escape(errorText(e))});
      } finally {
        this.busy = null;
      }
    },

    escape(text) {
      const element = document.createElement('span');
      element.textContent = String(text);
      return element.innerHTML;
    }
  }
}
</script>

<style scoped>
.schedules-page {
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

.schedules-content {
  max-width: 1000px;
  margin: 0 auto;
  padding: 16px 16px 48px;
}

.schedules-toolbar {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.schedules-intro {
  flex: 1 1 auto;
  margin: 0 0 12px;
  color: var(--font-color-medium);
}

.schedules-toolbar .btn-flat {
  color: var(--font-color-medium);
}

.schedules-error {
  color: #D32F2F;
  margin-bottom: 12px;
}

.schedules-empty {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 32px 0;
  justify-content: center;
  color: var(--font-color-medium);
}

.schedule-cards {
  margin: 0;
  padding: 0;
  list-style: none;
}

.schedule-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin-bottom: 10px;
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--background-color-high-emphasis);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.18);
  color: var(--font-color-main);
}

.schedule-paused, .schedule-finished {
  opacity: 0.7;
}

.schedule-order {
  flex: 0 0 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--primary-color);
  color: var(--font-on-primary-color-main);
  font-weight: 500;
}

.schedule-paused .schedule-order, .schedule-finished .schedule-order {
  background: var(--separator-color);
}

.schedule-when {
  flex: 0 0 150px;
  display: flex;
  flex-direction: column;
}

.schedule-relative {
  font-weight: 500;
  font-size: 1.05em;
}

.schedule-date {
  font-size: 0.85em;
  color: var(--font-color-medium);
}

.schedule-main {
  flex: 1 1 260px;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.schedule-script {
  font-weight: 500;
}

.schedule-repeat {
  color: var(--font-color-main);
}

.schedule-details {
  font-size: 0.85em;
  color: var(--font-color-medium);
  overflow: hidden;
  text-overflow: ellipsis;
}

.schedule-alert-icon {
  font-size: 15px;
  vertical-align: text-bottom;
  color: var(--primary-color);
}

.schedule-status {
  display: inline-block;
  margin-right: 6px;
  padding: 0 8px;
  border-radius: 10px;
  font-weight: 500;
  font-size: 0.95em;
}

.status-scheduled {
  background: rgba(104, 159, 56, 0.18);
  color: #33691E;
}

.status-paused {
  background: rgba(216, 27, 96, 0.12);
  color: #AD1457;
}

.status-finished {
  background: var(--separator-color);
  color: var(--font-color-medium);
}

.schedule-actions {
  flex: 0 1 auto;
  display: flex;
  flex-wrap: wrap;
  margin-left: auto;
}

.schedule-actions .btn-flat {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0 10px;
  color: var(--primary-color);
  text-transform: none;
}

.schedule-actions .material-icons {
  font-size: 20px;
}

.schedule-actions .schedule-delete {
  color: #D32F2F;
}

@media (max-width: 700px) {
  .schedule-actions .btn-flat span {
    display: none;
  }
}
</style>
