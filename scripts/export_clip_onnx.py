"""Export the CLIP ViT-B/32 image tower to ONNX for training features and serving (D-049, D-050).

Runs on Colab (needs the `gpu` extra: torch, open_clip, onnx; CPU is enough):
  python scripts/export_clip_onnx.py --out data/features/encoder-clip-vit-b-32

Writes encoder.onnx (fp32, dynamic batch) and encoder.json (arch, pretrained tag, image size,
mean/std). Self-check: for a few generated images, the ONNX encoder fed by OUR preprocessing
(ppc.serving.preprocess) must match open_clip's own encode_image(preprocess(img)) with cosine
similarity >= 0.995, or the export fails. That check is what guarantees the API sees the same
model as training.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

ARCH, PRETRAINED = "ViT-B-32", "laion2b_s34b_b79k"


def test_images(n: int = 6) -> list[bytes]:
    from PIL import Image

    rng = np.random.default_rng(0)
    out = []
    for i in range(n):
        w, h = (320 + 37 * i, 240 + 53 * i)
        arr = (rng.random((h, w, 3)) * 255).astype(np.uint8)
        arr[: h // 2, : w // 3] = [200, 30 + 20 * i, 40]  # some structure, not only noise
        buf = io.BytesIO()
        Image.fromarray(arr).save(buf, format="PNG")
        out.append(buf.getvalue())
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="data/features/encoder-clip-vit-b-32")
    a = ap.parse_args()
    import open_clip
    import torch
    from PIL import Image

    from ppc.serving.detector import Encoder
    from ppc.serving.preprocess import CLIP_MEAN, CLIP_STD

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model, _, preprocess = open_clip.create_model_and_transforms(ARCH, pretrained=PRETRAINED)
    visual = model.visual.eval()
    size = visual.image_size[0] if isinstance(visual.image_size, tuple) else visual.image_size
    with torch.no_grad():
        torch.onnx.export(
            visual,
            torch.randn(1, 3, size, size),
            str(out / "encoder.onnx"),
            input_names=["pixel_values"],
            output_names=["embedding"],
            dynamic_axes={"pixel_values": {0: "batch"}, "embedding": {0: "batch"}},
            opset_version=17,
            dynamo=False,  # torch>=2.5 defaults to the dynamo exporter (needs onnxscript)
        )
    spec = {
        "arch": ARCH,
        "pretrained": PRETRAINED,
        "image_size": int(size),
        "mean": list(CLIP_MEAN),
        "std": list(CLIP_STD),
        "embedding": "image tower output",
        "torch": torch.__version__,
        "open_clip": open_clip.__version__,
    }
    (out / "encoder.json").write_text(json.dumps(spec, indent=2) + "\n")

    enc = Encoder(out / "encoder.onnx", spec)
    imgs = test_images()
    ours = enc.embed(imgs)
    with torch.no_grad():
        ref = (
            model.encode_image(
                torch.stack([preprocess(Image.open(io.BytesIO(b)).convert("RGB")) for b in imgs])
            )
            .float()
            .numpy()
        )
    ref /= np.linalg.norm(ref, axis=1, keepdims=True)
    cos = (ours * ref).sum(axis=1)
    print(
        json.dumps(
            {
                "encoder": str(out / "encoder.onnx"),
                "cosine_min": float(cos.min()),
                "cosine_mean": float(cos.mean()),
            },
            indent=2,
        )
    )
    if cos.min() < 0.995:
        raise SystemExit(
            f"export check failed: cosine {cos.min():.4f} < 0.995 (preprocessing mismatch?)"
        )


if __name__ == "__main__":
    main()
