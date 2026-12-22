"""Generate the Colab notebooks in colab/ from one spec, so their setup stays identical.

Notebooks are thin: every real step is a repository command (pipeline stage or module),
so results do not depend on where they ran. Edit THIS file, then run:

  uv run python scripts/build_notebooks.py          # write colab/*.ipynb
  uv run python scripts/build_notebooks.py --check  # fail if notebooks are out of date (CI)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "colab"
SLUG = "shashikanth077/multimodal-privacy-detection"


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(True)}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.strip("\n").splitlines(True),
    }


def badge(name: str) -> str:
    url = f"https://colab.research.google.com/github/{SLUG}/blob/master/colab/{name}"
    return f"[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)]({url})"


def bootstrap(extras: str, need_gpu: bool) -> list[dict]:
    gpu_check = (
        "assert torch_ok, 'Runtime → Change runtime type → T4 GPU, then rerun this cell'"
        if need_gpu
        else "print('GPU not required for this notebook' if not torch_ok else '')"
    )
    return [
        md(
            """
## 1 · Set up the session (run every time a runtime starts)
Colab VMs are wiped after a disconnect. These cells mount Google Drive (persistent
storage), clone the repository at `REF`, install the **locked** dependency versions and
link Drive folders into the repo. Re-running them is safe.

One-time: add `GH_TOKEN` (fine-grained token, *Contents: read & write* on this repo only)
and, for PRISM, `HF_TOKEN` in the 🔑 **Secrets** panel and enable notebook access.
"""
        ),
        code(
            f"""
import shutil, subprocess
torch_ok = shutil.which("nvidia-smi") is not None and (
    subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0
)
gpu_info = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout
print(gpu_info if torch_ok else "no GPU")
{gpu_check}
"""
        ),
        code(
            """
from google.colab import drive
drive.mount("/content/drive")
"""
        ),
        code(
            f"""
import os, pathlib, subprocess
from google.colab import userdata
REPO = "{SLUG}"
REF = "master"          # branch, tag (e.g. splits-v1) or commit to run
EXTRAS = "{extras}"     # data (Phase 1) · research (Phase 2+)
DIR = pathlib.Path("/content/multimodal-privacy-detection")


def secret(name):
    try:
        return userdata.get(name)
    except Exception:
        return ""
token = secret("GH_TOKEN")
os.environ["GH_TOKEN"] = token
os.environ["HF_TOKEN"] = secret("HF_TOKEN")
os.environ["PPC_STORAGE"] = "/content/drive/MyDrive/ppc"

def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    if r.returncode:  # never print the token
        raise RuntimeError((r.stderr or r.stdout).replace(token, "***") if token else r.stderr)
    return r.stdout

url = f"https://x-access-token:{{token}}@github.com/{{REPO}}.git" if token else f"https://github.com/{{REPO}}.git"
if not (DIR / ".git").exists():
    git("clone", "-q", url, str(DIR))
    git("-C", str(DIR), "remote", "set-url", "origin", f"https://github.com/{{REPO}}.git")
git("-C", str(DIR), "fetch", "-q", "--tags", url)  # the test-split guard reads tags
git("-C", str(DIR), "fetch", "-q", url, REF)
git("-C", str(DIR), "checkout", "-q", "FETCH_HEAD")
os.chdir(DIR)
print("running", git("log", "-1", "--format=%h %s"))
"""
        ),
        code(
            """
!bash colab/setup.sh $EXTRAS
"""
        ),
    ]


def push_cells(msg: str) -> list[dict]:
    return [
        md(
            """
## Save results back to GitHub
Commits `results/`, `data/manifests/` and `configs/data/prism.yaml` to a **new branch**
`colab/results-<time>` and pushes it. Open the printed link to create a pull request; CI
checks it before it reaches `master`. Images and weights are refused by the script.
Large artefacts (images, features, checkpoints, MLflow) stay on Drive in `MyDrive/ppc/`.
"""
        ),
        code(f'!bash colab/push_results.sh "{msg}"'),
    ]


NOTEBOOKS: dict[str, list[dict]] = {
    "00_setup_check.ipynb": [
        md(
            f"""
