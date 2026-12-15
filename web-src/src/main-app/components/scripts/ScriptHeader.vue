<template>
  <div class="script-header main-content-header">
    <h2 v-show="selectedScript" class="header">{{ selectedScript }}</h2>
    <ExecutionInstanceTabs/>
    <div class="spacer"></div>
    <button v-if="hasGuide" class="button-guide btn-flat" title="Open the guide for this script" type="button"
            @click="openGuide(null)">
      <i class="material-icons">help_outline</i><span class="button-guide-text">Guide</span>
    </button>
    <LastRunButton/>
    <GiteaUpdateButton/>
    <button class="button-history btn btn-flat"
            @click="openParameterHistory"
            title="Parameter History">
      <i class="material-icons">history</i>
    </button>
    <ParameterHistoryModal ref="parameterHistoryModal" :scriptName="selectedScript" @use-parameters="handleUseParameters"/>
    <ScriptGuidePanel :anchor="guideAnchor" :open="guideOpen" :scriptName="selectedScript" @close="guideOpen = false"/>
  </div>
</template>

<script>
import ExecutionInstanceTabs from '@/main-app/components/scripts/ExecutionInstanceTabs';
import GiteaUpdateButton from '@/main-app/components/scripts/GiteaUpdateButton';
import LastRunButton from '@/main-app/components/scripts/LastRunButton';
import ParameterHistoryModal from '@/main-app/components/scripts/ParameterHistoryModal';
import ScriptGuidePanel from '@/main-app/components/scripts/ScriptGuidePanel';
import {mapState} from 'vuex';

export default {
  name: 'ScriptHeader',

  components: {ExecutionInstanceTabs, GiteaUpdateButton, LastRunButton, ParameterHistoryModal, ScriptGuidePanel},

  data() {
    return {
      guideOpen: false,
      guideAnchor: null
    }
  },

  mounted() {
    this.$root.$on('open-script-guide', this.openGuide);
  },

  beforeDestroy() {
    this.$root.$off('open-script-guide', this.openGuide);
  },

  watch: {
    selectedScript() {
      this.guideOpen = false;
    }
  },

  computed: {
    ...mapState('scriptConfig', {
      hasGuide: state => !!(state.scriptConfig && state.scriptConfig.hasHelp)
    }),
    ...mapState('scripts', {
      selectedScript: 'selectedScript'
    }),
    ...mapState('executions', ['currentExecutor', 'executors'])
  },
  methods: {
    openGuide(anchor) {
      this.guideAnchor = anchor || null;
      this.guideOpen = true;
    },

    openParameterHistory() {
      this.$refs.parameterHistoryModal.open();
    },

    handleUseParameters(values) {
      // Set all parameter values using the scriptSetup store
      for (const [parameterName, value] of Object.entries(values)) {
        this.$store.dispatch('scriptSetup/setParameterValue', { parameterName, value });
      }
    }
  }
}
</script>

<style scoped>
.button-guide {
  display: flex;
  align-items: center;
  gap: 4px;
  height: 40px;
  padding: 0 12px;
  margin-right: 4px;
  border-radius: 20px;
  color: var(--primary-color);
  text-transform: none;
}

.button-guide i {
  font-size: 20px;
}

@media (max-width: 600px) {
  .button-guide-text {
    display: none;
  }
}

.script-header {
  display: flex;
  align-items: center;
  height: 56px;
}

.script-header h2.header {
  padding: 0;
  margin-right: 24px;
  flex: 0 0 auto;

  line-height: 1.7em;
  font-size: 1.7em;
}

.execution-instance-tabs {
  flex: 1 1 0;
  min-width: 0;
}

.spacer {
  flex: 1 1 0;
}

.button-history {
  margin-right: 16px;
  width: 40px;
  height: 40px;
  line-height: 40px;
  padding: 0;
  min-width: 40px;
  color: var(--font-color-medium);
}

.button-history i {
  font-size: 24px;
}
</style>