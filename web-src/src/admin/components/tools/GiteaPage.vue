<template>
  <!-- Import from Gitea as tiles (3.6.0): one per Script Server repo, with its category's icon.
       Runs go through the Import from Gitea runner, so they're in Logs like any other run. -->
  <div class="tool-page gitea-page">
    <div class="tool-content">
      <div class="tool-title-row">
        <h1 class="tool-title">Import from Gitea</h1>
        <router-link :to="formLink" class="tool-form-link">Use the form instead</router-link>
        <ToolGuide :script-name="runner"/>
      </div>
      <p class="tool-lead">Each tile is a Script Server repo in Gitea. Install adds its scripts here;
        Update brings in what changed.</p>

      <div v-if="loading && !data" class="tool-panel tool-row"><span class="tool-spinner"></span>
        Asking Gitea…
      </div>
      <div v-else-if="loadError" class="tool-panel problem tool-error">{{ loadError }}</div>

      <template v-else-if="data">
        <!-- Pre-check: URL and token come from the Secrets Store, never typed here -->
        <div v-if="data.error" class="tool-panel problem">
          <p v-if="data.error.kind === 'connect'" class="tool-error">Could not reach Gitea: {{ data.error.message }}</p>
          <p v-else>{{ data.error.message }}</p>
          <p v-if="data.error.entry">Open <router-link :to="secretsLink">Secrets Manager</router-link> and set
            <b class="tool-mono">{{ data.error.entry }}</b> (it's listed as needing a value). Then come back here.</p>
          <button class="tool-button secondary" @click="load"><i class="material-icons">refresh</i>Check again</button>
        </div>

        <div v-else class="tool-panel">
          <div class="tool-row">
            <i class="material-icons" style="color: #689F38">cloud_done</i>
            <span>Connected to <span class="tool-mono">{{ data.url }}</span> as <b>{{ data.user }}</b></span>
          </div>
          <div v-if="data.tokens.length > 1" class="tool-row token-row">
            <span class="tool-muted">Token used:</span>
            <div class="tool-chips">
              <button v-for="token in data.tokens" :key="token.key"
                      :class="{selected: token.key === data.default_token}"
                      :disabled="savingToken" :title="'Set ' + token.key + ' ' + (token.updated_at || '')"
                      class="tool-chip" @click="setDefaultToken(token.key)">
                <i v-if="token.key === data.default_token" class="material-icons">star</i>{{ token.key }}
              </button>
            </div>
            <span class="tool-muted">the starred one is the default</span>
          </div>
        </div>

        <template v-if="!data.error">
          <div class="tool-row summary-row">
            <div class="tool-chips">
              <button v-for="f in filters" :key="f.id" :class="{selected: filter === f.id}" class="tool-chip"
                      @click="filter = f.id">{{ f.label }} <span class="count">{{ count(f.id) }}</span></button>
            </div>
            <div class="bulk-actions">
              <button v-if="installed.length" :disabled="busy" class="tool-button secondary"
                      @click="runBulk('installed')">
                <i class="material-icons">sync</i>Update all installed ({{ installed.length }})
              </button>
              <button v-if="notInstalled.length" :disabled="busy" class="tool-button secondary"
                      @click="runBulk('all')">
                <i class="material-icons">cloud_download</i>Install all
              </button>
            </div>
          </div>
          <div v-if="bulk" :class="bulk.cls" class="tool-panel tool-result bulk-result">
            <span v-if="bulk.running" class="tool-row"><span class="tool-spinner"></span>{{ bulk.text }}</span>
            <span v-else>{{ bulk.text }}<a v-if="bulk.executionId" :href="logHref(bulk.executionId)">Open log</a></span>
          </div>

          <div v-if="!shown.length" class="tool-panel tool-muted">{{ emptyText }}</div>
          <div class="tool-grid">
            <div v-for="repo in shown" :key="repo.full_name" :class="{attention: repo.status === 'newer'}"
                 class="tool-tile">
              <div class="tool-tile-head">
                <span :class="{plain: !repo.icon}" class="tool-tile-icon">
                  <CategoryIcon :icon="repo.icon || 'cloud_queue'"/>
                </span>
                <div class="tool-tile-title">
                  <span class="tool-tile-name">{{ repo.category || repoName(repo) }}</span>
                  <span class="tool-tile-sub tool-mono">{{ repo.full_name }}</span>
                </div>
              </div>
              <span :class="statusClass(repo)" class="tool-status">
                <i class="material-icons">{{ statusIcon(repo) }}</i>{{ statusText(repo) }}
              </span>
              <p v-if="repo.description || repo.summary" class="tool-tile-text">{{ repo.description || repo.summary }}</p>
              <div class="tool-tile-meta">{{ metaText(repo) }}</div>
              <div v-if="results[repo.full_name]" :class="results[repo.full_name].cls" class="tool-result">
                <span v-if="results[repo.full_name].running" class="tool-row">
                  <span class="tool-spinner"></span>{{ results[repo.full_name].text }}</span>
                <span v-else>{{ results[repo.full_name].text }}<a v-if="results[repo.full_name].executionId"
                                                                   :href="logHref(results[repo.full_name].executionId)">Open log</a></span>
              </div>
              <div class="tool-tile-actions">
                <button :disabled="busy" class="tool-button" @click="runOne(repo, true)">
                  <i class="material-icons">{{ repo.installed ? 'sync' : 'cloud_download' }}</i>{{ actionText(repo) }}
                </button>
                <button :disabled="busy" class="tool-button secondary" title="List what would change, writing nothing"
                        @click="runOne(repo, false)">Preview
                </button>
              </div>
            </div>
          </div>

          <details v-if="data.other.length" class="tool-details other-repos">
            <summary>{{ data.other.length }} other repo(s) hidden: no runners/ folder, so nothing for Script
              Server
            </summary>
            <span class="tool-mono tool-muted">{{ data.other.join(', ') }}</span>
          </details>
        </template>
      </template>
    </div>
  </div>
</template>

<script>
import CategoryIcon from '@/common/components/CategoryIcon';
import {axiosInstance} from '@/common/utils/axios_utils';
import {errorText, lastLines, logLink, runScript, summaryLine} from '@/common/utils/runScript';
import ToolGuide from './ToolGuide';
import './tools.css';

export const RUNNER = 'Import from Gitea';

// A run is started with what the form shows, so a list field takes its label (the runner's
// values_ui_mapping), not its value
export const WHICH_LABELS = {one: 'One repo', installed: 'Update all installed', all: 'Install all'};

function shortDate(iso) {
  if (!iso) {
    return null;
  }
  const date = new Date(iso);
  return isNaN(date.getTime()) ? null
      : date.toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'});
}

export default {
  name: 'GiteaPage',
  components: {CategoryIcon, ToolGuide},

  data() {
    return {
      data: null,
      loading: false,
      loadError: null,
      filter: 'all',
      results: {},
      bulk: null,
      busy: false,
      savingToken: false,
      runner: RUNNER
    };
  },

  computed: {
    formLink() {
      return {path: '/settings/' + encodeURIComponent(RUNNER), query: {form: '1'}};
    },
    secretsLink() {
      return '/settings/' + encodeURIComponent('Secrets Manager');
    },
    repos() {
      return (this.data && this.data.repos) || [];
    },
    installed() {
      return this.repos.filter(r => r.installed);
    },
    notInstalled() {
      return this.repos.filter(r => !r.installed);
    },
    filters() {
      return [
        {id: 'all', label: 'All'},
        {id: 'newer', label: 'Update available'},
        {id: 'installed', label: 'Installed'},
        {id: 'new', label: 'Not installed'}
      ];
    },
    shown() {
      return this.repos.filter(r => this.matches(r, this.filter));
    },
    emptyText() {
      return this.repos.length ? 'Nothing here with this filter.'
          : 'No Script Server repos (with a runners/ folder) found for this token.';
    }
  },

  mounted() {
    this.load();
  },

  methods: {
    async load() {
      this.loading = true;
      this.loadError = null;
      try {
        const {data} = await axiosInstance.get('admin/tools/gitea');
        this.data = data;
        if (this.filter === 'all' && data.repos && data.repos.some(r => r.status === 'newer')) {
          this.filter = 'newer';
        }
      } catch (e) {
        this.loadError = 'Could not load: ' + errorText(e);
      } finally {
        this.loading = false;
      }
    },

    matches(repo, filter) {
      if (filter === 'newer') {
        return repo.status === 'newer';
      }
      if (filter === 'installed') {
        return !!repo.installed;
      }
      if (filter === 'new') {
        return !repo.installed;
      }
      return true;
    },

    count(filter) {
      return this.repos.filter(r => this.matches(r, filter)).length;
    },

    repoName(repo) {
      return repo.full_name.split('/').pop();
    },

    statusText(repo) {
      if (!repo.installed) {
        return 'Not installed';
      }
      return repo.status === 'newer' ? 'Update available' : 'Up to date';
    },
    statusIcon(repo) {
      if (!repo.installed) {
        return 'fiber_new';
      }
      return repo.status === 'newer' ? 'update' : 'check_circle';
    },
    statusClass(repo) {
      if (!repo.installed) {
        return 'new';
      }
      return repo.status === 'newer' ? 'todo' : 'ok';
    },
    actionText(repo) {
      if (!repo.installed) {
        return 'Install';
      }
      return repo.status === 'newer' ? 'Update' : 'Re-install';
    },

    metaText(repo) {
      const parts = [];
      if (repo.runner_count) {
        parts.push(repo.runner_count + (repo.runner_count === 1 ? ' runner' : ' runners'));
      }
      const changed = shortDate(repo.updated_at);
      if (changed) {
        parts.push('changed ' + changed);
      }
      if (repo.installed) {
        const imported = shortDate(repo.installed.imported_at);
        parts.push(imported ? 'installed ' + imported : 'installed');
        if (repo.installed.branch && repo.installed.branch !== repo.default_branch) {
          parts.push('branch ' + repo.installed.branch);
        }
      }
      if (repo.check_failed) {
        parts.push("Gitea couldn't list its runners");
      }
      return parts.join(' · ');
    },

    logHref(executionId) {
      return logLink(executionId);
    },

    async runOne(repo, apply) {
      const params = {
        which: WHICH_LABELS.one,
        manual_repo: repo.full_name,
        // The branch it was installed from; blank means the repo's default branch
        branch: (repo.installed && repo.installed.branch) || '',
        token_key: this.data.auto_token_value
      };
      if (apply) {
        params.apply = true;
      }
      const verb = apply ? (repo.installed ? 'Updating' : 'Installing') : 'Previewing';
      await this.run(params, result => this.$set(this.results, repo.full_name, result), verb + '…', apply);
    },

    async runBulk(which) {
      const params = {which: WHICH_LABELS[which], token_key: this.data.auto_token_value, apply: true};
      const text = which === 'all' ? 'Installing every Script Server repo…' : 'Updating every installed repo…';
      await this.run(params, result => (this.bulk = result), text, true);
    },

    async run(params, show, runningText, reload) {
      this.busy = true;
      show({running: true, text: runningText, cls: ''});
      try {
        const {executionId, exitCode, log} = await runScript(RUNNER, params);
        const summary = summaryLine(log);
        if (exitCode === 0) {
          show({text: summary || 'Done.', cls: 'ok', executionId});
        } else {
          show({text: 'Failed: ' + (lastLines(log) || 'see the log'), cls: 'failed', executionId});
        }
      } catch (e) {
        show({text: 'Could not run ' + RUNNER + ': ' + errorText(e), cls: 'failed'});
      } finally {
        this.busy = false;
      }
      if (reload) {
        await this.load();
      }
    },

    async setDefaultToken(key) {
      if (key === this.data.default_token) {
        return;
      }
      this.savingToken = true;
      try {
        await axiosInstance.put('admin/tools/gitea/default-token', {key});
        await this.load();
      } catch (e) {
        this.loadError = 'Could not change the default token: ' + errorText(e);
      } finally {
        this.savingToken = false;
      }
    }
  }
}
</script>

<style scoped>
.token-row {
  margin-top: 10px;
}

.summary-row {
  justify-content: space-between;
  margin-bottom: 12px;
}

.bulk-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.other-repos {
  margin-top: 20px;
}
</style>