# 00 · Setup check — Privacy Post-Check on Colab
{badge("00_setup_check.ipynb")}

Run this once on a new Google account or after changing dependencies. It proves the Colab
environment runs the same code as your laptop and CI: the full test suite must pass.
Docs: `docs/colab.html` in the repository.
"""
        ),
        *bootstrap("data", need_gpu=False),
        md("## 2 · What is where"),
        code(
            """
!python -m ppc.runtime info
!ls -la data/ | grep -- '->'
!python scripts/run_pipeline.py --list
"""
        ),
    ],
    "01_phase1_data.ipynb": [
        md(
            f"""
# 01 · Phase 1 — data and labels: FineViP, PRISM, audit, annotation, splits
{badge("01_phase1_data.ipynb")}

CPU is enough (choose a GPU runtime only if you continue with Phase 2 afterwards). Every
step is a stage of `configs/pipeline.yaml`; finished stages are skipped, so after a
disconnect just run all cells again. Raw files and the image cache live on Drive.
"""
        ),
        *bootstrap("data", need_gpu=False),
        md(
            """
## 2 · FineViP: download, manifest, label inventory, link audit, image cache
`finevip.images` downloads ~17k images to `MyDrive/ppc/images` — the longest step. It is
resumable: rerun the cell if the session ends.
"""
        ),
        code(
            "!python scripts/run_pipeline.py --stages"
            " finevip.download finevip.build finevip.inventory"
        ),
        code("!python scripts/run_pipeline.py --stages finevip.links"),
        code("!python scripts/run_pipeline.py --stages finevip.images"),
        md(
            """
## 3 · PRISM: download and inspect, then fill the config
After `prism.inspect`, read the structure below, open `configs/data/prism.yaml` in the
Colab file browser (left), fill in `layout` and the `fields`, save, then run the build.
"""
        ),
        code("!python scripts/run_pipeline.py --stages prism.download prism.inspect"),
        code(
            """
import json
print(json.dumps(json.load(open("results/p1/prism_inspect.json")), indent=1)[:6000])
"""
        ),
        code("!python scripts/run_pipeline.py --stages prism.build"),
        md(
            """
## 4 · Five-category taxonomy, mapping check and dataset audit (D-096)
`labels.check` proves every source label has a mapping row (map or exclude, with a reason).
`data.audit` counts the five target categories per open split (the test split is never
counted) and finds near-duplicate images with the image cache — rerun with `--force` after
`finevip.images` so the duplicates check sees the images.
"""
        ),
        code("!python scripts/run_pipeline.py --stages labels.check data.audit --force"),
        code(
            """
import json
a = json.load(open("results/p1/audit.json"))["datasets"]["finevip"]
for split, b in a["target_category_counts"].items():
    print(split, b["items"], "images | positives:", b["positives"])
    print("   no target:", b["items_without_any_target"])
"""
        ),
        md(
            """
## 5 · Annotation sheets: full sheet, 40-post pilot, action sheet, scenario plan
Writes blank sheets (schema `post-labels-v2`, D-097) into `data/annotations/`. They are
already committed; `--force` only after the PRISM manifest changed.
"""
        ),
        code(
            "!python scripts/run_pipeline.py --stages annotate.sheet annotate.pilot"
            " actions.sheet scenarios.plan"
        ),
        md(
            """
## 5b · Practice set before the pilot (D-118)
Fourteen invented posts with an answer key, to train both annotators on the guide. The
images are synthetic cards rendered here (never committed). Each annotator labels
`data/annotations/practice/practice_blank.csv` in the tool (image folder:
`data/raw/practice/images`), exports `practice_a.csv` / `practice_b.csv`, and
`practice.score` compares it with the key: 80% correct is needed before the pilot.
"""
        ),
        code("!python scripts/run_pipeline.py --stages practice.build practice.images"),
        md(
            """
