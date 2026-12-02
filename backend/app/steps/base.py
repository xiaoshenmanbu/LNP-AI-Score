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

    async def execute(self, abort: asyncio.Event, on_progress: Progress) -> None:
        params = {"sim_duration_sec": self.spec.sim_duration_sec}
        await self.device.execute(self.spec.command, params, on_progress, abort)
