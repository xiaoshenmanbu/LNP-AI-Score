"""AI 转染效率预测。driver=real 时拉起 TransLNP 脚本，不算常驻服务。"""

from __future__ import annotations

import asyncio
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

from app.config import ROOT, DeviceSpec
from app.devices.base import Instrument, Progress
from app.devices.sim import SimInstrument
from app.errors import StepAborted

OUTPUT_DIR = ROOT / "outputs" / "ai_screen"


class TransLnpScreen(Instrument):
    def __init__(self, spec: DeviceSpec) -> None:
        super().__init__(spec)
        self.candidate_count = 0
        self.default_top_n = spec.top_n
        self.last_results: list[dict] = []
        self._process: asyncio.subprocess.Process | None = None

    async def connect(self) -> None:
        await asyncio.to_thread(self._prepare)
        python = _python_executable(self.spec)
        script = Path(self.spec.script)
        csv_path = Path(self.spec.input_csv)
        model_dir = Path(self.spec.model_dir)
        self.spec.python = str(python)
        if not python.is_file():
            raise ConnectionError(f"找不到 TransLNP 的 Python：{python}")
        if not script.is_file():
            raise ConnectionError(f"找不到预测脚本：{script}")
        if not csv_path.is_file():
            raise ConnectionError(f"找不到候选文件：{csv_path}")
        if not (model_dir / "config.yaml").is_file() or not (model_dir / "model_0.pth").is_file():
            raise ConnectionError(f"模型目录不完整：{model_dir}")
        weight = _pretrained_weight(model_dir)
        if not weight.is_file():
            raise ConnectionError(f"找不到预训练权重：{weight}")
        self.candidate_count = _count_smiles(csv_path)
        self.default_top_n = min(self.spec.top_n, self.candidate_count)
        self.detail = "TransLNP"

    def _prepare(self) -> None:
        script = Path(self.spec.script)
        prepare = script.parent / "prepare.py"
        if not prepare.is_file():
            return
        completed = subprocess.run(
            [sys.executable, str(prepare)],
            cwd=str(script.parent),
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise ConnectionError(detail or "TransLNP 环境准备失败")

    async def abort(self) -> None:
        await super().abort()
        process = self._process
        if process is not None and process.returncode is None:
            process.kill()

    async def execute(self, command: str, params: dict, on_progress: Progress, abort: asyncio.Event) -> None:
        del command
        self.last_results = []
        self.bind_abort(abort)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        top_n = int(params.get("top_n") or self.default_top_n or 1)
        process = await asyncio.create_subprocess_exec(
            self.spec.python,
            self.spec.script,
            "--input",
            self.spec.input_csv,
            "--top-n",
            str(top_n),
            "--model-dir",
            self.spec.model_dir,
            "--out-dir",
            str(OUTPUT_DIR),
            cwd=str(Path(self.spec.script).parent),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
        )
        self._process = process
        stderr = bytearray()
        assert process.stdout is not None
        assert process.stderr is not None
        stdout_task: asyncio.Task | None = None
        stderr_task: asyncio.Task | None = None
        try:
            stdout_task = asyncio.create_task(_read_progress(process.stdout, on_progress))
            stderr_task = asyncio.create_task(_drain(process.stderr, stderr))
            while not stdout_task.done():
                if abort.is_set():
                    process.kill()
                    raise StepAborted()
                await asyncio.wait({stdout_task}, timeout=0.3)
            await stdout_task
            await stderr_task
            code = await process.wait()
            if abort.is_set():
                raise StepAborted()
            if code != 0:
                message = stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(message[-1200:] or f"TransLNP 退出码 {code}")
            self.last_results = _load_results(OUTPUT_DIR / "results.json")
            await on_progress(100)
        finally:
            if process.returncode is None:
                process.kill()
            pending = [task for task in (stdout_task, stderr_task) if task is not None]
            for task in pending:
                if not task.done():
                    task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            self._process = None
            self.clear_abort()


def build(spec: DeviceSpec) -> Instrument:
    if spec.driver == "sim":
        return SimInstrument(spec)
    if spec.driver == "real":
        return TransLnpScreen(spec)
    raise ValueError(f"设备 {spec.id} 的 driver 只能是 sim 或 real")


def _python_executable(spec: DeviceSpec) -> Path:
    configured = Path(spec.python)
    if configured.is_file():
        return configured
    root = Path(spec.script).resolve().parent
    for candidate in (root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return configured


def _count_smiles(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        names = {name.strip().lower(): name for name in (reader.fieldnames or [])}
        column = names.get("smiles")
        count = 0
        for row in reader:
            text = row.get(column, "") if column else ""
            if str(text).strip():
                count += 1
    if count <= 0:
        raise ConnectionError(f"候选文件里没有 SMILES：{path}")
    return count


def _pretrained_weight(model_dir: Path) -> Path:
    config = yaml.safe_load((model_dir / "config.yaml").read_text(encoding="utf-8")) or {}
    filename = "mol_pre_no_h_220816.pt" if config.get("remove_hs", True) else "mol_pre_all_h_220816.pt"
    return model_dir.parents[2] / "weights" / filename


async def _read_progress(stream: asyncio.StreamReader, on_progress: Progress) -> None:
    while True:
        line = await stream.readline()
        if not line:
            return
        text = line.decode("utf-8", errors="replace").strip()
        if not text.startswith("SCREEN "):
            continue
        try:
            payload = json.loads(text[7:])
        except json.JSONDecodeError:
            continue
        total = int(payload.get("total") or 0)
        done = int(payload.get("done") or 0)
        if total > 0 and done > 0:
            await on_progress(min(100.0, done / total * 100))


async def _drain(stream: asyncio.StreamReader, sink: bytearray) -> None:
    while True:
        chunk = await stream.read(4096)
        if not chunk:
            return
        sink.extend(chunk)
        if len(sink) > 8000:
            del sink[:-8000]


def _load_results(path: Path) -> list[dict]:
    if not path.is_file():
        raise RuntimeError("TransLNP 没有写出结果")
    payload = json.loads(path.read_text(encoding="utf-8"))
    results = []
    for item in payload.get("results", []):
        image = str(item.get("image") or "")
        results.append(
            {
                "rank": int(item["rank"]),
                "smiles": str(item["smiles"]),
                "score": float(item["score"]),
                "level": str(item.get("level") or ""),
                "target": None if item.get("target") is None else float(item["target"]),
                "image": f"/screen-images/{image}" if image else "",
            }
        )
    return results
