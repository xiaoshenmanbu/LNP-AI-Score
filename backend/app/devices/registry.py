"""按配置创建全部设备。"""

from __future__ import annotations

from collections.abc import Callable

from app.config import DeviceSpec
from app.devices.base import Device

from . import ai_model, encapsulator, incubator, liquid_handler, plate_reader, robot

Builder = Callable[[DeviceSpec], Device]

BUILDERS: dict[str, Builder] = {
    "robot": robot.build,
    "ai_model": ai_model.build,
    "liquid_handler": liquid_handler.build,
    "encapsulator": encapsulator.build,
    "incubator": incubator.build,
    "plate_reader": plate_reader.build,
}


def build_devices(specs: list[DeviceSpec]) -> dict[str, Device]:
    devices: dict[str, Device] = {}
    for spec in specs:
        builder = BUILDERS.get(spec.kind)
        if builder is None:
            known = "、".join(BUILDERS)
            raise ValueError(f"未知设备类型 {spec.kind}，已登记的类型：{known}")
        devices[spec.id] = builder(spec)
    return devices
