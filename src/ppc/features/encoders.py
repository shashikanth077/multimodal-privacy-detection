"""Encoder registry. Real encoders load lazily (PyTorch, open_clip, transformers are only
installed on the GPU runtime, extra `gpu`); `dummy-*` encoders are deterministic NumPy
stand-ins so the whole extraction → pilot path is testable on any CPU and in CI.

Every encoder returns float32, L2-normalised rows. Model ids and pretrained tags are pinned
here, so the cache key (encoder name) identifies the exact weights (D-030, D-031).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

PREPROCESSING_VERSION = 1  # bump when image/text preprocessing changes → new cache key


@dataclass
class Encoder:
    name: str
    modality: str  # image | text
    dim: int
    spec: dict[str, str] = field(default_factory=dict)
    _model: Any = None

    def encode(self, items: Sequence[Path | str], batch_size: int = 64) -> np.ndarray:
        rows = [
            self._encode_batch(items[i : i + batch_size]) for i in range(0, len(items), batch_size)
        ]
        out = np.concatenate(rows) if rows else np.zeros((0, self.dim), dtype=np.float32)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return (out / np.where(norms == 0, 1, norms)).astype(np.float32)

    # ---------------------------------------------------------------- backends
    def _encode_batch(self, batch: Sequence[Path | str]) -> np.ndarray:
        kind = self.spec["backend"]
        if kind == "dummy":
            return np.stack([_dummy_vector(x, self.dim, self.modality) for x in batch])
        if kind == "open_clip":
            return self._open_clip(batch)
        if kind == "hf_mean":
            return self._hf_mean(batch)
        if kind == "sbert":
            return self._sbert(batch)
        if kind == "hf_image_pool":
            return self._hf_image_pool(batch)
        raise ValueError(f"unknown backend {kind}")

    def _device(self) -> str:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"

    def _open_clip(self, batch: Sequence[Path | str]) -> np.ndarray:
        import open_clip
        import torch
        from PIL import Image

        if self._model is None:
            model, _, preprocess = open_clip.create_model_and_transforms(
                self.spec["arch"], pretrained=self.spec["pretrained"]
            )
            tok = open_clip.get_tokenizer(self.spec["arch"])
            self._model = (model.eval().to(self._device()), preprocess, tok)
        model, preprocess, tok = self._model
        with torch.no_grad():
            if self.modality == "image":
                x = torch.stack([preprocess(Image.open(p).convert("RGB")) for p in batch])
                f = model.encode_image(x.to(self._device()))
            else:
                f = model.encode_text(tok([str(t) for t in batch]).to(self._device()))
        return f.float().cpu().numpy()

    def _hf_mean(self, batch: Sequence[Path | str]) -> np.ndarray:
        import torch
        from transformers import AutoModel, AutoTokenizer

        if self._model is None:
            tok = AutoTokenizer.from_pretrained(
                self.spec["model"], revision=self.spec.get("revision")
            )
            model = AutoModel.from_pretrained(
                self.spec["model"], revision=self.spec.get("revision")
            )
            self._model = (model.eval().to(self._device()), tok)
        model, tok = self._model
        enc = tok(
            [str(t) for t in batch],
            padding=True,
            truncation=True,
            max_length=128,
            return_tensors="pt",
        ).to(self._device())
        with torch.no_grad():
            h = model(**enc).last_hidden_state
        mask = enc["attention_mask"].unsqueeze(-1).float()
        return ((h * mask).sum(1) / mask.sum(1)).float().cpu().numpy()

    def _hf_image_pool(self, batch: Sequence[Path | str]) -> np.ndarray:
        """ImageNet CNN baseline (e.g. ResNet-50): the model's pooled output (D-094f)."""
        import torch
        from PIL import Image
        from transformers import AutoImageProcessor, AutoModel

        if self._model is None:
            proc = AutoImageProcessor.from_pretrained(
                self.spec["model"], revision=self.spec.get("revision")
            )
            model = AutoModel.from_pretrained(
                self.spec["model"], revision=self.spec.get("revision")
            )
            self._model = (model.eval().to(self._device()), proc)
        model, proc = self._model
        imgs = [Image.open(p).convert("RGB") for p in batch]
        x = proc(images=imgs, return_tensors="pt").to(self._device())
        with torch.no_grad():
            pooled = model(**x).pooler_output
        return pooled.reshape(pooled.shape[0], -1).float().cpu().numpy()

    def _sbert(self, batch: Sequence[Path | str]) -> np.ndarray:
        from sentence_transformers import SentenceTransformer

        if self._model is None:
            self._model = SentenceTransformer(self.spec["model"], device=self._device())
        return self._model.encode([str(t) for t in batch], convert_to_numpy=True)


def _dummy_vector(x: Path | str, dim: int, modality: str) -> np.ndarray:
    data = Path(x).read_bytes() if modality == "image" else str(x).encode()
    seed = int.from_bytes(hashlib.sha256(data).digest()[:8], "little")
    return np.random.default_rng(seed).standard_normal(dim).astype(np.float32)


REGISTRY: dict[str, dict] = {
    # image encoders for the pilot (ViT-B size, thesis plan)
    "clip-vit-b-32": {
        "modality": "image",
        "dim": 512,
        "backend": "open_clip",
        "arch": "ViT-B-32",
        "pretrained": "laion2b_s34b_b79k",
    },
    "siglip-vit-b-16": {
        "modality": "image",
        "dim": 768,
        "backend": "open_clip",
        "arch": "ViT-B-16-SigLIP",
        "pretrained": "webli",
    },
    # baseline row for the pilot, not a candidate (D-094f)
    "resnet-50": {
        "modality": "image",
        "dim": 2048,
        "backend": "hf_image_pool",
        "model": "microsoft/resnet-50",
    },
    # text encoders (pilot waits for annotated PRISM captions, D-036)
    "deberta-v3-base": {
        "modality": "text",
        "dim": 768,
        "backend": "hf_mean",
        "model": "microsoft/deberta-v3-base",
    },
    "sbert-mpnet": {
        "modality": "text",
        "dim": 768,
        "backend": "sbert",
        "model": "sentence-transformers/all-mpnet-base-v2",
    },
    # baseline row for the text pilot, not a candidate (D-094f)
    "roberta-base": {
        "modality": "text",
        "dim": 768,
        "backend": "hf_mean",
        "model": "FacebookAI/roberta-base",
    },
    # CLIP text tower for the joint-embedding reference model
    "clip-vit-b-32-text": {
        "modality": "text",
        "dim": 512,
        "backend": "open_clip",
        "arch": "ViT-B-32",
        "pretrained": "laion2b_s34b_b79k",
    },
    # deterministic CPU stand-ins for tests and smoke runs
    "dummy-image": {"modality": "image", "dim": 16, "backend": "dummy"},
    "dummy-text": {"modality": "text", "dim": 16, "backend": "dummy"},
}


def load(name: str) -> Encoder:
    if name not in REGISTRY:
        raise KeyError(f"unknown encoder {name!r}; known: {sorted(REGISTRY)}")
    spec = dict(REGISTRY[name])
    return Encoder(name=name, modality=spec.pop("modality"), dim=spec.pop("dim"), spec=spec)
