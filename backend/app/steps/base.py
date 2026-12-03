"""一步实验。步骤只调用设备，不关心连接方式和页面。"""

from __future__ import annotations

import asyncio

from app.config import StepSpec
from app.devices.base import Instrument, Progress
from app.schemas import StepStatus


class Step:
    def __init__(self, spec: StepSpec, device: Instrument) -> None:
        self.spec = spec
        self.device = device
        self.status = StepStatus.idle
        self.progress = 0.0
        self.phase_progress = 0.0
        self.adjustable = False
        self.top_n = 1
        self.top_n_max = 1
        self.results: list[dict] = []

    async def execute(self, abort: asyncio.Event, on_progress: Progress) -> None:
        params = {"sim_duration_sec": self.spec.sim_duration_sec, "top_n": self.top_n}
        await self.device.execute(self.spec.command, params, on_progress, abort)
        self.results = list(getattr(self.device, "last_results", []))
