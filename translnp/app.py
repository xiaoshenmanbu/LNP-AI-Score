"""Gradio demo: SMILES in, TransLNP transfection efficiency out.

Run from the repository root:

    pip install gradio
    python app.py
"""

from __future__ import annotations

import html
import os
import queue
import threading
from pathlib import Path

import gradio as gr
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
WEIGHTS = ROOT / "weights"

MODEL_OPTIONS = {
    "Random + LDS（随机划分，标签分布平滑）": [
        ROOT / "random_LDS",
        ROOT / "dataset" / "Random" / "LDS",
    ],
    "Scaffold + FDS（骨架划分，特征分布平滑）": [
        ROOT / "dataset" / "Scaffold" / "FDS",
        ROOT / "scaffold_FDS",
    ],
}

_PREDICTORS: dict[str, object] = {}
_PREDICT_LOCK = threading.Lock()
_RUNNING = threading.Event()
_RUNNING.set()
_JOB_LOCK = threading.Lock()
_JOB_ID = 0
_JOB_SESSION = None
_CANCEL_JOB = None


class _Stopped(Exception):
    """当前页面已关闭，预测线程应在下一个检查点退出。"""


def pause_run():
    _RUNNING.clear()


def resume_run():
    _RUNNING.set()


def _request_cancel(job_id):
    global _CANCEL_JOB
    with _JOB_LOCK:
        if job_id is None or _CANCEL_JOB == job_id:
            return
        _CANCEL_JOB = job_id
    _RUNNING.set()
    print("预测已因页面关闭而中断", flush=True)


def cancel_session_hash(session):
    if not session:
        return
    with _JOB_LOCK:
        job_id = _JOB_ID if session == _JOB_SESSION else None
    _request_cancel(job_id)


def cancel_session(request: gr.Request):
    cancel_session_hash(getattr(request, "session_hash", None))


def bind_session(request: gr.Request):
    return getattr(request, "session_hash", "") or ""


def _reference_labels() -> pd.Series:
    frames = []
    for path in (
        ROOT / "dataset" / "Random" / "train.csv",
        ROOT / "dataset" / "Random" / "test.csv",
    ):
        if path.is_file():
            frames.append(pd.read_csv(path))
    if not frames:
        return pd.Series(dtype=float)
    data = pd.concat(frames, ignore_index=True)
    return pd.to_numeric(data["TARGET"], errors="coerce").dropna()


REFERENCE = _reference_labels()


def _reference_stats() -> dict[str, float]:
    if REFERENCE.empty:
        return {}
    return {
        "n": float(len(REFERENCE)),
        "min": float(REFERENCE.min()),
        "q25": float(REFERENCE.quantile(0.25)),
        "median": float(REFERENCE.median()),
        "q75": float(REFERENCE.quantile(0.75)),
        "max": float(REFERENCE.max()),
    }


STATS = _reference_stats()


def _level(value: float) -> str:
    if not STATS:
        return "无参考分布"
    if value < STATS["q25"]:
        return "偏低"
    if value < STATS["median"]:
        return "中等偏低"
    if value < STATS["q75"]:
        return "中等偏高"
    return "偏高"


def _example_choices() -> list[tuple[str, str]]:
    path = ROOT / "dataset" / "Random" / "test.csv"
    if not path.is_file():
        return []
    data = pd.read_csv(path)
    data["TARGET"] = pd.to_numeric(data["TARGET"], errors="coerce")
    data = data.dropna(subset=["TARGET", "SMILES"]).sort_values("TARGET")
    if data.empty:
        return []
    picks = [
        ("测试集低值", data.iloc[0]),
        ("测试集中位", data.iloc[(data["TARGET"] - data["TARGET"].median()).abs().argmin()]),
        ("测试集高值", data.iloc[-1]),
    ]
    choices = []
    seen = set()
    for name, row in picks:
        smiles = str(row["SMILES"])
        if smiles in seen:
            continue
        seen.add(smiles)
        choices.append((f"{name}（实验 TARGET {float(row['TARGET']):.2f}）", smiles))
    return choices


