<template>
  <section class="customisation-section">
    <h5 class="customisation-heading">Categories</h5>
    <p class="customisation-intro">
      The groups in the sidebar's left rail, in this order. Tap an icon to choose a new one from every icon
      available. A category used by a script can't be renamed or removed here: its scripts name it, so change
      the scripts' Category instead.
    </p>

    <div v-if="loading" class="customisation-intro">Loading…</div>
    <div v-else-if="loadError" class="customisation-error">{{ loadError }}</div>

    <template v-else>
      <ul class="category-rows">
        <li v-for="(category, index) in categories" :key="category.key" class="category-row">
          <button :title="'Change the icon of ' + (category.name || 'this category')" class="category-icon-button"
                  type="button" @click="openPicker(category)">
            <CategoryIcon :icon="category.icon || defaultIcon"/>
          </button>

          <div class="category-main">
            <input v-if="!category.scripts.length" v-model="category.name" aria-label="Category name"
                   autocapitalize="off" autocorrect="off" class="category-name-input" maxlength="40"
                   placeholder="Name" spellcheck="false">
            <span v-else class="category-name">{{ category.name }}</span>
            <span :title="category.scripts.join(', ')" class="category-scripts">
              {{ describeScripts(category.scripts) }}
            </span>
            <button v-if="suggestImageIcon(category)" class="category-suggestion" type="button"
                    @click="category.icon = category.imageIcon">
              Use <CategoryIcon :icon="category.imageIcon"/> {{ category.imageIcon }}
            </button>
          </div>

          <div class="category-actions">
            <button :disabled="index === 0" class="btn-flat btn-icon" title="Move up" type="button"
                    @click="move(index, -1)">
              <i class="material-icons">arrow_upward</i>
            </button>
            <button :disabled="index === categories.length - 1" class="btn-flat btn-icon" title="Move down"
                    type="button" @click="move(index, 1)">
              <i class="material-icons">arrow_downward</i>
            </button>
            <button :disabled="category.scripts.length > 0"
                    :title="category.scripts.length ? 'Used by a script, so it stays' : 'Remove'"
                    class="btn-flat btn-icon" type="button" @click="remove(index)">
              <i class="material-icons">delete</i>
            </button>
          </div>
        </li>

        <li v-if="uncategorised" class="category-row category-row-uncategorised">
          <button class="category-icon-button" title="Change the icon of scripts with no category" type="button"
                  @click="openPicker(uncategorised)">
            <CategoryIcon :icon="uncategorised.icon"/>
          </button>
          <div class="category-main">
            <span class="category-name">{{ uncategorised.name }}</span>
            <span class="category-scripts">
              Scripts with no category, always last. {{ describeScripts(uncategorised.scripts) }}
            </span>
          </div>
        </li>
      </ul>

      <button class="btn-flat add-category" type="button" @click="add">
        <i class="material-icons left">add</i>Add a category
      </button>

      <div class="customisation-actions">
        <button :disabled="!changed || saving" class="btn" type="button" @click="save">Save categories</button>
        <button :disabled="!changed || saving" class="btn-flat" type="button" @click="discard">Undo changes</button>
        <span v-if="message" class="customisation-message">{{ message }}</span>
        <span v-if="error" class="customisation-error">{{ error }}</span>
      </div>
    </template>

    <IconPicker v-if="picking" :title="pickerTitle" :value="picking.icon || defaultIcon"
                @close="picking = null" @pick="pickIcon"/>
  </section>
</template>

<script>
import CategoryIcon from '@/common/components/CategoryIcon';
import IconPicker from '@/common/components/IconPicker';
import {axiosInstance} from '@/common/utils/axios_utils';

let nextKey = 1;

function toRows(view) {
  return view.categories.map(category => ({...category, key: nextKey++}));
}

function snapshot(categories, uncategorised) {
  return JSON.stringify({
    categories: categories.map(category => ({name: category.name.trim(), icon: category.icon})),
    uncategorisedIcon: uncategorised ? uncategorised.icon : null
  });
}

