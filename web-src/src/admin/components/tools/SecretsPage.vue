<template>
  <!-- Secrets Manager as cards (3.6.0): one per product, its keys inside. Tap a key to set it.
       Values are never shown or sent back: only whether a key is set, when and how long. -->
  <div class="tool-page secrets-page">
    <div class="tool-content">
      <div class="tool-title-row">
        <h1 class="tool-title">Secrets</h1>
        <router-link :to="formLink" class="tool-form-link">Use the form instead</router-link>
        <ToolGuide :script-name="runner"/>
      </div>
      <p class="tool-lead">Keys and addresses your scripts use. A script that needs one adds it here as
        <b>Needs a value</b>: tap it and type the value.</p>

      <div v-if="loading && !products" class="tool-panel tool-row"><span class="tool-spinner"></span>Loading…</div>
      <div v-else-if="loadError" class="tool-panel problem tool-error">{{ loadError }}</div>

      <template v-else-if="products">
        <div class="tool-row filter-row">
          <div class="tool-chips">
            <button v-for="f in filters" :key="f.id" :class="{selected: filter === f.id}" class="tool-chip"
                    @click="filter = f.id">{{ f.label }} <span class="count">{{ count(f.id) }}</span></button>
          </div>
          <input v-model="search" autocapitalize="off" autocorrect="off" class="tool-input browser-default search"
                 placeholder="Search" spellcheck="false" type="search">
        </div>

        <div v-if="!grouped.length" class="tool-panel tool-muted">{{ emptyText }}</div>
        <template v-for="group in grouped">
          <h2 :key="group.name + '-h'" class="tool-group-heading">{{ group.name }}</h2>
          <div :key="group.name" class="tool-grid">
            <div v-for="product in group.products" :key="product.product"
                 :class="{attention: product.missing}" class="tool-tile">
              <div class="tool-tile-head">
                <span class="tool-tile-icon plain">{{ product.icon }}</span>
                <div class="tool-tile-title">
                  <span class="tool-tile-name">{{ product.label }}</span>
                  <span class="tool-tile-sub tool-mono">{{ product.product }}</span>
                </div>
              </div>
              <span :class="product.missing ? 'todo' : 'ok'" class="tool-status">
                <i class="material-icons">{{ product.missing ? 'vpn_key' : 'check_circle' }}</i>{{ productStatus(product) }}
              </span>

              <div class="key-list">
                <div v-for="entry in product.keys" :key="entry.key" class="key-item">
                  <button :class="{open: isEditing(product, entry)}" class="key-row" @click="edit(product, entry)">
                    <span :class="entry.set ? 'set' : 'unset'" class="key-dot"></span>
                    <span class="key-text">
                      <span class="tool-mono key-name">{{ entry.key }}</span>
                      <span class="key-detail">{{ keyDetail(entry) }}</span>
                    </span>
                    <i class="material-icons key-edit">{{ entry.set ? 'edit' : 'add' }}</i>
                  </button>
                  <form v-if="isEditing(product, entry)" class="key-editor" @submit.prevent="save">
                    <input ref="valueInput" v-model="editor.value" :placeholder="entry.set ? 'New value' : 'Value'"
                           autocapitalize="off" autocomplete="off" autocorrect="off"
                           class="tool-input browser-default" spellcheck="false" type="text">
                    <input v-model="editor.description" autocapitalize="off" class="tool-input browser-default"
                           placeholder="Note (optional)" type="text">
                    <div class="tool-row">
                      <button :disabled="saving || !editor.value" class="tool-button" type="submit">Save</button>
                      <button class="tool-button secondary" type="button" @click="editor = null">Cancel</button>
                      <button v-if="entry.set || entry.source === 'requested'" :disabled="saving" class="tool-button danger"
                              type="button" @click="remove(product, entry)">
                        {{ entry.set ? 'Delete' : 'Remove' }}
                      </button>
                    </div>
                    <div v-if="editor.error" class="tool-error">{{ editor.error }}</div>
                  </form>
                </div>
              </div>

              <div v-if="tests[product.product]" :class="tests[product.product].cls" class="tool-result">
                <span v-if="tests[product.product].running" class="tool-row"><span class="tool-spinner"></span>Testing…</span>
                <template v-else>
                  <div><b>{{ tests[product.product].headline }}</b></div>
                  <div v-for="fact in tests[product.product].facts" :key="fact[0]" class="tool-muted">
                    {{ fact[0] }}: {{ fact[1] }}
                  </div>
                  <div v-if="tests[product.product].warning">{{ tests[product.product].warning }}</div>
                </template>
              </div>
              <div v-if="product.testable && !product.missing" class="tool-tile-actions">
                <button :disabled="tests[product.product] && tests[product.product].running"
                        class="tool-button secondary" @click="test(product)">
                  <i class="material-icons">play_arrow</i>Test
                </button>
              </div>
            </div>
          </div>
        </template>

        <div class="tool-panel new-secret">
          <details :open="newOpen" @toggle="newOpen = $event.target.open">
            <summary>Add a secret no script has asked for</summary>
            <form class="key-editor" @submit.prevent="saveNew">
              <input v-model="newEntry.product" autocapitalize="off" class="tool-input browser-default"
                     list="secret-products" placeholder="Product, e.g. sonarr" spellcheck="false" type="text">
              <datalist id="secret-products">
                <option v-for="p in products" :key="p.product" :value="p.product"/>
              </datalist>
              <input v-model="newEntry.key" autocapitalize="off" class="tool-input browser-default"
                     placeholder="Key, e.g. API_KEY" spellcheck="false" type="text">
              <input v-model="newEntry.value" autocapitalize="off" autocomplete="off" autocorrect="off"
                     class="tool-input browser-default" placeholder="Value" spellcheck="false" type="text">
              <input v-model="newEntry.description" class="tool-input browser-default" placeholder="Note (optional)"
                     type="text">
              <div class="tool-row">
                <button :disabled="saving || !newEntry.product || !newEntry.key || !newEntry.value"
                        class="tool-button" type="submit">Add
                </button>
                <span v-if="newEntry.error" class="tool-error">{{ newEntry.error }}</span>
              </div>
            </form>
          </details>
        </div>
      </template>
    </div>
  </div>
