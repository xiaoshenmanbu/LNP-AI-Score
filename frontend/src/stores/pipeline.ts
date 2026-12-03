import { defineStore } from 'pinia'
import { ref } from 'vue'
import { abortStep, fetchPipeline, runAll, setTopN, startStep, stopAll } from '../api/client'
import { connectSocket } from '../api/socket'
import type { PipelineSnapshot } from '../types/pipeline'

export const usePipelineStore = defineStore('pipeline', () => {
  const snapshot = ref<PipelineSnapshot | null>(null)
  const lastError = ref('')
  let disconnect: (() => void) | null = null

  function bind() {
    void fetchPipeline()
      .then((data) => {
        snapshot.value = data
      })
      .catch(() => {
        lastError.value = '无法连接控制服务'
      })
    disconnect = connectSocket((next) => {
      snapshot.value = next
    })
  }

  function unbind() {
    disconnect?.()
    disconnect = null
  }

  async function run(action: () => Promise<void>) {
    lastError.value = ''
    try {
      await action()
    } catch (error) {
      lastError.value = error instanceof Error ? error.message : '操作失败'
    }
  }

  return {
    snapshot,
    lastError,
    bind,
    unbind,
    startAll: () => run(runAll),
    stopAll: () => run(stopAll),
    startStep: (id: string) => run(() => startStep(id)),
    abortStep: (id: string) => run(() => abortStep(id)),
    setTopN: (id: string, topN: number) => run(() => setTopN(id, topN)),
  }
})
