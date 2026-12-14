<template>
  <section class="customisation-section">
    <h5 class="customisation-heading">Colours</h5>
    <p class="customisation-intro">
      Pick a colour and see the page change straight away. Nothing is saved until you press
      <b>Save colours</b>. Saved colours show on every device at its next page reload.
    </p>

    <div v-if="themeState === 'hand-edited'" class="customisation-warning">
      <b>theme.css was edited by hand.</b> Saving here replaces it; your version is kept as
      <code>conf/theme/theme.css.bak</code>.
    </div>

    <div class="colour-swatches" role="radiogroup" aria-label="Colour">
      <button v-for="preset in presets" :key="preset.id" :aria-checked="String(draft.colour === preset.id)"
              :class="{selected: draft.colour === preset.id}" class="colour-swatch" role="radio" type="button"
              @click="set('colour', preset.id)">
        <span :style="{background: preset.primary}" class="colour-dot">
          <i v-if="draft.colour === preset.id" class="material-icons">check</i>
        </span>
        <span class="colour-name">{{ preset.title }}</span>
      </button>
      <label :class="{selected: draft.colour === 'custom'}" class="colour-swatch colour-swatch-custom">
        <span :style="{background: draft.custom_colour}" class="colour-dot">
          <i v-if="draft.colour === 'custom'" class="material-icons">check</i>
          <input :value="draft.custom_colour" aria-label="Custom colour" class="colour-input" type="color"
                 @input="setCustom($event.target.value)">
        </span>
        <span class="colour-name">Custom…</span>
      </label>
    </div>

    <div class="customisation-row">
      <span class="customisation-label">Mode</span>
      <div class="choice-buttons" role="radiogroup" aria-label="Mode">
        <button :class="{selected: draft.mode === 'auto'}" type="button" @click="set('mode', 'auto')">
          <i class="material-icons">brightness_auto</i>Automatic
        </button>
        <button :class="{selected: draft.mode === 'light'}" type="button" @click="set('mode', 'light')">
          <i class="material-icons">wb_sunny</i>Light
        </button>
        <button :class="{selected: draft.mode === 'dark'}" type="button" @click="set('mode', 'dark')">
          <i class="material-icons">brightness_3</i>Dark
        </button>
      </div>
      <span v-if="draft.mode === 'auto'" class="mode-note">
        Follows each device's own Light/Dark setting, and switches when it does (on an iPad: Settings ›
        Display &amp; Brightness, or Control Centre). This device is in <b>{{ deviceDark ? 'Dark' : 'Light' }}</b>
        mode now.
      </span>
    </div>

    <div class="customisation-row">
      <span class="customisation-label">Title banner</span>
      <div class="choice-buttons" role="radiogroup" aria-label="Title banner">
        <button :class="{selected: draft.banner === 'gradient'}" type="button" @click="set('banner', 'gradient')">
          Soft gradient
        </button>
        <button :class="{selected: draft.banner === 'plain'}" type="button" @click="set('banner', 'plain')">
          Plain
        </button>
      </div>
    </div>

    <div class="colour-preview" aria-hidden="true">
      <div class="colour-preview-bar">
        <span>Logs</span><span class="active">Schedules</span><span>Customisation</span>
      </div>
      <div class="colour-preview-banner">Hello World</div>
      <div class="colour-preview-body">
        <div class="colour-preview-field">
          <span class="colour-preview-label">Name</span>
          <span class="colour-preview-input">World</span>
        </div>
        <span class="colour-preview-button">Execute</span>
        <div class="colour-preview-output">
          <span class="text_color_blue">Report</span> <span class="text_color_green">OK</span> done,
          <span class="text_color_yellow">WARN</span> one skipped, <span class="text_color_red">ERROR</span> none
        </div>
      </div>
    </div>

    <div class="customisation-actions">
      <button :disabled="!changed || saving" class="btn" type="button" @click="save">Save colours</button>
      <button :disabled="!changed || saving" class="btn-flat" type="button" @click="discard">Undo changes</button>
      <span v-if="message" class="customisation-message">{{ message }}</span>
      <span v-if="error" class="customisation-error">{{ error }}</span>
    </div>
  </section>
</template>

<script>
import {axiosInstance} from '@/common/utils/axios_utils';

const PREVIEW_STYLE_ID = 'customisation-theme-preview';
const KEYS = ['colour', 'custom_colour', 'mode', 'banner'];

function pick(settings) {
  const result = {};
  KEYS.forEach(key => result[key] = settings[key]);
  return result;
}

export function reloadThemeStylesheet() {
  const link = document.querySelector('link[href*="theme/theme.css"]');
  if (link) {
    link.href = link.href.replace(/\?.*$/, '') + '?v=' + Date.now();
  }
}