EXAMPLES = _example_choices()
EXAMPLE_MAP = dict(EXAMPLES)


def fill_example(name: str):
    if name in EXAMPLE_MAP:
        return EXAMPLE_MAP[name]
    return gr.skip()


def _upload_path(csv_file) -> str | None:
    if csv_file is None:
        return None
    if isinstance(csv_file, str):
        return csv_file
    if isinstance(csv_file, dict):
        return csv_file.get("path") or csv_file.get("name")
    path = getattr(csv_file, "name", None)
    return str(path) if path else None


def _split_smiles(text: str) -> list[str]:
    lines = []
    for raw in (text or "").replace(",", "\n").splitlines():
        smiles = raw.strip()
        if smiles:
            lines.append(smiles)
    return lines


def _smiles_from_csv(path: str) -> list[str]:
    data = pd.read_csv(path)
    columns = {str(column).strip().lower(): column for column in data.columns}
    if "smiles" in columns:
        series = data[columns["smiles"]]
    elif data.shape[1] == 1:
        series = data.iloc[:, 0]
    else:
        raise ValueError("CSV 需要有 SMILES 列，或只包含一列 SMILES。")
    smiles = []
    for value in series.tolist():
        text = "" if pd.isna(value) else str(value).strip()
        if text:
            smiles.append(text)
    return smiles


def _canonicalize(smiles_list: list[str]) -> list[str]:
    from rdkit import Chem
    from rdkit import RDLogger

    RDLogger.DisableLog("rdApp.*")
    canonical = []
    invalid = []
    for index, smiles in enumerate(smiles_list, start=1):
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            invalid.append(f"第 {index} 条：{smiles}")
            continue
        canonical.append(Chem.MolToSmiles(mol, isomericSmiles=True))
    if invalid:
        preview = "\n".join(invalid[:8])
        extra = "" if len(invalid) <= 8 else f"\n……另有 {len(invalid) - 8} 条"
        raise ValueError(f"以下 SMILES 无法解析：\n{preview}{extra}")
    return canonical


def _find_checkpoint(candidates: list[Path]) -> Path | None:
    for root in candidates:
        if (root / "config.yaml").is_file() and (root / "model_0.pth").is_file():
            return root
        if not root.is_dir():
            continue
        for dirpath, _, filenames in os.walk(root):
            if "config.yaml" in filenames and "model_0.pth" in filenames:
                return Path(dirpath)
    return None


def _pretrained_weight(model_dir: Path) -> Path:
    import yaml

    config = yaml.safe_load((model_dir / "config.yaml").read_text(encoding="utf-8")) or {}
    remove_hs = config.get("remove_hs", True)
    filename = "mol_pre_no_h_220816.pt" if remove_hs else "mol_pre_all_h_220816.pt"
    return WEIGHTS / filename


def _model_dir() -> Path:
    override = os.environ.get("TRANSLNP_MODEL", "").strip()
    candidates = [Path(override)] if override else MODEL_OPTIONS[
        "Scaffold + FDS（骨架划分，特征分布平滑）"
    ]
    model_dir = _find_checkpoint(candidates)
    if model_dir is None:
        raise gr.Error("模型权重还没有放到可加载目录。")
    pretrained = _pretrained_weight(model_dir)
    if not pretrained.is_file():
        raise gr.Error("预训练权重还没有放到 weights 目录。")
    return model_dir


def _load_predictor(model_dir: Path):
    key = str(model_dir)
    predictor = _PREDICTORS.get(key)
    if predictor is None:
        from predict import MolPredict

        predictor = MolPredict(load_model=key, visual=False)
        _PREDICTORS[key] = predictor
    return predictor


