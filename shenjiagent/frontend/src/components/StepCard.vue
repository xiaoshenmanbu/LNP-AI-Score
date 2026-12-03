<script setup lang="ts">
import { computed, ref } from 'vue'
import { usePipelineStore } from '../stores/pipeline'
import type { StepState } from '../types/pipeline'

const props = defineProps<{ step: StepState }>()
const store = usePipelineStore()
const showResults = ref(false)
const topLocked = computed(() => store.snapshot?.state === 'running' || props.step.status === 'done')
const showTarget = computed(() => props.step.results.some((item) => item.target !== null))

function commitTopN(event: Event) {
  const input = event.target as HTMLInputElement
  const raw = Number(input.value)
  if (!Number.isFinite(raw)) {
    input.value = String(props.step.top_n)
    return
  }
  const next = Math.min(props.step.top_n_max, Math.max(1, Math.round(raw)))
  input.value = String(next)
  if (next !== props.step.top_n) void store.setTopN(props.step.id, next)
}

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
          <tr v-if="step.adjustable">
            <td>输出前 N 名</td>
            <td>
              <input
                class="topn"
                type="number"
                :min="1"
                :max="step.top_n_max"
                :value="step.top_n"
                :disabled="topLocked"
                @change="commitTopN"
              />
            </td>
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
        <button
          v-if="step.adjustable"
          class="btn result"
          :class="{ ready: step.results_ready }"
          :disabled="!step.results_ready"
          @click="showResults = true"
        >
          结果
        </button>
      </div>
    </div>
    <div v-if="showResults" class="mask" @click.self="showResults = false">
      <div class="dialog" role="dialog" aria-label="预测结果">
        <div class="dialog-head">
          <h3>AI 转染效率预测 · Top {{ step.results.length }}</h3>
          <button class="btn close" @click="showResults = false">关闭</button>
        </div>
        <p class="dialog-note">候选共 {{ step.top_n_max }} 条，按预测转染效率展示前 {{ step.results.length }} 名。</p>
        <div class="hits">
          <article v-for="item in step.results" :key="item.rank" class="hit">
            <img v-if="item.image" :src="item.image" :alt="`第 ${item.rank} 名结构式`" />
            <div>
              <div class="hit-rank">第 {{ item.rank }} 名</div>
              <div class="hit-score">预测 {{ item.score.toFixed(2) }}<span v-if="item.level"> · {{ item.level }}</span></div>
              <div v-if="showTarget && item.target !== null" class="hit-target">实验值 {{ item.target.toFixed(2) }}</div>
              <div class="hit-smiles">{{ item.smiles }}</div>
            </div>
          </article>
        </div>
      </div>
    </div>
  </article>
</template>
