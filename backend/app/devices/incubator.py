"""细胞培养设备。真机协议只改本文件。"""

from __future__ import annotations

from app.config import DeviceSpec
from app.devices.base import Instrument
from app.devices.factory import build_instrument

_REASON = "细胞培养设备真机驱动尚未接入"


def build(spec: DeviceSpec) -> Instrument:
    return build_instrument(spec, _REASON)
