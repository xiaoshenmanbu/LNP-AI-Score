"""搬运机器人。真机协议只改本文件。"""

from __future__ import annotations

from app.config import DeviceSpec
from app.devices.base import Robot
from app.devices.factory import build_robot

_REASON = "搬运机器人真机驱动尚未接入"


def build(spec: DeviceSpec) -> Robot:
    return build_robot(spec, _REASON)