</template>

<script>
import {axiosInstance} from '@/common/utils/axios_utils';
import {errorText} from '@/common/utils/runScript';
import ToolGuide from './ToolGuide';
import './tools.css';

export const RUNNER = 'Secrets Manager';

function emptyNew() {
  return {product: '', key: '', value: '', description: '', error: null};
}

export default {
  name: 'SecretsPage',
  components: {ToolGuide},

  data() {
    return {
      products: null,
      loading: false,
      loadError: null,
      filter: null,
      search: '',
      editor: null,
      saving: false,
      tests: {},
      newEntry: emptyNew(),
      newOpen: false,
      runner: RUNNER
    };
  },

  computed: {
    formLink() {
      return {path: '/settings/' + encodeURIComponent(RUNNER), query: {form: '1'}};
    },
    filters() {
      return [
        {id: 'missing', label: 'Needs a value'},
        {id: 'set', label: 'Set'},
        {id: 'all', label: 'All'}
      ];
    },
    shown() {
      const words = this.search.trim().toLowerCase();
      return (this.products || []).filter(p => this.matches(p, this.filter))
          .filter(p => !words || [p.product, p.label, p.group, ...p.keys.map(k => k.key)]
              .some(text => String(text).toLowerCase().includes(words)));
    },
    grouped() {
      const groups = [];
      for (const product of this.shown) {
        let group = groups.find(g => g.name === product.group);
        if (!group) {
          group = {name: product.group, products: []};
          groups.push(group);
        }
        group.products.push(product);
      }
      return groups;
    },
    emptyText() {
      if (this.filter === 'missing') {
        return 'Nothing is waiting for a value.';
      }
      return this.search ? 'No secret matches.' : 'No secrets yet.';
    }
  },

  mounted() {
    this.load();
  },

  methods: {
    async load() {
      this.loading = true;
      try {
        const {data} = await axiosInstance.get('admin/tools/secrets');
        this.products = data.products || [];
        this.loadError = null;
        if (this.filter === null) {
          this.filter = this.products.some(p => p.missing) ? 'missing' : 'all';
        }
      } catch (e) {
        this.loadError = 'Could not load the secrets: ' + errorText(e);
      } finally {
        this.loading = false;
      }
    },

    matches(product, filter) {
      if (filter === 'missing') {
        return product.missing > 0;
      }
      if (filter === 'set') {
        return product.keys.some(k => k.set);
      }
      return true;
    },

    count(filter) {
      return (this.products || []).filter(p => this.matches(p, filter)).length;
    },

    productStatus(product) {
      if (!product.missing) {
        return product.keys.length === 1 ? 'Set' : 'All set';
      }
      if (product.missing === product.keys.length) {
        return 'Needs a value';
      }
      return product.missing + ' of ' + product.keys.length + ' need a value';
    },

    keyDetail(entry) {
      if (entry.set) {
        const parts = ['set ' + (entry.updated_at || '').substring(0, 16), entry.length + ' characters'];
        if (entry.description) {
          parts.push(entry.description);
        }
        return parts.join(' · ');
      }
      return entry.description || 'needs a value';
    },

    isEditing(product, entry) {
      return this.editor && this.editor.product === product.product && this.editor.key === entry.key;
    },

    edit(product, entry) {
      if (this.isEditing(product, entry)) {
        this.editor = null;
        return;
      }
      this.editor = {product: product.product, key: entry.key, value: '', description: '', error: null};
      this.$nextTick(() => {
        const inputs = this.$refs.valueInput;
        const input = Array.isArray(inputs) ? inputs[0] : inputs;
        if (input) {
          input.focus();
        }
      });
    },

    async save() {
      const editor = this.editor;
      this.saving = true;
      try {
        await axiosInstance.put('admin/tools/secrets', {
          product: editor.product, key: editor.key, value: editor.value, description: editor.description
        });
        this.editor = null;
        this.$delete(this.tests, editor.product);
        await this.load();
      } catch (e) {
        editor.error = errorText(e);
      } finally {
        this.saving = false;
      }
    },

    async remove(product, entry) {
      const what = product.product + ' | ' + entry.key;
      const question = entry.set ? `Delete the value of ${what}? Scripts using it will stop working.`
          : `Remove ${what} from the list? A script that still asks for it adds it back.`;
      if (!window.confirm(question)) {
        return;
      }
      this.saving = true;
      try {
        await axiosInstance.delete('admin/tools/secrets', {params: {product: product.product, key: entry.key}});
        this.editor = null;
        await this.load();
      } catch (e) {
        this.editor.error = errorText(e);
      } finally {
        this.saving = false;
      }
    },

    async saveNew() {
      const entry = this.newEntry;
      this.saving = true;
      try {
        await axiosInstance.put('admin/tools/secrets', {
          product: entry.product.trim(), key: entry.key.trim(), value: entry.value, description: entry.description
        });
        this.newEntry = emptyNew();
        this.newOpen = false;
        this.filter = 'all';
        await this.load();
      } catch (e) {
        entry.error = errorText(e);
      } finally {
        this.saving = false;
      }
    },

    async test(product) {
      this.$set(this.tests, product.product, {running: true});
      try {
        const {data} = await axiosInstance.post('admin/tools/secrets/test', {product: product.product});
        const result = data.error ? {headline: data.error, cls: 'failed'}
            : {
              headline: (data.ok ? (data.verified === false ? 'UNVERIFIED: ' : 'OK: ') : 'FAILED: ') + (data.headline || ''),
              facts: data.facts || [],
              warning: data.warning,
              cls: data.ok ? 'ok' : 'failed'
            };
        this.$set(this.tests, product.product, result);
      } catch (e) {
        this.$set(this.tests, product.product, {headline: 'Could not test: ' + errorText(e), cls: 'failed'});
      }
    }
  }
}
</script>

<style scoped>
.filter-row {
  justify-content: space-between;
  margin-bottom: 4px;
}

.tool-page input.search {
  width: 220px;
}

.key-list {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--separator-color);
  border-radius: 8px;
  overflow: hidden;
}

.key-item + .key-item {
  border-top: 1px solid var(--separator-color);
}

.key-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 48px;
  padding: 6px 10px;
  border: none;
  background: none;
  color: var(--font-color-main);
  text-align: left;
  cursor: pointer;
}

.key-row.open, .key-row:hover {
  background: var(--surface-color);
}

.key-dot {
  flex: 0 0 auto;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.key-dot.set {
  background: #689F38;
}

.key-dot.unset {
  border: 2px solid #D81B60;
}

.key-text {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.key-detail {
  font-size: 0.82em;
  color: var(--font-color-medium);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.key-edit {
  flex: 0 0 auto;
  font-size: 18px;
  color: var(--primary-color);
}

.key-editor {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  background: var(--surface-color);
}

.new-secret {
  margin-top: 24px;
}

.new-secret .key-editor {
  margin-top: 10px;
  max-width: 420px;
  background: none;
  padding: 0;
}
</style>
