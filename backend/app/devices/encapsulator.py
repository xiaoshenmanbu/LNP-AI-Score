"""脂质纳米颗粒包封设备。真机协议只改本文件。"""

from __future__ import annotations

from app.config import DeviceSpec
from app.devices.base import Instrument
from app.devices.factory import build_instrument

_REASON = "包封设备真机驱动尚未接入"


def build(spec: DeviceSpec) -> Instrument:
    return build_instrument(spec, _REASON)
