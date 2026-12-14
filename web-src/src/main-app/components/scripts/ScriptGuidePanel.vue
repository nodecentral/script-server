<template>
  <div v-if="open" class="script-guide-root" @keydown.esc="close">
    <div class="script-guide-backdrop" @click="close"></div>
    <aside :aria-label="'Guide: ' + scriptName" aria-modal="true" class="script-guide-panel" role="dialog">
      <header class="script-guide-header">
        <i class="material-icons" aria-hidden="true">help_outline</i>
        <h5 class="script-guide-title">Guide · {{ scriptName }}</h5>
        <button ref="closeButton" aria-label="Close the guide" class="script-guide-close" type="button"
                @click="close">
          <i class="material-icons">close</i>
        </button>
      </header>
      <nav v-if="tabs.length > 1" class="script-guide-tabs" role="tablist">
        <button v-for="(tab, index) in tabs"
                :key="tab.id"
                :aria-selected="index === activeTab ? 'true' : 'false'"
                :class="{active: index === activeTab}"
                class="script-guide-tab"
                role="tab"
                type="button"
                @click="activeTab = index">{{ tab.title }}
        </button>
      </nav>
      <div ref="body" class="script-guide-body">
        <p v-if="loading" class="script-guide-status">Loading the guide…</p>
        <p v-else-if="error" class="script-guide-status script-guide-error">{{ error }}</p>
        <article v-else-if="tabs.length" class="script-guide-content" v-html="tabs[activeTab].html"></article>
      </div>
    </aside>
  </div>
</template>

<script>
// A runner's guide (3.3.0): the Markdown file named by the runner's "help" field, served by
// GET /scripts/<name>/help. It slides over the form instead of taking space on it.
// "## " headings become tabs; a field's help_anchor opens the matching tab.
import {axiosInstance} from '@/common/utils/axios_utils';
import DOMPurify from 'dompurify';
import get from 'lodash/get';
import {marked} from 'marked';

export function slugify(text) {
  return String(text || '').toLowerCase().trim()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '');
}

