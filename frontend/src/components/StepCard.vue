<script setup lang="ts">
import { computed } from 'vue'
import { usePipelineStore } from '../stores/pipeline'
import type { StepState } from '../types/pipeline'

const props = defineProps<{ step: StepState }>()
const store = usePipelineStore()

const number = computed(() => String(props.step.index).padStart(2, '0'))
const cardClass = computed(() => {
  if (props.step.status === 'running') return 'card run'
  if (props.step.status === 'transferring') return 'card transfer'
  if (props.step.status === 'done') return 'card done'
  if (props.step.status === 'aborted' || props.step.status === 'error') return 'card err'
  return 'card'
})
const badgeClass = computed(() => {
  const status = props.step.status
  if (status === 'transferring') return 'badge st-transfer'
  if (status === 'running') return 'badge st-run'
  if (status === 'done') return 'badge st-done'
  if (status === 'aborted' || status === 'error') return 'badge st-err'
  return 'badge st-idle'
})
</script>

<template>
  <article :class="cardClass">
    <div class="card-head">
      <div class="step-no">STEP {{ number }}</div>
      <div class="step-name">{{ step.name }}</div>
      <div class="en">{{ step.en }}</div>
      <div v-if="step.transfer_required" class="route">搬运 {{ step.from_label }} → {{ step.to_label }}</div>
      <span :class="badgeClass">{{ step.label }}</span>
    </div>
    <div class="params">
      <table>
        <tbody>
          <tr v-for="(value, key) in step.params" :key="key">
            <td>{{ key }}</td>
            <td>{{ value }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="card-foot">
      <div class="bar">
        <div
          class="bar-fill"
          :class="{ move: step.status === 'transferring' }"
          :style="{ width: step.progress + '%' }"
        ></div>
      </div>
      <div class="ctrl-row">
        <button class="btn" :disabled="!step.can_start" @click="store.startStep(step.id)">启动</button>
        <button class="btn abort" :disabled="!step.can_abort" @click="store.abortStep(step.id)">中止</button>
      </div>
    </div>
  </article>
</template>
