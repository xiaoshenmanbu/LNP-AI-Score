import type { PipelineSnapshot } from '../types/pipeline'

export function connectSocket(onSnapshot: (snapshot: PipelineSnapshot) => void): () => void {
  let stop = false
  let socket: WebSocket | null = null
  let delay = 500

  const open = () => {
    if (stop) return
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws'
    socket = new WebSocket(`${protocol}://${location.host}/ws`)
    socket.onmessage = (event) => {
      try {
        const message = JSON.parse(String(event.data)) as { type?: string; data?: PipelineSnapshot }
        if (message.type === 'snapshot' && message.data) onSnapshot(message.data)
      } catch {
        // 忽略无法解析的推送
      }
    }
    socket.onopen = () => {
      delay = 500
    }
    socket.onclose = () => {
      if (stop) return
      window.setTimeout(open, delay)
      delay = Math.min(delay * 2, 5000)
    }
  }

  open()
  return () => {
    stop = true
    socket?.close()
  }
}