## 6 · Human step — annotate offline, then come back
Labelling is done by people, never in this notebook (no model labels the posts):
1. Download `tools/annotator.html` and the sheet (first the practice sheet, then
   `data/annotations/pilot/pilot_a_blank.csv` for annotator A, `pilot_b_blank.csv` for B) and
   open the tool in a browser, offline.
2. Follow `docs/annotation-guide.md`; export the CSV.
3. Commit it as `data/annotations/practice/practice_a.csv`, then `pilot/pilot_a.csv` /
   `pilot_b.csv` (later `a.csv`, `retest_a.csv`, `b.csv`, `adjudication.csv`, and the reason
   codes in `conflicts.csv`) on a branch, set `REF` in step 1 to that branch and rerun the notebook.
Stages that wait for a file people write are shown as *waiting (human step)* below.
"""
        ),
        md(
            """
## 7 · Agreement, reference labels, validation and final splits
Runs whatever is ready, in order: practice scores, pilot agreement (kappa, Krippendorff's alpha,
positive/negative agreement, PABAK, AC1, conflicts), the prevalence and power check (projected
positives per split, fewer than 20 val positives flagged, D-020), annotator statistics, sample
for annotator B, the drift retest, full agreement, adjudicated reference, reason codes,
validation (ids, pairing, leakage, unresolved conflicts), `splits.finalize` and the data card.
Finished stages are skipped.
"""
        ),
        code("!python scripts/run_pipeline.py --phase 1"),
        code(
            """
import json, pathlib
for name in (
    "practice_a", "practice_b", "pilot_agreement", "power", "quality_a", "drift",
    "agreement", "conflict_reasons", "validation", "splits_report",
):
    p = pathlib.Path(f"results/p1/{name}.json")
    print("==", p, "" if p.exists() else "(not there yet)")
    if p.exists():
        print(p.read_text()[:1500])
"""
        ),
        md("## 8 · Summary of generated results"),
        code(
            """
import json, pathlib
for p in sorted(pathlib.Path("results/p1").glob("*.json")):
    print("==", p)
    print(p.read_text()[:800])
card = pathlib.Path("results/p1/data_card.md")  # D-118, generated after splits.finalize
print("==", card, "" if card.exists() else "(not there yet)")
if card.exists():
    print(card.read_text())
"""
        ),
        *push_cells("P1 data loading (Colab)"),
    ],
    "02_phase2_detectors.ipynb": [
        md(
            f"""
# 02 · Phase 2 — four detectors on GPU (M1 image, M2 text, M3 late, M4 early)
{badge("02_phase2_detectors.ipynb")}

**Needs a GPU runtime** (T4 is enough for ViT-B / DeBERTa-base). Stages become active as
their modules are built in Phase 2; until then they are listed as *planned*.
Checkpoints and features are written to Drive, so a disconnect loses at most one epoch.
Colab limits: free sessions end after ~12 h or ~90 min idle — keep the tab active, and
prefer Kaggle (≈30 GPU h/week) for long multi-seed runs (D-005).
"""
        ),
        *bootstrap("data,gpu", need_gpu=True),
        md(
            """
## 2 · Image-encoder pilot (runs in parallel to Phase 1, D-036)
Needs `data/manifests/finevip_fetched.parquet` and the image cache on Drive (notebook 01,
stage `finevip.images`). Extracts CLIP and SigLIP features for FineViP train + val, then
trains one linear probe per category and encoder and compares them on validation.
"""
        ),
        code("!python scripts/run_pipeline.py --stages features.finevip pilot.encoders"),
        code(
            """
import json
p = json.load(open("results/p2/pilot.json"))
for name, e in p["encoders"].items():
    ap, f1 = round(e["val_macro_ap"], 3), round(e["val_macro_f1"], 3)
    print(name, "val macro-AP", ap, "macro-F1", f1)
print("ranking:", p["ranking_by_val_macro_ap"])
"""
        ),
        md("## 3 · All Phase 2 stages (later stages wait for splits-v1)"),
        code("!python scripts/run_pipeline.py --phase 2"),
        md(
            """
