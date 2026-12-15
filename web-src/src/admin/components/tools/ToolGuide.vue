<template>
  <!-- The runner's guide (its "help" file), opened over the page as on any script's form -->
  <span class="tool-guide">
    <button class="tool-button secondary" title="How this works" @click="open = true">
      <i class="material-icons">help_outline</i>Guide
    </button>
    <ScriptGuidePanel :open="open" :scriptName="scriptName" @close="open = false"/>
  </span>
</template>

<script>
import ScriptGuidePanel from '@/main-app/components/scripts/ScriptGuidePanel';

export default {
  name: 'ToolGuide',
  components: {ScriptGuidePanel},
  props: {
    scriptName: {type: String, required: true}
  },
  data() {
    return {open: false};
  }
}
</script>
