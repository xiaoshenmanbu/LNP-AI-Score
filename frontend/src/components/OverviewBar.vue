<script setup lang="ts">
import { computed } from 'vue'
import { usePipelineStore } from '../stores/pipeline'

const store = usePipelineStore()
const snapshot = computed(() => store.snapshot)
const dotClass = computed(() => {
  const dot = snapshot.value?.dot
  return dot === 'run' || dot === 'done' ? dot : ''
})
</script>

<template>
  <section class="overview">
    <div class="ov-item">流程状态<b>{{ snapshot?.state_label ?? '连接中' }}</b></div>
    <div class="ov-item">当前执行<b>{{ snapshot?.current_step_name ?? '—' }}</b></div>
    <div class="ov-item">已完成步骤<b>{{ snapshot ? `${snapshot.done_count} / ${snapshot.total}` : '—' }}</b></div>
    <div class="ov-item">预计剩余时间<b>{{ snapshot?.eta_text ?? '—' }}</b></div>
    <div class="pipeline-state">
      <span class="dot" :class="dotClass"></span>
      <span>{{ snapshot?.dot_text ?? '正在连接' }}</span>
    </div>
    <div v-if="snapshot" class="dev-row">
      <span v-for="device in snapshot.devices" :key="device.id" class="dev" :title="device.id">
        <span class="dot" :class="{ run: device.online }"></span>
        {{ device.name }}
        <b :class="{ off: !device.online }">{{ device.detail }}</b>
      </span>
    </div>
  </section>
</template>
