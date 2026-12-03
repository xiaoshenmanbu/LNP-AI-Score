"""用 TransLNP 给一批 SMILES 打分，保留预测转染效率最高的前 N 条。

控制平台在第 1 步启动时调用本脚本，不需要另开 Gradio。
标准输出只打进度，一行一个 JSON，以 SCREEN 开头。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def emit(payload: dict) -> None:
    print("SCREEN " + json.dumps(payload, ensure_ascii=False), flush=True)


def reference_levels() -> dict[str, float]:
    frames = []
    for path in (ROOT / "dataset" / "Random" / "train.csv", ROOT / "dataset" / "Random" / "test.csv"):
        if path.is_file():
            frames.append(pd.read_csv(path))
    if not frames:
        return {}
    data = pd.concat(frames, ignore_index=True)
    series = pd.to_numeric(data["TARGET"], errors="coerce").dropna()
    if series.empty:
        return {}
    return {
        "q25": float(series.quantile(0.25)),
        "median": float(series.median()),
        "q75": float(series.quantile(0.75)),
    }


def level_of(score: float, stats: dict[str, float]) -> str:
    if not stats:
        return ""
    if score < stats["q25"]:
        return "偏低"
    if score < stats["median"]:
        return "中等偏低"
    if score < stats["q75"]:
        return "中等偏高"
    return "偏高"


def read_candidates(path: Path) -> list[dict]:
    data = pd.read_csv(path)
    columns = {str(column).strip().lower(): column for column in data.columns}
    if "smiles" not in columns:
        raise SystemExit("候选文件需要有 SMILES 列")
    smiles_column = columns["smiles"]
    target_column = columns.get("target")
    rows = []
    for raw in data.to_dict(orient="records"):
        smiles = "" if pd.isna(raw[smiles_column]) else str(raw[smiles_column]).strip()
        if not smiles:
            continue
        target = None
        if target_column is not None and not pd.isna(raw[target_column]):
            target = float(raw[target_column])
        rows.append({"smiles": smiles, "target": target})
    if not rows:
        raise SystemExit("候选文件里没有 SMILES")
    return rows


def canonicalize(smiles: str) -> str:
    from rdkit import Chem
    from rdkit import RDLogger

    RDLogger.DisableLog("rdApp.*")
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise SystemExit(f"无法解析 SMILES：{smiles}")
    return Chem.MolToSmiles(molecule, isomericSmiles=True)


def draw(smiles: str, path: Path) -> None:
    from rdkit import Chem
    from rdkit import RDLogger
    from rdkit.Chem import Draw

    RDLogger.DisableLog("rdApp.*")
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise SystemExit(f"无法绘制结构式：{smiles}")
    image = Draw.MolToImage(molecule, size=(360, 220))
    image.save(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--top-n", required=True, type=int)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    candidates = read_candidates(Path(args.input))
    total = len(candidates)
    top_n = min(max(args.top_n, 1), total)
    model_dir = Path(args.model_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()

    from predict import MolPredict

    predictor = MolPredict(load_model=str(model_dir), visual=False)
    stats = reference_levels()
    scored = []
    for index, row in enumerate(candidates, start=1):
        canonical = canonicalize(row["smiles"])
        raw = predictor.predict([canonical])
        score = float(np.asarray(raw, dtype=float).reshape(-1)[0])
        scored.append({**row, "score": score, "level": level_of(score, stats)})
        emit({"event": "progress", "done": index, "total": total})

    scored.sort(key=lambda item: item["score"], reverse=True)
    chosen = scored[:top_n]
    results = []
    for rank, item in enumerate(chosen, start=1):
        filename = f"rank-{rank}.png"
        draw(item["smiles"], out_dir / filename)
        results.append(
            {
                "rank": rank,
                "smiles": item["smiles"],
                "score": round(item["score"], 4),
                "level": item["level"],
                "target": None if item["target"] is None else round(item["target"], 4),
                "image": filename,
            }
        )
    payload = {"top_n": top_n, "total": total, "results": results}
    (out_dir / "results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    emit({"event": "done", "count": len(results), "total": total})


if __name__ == "__main__":
    main()
