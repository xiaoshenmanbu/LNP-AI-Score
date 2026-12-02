"""设备统一接口。真机和模拟器都实现这一层，编排器只依赖这里。"""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Awaitable, Callable

from app.config import DeviceSpec

Progress = Callable[[float], Awaitable[None]]


class Device(ABC):
    def __init__(self, spec: DeviceSpec) -> None:
        self.spec = spec
        self.online = False
        self.detail = "未连接"
        self._abort_event: asyncio.Event | None = None

    @property
    def id(self) -> str:
        return self.spec.id

    @property
    def name(self) -> str:
        return self.spec.name

    @abstractmethod
    async def connect(self) -> None:
        """建立连接。失败时抛出异常，由编排器记成离线。"""

    def bind_abort(self, event: asyncio.Event) -> None:
        self._abort_event = event

    def clear_abort(self) -> None:
        self._abort_event = None

    async def abort(self) -> None:
        """停掉当前动作。模拟器只置位事件，真机在这里补硬件停止指令。"""
        if self._abort_event is not None:
            self._abort_event.set()


class Instrument(Device):
    """会执行实验命令的仪器。"""

    @abstractmethod
    async def execute(
        self,
        command: str,
        params: dict,
        on_progress: Progress,
        abort: asyncio.Event,
    ) -> None:
        """执行一条命令。abort 被置位时抛出 StepAborted。"""


class Robot(Device):
    """在工位之间搬运液体。"""

    @abstractmethod
    async def transfer(
        self,
        source: str,
        target: str,
        abort: asyncio.Event,
        on_progress: Progress,
    ) -> None:
        """把液体从 source 工位搬到 target 工位。"""
