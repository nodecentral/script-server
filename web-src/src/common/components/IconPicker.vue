<template>
  <!-- Every icon in the bundled Material Icons font, drawn as it will look, to tap and pick
       (3.3.0). Also takes one or two typed characters (£, an emoji), which show as text. -->
  <div class="icon-picker-backdrop" @click.self="$emit('close')" @keydown.esc="$emit('close')">
    <div ref="dialog" aria-label="Choose an icon" aria-modal="true" class="icon-picker" role="dialog" tabindex="-1">
      <div class="icon-picker-header">
        <span class="icon-picker-title">{{ title }}</span>
        <button class="icon-picker-close" title="Close" type="button" @click="$emit('close')">
          <i class="material-icons">close</i>
        </button>
      </div>

      <div class="icon-picker-tools">
        <input ref="search" v-model="search" autocapitalize="off" autocomplete="off" autocorrect="off"
               class="icon-picker-search" placeholder="Search icons, e.g. money, photo, home" spellcheck="false"
               type="search">
        <div class="icon-picker-text">
          <input v-model="text" class="icon-picker-text-input" maxlength="2" placeholder="£" title="Or type a character">
          <button :disabled="!textValid" class="icon-picker-use-text" type="button" @click="pick(text.trim())">
            Use text
          </button>
        </div>
      </div>

      <div v-if="!search" class="icon-picker-groups">
        <button v-for="group in groups" :key="group.id" :class="{active: group.id === activeGroup}"
                class="icon-picker-group" type="button" @click="activeGroup = group.id">{{ group.title }}
        </button>
      </div>

      <div class="icon-picker-grid">
        <button v-for="name in shownIcons" :key="name" :class="{selected: name === value}" :title="name"
                class="icon-picker-icon" type="button" @click="pick(name)">
          <i class="material-icons">{{ name }}</i>
          <span class="icon-picker-name">{{ name.replace(/_/g, ' ') }}</span>
        </button>
        <div v-if="shownIcons.length === 0" class="icon-picker-empty">
          No icon matches "{{ search }}". Try another word, or type a character above.
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import {ALL_ICON_NAMES, ICON_GROUPS} from '@/common/utils/materialIconNames';

const ALL_GROUP = 'all';

export default {
  name: 'IconPicker',

  props: {
    value: {type: String, default: null},
    title: {type: String, default: 'Choose an icon'}
  },

  data() {
    const isLigature = this.value && /^[a-z0-9_]+$/.test(this.value);
    const startGroup = isLigature && ICON_GROUPS.find(group => group.icons.includes(this.value));
    return {
      search: '',
      text: (this.value && !isLigature) ? this.value : '',
      activeGroup: startGroup ? startGroup.id : ICON_GROUPS[0].id
    };
  },

  computed: {
    groups() {
      return [...ICON_GROUPS, {id: ALL_GROUP, title: 'All'}];
    },

    shownIcons() {
      const search = this.search.trim().toLowerCase().replace(/\s+/g, '_');
      if (search) {
        return ALL_ICON_NAMES.filter(name => name.includes(search)).sort((a, b) => {
          // names starting with the search first
          const aStarts = a.startsWith(search) ? 0 : 1;
          const bStarts = b.startsWith(search) ? 0 : 1;
          return (aStarts - bStarts) || a.localeCompare(b);
        });
      }
      if (this.activeGroup === ALL_GROUP) {
        return ALL_ICON_NAMES;
      }
      const group = ICON_GROUPS.find(g => g.id === this.activeGroup);
      return group ? group.icons : [];
    },

    textValid() {
      const text = this.text.trim();
      return (text.length > 0) && (text.length <= 2) && !/^[a-z0-9_]+$/.test(text);
    }
  },

  mounted() {
    this.$refs.dialog.focus();
    const selected = this.$el.querySelector('.icon-picker-icon.selected');
    if (selected) {
      selected.scrollIntoView({block: 'center'});
    }
  },

  methods: {
    pick(icon) {
      this.$emit('pick', icon);
    }
  }
}
</script>

<style scoped>
.icon-picker-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1100;
  background: rgba(0, 0, 0, 0.45);

  display: flex;
  align-items: center;
  justify-content: center;
}

.icon-picker {
  display: flex;
  flex-direction: column;

  width: min(720px, calc(100vw - 24px));
  height: min(640px, calc(100vh - 48px));

  background: var(--background-color);
  color: var(--font-color-main);
  border-radius: 8px;
  box-shadow: var(--shadow-8dp);
  outline: none;
  overflow: hidden;
}

.icon-picker-header {
  display: flex;
  align-items: center;
  padding: 10px 8px 4px 16px;
}

.icon-picker-title {
  flex: 1 1 auto;
  font-size: 1.15em;
  font-weight: 500;
}

.icon-picker-close {
  border: none;
  background: none;
  color: var(--font-color-medium);
  cursor: pointer;
  padding: 6px;
}

.icon-picker-tools {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 0 16px;
}

.icon-picker .icon-picker-search {
  flex: 1 1 auto;
  margin: 0;
  height: 2.4rem;
}

.icon-picker-text {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}

.icon-picker .icon-picker-text-input {
  width: 3em;
  margin: 0;
  height: 2.4rem;
  text-align: center;
  font-size: 1.2em;
}

.icon-picker-use-text {
  border: 1px solid var(--outline-color);
  border-radius: 16px;
  background: none;
  color: var(--primary-color);
  padding: 4px 12px;
  cursor: pointer;
  white-space: nowrap;
}

.icon-picker-use-text:disabled {
  color: var(--font-color-disabled);
  cursor: default;
}

.icon-picker-groups {
  display: flex;
  gap: 6px;
  padding: 10px 16px 6px;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  scrollbar-width: none;
  flex: 0 0 auto;
}

.icon-picker-groups::-webkit-scrollbar {
  display: none;
}

.icon-picker-group {
  flex: 0 0 auto;
  border: 1px solid var(--outline-color);
  border-radius: 16px;
  background: none;
  color: var(--font-color-main);
  padding: 4px 12px;
  cursor: pointer;
  white-space: nowrap;
}

.icon-picker-group.active {
  background: var(--primary-color);
  border-color: var(--primary-color);
  color: var(--font-on-primary-color-main);
}

.icon-picker-grid {
  flex: 1 1 auto;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;

  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(84px, 1fr));
  grid-auto-rows: 78px;
  gap: 4px;
  padding: 8px 12px 16px;
  align-content: start;
}

.icon-picker-icon {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;

  border: 1px solid transparent;
  border-radius: 8px;
  background: none;
  color: var(--font-color-main);
  cursor: pointer;
  padding: 4px;
  min-width: 0;
}

.icon-picker-icon:hover {
  background: var(--hover-color);
}

.icon-picker-icon.selected {
  border-color: var(--primary-color);
  background: var(--primary-color-light-color);
}

.icon-picker-icon .material-icons {
  font-size: 30px;
}

.icon-picker-name {
  font-size: 11px;
  line-height: 1.2;
  color: var(--font-color-medium);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.icon-picker-empty {
  grid-column: 1 / -1;
  padding: 24px 8px;
  color: var(--font-color-medium);
}
</style>
