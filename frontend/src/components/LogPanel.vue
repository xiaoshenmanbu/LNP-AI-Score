<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { usePipelineStore } from '../stores/pipeline'

const store = usePipelineStore()
const logs = computed(() => store.snapshot?.logs ?? [])
const box = ref<HTMLElement | null>(null)

watch(logs, async () => {
  await nextTick()
  if (box.value) box.value.scrollTop = box.value.scrollHeight
})
</script>

<template>
  <section class="log-panel">
    <h2>系统运行日志</h2>
    <div id="log" ref="box">
      <div v-for="(line, index) in logs" :key="`${line.time}-${index}`">
        <span class="t">[{{ line.time }}]</span>
        <span :class="line.level"> {{ line.message }}</span>
      </div>
    </div>
  </section>
</template>
