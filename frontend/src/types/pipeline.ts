export type StepStatus = 'idle' | 'transferring' | 'running' | 'done' | 'aborted' | 'error'

export interface LogLine {
  time: string
  message: string
  level: string
}

export interface DeviceState {
  id: string
  name: string
  online: boolean
  detail: string
}

export interface ScreenHit {
  rank: number
  smiles: string
  score: number
  level: string
  target: number | null
  image: string
}

export interface StepState {
  id: string
  index: number
  name: string
  en: string
  desc: string
  params: Record<string, string>
  status: StepStatus
  label: string
  progress: number
  transfer_required: boolean
  from_label: string
  to_label: string
  can_start: boolean
  can_abort: boolean
  adjustable: boolean
  top_n: number
  top_n_max: number
  results_ready: boolean
  results: ScreenHit[]
}

export interface PipelineSnapshot {
  state: string
  state_label: string
  current_step_id: string | null
  current_step_name: string
  done_count: number
  total: number
  progress: number
  eta_text: string
  dot: string
  dot_text: string
  can_run_all: boolean
  can_stop_all: boolean
  steps: StepState[]
  devices: DeviceState[]
  logs: LogLine[]
}