def _result_html(
    rows: list[dict],
    total: int,
    finished: bool = False,
    paused: bool = False,
    current: dict | None = None,
) -> str:
    ordered = (
        sorted(rows, key=lambda row: row["预测转染效率"], reverse=True)
        if finished or paused
        else rows
    )
    if finished:
        status = "共 {} 条，已按转染效率从高到低排序。".format(len(rows))
    elif paused:
        status = "已暂停。已完成 {} / {}，已按转染效率从高到低排序。".format(len(rows), total)
    elif current:
        status = "正在预测第 {} / {} 条。".format(current["index"], total)
    elif rows:
        status = "已完成 {} / {}。".format(len(rows), total)
    else:
        status = "正在预测，共 {} 条。".format(total)
    progress = ""
    if current and not finished and not paused:
        steps = max(int(current["steps"]), 1)
        step = min(int(current["step"]), steps)
        record_pct = int(round(100 * step / steps))
        overall = len(rows) + step / steps
        progress = (
            "<div style='margin:8px 0 12px'>"
            "<div style='margin-bottom:6px;word-break:break-all'>{}</div>"
            "<progress value='{}' max='{}' style='width:100%;height:18px'></progress>"
            "<div style='margin:4px 0 10px'>{}%</div>"
            "<div style='margin-bottom:6px'>总进度 {} / {}</div>"
            "<progress value='{}' max='{}' style='width:100%;height:14px'></progress>"
            "</div>"
        ).format(
            html.escape(str(current["smiles"])),
            step,
            steps,
            record_pct,
            len(rows),
            total,
            overall,
            total,
        )
    body = "".join(
        "<tr><td style='border-bottom:1px solid #e5e7eb;padding:8px;word-break:break-all'>"
        "<button type='button' data-smiles='{}' "
        "style='background:none;border:none;padding:0;color:#1d4ed8;cursor:pointer;"
        "text-align:left;word-break:break-all;font:inherit;text-decoration:underline'>{}</button></td>"
        "<td style='border-bottom:1px solid #e5e7eb;padding:8px'>{}</td>"
        "<td style='border-bottom:1px solid #e5e7eb;padding:8px'>{}</td></tr>".format(
            html.escape(str(row["SMILES"]), quote=True),
            html.escape(str(row["SMILES"])),
            row["预测转染效率"],
            html.escape(str(row["参考水平"])),
        )
        for row in ordered
    )
    if not body:
        body = "<tr><td colspan='3'>等待第一条结果</td></tr>"
    return (
        "<div>"
        "<p style='margin:4px 0 8px'>{}</p>{}"
        "<div style='max-height:360px;overflow:auto;border:1px solid #e5e7eb;border-radius:8px'>"
        "<table style='width:100%;border-collapse:collapse'>"
        "<thead><tr>"
        "<th style='border-bottom:1px solid #e5e7eb;padding:8px;text-align:left'>SMILES</th>"
        "<th style='border-bottom:1px solid #e5e7eb;padding:8px;text-align:left'>预测转染效率</th>"
        "<th style='border-bottom:1px solid #e5e7eb;padding:8px;text-align:left'>参考水平</th>"
        "</tr></thead><tbody>{}</tbody></table></div></div>"
    ).format(html.escape(status), progress, body)


