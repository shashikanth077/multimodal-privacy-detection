#!/usr/bin/env bash
# Publish a verified model bundle as a GitHub Release "model-<name>" (D-050). The release
# triggers the "Publish model" workflow, which checks the hashes and copies the bundle to
# Azure Blob models/<name>/. This script then points configs/serving.yaml at the model so the
# next results PR (colab/push_results.sh) switches what the API serves — after review.
# Needs GH_TOKEN (fine-grained, Contents: read & write on this repo). Never prints it.
#   GH_TOKEN=... bash colab/publish_model.sh checkpoints/bundles/<name> policy/rules.interim.yaml
set -euo pipefail
DIR="${1:?usage: publish_model.sh <bundle dir> <policy file>}"
POLICY="${2:?usage: publish_model.sh <bundle dir> <policy file>}"
: "${GH_TOKEN:?set GH_TOKEN (Colab Secrets → GH_TOKEN)}"
REPO_SLUG="$(git remote get-url origin | sed -E 's#(https://|git@)github.com[:/]##; s#\.git$##')"
API="https://api.github.com/repos/$REPO_SLUG"
AUTH=(-H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github+json")

(cd "$DIR" && sha256sum -c SHA256SUMS >/dev/null) || { echo "bundle hashes do not verify"; exit 1; }
NAME="$(python -c "import json,sys;print(json.load(open(sys.argv[1]))['name'])" "$DIR/model.json")"
TAG="model-$NAME"
SHA="$(git rev-parse HEAD)"
[ -f "$POLICY" ] || { echo "policy file $POLICY not found"; exit 1; }

if curl -fs "${AUTH[@]}" "$API/releases/tags/$TAG" >/dev/null; then
  echo "release $TAG already exists — bump the version in ppc.models.interim.NAME for a new model"; exit 1
fi
BODY="$(python - "$DIR/model.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
lines = [f"Interim model bundle **{m['name']}** — not for {m['not_for']}.", "",
         f"- data: {m['data']}", f"- head: {m['head']}", f"- calibration: {m['calibration']}",
         f"- validation macro-AP: {m['val_macro_ap']:.3f}", f"- policy: {m['policy_version']}",
         f"- trained at commit `{m['training_provenance']['git_sha'][:7]}`", "",
         "| category | val AP | threshold | val positives |", "|---|---|---|---|"]
for c, v in m["per_category"].items():
    ap = "—" if v["val_ap"] is None else f"{v['val_ap']:.3f}"
    lines.append(f"| {c} | {ap} | {v['threshold']:.2f} | {v['val_positives']} |")
print(json.dumps({"body": "\n".join(lines)}))
PY
)"
REL="$(curl -fs "${AUTH[@]}" -X POST "$API/releases" -d "$(python - "$TAG" "$SHA" "$BODY" <<'PY'
import json, sys
tag, sha, body = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])["body"]
print(json.dumps({"tag_name": tag, "target_commitish": sha, "name": tag, "body": body,
                  "prerelease": True}))
PY
)")" || { echo "could not create release $TAG (check the token's Contents permission)"; exit 1; }
UPLOAD="$(echo "$REL" | python -c "import json,sys;print(json.load(sys.stdin)['upload_url'].split('{')[0])")"
for f in encoder.onnx encoder.json head.npz model.json SHA256SUMS; do
  echo "uploading $f ($(du -h "$DIR/$f" | cut -f1))"
  curl -fs "${AUTH[@]}" -H "Content-Type: application/octet-stream" \
    --data-binary @"$DIR/$f" "$UPLOAD?name=$f" >/dev/null
done

python - "$NAME" "$POLICY" <<'PY'
import sys, pathlib, re
p = pathlib.Path("configs/serving.yaml")
s = p.read_text()
s = re.sub(r"(?m)^model: .*$", f"model: {sys.argv[1]}", s)
s = re.sub(r"(?m)^policy: .*$", f"policy: {sys.argv[2]}", s)
p.write_text(s)
PY
echo "released $TAG → the 'Publish model' workflow copies it to Azure Blob."
echo "configs/serving.yaml now serves $NAME; run colab/push_results.sh and merge the PR to deploy."
