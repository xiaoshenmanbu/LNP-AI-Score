import type { PipelineSnapshot } from '../types/pipeline'

export async function fetchPipeline(): Promise<PipelineSnapshot> {
  const response = await fetch('/api/pipeline')
  if (!response.ok) throw new Error('无法读取流程状态')
  return response.json() as Promise<PipelineSnapshot>
}

async function post(url: string): Promise<void> {
  let response: Response
  try {
    response = await fetch(url, { method: 'POST' })
  } catch {
    throw new Error('无法连接控制服务')
  }
  if (response.ok) return
  let detail = `请求失败 (${response.status})`
  try {
    const body = await response.json()
    if (typeof body.detail === 'string') detail = body.detail
  } catch {
    // 保留上面的默认文案
  }
  throw new Error(detail)
}

export function runAll(): Promise<void> {
  return post('/api/pipeline/run')
}

export function stopAll(): Promise<void> {
  return post('/api/pipeline/stop')
}

export function startStep(id: string): Promise<void> {
  return post(`/api/steps/${id}/start`)
}

export function abortStep(id: string): Promise<void> {
  return post(`/api/steps/${id}/abort`)
}