export default {
  name: 'CategoriesSection',
  components: {CategoryIcon, IconPicker},

  data() {
    return {
      loading: true,
      loadError: null,
      categories: [],
      uncategorised: null,
      defaultIcon: 'label',
      savedSnapshot: null,
      picking: null,
      saving: false,
      message: null,
      error: null
    };
  },

  computed: {
    changed() {
      return snapshot(this.categories, this.uncategorised) !== this.savedSnapshot;
    },
    pickerTitle() {
      const name = this.picking && this.picking.name;
      return name ? 'Icon for ' + name : 'Choose an icon';
    }
  },

  mounted() {
    this.load();
  },

  watch: {
    changed(value) {
      if (value) {
        this.message = null;
      }
    }
  },

  methods: {
    async load() {
      this.loading = true;
      try {
        const response = await axiosInstance.get('admin/customisation/categories');
        this.apply(response.data);
      } catch (e) {
        this.loadError = 'Could not load the categories: ' + ((e.response && e.response.statusText) || e.message);
      } finally {
        this.loading = false;
      }
    },

    apply(view) {
      this.categories = toRows(view);
      this.uncategorised = {...view.uncategorised};
      this.defaultIcon = view.defaultIcon;
      this.savedSnapshot = snapshot(this.categories, this.uncategorised);
      this.$emit('loaded', view);
    },

    describeScripts(scripts) {
      if (!scripts.length) {
        return 'Not used by any script';
      }
      const shown = scripts.slice(0, 3).join(', ');
      const more = scripts.length > 3 ? ' and ' + (scripts.length - 3) + ' more' : '';
      return (scripts.length === 1 ? '1 script: ' : scripts.length + ' scripts: ') + shown + more;
    },

    suggestImageIcon(category) {
      return category.imageIcon && category.icon !== category.imageIcon
          && (!category.icon || category.icon === this.defaultIcon);
    },

    openPicker(row) {
      this.picking = row;
    },

    pickIcon(icon) {
      this.picking.icon = icon;
      this.picking = null;
    },

    move(index, step) {
      const target = index + step;
      const rows = this.categories.slice();
      [rows[index], rows[target]] = [rows[target], rows[index]];
      this.categories = rows;
    },

    remove(index) {
      this.categories.splice(index, 1);
    },

    add() {
      this.categories.push({name: '', icon: this.defaultIcon, scripts: [], imageIcon: null, key: nextKey++});
      this.$nextTick(() => {
        const inputs = this.$el.querySelectorAll('.category-name-input');
        if (inputs.length) {
          inputs[inputs.length - 1].focus();
        }
      });
    },

    discard() {
      this.error = null;
      this.load();
    },

    async save() {
      this.saving = true;
      this.error = null;
      try {
        const response = await axiosInstance.put('admin/customisation/categories', JSON.parse(
            snapshot(this.categories, this.uncategorised)));
        this.apply(response.data);
        this.message = 'Saved. The sidebar shows the change the next time its page is opened or reloaded.';
      } catch (e) {
        this.error = (e.response && e.response.statusText) || e.message || 'Failed';
      } finally {
        this.saving = false;
      }
    }
  }
}
</script>

<style scoped>
.category-rows {
  margin: 12px 0 0;
  border: 1px solid var(--outline-color);
  border-radius: 8px;
  overflow: hidden;
}

.category-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--separator-color);
}

.category-row:last-child {
  border-bottom: none;
}

.category-row-uncategorised {
  background: var(--surface-color);
}

.category-icon-button {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 10px;
  border: 1px solid var(--outline-color);
  background: var(--background-color);
  color: var(--font-color-main);
  cursor: pointer;
}

.category-icon-button:hover, .category-icon-button:focus {
  border-color: var(--primary-color);
  color: var(--primary-color);
}

.category-main {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.category-name {
  font-weight: 500;
  color: var(--font-color-main);
}

.customisation-section .category-name-input {
  height: 2em;
  margin: 0;
  max-width: 260px;
}

.category-scripts {
  font-size: 0.85em;
  color: var(--font-color-medium);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.category-suggestion {
  align-self: flex-start;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
  padding: 2px 10px;
  border-radius: 12px;
  border: 1px dashed var(--primary-color);
  background: none;
  color: var(--primary-color);
  font-size: 0.85em;
  cursor: pointer;
}

.category-actions {
  flex: 0 0 auto;
  display: flex;
}

.btn-icon {
  padding: 0 8px;
  color: var(--font-color-medium);
}

.btn-icon:disabled {
  background: none !important;
}

.add-category {
  margin-top: 8px;
  color: var(--primary-color);
}
</style>
