<template>
  <div class="customisation-page">
    <div class="customisation-content">
      <div v-if="loadError" class="customisation-error">{{ loadError }}</div>
      <template v-else-if="appearance">
        <ColoursSection :appearance="appearance" @updated="appearance = $event"/>
        <AppIconSection :appearance="appearance" :server-title="serverTitle" @updated="appearance = $event"/>
      </template>
      <div v-else class="customisation-intro">Loading…</div>
      <CategoriesSection/>
    </div>
  </div>
</template>

<script>
import {axiosInstance} from '@/common/utils/axios_utils';
import settingsRunnerStore from '../../store/settings-runner-store';
import AppIconSection from './AppIconSection';
import CategoriesSection from './CategoriesSection';
import ColoursSection from './ColoursSection';

export default {
  name: 'CustomisationPage',
  components: {ColoursSection, AppIconSection, CategoriesSection},

  data() {
    return {
      appearance: null,
      loadError: null
    };
  },

  computed: {
    serverTitle() {
      return settingsRunnerStore.state.serverConfig.serverName || null;
    }
  },

  async mounted() {
    try {
      const response = await axiosInstance.get('admin/customisation/appearance');
      this.appearance = response.data;
    } catch (e) {
      this.loadError = 'Could not load the settings: ' + ((e.response && e.response.statusText) || e.message);
    }
  }
}
</script>

<!-- Not scoped: shared by the three sections -->
<style>
.customisation-page {
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

.customisation-content {
  max-width: 900px;
  margin: 0 auto;
  padding: 16px 16px 48px;
}

.customisation-section {
  margin-bottom: 20px;
  padding: 16px 20px 20px;
  border-radius: 8px;
  background: var(--background-color-high-emphasis, var(--background-color));
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.18);
  color: var(--font-color-main);
}

.customisation-heading {
  margin: 0 0 6px;
  font-size: 1.35rem;
  font-weight: 500;
}

.customisation-intro {
  margin: 0 0 8px;
  color: var(--font-color-medium);
  line-height: 1.45;
}

.customisation-warning {
  margin: 8px 0;
  padding: 8px 12px;
  border-left: 4px solid #D81B60;
  background: rgba(216, 27, 96, 0.08);
}

.customisation-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin: 14px 0;
}

.customisation-label {
  flex: 0 0 110px;
  color: var(--font-color-medium);
}

.choice-buttons {
  display: inline-flex;
  border: 1px solid var(--outline-color);
  border-radius: 8px;
  overflow: hidden;
}

.choice-buttons button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 40px;
  padding: 0 16px;
  border: none;
  border-right: 1px solid var(--outline-color);
  background: none;
  color: var(--font-color-main);
  cursor: pointer;
  font-size: 0.95em;
}

.choice-buttons button:last-child {
  border-right: none;
}

.choice-buttons button .material-icons {
  font-size: 20px;
}

.choice-buttons button.selected {
  background: var(--primary-color);
  color: var(--font-on-primary-color-main);
}

.customisation-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  margin-top: 16px;
}

.customisation-actions .btn {
  background-color: var(--primary-color);
}

.customisation-actions .btn-flat {
  color: var(--primary-color);
}

.customisation-message {
  color: var(--font-color-medium);
}

.customisation-error {
  color: #D32F2F;
  white-space: pre-wrap;
}
</style>