def predict(smiles_text: str, csv_file, request: gr.Request):
    global _JOB_ID, _JOB_SESSION
    text_list = _split_smiles(smiles_text)
    csv_path = _upload_path(csv_file)
    if csv_path:
        smiles_list = _smiles_from_csv(csv_path)
        seen = set(smiles_list)
        for smiles in text_list:
            if smiles not in seen:
                smiles_list.append(smiles)
                seen.add(smiles)
    else:
        smiles_list = text_list
    if not smiles_list:
        raise gr.Error("请输入 SMILES。")
    original_smiles = list(smiles_list)
    try:
        smiles_list = _canonicalize(smiles_list)
    except ValueError as exc:
        raise gr.Error(str(exc)) from exc

    session = getattr(request, "session_hash", None)
    with _JOB_LOCK:
        _JOB_ID += 1
        my_id = _JOB_ID
        _JOB_SESSION = session
    _RUNNING.set()

    def cancelled():
        return _CANCEL_JOB == my_id

    model_dir = _model_dir()
    total = len(original_smiles)
    rows = []
    try:
        try:
            predictor = _load_predictor(model_dir)
            for index, (original, canonical) in enumerate(zip(original_smiles, smiles_list), start=1):
                if cancelled():
                    return
                events = queue.Queue()

                def _run(canonical=canonical, events=events):
                    def _report(step, steps):
                        if cancelled():
                            raise _Stopped()
                        events.put(("progress", step, steps))
                        if not _RUNNING.is_set():
                            events.put(("paused",))
                            while not _RUNNING.wait(timeout=0.5):
                                if cancelled():
                                    raise _Stopped()
                            if cancelled():
                                raise _Stopped()
                        if cancelled():
                            raise _Stopped()

                    try:
                        with _PREDICT_LOCK:
                            if cancelled():
                                events.put(("cancelled",))
                                return
                            result = predictor.predict([canonical], progress=_report)
                        events.put(("done", result))
                    except _Stopped:
                        events.put(("cancelled",))
                    except Exception as exc:
                        events.put(("error", exc))

                threading.Thread(target=_run, daemon=True).start()
                while True:
                    try:
                        kind, *payload = events.get(timeout=0.5)
                    except queue.Empty:
                        if cancelled():
                            return
                        continue
                    if kind == "progress":
                        step, steps = payload
                        yield _result_html(
                            rows,
                            total,
                            current={
                                "index": index,
                                "smiles": original,
                                "step": step,
                                "steps": steps,
                            },
                        )
                    elif kind == "paused":
                        yield _result_html(rows, total, paused=True)
                    elif kind == "cancelled":
                        return
                    elif kind == "error":
                        raise payload[0]
                    else:
                        raw_pred = payload[0]
                        break
                scores = np.asarray(raw_pred, dtype=float).reshape(-1)
                if len(scores) != 1:
                    raise gr.Error("预测条数与输入不一致。")
                score = float(scores[0])
                rows.append(
                    {
                        "SMILES": original,
                        "预测转染效率": round(score, 6),
                        "参考水平": _level(score),
                    }
                )
                yield _result_html(rows, total)
                if cancelled():
                    return
                if not _RUNNING.is_set():
                    yield _result_html(rows, total, paused=True)
                    while not _RUNNING.wait(timeout=0.5):
                        if cancelled():
                            return
                    if cancelled():
                        return
        except GeneratorExit:
            _request_cancel(my_id)
            raise
    except gr.Error:
        raise
    except Exception as exc:
        raise gr.Error(f"预测失败：{exc}") from exc
    finally:
        with _JOB_LOCK:
            if _JOB_ID == my_id and _JOB_SESSION == session:
                _JOB_SESSION = None

    yield _result_html(rows, total, finished=True)


def draw_structure(smiles: str):
    text = (smiles or "").strip()
    if not text:
        return None
    from rdkit import Chem
    from rdkit import RDLogger
    from rdkit.Chem import Draw

    RDLogger.DisableLog("rdApp.*")
    molecule = Chem.MolFromSmiles(text)
    if molecule is None:
        raise gr.Error("无法生成结构式。")
    return Draw.MolToImage(molecule, size=(480, 320))


_CLICK_JS = """
() => {
  if (window.__translmpSmilesClick) return;
  window.__translmpSmilesClick = true;
  const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
  document.addEventListener("click", (event) => {
    const node = event.target.closest("[data-smiles]");
    if (!node) return;
    const box = document.querySelector("#picked textarea");
    if (!box) return;
    setter.call(box, node.getAttribute("data-smiles") || "");
    box.dispatchEvent(new Event("input", { bubbles: true }));
  });
  window.addEventListener("pagehide", () => {
    const box = document.querySelector("#session-hash textarea, #session-hash input");
    const hash = box && box.value;
    if (!hash) return;
    const url = "/cancel-run?session_hash=" + encodeURIComponent(hash);
    try { navigator.sendBeacon(url); } catch (e) {}
  });
}
"""


