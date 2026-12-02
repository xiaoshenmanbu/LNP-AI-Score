"""模拟器与尚未接线的真机占位。"""

from __future__ import annotations

import asyncio

from app.config import DeviceSpec
from app.errors import StepAborted
from app.devices.base import Instrument, Progress, Robot


async def run_timed(duration: float, abort: asyncio.Event, on_progress: Progress) -> None:
    """按固定时长推进进度。abort 置位后立刻退出。"""
    if duration <= 0:
        await on_progress(100)
        return
    elapsed = 0.0
    while elapsed < duration:
        slice_len = min(0.2, duration - elapsed)
        if abort.is_set():
            raise StepAborted()
        try:
            await asyncio.wait_for(abort.wait(), timeout=slice_len)
        except TimeoutError:
            elapsed += slice_len
            await on_progress(min(100.0, elapsed / duration * 100))
            continue
        raise StepAborted()
    await on_progress(100)


class SimInstrument(Instrument):
    async def connect(self) -> None:
        self.detail = "模拟器"

    async def execute(self, command: str, params: dict, on_progress: Progress, abort: asyncio.Event) -> None:
        self.bind_abort(abort)
        try:
            duration = float(params.get("sim_duration_sec", self.spec.sim_duration_sec))
            await run_timed(duration, abort, on_progress)
        finally:
            self.clear_abort()


class SimRobot(Robot):
    async def connect(self) -> None:
        self.detail = "模拟器"

    async def transfer(self, source: str, target: str, abort: asyncio.Event, on_progress: Progress) -> None:
        del source, target
        self.bind_abort(abort)
        try:
            await run_timed(self.spec.sim_duration_sec, abort, on_progress)
        finally:
            self.clear_abort()


class UnwiredInstrument(Instrument):
    def __init__(self, spec: DeviceSpec, reason: str) -> None:
        super().__init__(spec)
        self.reason = reason

    async def connect(self) -> None:
        raise ConnectionError(self.reason)

    async def execute(self, command: str, params: dict, on_progress: Progress, abort: asyncio.Event) -> None:
        del command, params, on_progress, abort
        raise ConnectionError(self.reason)


class UnwiredRobot(Robot):
    def __init__(self, spec: DeviceSpec, reason: str) -> None:
        super().__init__(spec)
        self.reason = reason

    async def connect(self) -> None:
        raise ConnectionError(self.reason)

    async def transfer(self, source: str, target: str, abort: asyncio.Event, on_progress: Progress) -> None:
        del source, target, abort, on_progress
        raise ConnectionError(self.reason)
