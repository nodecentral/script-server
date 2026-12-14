<template>
  <section class="customisation-section">
    <h5 class="customisation-heading">Home screen and bookmark icon</h5>
    <p class="customisation-intro">
      The icon and name used when you add Script Server to an iPad or phone home screen, or bookmark it.
      On an iPad: open Script Server in Safari, tap <b>Share</b>, then <b>Add to Home Screen</b>.
      An icon already on a home screen keeps its old look: remove it and add it again after saving.
    </p>

    <div class="app-icon-layout">
      <div class="app-icon-previews" aria-label="Preview">
        <div class="app-icon-home">
          <canvas ref="large" class="app-icon-large"></canvas>
          <span class="app-icon-home-name">{{ shownName }}</span>
        </div>
        <div class="app-icon-tab">
          <canvas ref="small" class="app-icon-small"></canvas>
          <span>{{ shownName }}</span>
        </div>
      </div>

      <div class="app-icon-controls">
        <div class="customisation-row">
          <span class="customisation-label">Icon</span>
          <button class="app-icon-choose" type="button" @click="pickerOpen = true">
            <CategoryIcon :icon="draft.app_icon.icon"/>
            <span>{{ draft.app_icon.icon }}</span>
            <span class="app-icon-change">Change…</span>
          </button>
        </div>

        <div class="customisation-row">
          <span class="customisation-label">Background</span>
          <div class="app-icon-colours">
            <button v-for="colour in backgroundChoices" :key="colour" :style="{background: colour}"
                    :class="{selected: draft.app_icon.background === colour}" :title="colour"
                    class="app-icon-colour" type="button" @click="setIcon('background', colour)"></button>
            <label :class="{selected: !backgroundChoices.includes(draft.app_icon.background)}"
                   class="app-icon-colour app-icon-colour-custom" title="Any colour">
              <input :value="draft.app_icon.background" type="color"
                     @input="setIcon('background', $event.target.value.toUpperCase())">
            </label>
          </div>
        </div>

        <div class="customisation-row">
          <span class="customisation-label">Icon colour</span>
          <div class="choice-buttons">
            <button :class="{selected: draft.app_icon.foreground === '#FFFFFF'}" type="button"
                    @click="setIcon('foreground', '#FFFFFF')">White
            </button>
            <button :class="{selected: draft.app_icon.foreground === '#212121'}" type="button"
                    @click="setIcon('foreground', '#212121')">Black
            </button>
          </div>
        </div>

        <div class="customisation-row">
          <label class="customisation-label" for="app-name-input">Name</label>
          <input id="app-name-input" v-model="draft.app_name" :placeholder="serverTitle || 'Script Server'"
                 autocapitalize="off" autocorrect="off" class="app-name-input" maxlength="40" spellcheck="false">
        </div>

        <label class="app-icon-standalone">
          <input v-model="draft.standalone" class="filled-in" type="checkbox">
          <span>Open like an app from the home screen (no browser address bar)</span>
        </label>
      </div>
    </div>

    <div class="customisation-actions">
      <button :disabled="!changed || saving" class="btn" type="button" @click="save">Save icon and name</button>
      <button :disabled="!changed || saving" class="btn-flat" type="button" @click="discard">Undo changes</button>
      <button v-if="customIcon" :disabled="saving" class="btn-flat" type="button" @click="reset">
        Use the built-in icon
      </button>
      <span v-if="message" class="customisation-message">{{ message }}</span>
      <span v-if="error" class="customisation-error">{{ error }}</span>
    </div>

    <IconPicker v-if="pickerOpen" :value="draft.app_icon.icon" title="Choose the app icon"
                @close="pickerOpen = false" @pick="pickIcon"/>
  </section>
</template>

<script>
import CategoryIcon from '@/common/components/CategoryIcon';
import IconPicker from '@/common/components/IconPicker';
import {axiosInstance} from '@/common/utils/axios_utils';
import {drawAppIcon, ensureIconFontLoaded, renderAppIcons} from './appIcon';

function copy(settings) {
  return {
    app_name: settings.app_name,
    standalone: settings.standalone,
    app_icon: {...settings.app_icon}
  };
}