// Splits Markdown at "## " headings. Text before the first one goes into the first tab.
export function splitGuide(markdown) {
  const lines = String(markdown || '').split('\n');
  const tabs = [];
  let intro = [];
  let current = null;
  let inFence = false;

  for (const line of lines) {
    if (/^\s*(```|~~~)/.test(line)) {
      inFence = !inFence;
    }
    const match = !inFence && /^##\s+(.+?)\s*#*\s*$/.exec(line);
    if (match) {
      current = {title: match[1], id: slugify(match[1]), lines: []};
      tabs.push(current);
    } else if (current) {
      current.lines.push(line);
    } else {
      intro.push(line);
    }
  }

  const introText = intro.join('\n').trim();
  if (tabs.length === 0) {
    return [{title: 'Guide', id: 'guide', markdown: introText}];
  }
  if (introText) {
    tabs[0].lines = intro.concat([''], tabs[0].lines);
  }
  return tabs.map(t => ({title: t.title, id: t.id, markdown: t.lines.join('\n').trim()}));
}

function encodePathPart(part) {
  let decoded = part;
  try {
    decoded = decodeURIComponent(part);
  } catch (e) {
    // not valid %-encoding: use as typed
  }
  return encodeURIComponent(decoded);
}

function isRelativeUrl(url) {
  return url && !/^([a-z][a-z0-9+.-]*:|\/|#)/i.test(url);
}

export function renderGuideMarkdown(markdown, scriptName) {
  const html = DOMPurify.sanitize(marked.parse(markdown || '', {gfm: true, breaks: false}));
  const container = document.createElement('div');
  container.innerHTML = html;

  const assetBase = 'scripts/' + encodeURIComponent(scriptName) + '/help/';
  container.querySelectorAll('img').forEach(img => {
    const src = img.getAttribute('src');
    if (isRelativeUrl(src)) {
      img.setAttribute('src', assetBase + src.split('/').map(encodePathPart).join('/'));
    }
    img.setAttribute('loading', 'lazy');
  });
  container.querySelectorAll('a[href]').forEach(link => {
    const href = link.getAttribute('href');
    if (/^https?:/i.test(href)) {
      link.setAttribute('target', '_blank');
      link.setAttribute('rel', 'noopener noreferrer');
    } else if (href.startsWith('/')) {
      link.setAttribute('target', '_top');
    }
  });
  return container.innerHTML;
}

export default {
  name: 'ScriptGuidePanel',
  props: {
    scriptName: String,
    open: Boolean,
    anchor: String
  },

  data() {
    return {
      tabs: [],
      activeTab: 0,
      loading: false,
      error: null,
      loadedFor: null
    }
  },

  watch: {
    open: {
      immediate: true,
      handler(isOpen) {
        if (!isOpen) {
          return;
        }
        this.load();
        this.$nextTick(() => {
          if (this.$refs.closeButton) {
            this.$refs.closeButton.focus();
          }
        });
      }
    },
    anchor() {
      this.selectAnchor();
    },
    scriptName() {
      this.loadedFor = null;
      this.tabs = [];
    },
    activeTab() {
      if (this.$refs.body) {
        this.$refs.body.scrollTop = 0;
      }
    }
  },

  methods: {
    load() {
      if (this.loadedFor === this.scriptName && this.tabs.length) {
        this.selectAnchor();
        return;
      }
      const scriptName = this.scriptName;
      this.loading = true;
      this.error = null;

      axiosInstance.get('scripts/' + encodeURIComponent(scriptName) + '/help', {responseType: 'text'})
          .then(({data}) => {
            if (scriptName !== this.scriptName) {
              return;
            }
            this.tabs = splitGuide(data).map(tab => ({...tab, html: renderGuideMarkdown(tab.markdown, scriptName)}));
            this.loadedFor = scriptName;
            this.activeTab = 0;
            this.selectAnchor();
          })
          .catch(e => {
            const status = get(e, 'response.status');
            this.error = status === 404
                ? 'This script\'s guide file is missing.'
                : 'Couldn\'t load the guide: ' + (get(e, 'message') || e);
          })
          .finally(() => {
            this.loading = false;
          });
    },

    selectAnchor() {
      if (!this.anchor || !this.tabs.length) {
        return;
      }
      const slug = slugify(this.anchor);
      const index = this.tabs.findIndex(t => t.id === slug);
      if (index >= 0) {
        this.activeTab = index;
      }
    },

    close() {
      this.$emit('close');
    }
  }
}
</script>

<style scoped>
.script-guide-root {
  position: fixed;
  inset: 0;
  z-index: 1000;
}

.script-guide-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.25);
}

.script-guide-panel {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: min(520px, 100vw);
  display: flex;
  flex-direction: column;
  background: var(--background-color);
  color: var(--font-color-main);
  box-shadow: var(--shadow-16dp, -8px 0 28px rgba(0, 0, 0, 0.2));
  animation: guide-slide-in 0.2s ease-out;
}

@keyframes guide-slide-in {
  from {
    transform: translateX(40px);
    opacity: 0.4;
  }
  to {
    transform: none;
    opacity: 1;
  }
}

.script-guide-header {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 56px;
  padding: 0 8px 0 20px;
  border-bottom: 1px solid var(--separator-color, rgba(0, 0, 0, 0.12));
}

.script-guide-header > i {
  color: var(--primary-color);
}

.script-guide-title {
  flex: 1;
  margin: 0;
  font-size: 1.2rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.script-guide-close {
  width: 44px;
  height: 44px;
  border: 0;
  background: none;
  color: var(--font-color-medium);
  cursor: pointer;
}

.script-guide-tabs {
  display: flex;
  overflow-x: auto;
  scrollbar-width: none;
  padding: 0 12px;
  border-bottom: 1px solid var(--separator-color, rgba(0, 0, 0, 0.12));
}

.script-guide-tab {
  flex: 0 0 auto;
  min-height: 44px;
  padding: 0 12px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--font-color-medium);
  font: inherit;
  cursor: pointer;
}

.script-guide-tab.active {
  color: var(--primary-color);
  border-bottom-color: var(--primary-color);
}

.script-guide-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px 20px 32px;
}

.script-guide-status {
  color: var(--font-color-medium);
}

.script-guide-error {
  color: #C62828;
}

.script-guide-content {
  line-height: 1.55;
}

.script-guide-content >>> img {
  max-width: 100%;
  height: auto;
  border-radius: 6px;
  border: 1px solid var(--separator-color, rgba(0, 0, 0, 0.12));
}

.script-guide-content >>> h1,
.script-guide-content >>> h2,
.script-guide-content >>> h3 {
  font-size: 1.15rem;
  margin: 1.2em 0 0.4em;
}

.script-guide-content >>> ul {
  padding-left: 20px;
}

.script-guide-content >>> ul li {
  list-style-type: disc;
}

.script-guide-content >>> code {
  background: var(--background-color-high-emphasis);
  padding: 1px 4px;
  border-radius: 3px;
}

.script-guide-content >>> blockquote {
  margin: 12px 0;
  padding: 8px 14px;
  border-left: 0;
  border-radius: 6px;
  background: rgba(255, 193, 7, 0.15);
}

.script-guide-content >>> table {
  font-size: 0.9rem;
}
</style>
