#!/usr/bin/env bash
# Commit generated results and manifests from a Colab/Kaggle session to a NEW branch and push
# it, so results reach master only through a pull request with CI (never a direct push).
# Needs a fine-grained GitHub token with "Contents: read and write" on this repository only,
# passed in GH_TOKEN (Colab: Secrets panel). The token is never printed or stored in .git.
#   GH_TOKEN=... bash colab/push_results.sh "P1: FineViP link audit"
set -euo pipefail
MSG="${1:?usage: push_results.sh \"<what these results are>\"}"
: "${GH_TOKEN:?set GH_TOKEN (Colab Secrets → GH_TOKEN)}"
REPO_SLUG="$(git remote get-url origin | sed -E 's#(https://|git@)github.com[:/]##; s#\.git$##')"
BRANCH="colab/results-$(date -u +%Y%m%d-%H%M)"
SHA="$(git rev-parse --short HEAD)"

# Fetch state (what is on this session's cache) is session-local: never commit it. A committed
# fetch manifest makes "finevip.images" look done on a fresh runtime while the images are absent.
git add -- results data/manifests configs/data/prism.yaml configs/serving.yaml \
  'policy/rules.interim*.yaml' 2>/dev/null || true
git reset -q -- data/manifests/*_fetched.parquet data/manifests/*_fetched.parquet.sha256 \
  results/p1/finevip_images.json results/p1/benign_fetch.json results/interim/benign_fetch.json 2>/dev/null || true
if git diff --cached --quiet; then echo "nothing new to push"; exit 0; fi
# Guard: only small text/parquet files, never images or weights.
if git diff --cached --name-only | grep -E -i '\.(jpe?g|png|webp|gif|pt|pth|onnx|safetensors|ckpt|npz|npy|pkl|joblib|h5)$'; then
  echo "refusing: images or weights are staged"; exit 1
fi
git -c user.name="${GIT_NAME:-ppc-colab}" -c user.email="${GIT_EMAIL:-ppc-colab@users.noreply.github.com}" \
  commit -q -m "results: $MSG" -m "Generated on $(python -m ppc.runtime info | python -c 'import json,sys;d=json.load(sys.stdin);print(d["environment"], d.get("gpu") or "cpu")') from $SHA."
git checkout -q -b "$BRANCH"
git push -q "https://x-access-token:${GH_TOKEN}@github.com/${REPO_SLUG}.git" "HEAD:refs/heads/${BRANCH}" 2>&1 \
  | sed "s/${GH_TOKEN}/***/g"
echo "pushed ${BRANCH} — open a pull request: https://github.com/${REPO_SLUG}/compare/${BRANCH}?expand=1"
