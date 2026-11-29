"""Where the code runs (local / Colab / Kaggle), where large files live, and run metadata.

The same commands run on a laptop, in CI and on a Colab/Kaggle GPU. Only *storage* differs:
large, git-ignored artefacts (raw datasets, image cache, features, checkpoints, MLflow runs)
live in a persistent storage root and are symlinked into the repository, so every script
uses the same relative paths everywhere.

    storage root:  local  → $PPC_STORAGE or <repo>/../ppc-storage
                   colab  → /content/drive/MyDrive/ppc      (Google Drive, survives sessions)
                   kaggle → /kaggle/working/ppc

Run:
  uv run python -m ppc.runtime info     # environment, GPU, commit → JSON (attach to runs)
  uv run python -m ppc.runtime link     # create storage dirs and symlinks into the repo
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# repo-relative path → storage subfolder. All of these are git-ignored.
LINKS: dict[str, str] = {
    "data/raw": "raw",  # downloaded dataset releases (FineViP CSVs, PRISM files)
    "data/images": "images",  # image cache keyed by SHA-256
    "data/features": "features",  # cached encoder embeddings (Phase 2)
    "checkpoints": "checkpoints",  # model weights during training (Phase 2)
    "mlruns": "mlruns",  # MLflow tracking (local file store)
}


def detect() -> str:
    if "google.colab" in sys.modules or os.environ.get("COLAB_RELEASE_TAG"):
        return "colab"
    if os.environ.get("KAGGLE_KERNEL_RUN_TYPE"):
        return "kaggle"
    return "local"


def storage_root(env: str | None = None) -> Path:
    if os.environ.get("PPC_STORAGE"):
        return Path(os.environ["PPC_STORAGE"])
    env = env or detect()
    if env == "colab":
        return Path("/content/drive/MyDrive/ppc")
    if env == "kaggle":
        return Path("/kaggle/working/ppc")
    return REPO.parent / "ppc-storage"


def link_storage(repo: Path = REPO, root: Path | None = None) -> dict[str, str]:
    """Create storage folders and symlink them into the repo (idempotent).

    An existing real folder in the repo is never deleted: if it holds files, linking stops
    with an error so nothing is lost; an empty one is replaced by the link.
    """
    root = root or storage_root()
    done: dict[str, str] = {}
    for rel, sub in LINKS.items():
        target = root / sub
        target.mkdir(parents=True, exist_ok=True)
        link = repo / rel
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink():
            if link.resolve() == target.resolve():
                done[rel] = str(target)
                continue
            link.unlink()
        elif link.exists():
            if any(link.iterdir()):
                raise RuntimeError(f"{link} is a non-empty folder; move its files to {target}")
            link.rmdir()
        link.symlink_to(target, target_is_directory=True)
        done[rel] = str(target)
    return done


def _run(cmd: list[str], cwd: Path = REPO) -> str | None:
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def gpu_info() -> dict:
    info: dict = {"cuda_available": False}
    try:
        import torch  # optional until Phase 2

        info["torch"] = torch.__version__
        info["cuda_available"] = bool(torch.cuda.is_available())
        if info["cuda_available"]:
            info["cuda"] = torch.version.cuda
            info["gpu"] = torch.cuda.get_device_name(0)
            info["cudnn"] = torch.backends.cudnn.version()
    except ImportError:
        info["torch"] = None
    if "gpu" not in info and shutil.which("nvidia-smi"):
        name = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
        if name:
            info["gpu"] = name.splitlines()[0]
    return info


def metadata() -> dict:
    """Facts every results file should carry (CLAUDE.md rule 6)."""
    sha = _run(["git", "rev-parse", "HEAD"])
    dirty = _run(["git", "status", "--porcelain", "--untracked-files=no"])
    return {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": detect(),
        "git_sha": sha,
        "git_dirty": bool(dirty) if dirty is not None else None,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "storage_root": str(storage_root()),
        **gpu_info(),
    }


def provenance() -> dict:
    """Short provenance block for every generated results file."""
    m = metadata()
    return {k: m[k] for k in ("timestamp_utc", "environment", "git_sha", "git_dirty")}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["info", "link"])
    a = ap.parse_args(argv)
    out = metadata() if a.cmd == "info" else link_storage()
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