export default {
  name: 'ColoursSection',

  props: {
    appearance: {type: Object, required: true}
  },

  data() {
    return {
      draft: pick(this.appearance.settings),
      saved: pick(this.appearance.settings),
      saving: false,
      message: null,
      error: null,
      previewTimer: null,
      deviceDark: false
    };
  },

  computed: {
    presets() {
      return this.appearance.presets;
    },
    themeState() {
      return this.appearance.themeState;
    },
    changed() {
      return KEYS.some(key => this.draft[key] !== this.saved[key]);
    }
  },

  mounted() {
    if (window.matchMedia) {
      this.darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
      this.deviceDark = this.darkQuery.matches;
      this.onSchemeChange = event => this.deviceDark = event.matches;
      if (this.darkQuery.addEventListener) {
        this.darkQuery.addEventListener('change', this.onSchemeChange);
      } else if (this.darkQuery.addListener) {
        this.darkQuery.addListener(this.onSchemeChange);  // Safari before 14
      }
    }
  },

  beforeDestroy() {
    this.removePreview();
    if (this.darkQuery) {
      if (this.darkQuery.removeEventListener) {
        this.darkQuery.removeEventListener('change', this.onSchemeChange);
      } else if (this.darkQuery.removeListener) {
        this.darkQuery.removeListener(this.onSchemeChange);
      }
    }
  },

  methods: {
    set(key, value) {
      this.draft = {...this.draft, [key]: value};
      this.schedulePreview();
    },

    setCustom(value) {
      this.draft = {...this.draft, colour: 'custom', custom_colour: value.toUpperCase()};
      this.schedulePreview();
    },

    schedulePreview() {
      this.message = null;
      this.error = null;
      clearTimeout(this.previewTimer);
      this.previewTimer = setTimeout(this.preview, 120);
    },

    async preview() {
      if (!this.changed) {
        this.removePreview();
        return;
      }
      try {
        const response = await axiosInstance.post('admin/customisation/theme', this.draft);
        let style = document.getElementById(PREVIEW_STYLE_ID);
        if (!style) {
          style = document.createElement('style');
          style.id = PREVIEW_STYLE_ID;
          document.head.appendChild(style);
        }
        style.textContent = response.data;
      } catch (e) {
        this.error = this.describeError(e);
      }
    },

    removePreview() {
      const style = document.getElementById(PREVIEW_STYLE_ID);
      if (style) {
        style.remove();
      }
    },

    discard() {
      this.draft = {...this.saved};
      this.removePreview();
      this.message = null;
      this.error = null;
    },

    async save() {
      this.saving = true;
      this.error = null;
      try {
        const response = await axiosInstance.put('admin/customisation/theme', this.draft);
        this.saved = pick(response.data.settings);
        this.draft = {...this.saved};
        this.$emit('updated', response.data);
        reloadThemeStylesheet();
        // keep the preview until the reloaded theme.css has arrived, so the page doesn't flash
        setTimeout(this.removePreview, 800);
        this.message = 'Saved. Other open pages pick it up when they reload.';
      } catch (e) {
        this.error = this.describeError(e);
      } finally {
        this.saving = false;
      }
    },

    describeError(e) {
      return (e.response && (e.response.statusText || e.response.data)) || e.message || 'Failed';
    }
  }
}
</script>

<style scoped>
.mode-note {
  flex: 1 1 100%;
  color: var(--font-color-medium);
  font-size: 0.9em;
}

.colour-swatches {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 16px;
}

.colour-swatch {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  width: 76px;
  padding: 8px 4px;

  border: 1px solid transparent;
  border-radius: 8px;
  background: none;
  color: var(--font-color-main);
  cursor: pointer;
}

.colour-swatch.selected {
  border-color: var(--outline-color);
  background: var(--background-color-high-emphasis);
}

.colour-dot {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.12);
  color: #FFFFFF;
}

.colour-swatch-custom .colour-dot {
  background-image: conic-gradient(#F44336, #FFEB3B, #4CAF50, #2196F3, #9C27B0, #F44336) !important;
}

.colour-swatch-custom.selected .colour-dot {
  background-image: none !important;
}

.colour-input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}

.colour-name {
  font-size: 13px;
}

.colour-preview {
  max-width: 520px;
  margin: 18px 0 8px;
  border: 1px solid var(--separator-color);
  border-radius: 8px;
  overflow: hidden;
  background: var(--background-color);
  font-size: 13px;
}

.colour-preview-bar {
  display: flex;
  gap: 18px;
  padding: 10px 14px;
  background: var(--primary-color-dark-color);
  color: var(--font-on-primary-color-dark-medium);
  text-transform: uppercase;
  font-weight: 500;
  letter-spacing: 1px;
}

.colour-preview-bar .active {
  color: var(--font-on-primary-color-dark-main);
  box-shadow: inset 0 -2px 0 var(--font-on-primary-color-dark-main);
}

.colour-preview-banner {
  padding: 16px 14px;
  background: var(--script-header-background);
  color: var(--font-color-main);
  font-size: 18px;
}

.colour-preview-body {
  padding: 12px 14px 14px;
  color: var(--font-color-main);
}

.colour-preview-field {
  display: flex;
  flex-direction: column;
  margin-bottom: 10px;
}

.colour-preview-label {
  font-size: 11px;
  color: var(--font-color-medium);
}

.colour-preview-input {
  border-bottom: 1px solid var(--primary-color);
  padding: 2px 0;
  width: 180px;
}

.colour-preview-button {
  display: inline-block;
  padding: 6px 22px;
  border-radius: 2px;
  background: var(--primary-color);
  color: var(--font-on-primary-color-main);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.colour-preview-output {
  margin-top: 12px;
  padding: 8px 10px;
  background: var(--surface-color);
  font-family: monospace;
}
</style>
