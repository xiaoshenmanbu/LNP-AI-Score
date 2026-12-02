"""启动条件。后四步在这里要求机器人已经可以把液体送到工位。"""

from __future__ import annotations

from app.errors import GateError
from app.schemas import StepStatus
from app.steps.base import Step


def ensure_start(steps: list[Step], target: Step, robot_online: bool) -> None:
    if target.status == StepStatus.done:
        raise GateError(f"「{target.spec.name}」已完成")

    seen = False
    for step in steps:
        if step is target:
            seen = True
            break
        if step.status != StepStatus.done:
            raise GateError(f"需先完成「{step.spec.name}」")
    if not seen:
        raise GateError("未知步骤")

    if not target.device.online:
        raise GateError(f"{target.device.name}未连接")
    if target.spec.transfer and not robot_online:
        raise GateError("搬运机器人未连接")
