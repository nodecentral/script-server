<template>
  <div :class="{appeared, 'has-info': hasInfo, 'quiet-required': quietRequired}" class="parameter-field">
    <slot/>
    <button v-if="hasInfo"
            ref="infoButton"
            :aria-expanded="infoOpen ? 'true' : 'false'"
            :aria-label="'About ' + labelText"
            class="parameter-info-button"
            type="button"
            @click="toggleInfo">
      <i class="material-icons">info_outline</i>
    </button>
    <div v-if="parameter.hint" class="parameter-hint">{{ parameter.hint }}</div>
    <div v-if="infoOpen" ref="popover" class="parameter-info-popover" role="dialog" @keydown.esc="closeInfo">
      <div class="parameter-info-title">{{ labelText }}</div>
      <div class="parameter-info-text">{{ parameter.description }}</div>
      <div class="parameter-info-actions">
        <button v-if="hasGuide" class="parameter-info-link" type="button" @click="openGuide">Open in guide</button>
        <button class="parameter-info-link" type="button" @click="closeInfo">Close</button>
      </div>
    </div>
  </div>
</template>

<script>
// Wraps one form field (3.3.0): an (i) button that opens the parameter's description
// (a tooltip only works with a mouse, so on an iPad the description was never seen),
// the always-visible hint line, and a brief highlight when the field has just appeared.
import {isBlankString} from '@/common/utils/common';

export default {
  name: 'ParameterField',
  props: {
    parameter: Object,
    appeared: Boolean,
    hasGuide: Boolean,
    // 3.7.0: required but untouched: don't show "required" in red yet (the label's * says it)
    quietRequired: Boolean
  },

  data() {
    return {
      infoOpen: false
    }
  },

  computed: {
    hasInfo() {
      return !isBlankString(this.parameter.description) || (this.hasGuide && !!this.parameter.helpAnchor);
    },
    labelText() {
      return this.parameter.label || this.parameter.name;
    }
  },

  beforeDestroy() {
    document.removeEventListener('click', this.outsideClick, true);
  },

  methods: {
    toggleInfo() {
      if (this.infoOpen) {
        this.closeInfo();
      } else {
        this.infoOpen = true;
        document.addEventListener('click', this.outsideClick, true);
      }
    },

    closeInfo() {
      this.infoOpen = false;
      document.removeEventListener('click', this.outsideClick, true);
    },

    outsideClick(event) {
      const popover = this.$refs.popover;
      const button = this.$refs.infoButton;
      if ((popover && popover.contains(event.target)) || (button && button.contains(event.target))) {
        return;
      }
      this.closeInfo();
    },

    openGuide() {
      this.closeInfo();
      this.$root.$emit('open-script-guide', this.parameter.helpAnchor || null);
    }
  }
}
</script>

<style scoped>
.parameter-field {
  position: relative;
  min-width: 0;
  border-radius: 6px;
  transition: background-color 1.2s ease;
}

.parameter-field.appeared {
  background-color: rgba(255, 235, 59, 0.35);
  transition: none;
}

.parameter-field.has-info > .parameter >>> label,
.parameter-field.has-info > .button-group-field .button-group-label {
  padding-right: 28px;
}

.parameter-info-button {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--font-color-medium);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2;
}

.parameter-info-button i {
  font-size: 18px;
}

.parameter-info-button:hover,
.parameter-info-button[aria-expanded="true"] {
  color: var(--primary-color);
}

.parameter-hint {
  font-size: 0.8rem;
  line-height: 1.35;
  color: var(--font-color-medium);
  margin-top: -2px;
  margin-bottom: 6px;
}

/* 3.7.0: a row of buttons has no space under it (a text input keeps room for its error line),
   so the -2px that suits a text field jammed the hint against the buttons */
.button-group-field + .parameter-info-button + .parameter-hint,
.button-group-field + .parameter-hint {
  margin-top: 6px;
}

.parameter-field.quiet-required >>> .input-field:after {
  visibility: hidden;
}

.parameter-field.quiet-required >>> input:invalid:not(:focus),
.parameter-field.quiet-required >>> input.invalid:not(:focus),
.parameter-field.quiet-required >>> textarea:invalid:not(:focus) {
  border-bottom: 1px solid var(--font-color-medium);
  box-shadow: none;
}

.parameter-field.quiet-required >>> .file-upload-row.invalid:not(.focused) {
  border-bottom-color: var(--font-color-medium);
  box-shadow: none;
}

.parameter-info-popover {
  position: absolute;
  top: 28px;
  right: 0;
  z-index: 20;
  width: max(240px, 100%);
  max-width: min(360px, 90vw);
  padding: 12px 14px;
  border-radius: 6px;
  background: #263238;
  color: #ECEFF1;
  font-size: 0.85rem;
  line-height: 1.45;
  box-shadow: var(--shadow-8dp);
  white-space: pre-line;
}

.parameter-info-title {
  font-weight: 500;
  margin-bottom: 4px;
}

.parameter-info-actions {
  display: flex;
  gap: 16px;
  margin-top: 10px;
}

.parameter-info-link {
  padding: 0;
  border: 0;
  background: none;
  color: #9FA8DA;
  font-size: 0.85rem;
  cursor: pointer;
}
</style>