## 3 · Check reproducibility facts
Every results JSON must carry config, seed, commit and GPU (`/experiment-run` rules).
"""
        ),
        code("!python -m ppc.runtime info"),
        *push_cells("P2 detector runs (Colab)"),
    ],
    "03_interim_model.ipynb": [
        md(
            f"""
# 03 · Interim model → Azure, end to end (real predictions, no thesis data needed)
{badge("03_interim_model.ipynb")}

Trains the **interim M1 image model** on FineViP's official split and puts it live in the
Azure demo: Colab → GitHub Release → "Publish model" workflow → Azure Blob → API → web app.
Image only, FineViP's 11 categories, provisional tiers — labelled *interim* in the app and
**not a thesis result** (D-049). Needs a **T4 GPU** runtime (Runtime → Change runtime type; ~1-2 h).

What happens: FineViP images → ONNX image encoder (self-checked) → embeddings with the
*same* code the API runs → step 0: how often v0.1 warns on harmless photos → harmless
negatives from an external dataset → v0.2 heads + share-weighted calibration + capped
thresholds on validation (D-084) → generated policy → bundle → the API's own loader
reproduces the training scores → release.
"""
        ),
        *bootstrap("data,gpu", need_gpu=True),
        md(
            """
## 2 · FineViP images (skip what is already done — stages resume)
`finevip.images` downloads ~17k images to `MyDrive/ppc/images`. Rerun the cell after a
disconnect; the index resumes.
"""
        ),
        code(
            "!python scripts/run_pipeline.py --stages finevip.download finevip.build finevip.images"
        ),
        md(
            """
## 3 · Image encoder and FineViP train + val embeddings
The encoder is the verified one of the served release `model-interim-m1-clip-b32-v0.1`
(SHA-256 checked, D-088), so v0.1 and v0.2 see identical features. Re-exporting
(`interim.encoder`) is only for a new encoder; its self-check failed on Kaggle's newer torch.
"""
        ),
        code("!python scripts/run_pipeline.py --stages interim.encoder_release interim.features"),
        md(
            """
## 4 · Step 0 — how often does the served v0.1 warn on harmless photos?
Retrains v0.1 from `configs/interim/v0.1.yaml` (same data, same solver → the served model) and
runs every FineViP validation image labelled *Public* through the real policy engine (D-084).
"""
        ),
        code("!python scripts/run_pipeline.py --stages interim.baseline --force"),
        code(
            """
import json
h = json.load(open("results/interim/v0.1/harmless.json"))
print("v0.1 harmless validation images:", h["benign_items"], "| warned:", h["any_warning_rate"])
for c, r in sorted(h["per_category_fire_rate"].items(), key=lambda kv: -kv[1]):
    print(f"  {c:26s} fires on {r:.1%} of harmless images")
"""
        ),
        md(
            """
## 5 · Harmless images from PrivacyAlert (extra negatives, D-084, D-087)
PrivacyAlert (Zenodo 6406870) labels Flickr photos *public* / *private* and ships links, not
images. Use it under the Zenodo record's licence. Step a downloads and inspects the release.
**`configs/data/privacyalert.yaml`** is already filled from that inspect output (labels and
links are in separate files, joined on the photo id in each URL; the release's test files are
never opened); step a only shows the files again so a changed release is noticed. Many old
Flickr links are dead: the v0.2 run needs **≥ 500 harmless validation images** that actually
download (D-086), and `interim.train` refuses to run with fewer.
"""
        ),
        code("!python scripts/run_pipeline.py --stages privacyalert.download privacyalert.inspect"),
        code(
            """
import json
r = json.load(open("results/interim/privacyalert_inspect.json"))
print("files:", r["files"])
for name, t in r["tables"].items():
    print(); print(name, t.get("rows"), "rows")
    for col, c in t.get("columns", {}).items():
        print(f"  {col:20s} distinct {c['distinct']:6d}  values {c['values'] or c['example']}")
"""
        ),
        md("**b** · build the list (the config is committed) and fetch the images:"),
        code("!python scripts/run_pipeline.py --stages privacyalert.csv"),
        # --force: the previous run's committed outputs must not make these stages skip
        code("!python scripts/run_pipeline.py --stages benign.build benign.images --force"),
        md(
            """
