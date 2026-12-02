"""AI 转染效率预测。真机或模型服务只改本文件。"""

from __future__ import annotations

from app.config import DeviceSpec
from app.devices.base import Instrument
from app.devices.factory import build_instrument

_REASON = "AI 筛选服务真机驱动尚未接入"


def build(spec: DeviceSpec) -> Instrument:
    return build_instrument(spec, _REASON)