export default {
  name: 'AppIconSection',
  components: {CategoryIcon, IconPicker},

  props: {
    appearance: {type: Object, required: true},
    serverTitle: {type: String, default: null}
  },

  data() {
    return {
      draft: copy(this.appearance.settings),
      saved: copy(this.appearance.settings),
      pickerOpen: false,
      saving: false,
      message: null,
      error: null
    };
  },

  computed: {
    customIcon() {
      return this.appearance.customIcon;
    },
    shownName() {
      return this.draft.app_name || this.serverTitle || 'Script Server';
    },
    backgroundChoices() {
      const colours = this.appearance.presets.map(preset => preset.primary);
      return [...colours, '#212121', '#FFFFFF'];
    },
    changed() {
      return JSON.stringify(this.draft) !== JSON.stringify(this.saved);
    }
  },

  async mounted() {
    await ensureIconFontLoaded();
    this.redraw();
  },

  watch: {
    draft: {
      deep: true,
      handler() {
        this.message = null;
        this.redraw();
      }
    }
  },

  methods: {
    redraw() {
      if (this.$refs.large) {
        drawAppIcon(this.$refs.large, 180, this.draft.app_icon);
        drawAppIcon(this.$refs.small, 32, this.draft.app_icon);
      }
    },

    setIcon(key, value) {
      this.draft.app_icon = {...this.draft.app_icon, [key]: value};
    },

    pickIcon(icon) {
      this.pickerOpen = false;
      this.setIcon('icon', icon);
    },

    discard() {
      this.draft = copy(this.saved);
      this.error = null;
    },

    async save() {
      this.saving = true;
      this.error = null;
      try {
        const iconChanged = JSON.stringify(this.draft.app_icon) !== JSON.stringify(this.saved.app_icon);
        const icons = (iconChanged || !this.customIcon) ? await renderAppIcons(this.draft.app_icon) : null;
        const response = await axiosInstance.put('admin/customisation/app-icon', {settings: this.draft, icons});
        this.saved = copy(response.data.settings);
        this.draft = copy(response.data.settings);
        this.$emit('updated', response.data);
        this.refreshPageIcon();
        this.message = 'Saved. Add Script Server to the home screen again to see the new icon there.';
      } catch (e) {
        this.error = (e.response && (e.response.statusText || e.response.data)) || e.message || 'Failed';
      } finally {
        this.saving = false;
      }
    },

    async reset() {
      this.saving = true;
      try {
        const response = await axiosInstance.delete('admin/customisation/app-icon');
        this.$emit('updated', response.data);
        this.refreshPageIcon();
        this.message = 'Back to the built-in icon.';
      } catch (e) {
        this.error = (e.response && e.response.statusText) || e.message || 'Failed';
      } finally {
        this.saving = false;
      }
    },

    refreshPageIcon() {
      document.querySelectorAll('link[href*="theme/app-icon-"]').forEach(link => {
        link.href = link.href.replace(/\?.*$/, '') + '?v=' + Date.now();
      });
    }
  }
}
</script>

<style scoped>
.app-icon-layout {
  display: flex;
  flex-wrap: wrap;
  gap: 28px;
  align-items: flex-start;
  margin-top: 12px;
}

.app-icon-previews {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  padding: 20px 28px;
  border-radius: 12px;
  background: linear-gradient(160deg, #37474F, #263238);
}

.app-icon-home {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.app-icon-large {
  width: 90px;
  height: 90px;
  border-radius: 20px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
}

.app-icon-home-name {
  color: #FFFFFF;
  font-size: 13px;
  max-width: 120px;
  text-align: center;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-icon-tab {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px 6px 10px;
  border-radius: 8px 8px 0 0;
  background: #F1F3F4;
  color: #202124;
  font-size: 12px;
  max-width: 200px;
}

.app-icon-small {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
}

.app-icon-tab span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-icon-controls {
  flex: 1 1 320px;
  min-width: 0;
}

.app-icon-choose {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 6px 12px;
  border: 1px solid var(--outline-color);
  border-radius: 8px;
  background: none;
  color: var(--font-color-main);
  cursor: pointer;
}

.app-icon-change {
  color: var(--primary-color);
}

.app-icon-colours {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.app-icon-colour {
  position: relative;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: none;
  box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.2);
  cursor: pointer;
  padding: 0;
}

.app-icon-colour.selected {
  box-shadow: 0 0 0 2px var(--background-color), 0 0 0 4px var(--primary-color);
}

.app-icon-colour-custom {
  background: conic-gradient(#F44336, #FFEB3B, #4CAF50, #2196F3, #9C27B0, #F44336);
  overflow: hidden;
}

.app-icon-colour-custom input {
  position: absolute;
  inset: 0;
  opacity: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
}

.customisation-section .app-name-input {
  max-width: 280px;
  margin: 0;
}

.app-icon-standalone {
  display: block;
  margin-top: 10px;
}

.app-icon-standalone span {
  color: var(--font-color-main);
}
</style>
