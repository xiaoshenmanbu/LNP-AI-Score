<script setup lang="ts">
import { computed } from 'vue'
import { usePipelineStore } from '../stores/pipeline'

const store = usePipelineStore()
const progress = computed(() => store.snapshot?.progress ?? 0)
const pctText = computed(() => `${Math.round(progress.value)}%`)
const runLabel = computed(() => (store.snapshot?.state === 'done' ? '再次运行全流程' : '一键启动全流程'))
</script>

<template>
  <section class="runbar">
    <button class="btn-main" :disabled="!store.snapshot?.can_run_all" @click="store.startAll()">{{ runLabel }}</button>
    <button class="btn-main stop" :disabled="!store.snapshot?.can_stop_all" @click="store.stopAll()">全部中止</button>
    <div class="note">按顺序执行：AI 筛选 → 移液 → 包封 → 细胞培养 → 荧光素酶反应。后四步先由机器人把液体搬到位，再启动设备。</div>
    <p v-if="store.lastError" class="warn">{{ store.lastError }}</p>
    <div class="progress-wrap">
      <div class="progress-label"><span>总体进度</span><span>{{ pctText }}</span></div>
      <div class="progress-bar"><div class="progress-fill" :style="{ width: progress + '%' }"></div></div>
    </div>
  </section>
</template>
