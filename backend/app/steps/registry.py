"""按配置装载步骤。引擎不写死有哪几步。"""

from __future__ import annotations

from app.config import StepSpec
from app.devices.base import Device, Instrument
from app.steps.base import Step


def build_steps(specs: list[StepSpec], devices: dict[str, Device]) -> list[Step]:
    steps: list[Step] = []
    for spec in specs:
        device = devices.get(spec.device)
        if device is None:
            raise ValueError(f"步骤 {spec.id} 引用了不存在的设备 {spec.device}")
        if not isinstance(device, Instrument):
            raise ValueError(f"步骤 {spec.id} 的设备 {spec.device} 不能作为仪器执行")
        steps.append(Step(spec, device))
    return steps