## 6 · Train v0.2: harmless negatives, share-weighted calibration, capped thresholds
FineViP embeddings are reused from step 3; only the harmless images are embedded.
"""
        ),
        code(
            "!python scripts/run_pipeline.py --stages interim.features_v02 interim.train "
            "interim.bundle interim.verify --force"
        ),
        code(
            """
import json
m = json.load(open("results/interim/metrics.json"))
v = json.load(open("results/interim/verify.json"))
old = json.load(open("results/interim/v0.1/harmless.json"))
new = json.load(open("results/interim/harmless.json"))
print("FineViP validation macro-AP:", round(m["val_macro_ap"], 3), "| serve-path parity:", v["ok"])
print("harmless validation images warned: v0.1", old["any_warning_rate"],
      "→ v0.2", new["any_warning_rate"], "| private images warned: v0.1",
      old["private_warned_rate"], "→ v0.2", new["private_warned_rate"])
for c, x in m["per_category"].items():
    ap = "—" if x["val_ap"] is None else round(x["val_ap"], 3)
    print(f"{c:26s} AP {ap!s:6} threshold {x['threshold']:.2f} "
          f"harmless {x['harmless_warning_rate']:.1%} val+ {x['val_positives']}")
"""
        ),
        md(
            """
## 6b · Compare caps and harmless shares on the same images (D-089)
v0.1 is re-scored on v0.2's validation set, and v0.3 (5% cap instead of 2%) is trained on
the same features, as are v0.4 (5% cap, 0.25 harmless share) and v0.5 (5% cap, no share
weighting), so every model is measured on the same harmless and private images.
"""
        ),
        code(
            "!python scripts/run_pipeline.py --stages interim.audit_v01 interim.train_v03 "
            "interim.train_v04 interim.train_v05 interim.bundle_v04 interim.verify_v04 --force"
        ),
        code(
            """
import json
runs = {
    "v0.1": json.load(open("results/interim/v0.1/harmless_audit_v02set.json")),
    "v0.2": json.load(open("results/interim/harmless.json")),
    "v0.3": json.load(open("results/interim/v0.3/harmless.json")),
    "v0.4": json.load(open("results/interim/v0.4/harmless.json")),
    "v0.5": json.load(open("results/interim/v0.5/harmless.json")),
}
for k, r in runs.items():
    print(k, "harmless", r["benign_items"], "warned", r["any_warning_rate"],
          "| private warned", r["private_warned_rate"])
ms = {"v0.2": json.load(open("results/interim/metrics.json"))["per_category"]}
for k in ("v0.3", "v0.4", "v0.5"):
    ms[k] = json.load(open(f"results/interim/{k}/metrics.json"))["per_category"]
f1 = runs["v0.1"]["per_category_fire_rate"]
for c in ms["v0.2"]:
    rec = " ".join(f"{k} {m[c]['recall_at_threshold']:.3f}" for k, m in ms.items())
    harm = " ".join(f"{k} {m[c]['harmless_warning_rate']:.1%}" for k, m in ms.items())
    print(f"{c:26s} recall {rec} | harmless v0.1 {f1[c]:.1%} {harm}")
"""
        ),
        md(
            """
## 7 · Publish to Azure
Publishes **v0.4** (D-090: 5% cap, 0.25 harmless share), bundled and verified in step 6b.
Creates the GitHub Release `model-<name>` (needs `GH_TOKEN` with *Contents: read & write*).
The **Publish model** workflow then copies the verified bundle to Azure Blob. This also
points `configs/serving.yaml` at the model; the PR below switches what the API serves.
"""
        ),
        code("!python scripts/run_pipeline.py --stages interim.publish --force"),
        *push_cells("interim model results + serving config"),
        md(
            """
## 8 · Go live
1. GitHub → Actions: check **Publish model** is green (bundle in Blob).
2. Open the PR printed above and merge it → **Deploy to Azure** serves the model; its smoke
   test fails if the API does not answer with `mock: false` and this model.
