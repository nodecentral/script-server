<template>
  <!-- One Settings tab: a placement=settings runner, rendered with the main app's own script
       components so the preload banner, form, live output, execution tabs and scheduling behave
       exactly as they do in the user view - just below admin.html's horizontal tab bar instead
       of beside the sidebar. -->
  <component :is="nativePage" v-if="nativePage" class="settings-native-page"/>
  <div v-else class="settings-script-page">
    <div class="settings-script-header shadow-8dp">
      <ScriptHeader/>
      <div v-if="pageLoading" class="progress">
        <div class="indeterminate"></div>
      </div>
    </div>

    <div v-if="notListed" class="settings-script-message">
      <p>
        <b>{{ scriptName }}</b> is not a Settings script - its runner has no
        <code>"placement": "settings"</code>, or it no longer exists.
      </p>
    </div>
    <template v-else>
      <router-link v-if="hasNativePage" :to="nativeLink" class="settings-native-link">
        <i class="material-icons">view_module</i>Back to the tiles
      </router-link>
      <MainAppContent class="settings-script-content"/>
    </template>
  </div>
</template>

<script>
import MainAppContent from '@/main-app/components/scripts/MainAppContent';
import ScriptHeader from '@/main-app/components/scripts/ScriptHeader';
import {mapState} from 'vuex';
import settingsRunnerStore from '../../store/settings-runner-store';
import GiteaPage from '../tools/GiteaPage';
import PackagesPage from '../tools/PackagesPage';
import SecretsPage from '../tools/SecretsPage';

// 3.6.0: these settings runners open as a visual page; "?form=1" shows the runner's own form.
// The runners stay: the pages run them, and so do the cloud button, schedules and links.
export const NATIVE_PAGES = {
  'Import from Gitea': GiteaPage,
  'Secrets Manager': SecretsPage,
  'Install Package': PackagesPage
};

export default {
  name: 'SettingsScriptPage',
  components: {MainAppContent, ScriptHeader},

  // Injects the runner store for this subtree only - see settings-runner-store.js
  store: settingsRunnerStore,

  props: {
    scriptName: {
      type: String,
      required: true
    }
  },

  computed: {
    ...mapState('page', ['pageLoading']),
    ...mapState('scripts', {
      scriptsLoaded: 'loaded',
      settingsScripts: 'scripts'
    }),

    hasNativePage() {
      return Object.prototype.hasOwnProperty.call(NATIVE_PAGES, this.scriptName);
    },

    nativePage() {
      return this.hasNativePage && !(this.$route && this.$route.query.form) ? NATIVE_PAGES[this.scriptName] : null;
    },

    nativeLink() {
      return '/settings/' + encodeURIComponent(this.scriptName);
    },

    notListed() {
      return this.scriptsLoaded && !this.settingsScripts.some(script => script.name === this.scriptName);
    }
  },

  watch: {
    // The form (and its banner script) loads only when it's shown
    nativePage: {
      immediate: true,
      handler(nativePage) {
        if (!nativePage) {
          this.$store.dispatch('scripts/selectScript', this.scriptName);
        }
      }
    },
    scriptName(scriptName) {
      if (!this.nativePage) {
        this.$store.dispatch('scripts/selectScript', scriptName);
      }
    }
  }
}
</script>

<style scoped>
.settings-script-page {
  height: 100%;
  display: flex;
  flex-direction: column;

  background: var(--background-color);
}

/* Matches the user view's content header (AppLayout .content-header): same height, padding and
   elevation, so a script looks the same in both places. */
.settings-script-header {
  position: relative;
  flex: 0 0 auto;

  padding-left: 24px;
  border-bottom: 1px solid var(--separator-color);
  background: var(--script-header-background);
  z-index: 1;
}

.settings-script-header .progress {
  position: absolute;
  left: 0;
  bottom: -1px;
  margin: 0;
}

.settings-script-content {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  /* its own stacking context, below the header: the guide panel lives inside the header
     (z-index 1), and without this the form's (i) buttons and Execute bar painted over it */
  position: relative;
  z-index: 0;
}

.settings-native-page {
  height: 100%;
}

.settings-native-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  padding: 8px 24px 0;
  color: var(--primary-color);
}

.settings-native-link .material-icons {
  font-size: 18px;
}

.settings-script-message {
  padding: 16px 24px;
  color: var(--font-color-main);
}
</style>
