<template>
  <!-- Opens this script's most recent run in History (3.5.0). Hidden until the script has a
       logged run the user may see. Red when that run failed. -->
  <button v-if="lastRun"
          :class="{failed: lastRunFailed}"
          :title="tooltip"
          class="button-last-run btn btn-flat"
          type="button"
          @click="openLastRun">
    <i class="material-icons">receipt</i>
  </button>
</template>

<script>
import {axiosInstance} from '@/common/utils/axios_utils';
import {isNull} from '@/common/utils/common';
import {mapState} from 'vuex';

// History search matches any part of a script or user name, so ask for a few and keep the
// newest whose script name is exactly this one.
const SEARCH_LIMIT = 20;

export function pickLastRun(records, scriptName) {
  const runs = (records || []).filter(r => r.script === scriptName);
  if (runs.length === 0) {
    return null;
  }
  return runs.reduce((newest, run) =>
      (Date.parse(run.startTime) > Date.parse(newest.startTime) ? run : newest));
}

export function describeLastRun(run, now = new Date()) {
  if (isNull(run)) {
    return '';
  }
  const started = new Date(run.startTime);
  const sameDay = started.toDateString() === now.toDateString();
  const time = started.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
  const when = sameDay ? 'today ' + time : started.toLocaleDateString() + ' ' + time;
  let outcome;
  if (run.status === 'running') {
    outcome = 'still running';
  } else if (isNull(run.exitCode)) {
    outcome = 'finished';
  } else if (String(run.exitCode) === '0') {
    outcome = 'finished OK';
  } else {
    outcome = 'failed (exit code ' + run.exitCode + ')';
  }
  return 'Last run: ' + when + ', ' + outcome + '. Open its output.';
}

export default {
  name: 'LastRunButton',

  data() {
    return {
      lastRun: null,
      requestToken: 0
    };
  },

  computed: {
    ...mapState('scripts', ['selectedScript']),
    ...mapState('executions', ['currentExecutor']),

    lastRunFailed() {
      const run = this.lastRun;
      return !!run && run.status !== 'running' && !isNull(run.exitCode) && String(run.exitCode) !== '0';
    },

    tooltip() {
      return describeLastRun(this.lastRun);
    },

    currentStatus() {
      const executor = this.currentExecutor;
      return executor && executor.state ? executor.state.id + ':' + executor.state.status : null;
    }
  },

  watch: {
    selectedScript: {
      immediate: true,
      handler() {
        this.lastRun = null;
        this.load();
      }
    },

    currentStatus(value) {
      // A run made on this page: show it here once it has finished (and its log is written)
      if (value && value.endsWith(':finished')) {
        setTimeout(() => this.load(), 500);
      }
    }
  },

  methods: {
    load() {
      const scriptName = this.selectedScript;
      if (!scriptName) {
        return;
      }
      const token = ++this.requestToken;
      axiosInstance.get('history/execution_log/short', {
        params: {search: scriptName, limit: SEARCH_LIMIT, sort: 'startTime', order: 'desc'}
      }).then(({data}) => {
        if (token !== this.requestToken) {
          return;
        }
        const records = Array.isArray(data) ? data : (data && data.records);
        this.lastRun = pickLastRun(records, scriptName);
      }).catch(() => {
        if (token === this.requestToken) {
          this.lastRun = null;
        }
      });
    },

    openLastRun() {
      if (this.lastRun) {
        // The admin page (Settings tabs) has the same log viewer under Logs
        const base = /admin\.html$/.test(window.location.pathname) ? '/logs/' : '/history/';
        this.$router.push(base + encodeURIComponent(this.lastRun.id));
      }
    }
  }
}
</script>

<style scoped>
/* Same metrics as the Gitea update and Parameter History buttons beside it */
.button-last-run {
  margin-right: 4px;
  width: 40px;
  height: 40px;
  line-height: 40px;
  padding: 0;
  min-width: 40px;
  color: var(--font-color-medium);
}

.button-last-run i {
  font-size: 24px;
}

.button-last-run.failed {
  color: #e53935;
}
</style>