3. Open the staging web app: the footer names the interim model; M2-M4 stay disabled until
   the thesis labels exist (Phase 1).
"""
        ),
    ],
    "99_end_to_end.ipynb": [
        md(
            f"""
# 99 · End to end — every stage of the thesis pipeline
{badge("99_end_to_end.ipynb")}

Runs `configs/pipeline.yaml` from the data download to the thesis tables. Finished stages
are skipped; stages of later phases show as *planned* until built. The final test-set
evaluation refuses to run unless tag `policy-v1.0` exists (CLAUDE.md rule 1).
Stages that need people (annotation, adjudication, scenario review) show as *waiting (human
step)*: do them offline (notebook 01, step 6), commit the CSVs, set `REF` and rerun.
After the freeze, `features.test` → `models.predict.test` → `evaluation.test` run once.
Use a GPU runtime.
"""
        ),
        *bootstrap("data,gpu", need_gpu=True),
        md("## 2 · Plan, then run"),
        code("!python scripts/run_pipeline.py --all --dry-run"),
        code("!python scripts/run_pipeline.py --all"),
        *push_cells("end-to-end run (Colab)"),
    ],
}


KAGGLE_NOTE = (
    "**Kaggle:** File → Import notebook → GitHub → `kaggle/` in this repository. Turn on "
    "*Internet* (Settings). `/kaggle/working` is kept only as the run's output: for long work "
    "use *Save Version → Save & Run All* and push results before the session ends."
)


def kaggle_version(cells: list[dict]) -> list[dict]:
    """Kaggle variant of a Colab notebook: same commands, Kaggle secrets and storage.

    Colab-only pieces are replaced: Drive mount (dropped, Kaggle has no Drive), Colab
    secrets (Kaggle Secrets client) and /content paths (/kaggle/working). Everything else
    is the same pipeline, so results match Colab runs (D-005, D-024).
    """
    out = []
    for cell in cells:
        src = "".join(cell["source"])
        if "from google.colab import drive" in src:
            continue
        src = src.replace(
            "from google.colab import userdata",
            "from kaggle_secrets import UserSecretsClient\nuserdata = UserSecretsClient()",
        )
        src = src.replace("userdata.get(name)", "userdata.get_secret(name)")
        src = src.replace('"/content/drive/MyDrive/ppc"', '"/kaggle/working/ppc"')
        src = src.replace(
            '"/content/multimodal-privacy-detection"',
            '"/kaggle/working/multimodal-privacy-detection"',
        )
        src = src.replace("Google Drive (persistent storage)", "Kaggle working storage")
        src = src.replace("Colab VMs are wiped", "Kaggle sessions end")
        src = re.sub(r"\[!\[Open in Colab\]\([^)]*\)\]\([^)]*\)", KAGGLE_NOTE, src)
        src = src.replace(
            "Runtime → Change runtime type → T4 GPU", "Settings → Accelerator → GPU T4"
        )
        src = src.replace("🔑 **Secrets** panel", "Add-ons → **Secrets** panel")
        out.append({**cell, "source": src.splitlines(True)})
    return out


KAGGLE_NOTEBOOKS: dict[str, list[dict]] = {
    name: kaggle_version(cells) for name, cells in NOTEBOOKS.items()
}


def notebook(cells: list[dict]) -> dict:
    return {
        "cells": cells,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"provenance": [], "gpuType": "T4"},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


def render() -> dict[str, str]:
    files = {
        f"colab/{name}": json.dumps(notebook(cells), indent=1, ensure_ascii=False) + "\n"
        for name, cells in NOTEBOOKS.items()
    }
    files.update(
        {
            f"kaggle/{name}": json.dumps(notebook(cells), indent=1, ensure_ascii=False) + "\n"
            for name, cells in KAGGLE_NOTEBOOKS.items()
        }
    )
    return files


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    stale = []
    for name, text in render().items():
        path = REPO / name
        if a.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(REPO)}")
    if stale:
        print(f"out of date: {stale} — run scripts/build_notebooks.py", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
