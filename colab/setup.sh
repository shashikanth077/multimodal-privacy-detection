#!/usr/bin/env bash
# Colab/Kaggle setup, run from the repo root by the notebooks' first cell (idempotent).
# Installs exactly the locked dependency versions on top of the runtime's preinstalled
# PyTorch/CUDA build (recorded per run by `python -m ppc.runtime info`), links persistent
# storage (Google Drive on Colab) into the repo, and runs the test suite as a smoke check.
#   bash colab/setup.sh [extras]     # default extras: data (Phase 1); use "research" from Phase 2
set -euo pipefail
EXTRAS="${1:-data}"

command -v uv >/dev/null || pip -q install "uv==0.5.11"

# Locked versions of our own dependencies, without torch (keep the runtime's CUDA build).
uv export --frozen --no-hashes --no-dev --extra "$EXTRAS" --no-emit-project \
  | grep -v -E '^(torch|torchvision|torchaudio|nvidia-)' > /tmp/ppc-requirements.txt
uv pip install --system -q -r /tmp/ppc-requirements.txt
uv pip install --system -q --no-deps -e .
uv pip install --system -q "pytest>=8.2" "httpx>=0.27"

python -m ppc.runtime link >/dev/null
python -m pytest -q -p no:cacheprovider 2>&1 | tail -1
python -m ppc.runtime info
