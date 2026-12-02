"""按 driver 选择模拟器或真机占位。真机协议写进各自的设备模块。"""

from __future__ import annotations

from app.config import DeviceSpec
from app.devices.base import Instrument, Robot
from app.devices.sim import SimInstrument, SimRobot, UnwiredInstrument, UnwiredRobot


def build_instrument(spec: DeviceSpec, real_reason: str) -> Instrument:
    if spec.driver == "sim":
        return SimInstrument(spec)
    if spec.driver == "real":
        return UnwiredInstrument(spec, real_reason)
    raise ValueError(f"设备 {spec.id} 的 driver 只能是 sim 或 real")


def build_robot(spec: DeviceSpec, real_reason: str) -> Robot:
    if spec.driver == "sim":
        return SimRobot(spec)
    if spec.driver == "real":
        return UnwiredRobot(spec, real_reason)
    raise ValueError(f"设备 {spec.id} 的 driver 只能是 sim 或 real")
