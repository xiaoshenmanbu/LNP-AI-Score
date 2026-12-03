"""把运行所需的虚拟环境和权重放在本目录。

别人克隆仓库后这里还没有 .venv 和大约 2GB 的权重。
这些文件不能放进 Git：单个模型超过 GitHub 的 100MB 限制，虚拟环境也跟本机绑定。
缺什么就在这里补齐，不使用仓库以外的 TransLNP 目录。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEIGHT_URL = "https://github.com/wklix/LNPs/releases/download/v1.0/mol_pre_no_h_220816.pt"
FDS_URL = "https://github.com/wklix/LNPs/releases/download/v1.0/FDS.zip"
PACKAGES = [
    "torch==2.15.0",
    "numpy==1.26.0",
    "pandas==2.1.0",
    "scipy==1.11.2",
    "rdkit==2022.9.3",
    "scikit-learn",
    "pyyaml",
    "joblib",
    "tqdm",
    "addict==2.4.0",
]


def main() -> None:
    ensure_weights()
    ensure_venv()


def ensure_weights() -> None:
    weight = ROOT / "weights" / "mol_pre_no_h_220816.pt"
    if not weight.is_file():
        _download(WEIGHT_URL, weight)
    model = ROOT / "dataset" / "Scaffold" / "FDS" / "model_0.pth"
    if not model.is_file():
        archive = ROOT / "dataset" / "Scaffold" / "FDS.zip"
        _download(FDS_URL, archive)
        _extract_models(archive, model.parent)
        archive.unlink(missing_ok=True)
    if not model.is_file():
        raise SystemExit(f"模型权重没有放到 {model.parent}")


def ensure_venv() -> None:
    python = _venv_python()
    if python.is_file():
        return
    subprocess.check_call([sys.executable, "-m", "venv", str(ROOT / ".venv")])
    subprocess.check_call([str(python), "-m", "pip", "install", "--upgrade", "pip"])
    subprocess.check_call([str(python), "-m", "pip", "install", *PACKAGES])
    subprocess.check_call(
        [
            str(python),
            "-c",
            "import torch, pandas, numpy, rdkit, yaml, addict, sklearn, joblib, scipy, tqdm",
        ]
    )


def _venv_python() -> Path:
    if os.name == "nt":
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_suffix(dest.suffix + ".part")
    print(f"下载 {url}", flush=True)
    urllib.request.urlretrieve(url, temporary)
    temporary.replace(dest)


def _extract_models(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as package:
        names = [name for name in package.namelist() if name.endswith(".pth") and not name.endswith("/")]
        if not names:
            raise SystemExit("FDS.zip 里没有模型文件")
        for name in names:
            target = dest / Path(name).name
            if target.exists():
                continue
            with package.open(name) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


if __name__ == "__main__":
    main()
