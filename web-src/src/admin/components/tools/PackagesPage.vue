<template>
  <!-- Install Package as tiles (3.6.0). Installs go through the Install Package runner, so
       they're in Logs like any other run. -->
  <div class="tool-page packages-page">
    <div class="tool-content">
      <div class="tool-title-row">
        <h1 class="tool-title">Install Package</h1>
        <router-link :to="formLink" class="tool-form-link">Use the form instead</router-link>
        <ToolGuide :script-name="runner"/>
      </div>
      <p class="tool-lead">Extra programs and Python modules scripts can use. Python modules are kept;
        programs (apt) are lost when the container is recreated, and a script that needs one installs it
        again by itself.</p>

      <div v-if="loading && !packages" class="tool-panel tool-row"><span class="tool-spinner"></span>Loading…</div>
      <div v-else-if="loadError" class="tool-panel problem tool-error">{{ loadError }}</div>

      <template v-else-if="packages">
        <div class="tool-row filter-row">
          <div class="tool-chips">
            <button v-for="f in filters" :key="f.id" :class="{selected: filter === f.id}" class="tool-chip"
                    @click="filter = f.id">{{ f.label }} <span class="count">{{ count(f.id) }}</span></button>
          </div>
          <input v-model="search" autocapitalize="off" autocorrect="off" class="tool-input browser-default search"
                 placeholder="Search" spellcheck="false" type="search">
        </div>
        <div v-if="!shown.length" class="tool-panel tool-muted">Nothing matches.</div>
        <div class="tool-grid">
          <div v-for="pkg in shown" :key="pkg.kind + ':' + pkg.name" class="tool-tile">
            <div class="tool-tile-head">
              <span class="tool-tile-icon plain"><i class="material-icons">{{ iconFor(pkg) }}</i></span>
              <div class="tool-tile-title">
                <span class="tool-tile-name">{{ pkg.name }}</span>
                <span class="tool-tile-sub">{{ pkg.kind === 'pip' ? 'Python module' : pkg.kind === 'apt' ? 'Program (apt)' : 'Built in' }}</span>
              </div>
            </div>
            <span :class="statusClass(pkg)" class="tool-status">
              <i class="material-icons">{{ pkg.installed ? 'check_circle' : 'cloud_download' }}</i>{{ statusText(pkg) }}
            </span>
            <p class="tool-tile-text">{{ pkg.description }}</p>
            <div v-if="results[key(pkg)]" :class="results[key(pkg)].cls" class="tool-result">
              <span v-if="results[key(pkg)].running" class="tool-row"><span class="tool-spinner"></span>Installing…</span>
              <span v-else>{{ results[key(pkg)].text }}<a v-if="results[key(pkg)].executionId"
                                                          :href="logHref(results[key(pkg)].executionId)">Open log</a></span>
            </div>
            <div v-if="pkg.optional" class="tool-tile-actions">
              <button :disabled="busy" :class="{secondary: pkg.installed}" class="tool-button" @click="install(pkg)">
                <i class="material-icons">{{ pkg.installed ? 'refresh' : 'cloud_download' }}</i>
                {{ pkg.installed ? 'Install again' : 'Install' }}
              </button>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script>
import {axiosInstance} from '@/common/utils/axios_utils';
import {errorText, lastLines, logLink, runScript} from '@/common/utils/runScript';
import ToolGuide from './ToolGuide';
import './tools.css';

export const RUNNER = 'Install Package';

export default {
  name: 'PackagesPage',
  components: {ToolGuide},

  data() {
    return {
      packages: null,
      loading: false,
      loadError: null,
      filter: 'optional',
      search: '',
      results: {},
      busy: false,
      runner: RUNNER
    };
  },

  computed: {
    formLink() {
      return {path: '/settings/' + encodeURIComponent(RUNNER), query: {form: '1'}};
    },
    filters() {
      return [
        {id: 'optional', label: 'Can be installed'},
        {id: 'installed', label: 'Installed'},
        {id: 'image', label: 'In the image'}
      ];
    },
    shown() {
      const words = this.search.trim().toLowerCase();
      return (this.packages || []).filter(p => this.matches(p, this.filter))
          .filter(p => !words || (p.name + ' ' + p.description).toLowerCase().includes(words));
    }
  },

  mounted() {
    this.load();
  },

  methods: {
    async load() {
      this.loading = true;
      try {
        const {data} = await axiosInstance.get('admin/tools/packages');
        this.packages = data.packages || [];
        this.loadError = null;
      } catch (e) {
        this.loadError = 'Could not load the packages: ' + errorText(e);
      } finally {
        this.loading = false;
      }
    },

    matches(pkg, filter) {
      if (filter === 'optional') {
        return pkg.optional;
      }
      if (filter === 'installed') {
        return pkg.optional && pkg.installed;
      }
      return !pkg.optional;
    },

    count(filter) {
      return (this.packages || []).filter(p => this.matches(p, filter)).length;
    },

    key(pkg) {
      return pkg.kind + ':' + pkg.name;
    },

    iconFor(pkg) {
      if (pkg.icon) {
        return pkg.icon;
      }
      return pkg.kind === 'pip' ? 'code' : pkg.kind === 'apt' ? 'build' : 'extension';
    },

    statusText(pkg) {
      if (!pkg.optional) {
        return 'In the image';
      }
      if (pkg.installed) {
        return pkg.kept ? 'Installed' : 'Installed (until the container is recreated)';
      }
      return pkg.installed === null ? 'Not known' : 'Not installed';
    },

    statusClass(pkg) {
      if (!pkg.optional) {
        return 'neutral';
      }
      return pkg.installed ? 'ok' : 'new';
    },

    logHref(executionId) {
      return logLink(executionId);
    },

    async install(pkg) {
      const key = this.key(pkg);
      this.busy = true;
      this.$set(this.results, key, {running: true});
      try {
        const {executionId, exitCode, log} = await runScript(RUNNER, {packages: [pkg.value]});
        this.$set(this.results, key, exitCode === 0
            ? {text: 'Installed.', cls: 'ok', executionId}
            : {text: 'Failed: ' + (lastLines(log) || 'see the log'), cls: 'failed', executionId});
      } catch (e) {
        this.$set(this.results, key, {text: 'Could not run Install Package: ' + errorText(e), cls: 'failed'});
      } finally {
        this.busy = false;
      }
      await this.load();
    }
  }
}
</script>

<style scoped>
.filter-row {
  justify-content: space-between;
  margin-bottom: 14px;
}

.tool-page input.search {
  width: 220px;
}
</style>
