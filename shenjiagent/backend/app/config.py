"""读取仓库根目录下的 yaml 配置。"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent


class DeviceSpec(BaseModel):
    id: str
    kind: str
    name: str
    driver: str = "sim"
    sim_duration_sec: float = 3
    python: str = ""
    script: str = ""
    input_csv: str = ""
    model_dir: str = ""
    top_n: int = 10


class StepSpec(BaseModel):
    id: str
    name: str
    en: str
    desc: str
    device: str
    command: str
    transfer: bool = False
    from_station: str = ""
    to_station: str = ""
    from_label: str = ""
    to_label: str = ""
    sim_duration_sec: float = 6
    params: dict[str, str] = Field(default_factory=dict)


class AppConfig(BaseModel):
    steps: list[StepSpec]
    devices: list[DeviceSpec]


def load_config() -> AppConfig:
    pipeline_raw = _read_yaml(ROOT / "config" / "pipeline.yaml")
    devices_raw = _read_yaml(ROOT / "config" / "devices.yaml")

    devices: list[DeviceSpec] = []
    for device_id, body in devices_raw["devices"].items():
        data = dict(body)
        data["id"] = device_id
        data.setdefault("kind", device_id)
        for key in ("python", "script", "input_csv", "model_dir"):
            if data.get(key):
                data[key] = _locate(str(data[key]))
        devices.append(DeviceSpec.model_validate(data))

    steps = [StepSpec.model_validate(item) for item in pipeline_raw["steps"]]
    _validate(steps, devices)
    return AppConfig(steps=steps, devices=devices)


def _locate(value: str) -> str:
    path = Path(value.strip())
    if path.is_absolute():
        return str(path)
    return str(REPO / path)


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"缺少配置文件 {path}")
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"配置格式不正确：{path}")
    return loaded


def _validate(steps: list[StepSpec], devices: list[DeviceSpec]) -> None:
    step_ids = [step.id for step in steps]
    if len(step_ids) != len(set(step_ids)):
        raise ValueError("pipeline.yaml 里有重复的步骤 id")

    device_ids = [device.id for device in devices]
    if len(device_ids) != len(set(device_ids)):
        raise ValueError("devices.yaml 里有重复的设备 id")
    if "robot" not in device_ids:
        raise ValueError("devices.yaml 需要 id 为 robot 的搬运机器人")

    known = set(device_ids)
    for step in steps:
        if step.device not in known:
            raise ValueError(f"步骤 {step.id} 引用了不存在的设备 {step.device}")
        if step.transfer and (not step.from_station or not step.to_station):
            raise ValueError(f"步骤 {step.id} 需要填写搬运起点和终点")
