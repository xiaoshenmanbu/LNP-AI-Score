"""编排顺序和配置装载。"""

from __future__ import annotations

import asyncio
import unittest

from app.config import DeviceSpec, StepSpec, load_config
from app.devices import liquid_handler
from app.devices.base import Instrument, Progress, Robot
from app.devices.registry import build_devices
from app.errors import GateError, StepAborted
from app.orchestration.engine import Engine
from app.schemas import StepStatus
from app.steps import build_steps
from app.steps.base import Step


class FakeHub:
    async def broadcast(self, message: dict) -> None:
        del message


class HoldRobot(Robot):
    def __init__(self, spec: DeviceSpec) -> None:
        super().__init__(spec)
        self.entered = asyncio.Event()
        self.online = True
        self.detail = "模拟器"

    async def connect(self) -> None:
        self.detail = "模拟器"

    async def transfer(self, source: str, target: str, abort: asyncio.Event, on_progress: Progress) -> None:
        del source, target, on_progress
        self.entered.set()
        await abort.wait()
        raise StepAborted()


class BoomInstrument(Instrument):
    def __init__(self, spec: DeviceSpec) -> None:
        super().__init__(spec)
        self.online = True
        self.detail = "模拟器"

    async def connect(self) -> None:
        self.detail = "模拟器"

    async def execute(self, command: str, params: dict, on_progress: Progress, abort: asyncio.Event) -> None:
        del command, params, on_progress, abort
        raise AssertionError("到位前不应启动设备")


class FlowTest(unittest.IsolatedAsyncioTestCase):
    async def test_config_runs_robot_before_device(self) -> None:
        config = load_config()
        for step in config.steps:
            step.sim_duration_sec = 0.05
        for device in config.devices:
            device.driver = "sim"
            device.sim_duration_sec = 0.05

        devices = build_devices(config.devices)
        robot = devices["robot"]
        assert isinstance(robot, Robot)
        engine = Engine(build_steps(config.steps, devices), devices, robot, FakeHub())
        await engine.startup()
        await engine.start(None, auto=True)
        await engine.wait()

        messages = [item.message for item in engine.logs]
        self.assertIn("全流程执行完毕", messages)
        self.assertTrue(all(step.status == StepStatus.done for step in engine.steps))

        start_ai = messages.index("启动步骤 1：AI 转染效率预测")
        self.assertNotIn("步骤 1 搬运液体", " ".join(messages))
        for index, name in (
            (2, "自动移液"),
            (3, "脂质纳米颗粒包封"),
            (4, "细胞培养"),
            (5, "荧光素酶反应"),
        ):
            move = next(i for i, text in enumerate(messages) if text.startswith(f"步骤 {index} 搬运液体"))
            start = messages.index(f"启动步骤 {index}：{name}")
            self.assertLess(start_ai, move)
            self.assertLess(move, start)

        self.assertTrue(engine.view().can_run_all)
        kept = engine.steps[0].top_n
        await engine.start(None, auto=True)
        self.assertTrue(all(step.status != StepStatus.done for step in engine.steps))
        self.assertEqual(engine.steps[0].top_n, kept)
        self.assertTrue(any("重新从第一步开始" in item.message for item in engine.logs))
        await engine.wait()
        self.assertTrue(all(step.status == StepStatus.done for step in engine.steps))
        self.assertTrue(engine.view().can_run_all)

    async def test_abort_during_transfer_does_not_start_device(self) -> None:
        device_spec = DeviceSpec(id="liquid_handler", kind="liquid_handler", name="移液工作站", driver="sim")
        robot_spec = DeviceSpec(id="robot", kind="robot", name="搬运机器人", driver="sim")
        step = Step(
            StepSpec(
                id="liquid_handle",
                name="自动移液",
                en="Automated Liquid Handling",
                desc="搬运到位后才启动",
                device="liquid_handler",
                command="dispense",
                transfer=True,
                from_station="prep",
                to_station="liquid",
                from_label="备液区",
                to_label="移液工位",
            ),
            BoomInstrument(device_spec),
        )
        robot = HoldRobot(robot_spec)
        engine = Engine([step], {"liquid_handler": step.device, "robot": robot}, robot, FakeHub())
        await engine.start("liquid_handle", auto=False)
        await robot.entered.wait()
        self.assertEqual(step.status, StepStatus.transferring)
        await engine.stop()
        self.assertEqual(step.status, StepStatus.aborted)
        self.assertTrue(any("搬运已中止" in item.message for item in engine.logs))

    async def test_later_step_is_blocked_until_previous_done(self) -> None:
        config = load_config()
        for device in config.devices:
            device.driver = "sim"
        devices = build_devices(config.devices)
        robot = devices["robot"]
        assert isinstance(robot, Robot)
        engine = Engine(build_steps(config.steps, devices), devices, robot, FakeHub())
        await engine.startup()
        with self.assertRaises(GateError):
            await engine.start("liquid_handle", auto=False)

    def test_real_driver_is_not_connected(self) -> None:
        spec = DeviceSpec(id="liquid_handler", kind="liquid_handler", name="移液工作站", driver="real")
        device = liquid_handler.build(spec)

        async def connect() -> None:
            await device.connect()

        with self.assertRaises(ConnectionError):
            asyncio.run(connect())


if __name__ == "__main__":
    unittest.main()
