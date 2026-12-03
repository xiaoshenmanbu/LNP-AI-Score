"""前后端共用的状态形状。"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class StepStatus(str, Enum):
    idle = "idle"
    transferring = "transferring"
    running = "running"
    done = "done"
    aborted = "aborted"
    error = "error"


class LogView(BaseModel):
    time: str
    message: str
    level: str


class DeviceView(BaseModel):
    id: str
    name: str
    online: bool
    detail: str


class ScreenHit(BaseModel):
    rank: int
    smiles: str
    score: float
    level: str
    target: float | None = None
    image: str


class StepView(BaseModel):
    id: str
    index: int
    name: str
    en: str
    desc: str
    params: dict[str, str]
    status: StepStatus
    label: str
    progress: float
    transfer_required: bool
    from_label: str
    to_label: str
    can_start: bool
    can_abort: bool
    adjustable: bool = False
    top_n: int = 1
    top_n_max: int = 1
    results_ready: bool = False
    results: list[ScreenHit] = Field(default_factory=list)


class PipelineView(BaseModel):
    state: str
    state_label: str
    current_step_id: str | None
    current_step_name: str
    done_count: int
    total: int
    progress: float
    eta_text: str
    dot: str
    dot_text: str
    can_run_all: bool
    can_stop_all: bool
    steps: list[StepView]
    devices: list[DeviceView]
    logs: list[LogView] = Field(default_factory=list)
