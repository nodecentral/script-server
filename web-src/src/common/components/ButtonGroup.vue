<template>
  <div :title="config.description" class="button-group-field" role="radiogroup" :aria-label="fieldLabel">
    <span class="button-group-label">{{ fieldLabel }}</span>
    <div class="button-group-options">
      <button v-for="option in options"
              :key="option"
              :aria-checked="option === value ? 'true' : 'false'"
              :class="{selected: option === value}"
              :disabled="disabled"
              class="button-group-option"
              role="radio"
              type="button"
              @click="select(option)">
        {{ option }}
      </button>
    </div>
  </div>
</template>

<script>
// A short "list" parameter as a row of buttons (ui.style: "buttons", 3.3.0): one tap
// instead of opening a dropdown. Same value and validation as the combobox.
import {parameterLabel} from '@/common/utils/parameterLabel';
import {isEmptyString, isNull} from '@/common/utils/common';

export default {
  name: 'ButtonGroup',
  props: {
    value: [String, Number],
    config: Object,
    disabled: {
      type: Boolean,
      default: false
    }
  },

  computed: {
    fieldLabel() {
      return parameterLabel(this.config);
    },
    options() {
      return this.config.values || [];
    }
  },

  watch: {
    value: {
      immediate: true,
      handler() {
        this.validate();
      }
    },
    'config.values'() {
      if (!isNull(this.value) && !isEmptyString(this.value) && !this.options.includes(this.value)) {
        this.$emit('input', null);
      }
      this.validate();
    },
    'config.required'() {
      this.validate();
    }
  },

  methods: {
    select(option) {
      // tapping the selected button again clears it, unless it's required
      const newValue = (option === this.value && !this.config.required) ? null : option;
      this.$emit('input', newValue);
    },

    validate() {
      const empty = isNull(this.value) || isEmptyString(this.value);
      let error = '';
      if (empty && this.config.required) {
        error = 'required';
      } else if (!empty && !this.options.includes(this.value)) {
        error = 'Obsolete value';
      }
      this.$emit('error', error);
    }
  }
}
</script>

<style scoped>
.button-group-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}

.button-group-label {
  font-size: 0.8rem;
  color: var(--font-color-medium, #757575);
}

.button-group-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.button-group-option {
  min-height: 40px;
  padding: 0 16px;
  border-radius: 20px;
  border: 1px solid var(--primary-color, #3f51b5);
  background: var(--background-color, #fff);
  color: var(--primary-color, #3f51b5);
  font-size: 14px;
  cursor: pointer;
}

.button-group-option.selected {
  background: var(--primary-color, #3f51b5);
  border-color: var(--primary-color, #3f51b5);
  color: var(--font-on-primary-color-main, #fff);
}

.button-group-option:disabled {
  opacity: 0.5;
  cursor: default;
}

.button-group-option:focus-visible {
  outline: 2px solid var(--primary-color, #3f51b5);
  outline-offset: 2px;
}
</style>