def build_demo() -> gr.Blocks:
    with gr.Blocks(
        title="转染效率预测",
        js=_CLICK_JS,
        css="""
        footer { display: none !important; }
        #smiles textarea {
            min-height: 64px !important;
            height: 64px !important;
            max-height: 64px !important;
        }
        #csv {
            flex: 0 0 240px !important;
            max-width: 240px !important;
            min-width: 240px !important;
        }
        #csv label { display: none !important; }
        #csv .wrap {
            min-height: 74px !important;
            height: 74px !important;
            font-size: 0 !important;
            line-height: 0 !important;
            padding: 8px 12px !important;
            display: flex !important;
            flex-direction: row !important;
            align-items: center !important;
            justify-content: center !important;
            gap: 8px !important;
        }
        #csv .wrap::after {
            content: "点击或拖入 CSV";
            font-size: 15px !important;
            line-height: 1.2 !important;
            white-space: nowrap !important;
        }
        #csv .or { display: none !important; }
        #csv .icon-wrap {
            width: 22px !important;
            height: 22px !important;
            margin: 0 !important;
            flex: 0 0 22px !important;
        }
        #csv .file-preview,
        #csv .file-preview-holder {
            font-size: 14px !important;
            line-height: 1.4 !important;
            max-height: 72px !important;
            overflow: auto !important;
        }
        """,
    ) as demo:
        gr.Markdown("# 转染效率预测")
        smiles_box = gr.Textbox(
            label="SMILES",
            lines=2,
            max_lines=2,
            elem_id="smiles",
            placeholder="每行一条 SMILES。也可以上传 CSV。",
        )
        with gr.Row():
            example_box = gr.Dropdown(
                choices=[name for name, _ in EXAMPLES],
                label="填入测试集示例",
                scale=1,
            )
            csv_box = gr.File(
                show_label=False,
                file_types=[".csv"],
                elem_id="csv",
                scale=0,
                min_width=240,
            )
        with gr.Row():
            run_button = gr.Button("预测", variant="primary", scale=2)
            pause_button = gr.Button("暂停", scale=1)
            resume_button = gr.Button("继续", scale=1)
        gr.Markdown("预测结果（点击 SMILES 查看结构式）")
        table_box = gr.HTML(value="", elem_id="results")
        picked = gr.Textbox(elem_id="picked", visible=False)
        session_box = gr.Textbox(elem_id="session-hash", visible=False)
        structure_box = gr.Image(label="化学结构式", type="pil", interactive=False, height=320)
        example_box.change(fill_example, inputs=example_box, outputs=smiles_box)
        run_button.click(
            predict,
            inputs=[smiles_box, csv_box],
            outputs=table_box,
        )
        pause_button.click(pause_run, queue=False)
        resume_button.click(resume_run, queue=False)
        demo.load(bind_session, outputs=session_box, queue=False, show_progress="hidden")
        demo.unload(cancel_session)
        for dependency in demo.fns.values():
            if any(len(target) > 1 and target[1] == "unload" for target in dependency.targets):
                dependency.queue = False
        picked.change(
            draw_structure,
            inputs=picked,
            outputs=structure_box,
            show_progress="hidden",
        )
    return demo


def _install_cancel_route():
    from gradio.routes import App as GradioApp

    original = GradioApp.create_app

    def create_app(blocks, app_kwargs=None, auth_dependency=None):
        app = original(
            blocks, app_kwargs=app_kwargs, auth_dependency=auth_dependency
        )

        @app.api_route("/cancel-run", methods=["GET", "POST"])
        def cancel_run(session_hash: str = ""):
            cancel_session_hash(session_hash)
            return {"ok": True}

        return app

    GradioApp.create_app = staticmethod(create_app)


if __name__ == "__main__":
    os.chdir(ROOT)
    _install_cancel_route()
    build_demo().launch(
        server_name="0.0.0.0",
        server_port=7860,
        show_error=True,
        show_api=False,
    )
