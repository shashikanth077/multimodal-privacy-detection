"""Image detector served by the API (interim M1, D-049): ONNX encoder → L2-normalised
embedding → per-category logistic head → Platt-calibrated probability.

`embed` is also what training uses (ppc.models.interim), so scores served in Azure equal the
scores the thresholds were chosen on.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from ppc.serving import bundle
from ppc.serving.preprocess import preprocess


class Encoder:
    def __init__(self, onnx_path: Path, spec: dict):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(onnx_path), opts, providers=["CPUExecutionProvider"]
        )
        self.input = self.session.get_inputs()[0].name
        self.spec = spec

    def embed(self, images: Sequence[bytes], batch: int = 32) -> np.ndarray:
        out = []
        size = int(self.spec.get("image_size", 224))
        mean, std = tuple(self.spec["mean"]), tuple(self.spec["std"])
        for i in range(0, len(images), batch):
            x = np.stack([preprocess(b, size, mean, std) for b in images[i : i + batch]])
            e = self.session.run(None, {self.input: x})[0].astype(np.float32)
            out.append(e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-12))
        return np.concatenate(out) if out else np.zeros((0, 0), np.float32)


class ImageDetector:
    """Loaded from a verified bundle folder."""

    def __init__(self, folder: Path):
        self.meta = bundle.verify(folder)
        self.name: str = self.meta["name"]
        self.categories: list[str] = self.meta["categories"]
        self.variants: list[str] = self.meta.get("variants", ["M1"])
        self.encoder = Encoder(
            folder / "encoder.onnx", json.loads((folder / "encoder.json").read_text())
        )
        head = np.load(folder / "head.npz")
        self.W, self.b = head["W"], head["b"]
        self.cal_a, self.cal_b = head["cal_a"], head["cal_b"]
        if self.W.shape[0] != len(self.categories):
            raise bundle.BundleError("head size does not match the category list")

    def scores_from_embeddings(self, e: np.ndarray) -> np.ndarray:
        z = e @ self.W.T + self.b
        return 1.0 / (1.0 + np.exp(-(self.cal_a * z + self.cal_b)))

    def predict(self, image: bytes) -> dict[str, float]:
        p = self.scores_from_embeddings(self.encoder.embed([image]))[0]
        return {c: float(round(v, 4)) for c, v in zip(self.categories, p, strict=True)}
