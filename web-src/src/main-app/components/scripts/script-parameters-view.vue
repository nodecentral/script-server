<template>
  <div ref="parametersPanel" :style="{ 'grid-template-columns': 'repeat(' + gridColumns + ', minmax(0, 1fr))'}"
       class="script-parameters-panel">
    <template v-for="item in layout">
      <div v-if="item.kind === 'section'"
           :key="'section-' + item.id"
           :style="'grid-column-start: span ' + gridColumns"
           class="parameter-section">
        <button v-if="item.collapsible"
                :aria-expanded="isSectionOpen(item) ? 'true' : 'false'"
                class="parameter-section-toggle"
                type="button"
                @click="toggleSection(item)">
          <i class="material-icons">{{ isSectionOpen(item) ? 'expand_more' : 'chevron_right' }}</i>
          <span>{{ item.title }}</span>
          <span v-if="!isSectionOpen(item)" class="parameter-section-count">({{ item.count }})</span>
        </button>
        <h6 v-else>{{ item.title }}</h6>
      </div>
      <ParameterSeparator
          v-else-if="item.kind === 'separator'"
          :key="'separator-' + item.parameter.name"
          :separator="item.parameter.ui?.separatorBefore"
          :style="'grid-column-start: span ' + gridColumns"/>
      <ParameterField
          v-else
          v-show="item.open"
          :key="item.parameter.name"
          :appeared="appeared.includes(item.parameter.name)"
          :data-parameter="item.parameter.name"
          :has-guide="hasGuide"
          :parameter="item.parameter"
          :quiet-required="isQuietRequired(item.parameter)"
          :style="getGridCellStyle(item.parameter)"
          @change.native="markFieldTouched(item.parameter.name)"
          @focusout.native="markFieldTouched(item.parameter.name)">
        <component
            :is="getComponentType(item.parameter)"
            :class="{'inline': isInline(item.parameter)}"
            :config="item.parameter"
            :forceValue="forcedValueParameters.includes(item.parameter.name)"
            :value="getParameterValue(item.parameter)"
            class="parameter"
            @error="handleError(item.parameter, $event)"
            @input="setParameterValue(item.parameter.name, $event)"/>
      </ParameterField>
    </template>
  </div>
</template>

<script>
import Checkbox from '@/common/components/checkbox'
import Combobox from '@/common/components/combobox'
import FileUpload from '@/common/components/file_upload'
import ServerFileField from '@/common/components/server_file_field'
import TextArea from '@/common/components/TextArea'
import Textfield from '@/common/components/textfield'
import {isNull} from '@/common/utils/common';
import ParameterSeparator from '@/main-app/components/scripts/ParameterSeparator.vue';
import ParameterField from '@/main-app/components/scripts/ParameterField.vue';
import ButtonGroup from '@/common/components/ButtonGroup';
import {mapActions, mapGetters, mapState} from 'vuex'
import {comboboxTypes, isRecursiveFileParameter} from '../../utils/model_helper'

