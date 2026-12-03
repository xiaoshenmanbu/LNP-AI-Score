"""流程编排。同一时间只跑一步；需要搬运的步骤先到位再启动设备。"""

from __future__ import annotations

import asyncio
from datetime import datetime

from app.devices.base import Device, Robot
from app.errors import BusyError, GateError, StepAborted
from app.orchestration.gate import ensure_start
from app.orchestration.state import build_view
from app.schemas import LogView, PipelineView, StepStatus
from app.steps.base import Step


class Engine:
    def __init__(self, steps: list[Step], devices: dict[str, Device], robot: Robot, hub) -> None:
        self.steps = steps
        self.devices = devices
        self.device_list = list(devices.values())
        self.robot = robot
        self.hub = hub
        self.state = "idle"
        self.current_id: str | None = None
        self.auto = False
        self.logs: list[LogView] = []
        self._abort = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._active: Device | None = None
        self._lock = asyncio.Lock()
        self._stop_lock = asyncio.Lock()

    def view(self) -> PipelineView:
        return build_view(
            steps=self.steps,
            devices=self.device_list,
            logs=self.logs,
            state=self.state,
            current_id=self.current_id,
            robot_online=self.robot.online,
            robot_duration=self.robot.spec.sim_duration_sec,
        )

    def log(self, message: str, level: str = "info") -> None:
        self.logs.append(LogView(time=datetime.now().strftime("%H:%M:%S"), message=message, level=level))
        if len(self.logs) > 400:
            self.logs = self.logs[-400:]

    async def emit(self) -> None:
        await self.hub.broadcast({"type": "snapshot", "data": self.view().model_dump(mode="json")})

    async def startup(self) -> None:
        for device in self.device_list:
            try:
                await device.connect()
            except Exception as exc:
                device.online = False
                device.detail = "离线"
                self.log(f"{device.name} 连接失败：{exc}", "err")
                continue
            device.online = True
            self.log(f"{device.name} 已连接（{device.detail}）", "ok")
        self._sync_screen_limits()
        self.log("系统初始化完成", "ok")
        await self.emit()

    def _sync_screen_limits(self) -> None:
        for step in self.steps:
            count = int(getattr(step.device, "candidate_count", 0) or 0)
            if count <= 0:
                continue
            step.adjustable = True
            step.top_n_max = count
            default = int(getattr(step.device, "default_top_n", count) or count)
            step.top_n = min(max(default, 1), count)

    async def set_top_n(self, step_id: str, top_n: int) -> None:
        if self.state == "running":
            raise GateError("流程运行中不能修改前 N 名")
        step = next((item for item in self.steps if item.spec.id == step_id), None)
        if step is None:
            raise GateError("未知步骤")
        if not step.adjustable:
            raise GateError("这一步不能设置前 N 名")
        if top_n < 1 or top_n > step.top_n_max:
            raise GateError(f"前 N 名需要在 1 到 {step.top_n_max} 之间")
        step.top_n = top_n
        await self.emit()

    async def shutdown(self) -> None:
        if self._task is not None and not self._task.done():
            await self.stop()

    async def start(self, step_id: str | None, auto: bool) -> None:
        async with self._lock:
            if self._task is not None and not self._task.done():
                raise BusyError("已有步骤在执行")
            if step_id is None and self._all_done():
                self._reset_steps()
                self.log("上一轮已结束，重新从第一步开始", "step")
            target = self._select(step_id)
            ensure_start(self.steps, target, self.robot.online)
            self.auto = auto
            self._abort = asyncio.Event()
            self._task = asyncio.create_task(self._run_from(target, auto))

    async def stop(self) -> None:
        async with self._stop_lock:
            was_auto = self.auto
            self.auto = False
            task = self._task
            if task is None or task.done():
                return
            self._abort.set()
            active = self._active
            if active is not None:
                await active.abort()
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=5)
            except TimeoutError:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            if was_auto and any(step.status != StepStatus.done for step in self.steps):
                self.log("全流程已中止", "err")
                await self.emit()

    async def wait(self) -> None:
        task = self._task
        if task is not None:
            await task

    def _all_done(self) -> bool:
        return bool(self.steps) and all(step.status == StepStatus.done for step in self.steps)

    def _reset_steps(self) -> None:
        for step in self.steps:
            step.status = StepStatus.idle
            step.progress = 0.0
            step.phase_progress = 0.0
            step.results = []

    def _select(self, step_id: str | None) -> Step:
        if step_id is None:
            for step in self.steps:
                if step.status != StepStatus.done:
                    return step
            raise GateError("流程已全部完成")
        for step in self.steps:
            if step.spec.id == step_id:
                return step
        raise GateError("未知步骤")

    def _next_pending(self, current: Step) -> Step | None:
        found = False
        for step in self.steps:
            if step is current:
                found = True
                continue
            if found and step.status != StepStatus.done:
                return step
        return None

    async def _run_from(self, first: Step, auto: bool) -> None:
        self.state = "running"
        self.current_id = first.spec.id
        self.auto = auto
        try:
            if auto:
                self.log(f"启动全流程：{len(self.steps)} 个步骤将按顺序执行", "step")
                await self.emit()
            current: Step | None = first
            while current is not None:
                if self._abort.is_set():
                    break
                self.current_id = current.spec.id
                await self._run_one(current)
                if current.status != StepStatus.done or not self.auto:
                    break
                current = self._next_pending(current)
        finally:
            all_done = bool(self.steps) and all(step.status == StepStatus.done for step in self.steps)
            if all_done:
                self.log("全流程执行完毕", "ok")
            self.current_id = None
            self.auto = False
            self.state = "idle"
            await self.emit()

    async def _run_one(self, step: Step) -> None:
        index = self.steps.index(step) + 1
        name = step.spec.name
        phase = "device"
        last_emit = 0.0

        async def on_progress(pct: float) -> None:
            nonlocal last_emit
            step.phase_progress = pct
            if step.spec.transfer and phase == "transfer":
                step.progress = pct * 0.3
            elif step.spec.transfer:
                step.progress = 30 + pct * 0.7
            else:
                step.progress = pct
            now = asyncio.get_running_loop().time()
            if pct >= 100 or now - last_emit >= 0.2:
                last_emit = now
                await self.emit()

        try:
            step.progress = 0
            step.phase_progress = 0
            step.results = []
            if step.spec.transfer:
                phase = "transfer"
                step.status = StepStatus.transferring
                self.log(f"步骤 {index} 搬运液体：{step.spec.from_label} → {step.spec.to_label}", "step")
                await self.emit()
                self._active = self.robot
                try:
                    await self.robot.transfer(
                        step.spec.from_station,
                        step.spec.to_station,
                        self._abort,
                        on_progress,
                    )
                finally:
                    self._active = None
                if self._abort.is_set():
                    raise StepAborted()

            phase = "device"
            step.phase_progress = 0
            step.status = StepStatus.running
            self.log(f"启动步骤 {index}：{name}", "step")
            await self.emit()
            self._active = step.device
            try:
                await step.execute(self._abort, on_progress)
            finally:
                self._active = None
            if self._abort.is_set():
                raise StepAborted()

            step.status = StepStatus.done
            step.progress = 100
            step.phase_progress = 100
            self.log(f"{name} 完成", "ok")
            await self.emit()
        except asyncio.CancelledError:
            step.status = StepStatus.aborted
            self.log(f"{name} 已中止", "err")
            raise
        except StepAborted:
            step.status = StepStatus.aborted
            action = "搬运已中止" if phase == "transfer" else "已中止"
            self.log(f"{name} {action}", "err")
            await self.emit()
        except Exception as exc:
            where = "搬运" if phase == "transfer" else "执行"
            step.status = StepStatus.error
            self.log(f"{name} {where}失败：{exc}", "err")
            await self.emit()
