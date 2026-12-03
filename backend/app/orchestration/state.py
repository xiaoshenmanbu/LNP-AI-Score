"""把内存里的步骤状态收成页面要的一份快照。"""

from __future__ import annotations

from app.devices.base import Device
from app.schemas import DeviceView, LogView, PipelineView, ScreenHit, StepStatus, StepView
from app.steps.base import Step

LABELS = {
    StepStatus.idle: "待机",
    StepStatus.transferring: "搬运中",
    StepStatus.running: "运行中",
    StepStatus.done: "完成",
    StepStatus.aborted: "已中止",
    StepStatus.error: "故障",
}


def format_eta(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    whole = max(0, int(round(seconds)))
    if whole == 0:
        return "0 秒"
    if whole < 60:
        return f"约 {whole} 秒"
    return f"约 {round(whole / 60)} 分钟"


def build_view(
    *,
    steps: list[Step],
    devices: list[Device],
    logs: list[LogView],
    state: str,
    current_id: str | None,
    robot_online: bool,
    robot_duration: float,
) -> PipelineView:
    total = len(steps)
    done_count = sum(1 for step in steps if step.status == StepStatus.done)
    progress = sum(step.progress for step in steps) / total if total else 0.0
    all_done = total > 0 and done_count == total
    running = state == "running"
    current = next((step for step in steps if step.spec.id == current_id), None)

    if running:
        state_label = "运行中"
        dot = "run"
        dot_text = "流程执行中"
        current_name = current.spec.name if current else "—"
        eta_text = format_eta(_remaining(steps, current_id, robot_duration))
    elif all_done:
        state_label = "已完成"
        dot = "done"
        dot_text = "全流程完成"
        current_name = "—"
        eta_text = "0 秒"
    else:
        state_label = "部分完成" if done_count else "待机"
        dot = "idle"
        dot_text = "部分设备离线" if any(not device.online for device in devices) else "系统就绪"
        current_name = "—"
        eta_text = "—"

    first_open = next((step for step in steps if step.status != StepStatus.done), None)
    step_views: list[StepView] = []
    for index, step in enumerate(steps, start=1):
        ready = step.device.online and (robot_online or not step.spec.transfer)
        step_views.append(
            StepView(
                id=step.spec.id,
                index=index,
                name=step.spec.name,
                en=step.spec.en,
                desc=step.spec.desc,
                params=step.spec.params,
                status=step.status,
                label=LABELS[step.status],
                progress=round(step.progress, 1),
                transfer_required=step.spec.transfer,
                from_label=step.spec.from_label,
                to_label=step.spec.to_label,
                can_start=not running and first_open is step and ready,
                can_abort=running and step.spec.id == current_id,
                adjustable=step.adjustable,
                top_n=step.top_n,
                top_n_max=step.top_n_max,
                results_ready=step.status == StepStatus.done and bool(step.results),
                results=[ScreenHit.model_validate(item) for item in step.results],
            )
        )

    return PipelineView(
        state="done" if all_done and not running else ("running" if running else "idle"),
        state_label=state_label,
        current_step_id=current_id if running else None,
        current_step_name=current_name,
        done_count=done_count,
        total=total,
        progress=round(progress, 1),
        eta_text=eta_text,
        dot=dot,
        dot_text=dot_text,
        can_run_all=any(step.can_start for step in step_views) or (all_done and not running),
        can_stop_all=running,
        steps=step_views,
        devices=[
            DeviceView(id=device.id, name=device.name, online=device.online, detail=device.detail)
            for device in devices
        ],
        logs=list(logs),
    )


def _remaining(steps: list[Step], current_id: str | None, robot_duration: float) -> float:
    total = 0.0
    for step in steps:
        if step.status == StepStatus.done:
            continue
        device_sec = step.spec.sim_duration_sec
        robot_sec = robot_duration if step.spec.transfer else 0.0
        if step.spec.id != current_id:
            total += device_sec + robot_sec
            continue
        done_ratio = min(1.0, max(0.0, step.phase_progress / 100))
        if step.status == StepStatus.transferring:
            total += robot_sec * (1 - done_ratio) + device_sec
        elif step.status == StepStatus.running:
            total += device_sec * (1 - done_ratio)
        else:
            total += device_sec + robot_sec
    return total