export default {
  name: 'script-parameters-view',
  components: {ParameterSeparator, ParameterField},

  data: function () {
    return {
      gridColumns: 7,
      // fields that just appeared because of a choice above them (briefly highlighted)
      appeared: [],
      sectionOpenState: {},
      // 3.7.0: a required field's "required" stays quiet until the user has been in the field
      // and left it, or pressed Execute (revealErrors); red on arrival read as an error
      touchedFields: [],
      errorsRevealed: false
    }
  },

  computed: {
    ...mapState('scriptConfig', {
      parameters: 'parameters',
      scriptConfig: 'scriptConfig'
    }),
    ...mapGetters('scriptSetup', ['hiddenParameters']),

    hasGuide() {
      return !!(this.scriptConfig && this.scriptConfig.hasHelp);
    },

    sectionsById() {
      const result = {};
      for (const section of ((this.scriptConfig && this.scriptConfig.sections) || [])) {
        result[section.id] = section;
      }
      return result;
    },

    visibleParameters() {
      const hidden = this.hiddenParameters || [];
      return (this.parameters || []).filter(p => !hidden.includes(p.name));
    },

    // The grid, in parameter order: a section heading where the section changes, separators,
    // and the shown fields. A collapsed section's fields stay mounted (their values are sent).
    layout() {
      const items = [];
      let currentSection = null;
      let currentSectionItem = null;

      for (const parameter of this.visibleParameters) {
        const sectionId = parameter.section || null;
        if (sectionId !== currentSection) {
          currentSection = sectionId;
          currentSectionItem = null;
          if (sectionId) {
            const section = this.sectionsById[sectionId] || {id: sectionId, title: sectionId, collapsed: false};
            currentSectionItem = {
              kind: 'section',
              id: section.id,
              title: section.title,
              collapsible: !!section.collapsed,
              collapsedByDefault: !!section.collapsed,
              count: 0
            };
            items.push(currentSectionItem);
          }
        }

        const open = currentSectionItem ? this.isSectionOpen(currentSectionItem) : true;
        if (currentSectionItem) {
          currentSectionItem.count++;
        }

        if (open && parameter.ui?.separatorBefore && !this.startsWithNewLine(parameter)) {
          items.push({kind: 'separator', parameter});
        }
        items.push({kind: 'parameter', parameter, open});
      }
      return items;
    },
    ...mapState('scriptSetup', {
      parameterErrors: 'errors',
      parameterValues: 'parameterValues',
      forcedValueParameters: 'forcedValueParameters'
    })
  },

  watch: {
    hiddenParameters(newHidden, oldHidden) {
      const names = (this.parameters || []).map(p => p.name);
      const shownNow = (oldHidden || []).filter(name => !(newHidden || []).includes(name) && names.includes(name));
      if (shownNow.length === 0) {
        return;
      }

      this.appeared = shownNow;
      clearTimeout(this._appearedTimer);
      this._appearedTimer = setTimeout(() => {
        this.appeared = [];
      }, 1800);

      this.$nextTick(() => {
        const panel = this.$refs.parametersPanel;
        const first = panel && panel.querySelector('[data-parameter="' + CSS.escape(shownNow[0]) + '"]');
        if (first && first.scrollIntoView) {
          first.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        }
      });
    },

    'scriptConfig.name'() {
      this.sectionOpenState = {};
      this.appeared = [];
      this.touchedFields = [];
      this.errorsRevealed = false;
    }
  },

  mounted() {
    window.addEventListener('resize', this.recalculateParamsLayout)

    this.$nextTick(() => {
      this.recalculateParamsLayout()
    })
  },

  beforeDestroy() {
    clearTimeout(this._appearedTimer)
    window.removeEventListener('resize', this.recalculateParamsLayout)
  },

  methods: {
    ...mapActions('scriptSetup', {
      setParameterValueInStore: 'setParameterValue',
      setParameterErrorInStore: 'setParameterError'
    }),
    isSectionOpen(section) {
      if (section.id in this.sectionOpenState) {
        return this.sectionOpenState[section.id];
      }
      return !section.collapsedByDefault;
    },

    toggleSection(section) {
      this.$set(this.sectionOpenState, section.id, !this.isSectionOpen(section));
    },

    getComponentType(parameter) {
      if ((parameter.ui?.style === 'buttons') && (parameter.type === 'list')) {
        return ButtonGroup;
      }
      if (parameter.withoutValue) {
        return Checkbox;
      } else if (isRecursiveFileParameter(parameter)) {
        return ServerFileField;
      } else if (comboboxTypes.includes(parameter.type)) {
        return Combobox;
      } else if (parameter.type === 'file_upload') {
        return FileUpload;
      } else if (parameter.type === 'multiline_text') {
        return TextArea;
      } else {
        return Textfield;
      }
    },

    isInline(parameter) {
      return parameter.type !== 'multiline_text'
    },

    isQuietRequired(parameter) {
      return !this.errorsRevealed
          && !this.touchedFields.includes(parameter.name)
          && ((this.parameterErrors || {})[parameter.name] === 'required');
    },

    markFieldTouched(name) {
      if (!this.touchedFields.includes(name)) {
        this.touchedFields.push(name);
      }
    },

    revealErrors() {
      this.errorsRevealed = true;
    },

    // Clear form: "required" is quiet again until a field is left or Execute pressed
    resetFeedback() {
      this.touchedFields = [];
      this.errorsRevealed = false;
    },

    handleError(parameter, error) {
      this.setParameterErrorInStore({parameterName: parameter.name, errorMessage: error})
    },

    setParameterValue(parameterName, value) {
      this.setParameterValueInStore({parameterName, value});
    },

    getParameterValue(parameter) {
      const value = this.parameterValues[parameter.name];
      if (!isNull(value)) {
        return value;
      }

      if (parameter.withoutValue) {
        return false;
      }

      return value;
    },

    recalculateParamsLayout() {
      const width = this.$refs.parametersPanel.clientWidth
      const minCellWidth = 200

      this.gridColumns = Math.floor(width / minCellWidth)
    },

    getGridCellStyle(parameter) {
      if (this.isInline(parameter)) {
        const styles = []

        if (this.startsWithNewLine(parameter)) {
          styles.push('grid-column-start: 1')
        }

        let widthWeight = parameter.ui?.['widthWeight'];
        if (!widthWeight && (parameter.ui?.style === 'buttons')) {
          widthWeight = 3;
        }
        // 3.7.0: room for the Choose file button and the file's name
        if (!widthWeight && (parameter.type === 'file_upload')) {
          widthWeight = 2;
        }
        if (widthWeight) {
          styles.push('grid-column-end: span ' + Math.min(widthWeight, this.gridColumns))
        }

        return styles.join('; ')
      }

      return 'grid-column-end: span ' + this.gridColumns
    },

    startsWithNewLine(parameter) {
      const separator = parameter.ui?.separatorBefore
      if (isNull(separator)) {
        return false
      }

      if (separator.title) {
        return false
      }

      return separator.type === 'new_line'
    }
  }
}
</script>

