"""CLIP image preprocessing in Pillow + NumPy (no PyTorch), shared by training and serving.

Resize the shorter side to `size` (bicubic), centre-crop to size x size, scale to [0, 1],
normalise per channel, return float32 CHW. Matches open_clip's ViT-B-32 transform; the
Colab export checks the agreement numerically (scripts/export_clip_onnx.py).
Works on bytes in memory: nothing is written to disk.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

CLIP_MEAN = (0.48145466, 0.4578275, 0.40821073)
CLIP_STD = (0.26862954, 0.26130258, 0.27577711)


def preprocess(data: bytes, size: int = 224, mean=CLIP_MEAN, std=CLIP_STD) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        w, h = im.size
        scale = size / min(w, h)
        im = im.resize(
            (max(size, round(w * scale)), max(size, round(h * scale))), Image.Resampling.BICUBIC
        )
        w, h = im.size
        left, top = (w - size) // 2, (h - size) // 2
        im = im.crop((left, top, left + size, top + size))
        x = np.asarray(im, dtype=np.float32) / 255.0
    x = (x - np.asarray(mean, dtype=np.float32)) / np.asarray(std, dtype=np.float32)
    return np.ascontiguousarray(x.transpose(2, 0, 1), dtype=np.float32)
