<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import LogPanel from './components/LogPanel.vue'
import OverviewBar from './components/OverviewBar.vue'
import RunBar from './components/RunBar.vue'
import StepCard from './components/StepCard.vue'
import { usePipelineStore } from './stores/pipeline'

const store = usePipelineStore()
const clock = ref('--')
let timer = 0

const steps = computed(() => store.snapshot?.steps ?? [])

function tick() {
  clock.value = new Date().toTimeString().slice(0, 8)
}

onMounted(() => {
  tick()
  timer = window.setInterval(tick, 1000)
  store.bind()
})

onUnmounted(() => {
  window.clearInterval(timer)
  store.unbind()
})
</script>

<template>
  <div class="page">
    <header class="header">
      <div>
        <h1>智能实验流程控制平台</h1>
        <div class="sub">mRNA 转染全流程自动化 · AI 驱动候选筛选与执行</div>
      </div>
      <div class="meta">
        <div>系统时间<br /><b>{{ clock }}</b></div>
      </div>
    </header>

    <OverviewBar />
    <RunBar />

    <div v-if="steps.length" class="grid">
      <StepCard v-for="step in steps" :key="step.id" :step="step" />
    </div>
    <p v-else class="connecting">正在连接控制服务…</p>

    <LogPanel />
    <footer class="footer">智能生物医药自动化平台 · 内部演示系统</footer>
  </div>
</template>