<style scoped>
.script-parameters-panel >>> {
  margin-top: 15px;
  margin-right: 0;
  display: grid;
  gap: 24px;
  row-gap: 18px;
}

.script-parameters-panel >>> .parameter.inline {
  margin-left: 0;
}

/* 3.7.0: a field fills its grid cell, so width_weight widens the input, not just the cell
   (materialize's .input-field.inline is inline-block and shrank every input to ~225px) */
.script-parameters-panel >>> .input-field.parameter.inline {
  display: block;
  width: 100%;
}

.script-parameters-panel >>> .parameter input,
.script-parameters-panel >>> .parameter textarea {
  margin: 0;

  font-size: 1rem;
  height: 1.5em;
  line-height: 1.5em;
}

.script-parameters-panel >>> .parameter textarea {
  padding-bottom: 0;
  padding-top: 0;

  min-height: 1.5em;
  box-sizing: content-box;
}

.script-parameters-panel >>> .parameter > label {
  font-size: 1rem;
}

/* 3.3.0: labels sit above the field all the time (not inside it as a placeholder), so a
   field's placeholder can show an example, and a filled form still says what each field is */
.script-parameters-panel >>> .parameter > label,
.script-parameters-panel >>> .parameter > label.active {
  transform: translateY(-70%) scale(0.8);
}

.script-parameters-panel >>> .parameter input::placeholder,
.script-parameters-panel >>> .parameter textarea::placeholder {
  color: var(--font-color-disabled);
}

.parameter-section {
  margin-top: 10px;
  border-bottom: 1px solid var(--separator-color, rgba(0, 0, 0, 0.12));
}

.parameter-section h6,
.parameter-section-toggle {
  margin: 0;
  padding: 4px 0 6px;
  font-size: 0.8rem;
  font-weight: 500;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--primary-color);
}

.parameter-section-toggle {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 40px;
  border: 0;
  background: none;
  cursor: pointer;
}

.parameter-section-toggle i {
  font-size: 20px;
}

.parameter-section-count {
  color: var(--font-color-medium);
  letter-spacing: 0;
}

.script-parameters-panel >>> .input-field input[type=checkbox] + span {
  padding-left: 28px;
}

.script-parameters-panel >>> .input-field .select-wrapper + label {
  transform: scale(0.8);
  top: -18px;
}

.script-parameters-panel >>> .input-field:after {
  top: 1.7em;
  left: 0.1em;
}

.script-parameters-panel >>> .file-upload-field:after {
  top: calc(100% + 2px);
}

.script-parameters-panel >>> .dropdown-content {
  max-width: 50vw;
  min-width: 100%;
  white-space: nowrap;

  margin-bottom: 0;
}

.script-parameters-panel >>> .dropdown-content > li > span {
  overflow-x: hidden;
  text-overflow: ellipsis;
}

</style>
