<template>
  <!-- 3.7.0: the label sits above the field (it used to sit over the upload icon), with a real
       "Choose file" button and the chosen file's name, or "No file chosen", next to it. -->
  <div :data-error="error" :title="config.description" class="input-field file-upload-field">
    <label :for="inputId" class="file-upload-field-label active">{{ fieldLabel }}</label>
    <input :id="inputId"
           ref="fileField"
           :required="config.required"
           class="validate"
           type="file"
           @blur="focused = false"
           @change="updateValue"
           @focus="focused = true"/>
    <div :class="{focused, invalid: !!error}" class="file-upload-row">
      <button ref="uploadButton" class="file-upload-button" type="button" @click="chooseFile">
        <i class="material-icons">file_upload</i>
        <span>{{ value ? 'Change file' : 'Choose file' }}</span>
      </button>
      <span :class="{empty: !value}" :title="valueText" class="file-upload-field-value">{{ valueText }}</span>
      <button v-if="value && !config.required" aria-label="Remove the file" class="file-upload-clear"
              type="button" @click="clearFile">
        <i class="material-icons">close</i>
      </button>
    </div>
  </div>
</template>

<script>
import {parameterLabel} from '@/common/utils/parameterLabel';
import {getFileInputValue, isNull} from '@/common/utils/common';

let nextId = 0;

export default {
  props: {
    'value': [File],
    'config': Object
  },

  data: function () {
    return {
      error: '',
      focused: false,
      inputId: 'file-upload-' + (nextId++)
    }
  },

  computed: {
    fieldLabel() {
      return parameterLabel(this.config);
    },

    valueText() {
      if (isNull(this.value)) {
        return 'No file chosen';
      }

      return this.value.name;
    },
  },

  mounted: function () {
    this.updateValue();
  },

  methods: {
    chooseFile() {
      this.$refs.fileField.click();
    },

    clearFile() {
      this.$refs.fileField.value = '';
      this.updateValue();
    },

    updateValue() {
      const fileField = this.$refs.fileField;
      let value = getFileInputValue(fileField)

      this.error = this.getValidationError(value);
      fileField.setCustomValidity(this.error);

      this.$emit('error', this.error);
      this.$emit('input', value);
    },

    getValidationError(value) {
      var empty = isNull(value);

      if (this.config.required && empty) {
        return 'required';
      }

      return '';
    }
  }
}
</script>

<style scoped>
input[type=file] {
  position: absolute;
  left: -9999px;
  opacity: 0;
}

/* the error line ("required") goes under the row, as for a text field */
.file-upload-field:after {
  top: calc(100% + 2px);
  left: 0.1em;
}

.file-upload-field-label {
  pointer-events: none;
}

.file-upload-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 3rem;
  border-bottom: 1px solid var(--font-color-medium);
}

.file-upload-row.focused {
  border-bottom-color: var(--primary-color);
  box-shadow: 0 1px 0 0 var(--primary-color);
}

.file-upload-row.invalid {
  border-bottom-color: #e51c23;
  box-shadow: 0 1px 0 0 #e51c23;
}

.file-upload-button {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 4px;
  min-height: 32px;
  padding: 0 12px 0 8px;
  border: 1px solid var(--primary-color);
  border-radius: 16px;
  background: none;
  color: var(--primary-color);
  font-size: 0.9rem;
  cursor: pointer;
}

.file-upload-button i {
  font-size: 18px;
}

.file-upload-field-value {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 1rem;
  color: var(--font-color-main);
}

.file-upload-field-value.empty {
  color: var(--font-color-disabled);
}

.file-upload-clear {
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--font-color-medium);
  cursor: pointer;
}

.file-upload-clear i {
  font-size: 18px;
}
</style>
