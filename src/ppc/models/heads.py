"""Multi-label classification head on frozen features (M1, M2, M4), in plain NumPy.

One sigmoid output per target category. Hidden size 0 is a linear (logistic) head; a
hidden size > 0 adds one ReLU layer. The same code trains every detector, so M1, M2 and M4
differ only in their input features (rule 2).

- Inputs are standardised with the TRAIN mean and std (stored with the head).
- Rare categories: weighted BCE with pos_weight = min(neg/pos, cap) from train counts (D-032).
- L2 weight decay, Adam, mini-batches in a seeded order.
- Early stopping on the validation loss WITHOUT class weights; the best epoch's weights are
  kept. Validation is used for stopping and selection only, never for gradients.

NumPy keeps the head testable in CI (no torch) and exactly reproducible on CPU. Fine-tuning
the encoders (D-034) is a separate GPU step.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class HeadConfig:
    hidden: int = 0
    lr: float = 1e-3
    weight_decay: float = 1e-4
    epochs: int = 200
    batch_size: int = 256
    patience: int = 10
    pos_weight_cap: float = 10.0


def sigmoid(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.tanh(0.5 * z))  # numerically stable


def bce(y: np.ndarray, z: np.ndarray, pos_weight: np.ndarray | None = None) -> float:
    """Mean binary cross-entropy on logits; optional per-category positive weight."""
    log_p = -np.logaddexp(0.0, -z)
    log_q = -np.logaddexp(0.0, z)
    pw = 1.0 if pos_weight is None else pos_weight
    return float(-(pw * y * log_p + (1 - y) * log_q).mean())


def pos_weights(y: np.ndarray, cap: float) -> np.ndarray:
    pos = y.sum(axis=0).astype(float)
    neg = len(y) - pos
    w = np.where(pos > 0, neg / np.maximum(pos, 1.0), 1.0)
    return np.clip(w, 1.0, cap)


class Head:
    def __init__(self, cfg: HeadConfig, d_in: int, k: int, seed: int):
        self.cfg, self.seed = cfg, seed
        init_ss, order_ss = np.random.SeedSequence(seed).spawn(2)  # independent streams
        self._order_ss = order_ss
        rng = np.random.default_rng(init_ss)
        self.params: dict[str, np.ndarray] = {}
        if cfg.hidden > 0:
            self.params["W1"] = rng.normal(0, np.sqrt(2.0 / d_in), (d_in, cfg.hidden))
            self.params["b1"] = np.zeros(cfg.hidden)
            self.params["W2"] = rng.normal(0, np.sqrt(1.0 / cfg.hidden), (cfg.hidden, k))
        else:
            self.params["W2"] = rng.normal(0, np.sqrt(1.0 / d_in), (d_in, k)) * 0.1
        self.params["b2"] = np.zeros(k)
        self.mean = np.zeros(d_in)
        self.std = np.ones(d_in)
        self.pos_weight = np.ones(k)
        self.history: list[dict] = []
        self.best_epoch = 0

    # ------------------------------------------------------------------ forward / backward
    def _forward(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray | None]:
        p = self.params
        if "W1" in p:
            h = np.maximum(x @ p["W1"] + p["b1"], 0.0)
            return h @ p["W2"] + p["b2"], h
        return x @ p["W2"] + p["b2"], None

    def _grads(self, x: np.ndarray, y: np.ndarray) -> dict[str, np.ndarray]:
        z, h = self._forward(x)
        s = sigmoid(z)
        pw = self.pos_weight
        dz = (s * (pw * y + 1 - y) - pw * y) / z.size  # d mean-weighted-BCE / dz
        p, g = self.params, {}
        inp = h if h is not None else x
        g["W2"] = inp.T @ dz + self.cfg.weight_decay * p["W2"]
        g["b2"] = dz.sum(axis=0)
        if h is not None:
            dh = (dz @ p["W2"].T) * (h > 0)
            g["W1"] = x.T @ dh + self.cfg.weight_decay * p["W1"]
            g["b1"] = dh.sum(axis=0)
        return g

    def _scale(self, x: np.ndarray) -> np.ndarray:
        return (x - self.mean) / self.std

    # ------------------------------------------------------------------ API
    def fit(self, x: np.ndarray, y: np.ndarray, x_val: np.ndarray, y_val: np.ndarray) -> Head:
        cfg = self.cfg
        self.mean = x.mean(axis=0)
        self.std = x.std(axis=0) + 1e-6
        self.pos_weight = pos_weights(y, cfg.pos_weight_cap)
        xs, xv = self._scale(x), self._scale(x_val)
        y, y_val = y.astype(float), y_val.astype(float)
        rng = np.random.default_rng(self._order_ss)
        m = {k: np.zeros_like(v) for k, v in self.params.items()}
        v = {k: np.zeros_like(v) for k, v in self.params.items()}
        b1, b2, eps, t = 0.9, 0.999, 1e-8, 0
        best, best_params, wait = np.inf, None, 0
        for epoch in range(1, cfg.epochs + 1):
            order = rng.permutation(len(xs))
            for i in range(0, len(order), cfg.batch_size):
                idx = order[i : i + cfg.batch_size]
                g = self._grads(xs[idx], y[idx])
                t += 1
                for k in self.params:
                    m[k] = b1 * m[k] + (1 - b1) * g[k]
                    v[k] = b2 * v[k] + (1 - b2) * g[k] ** 2
                    mh, vh = m[k] / (1 - b1**t), v[k] / (1 - b2**t)
                    self.params[k] -= cfg.lr * mh / (np.sqrt(vh) + eps)
            tr = bce(y, self._forward(xs)[0], self.pos_weight)
            va = bce(y_val, self._forward(xv)[0])
            self.history.append({"epoch": epoch, "train_loss": tr, "val_loss": va})
            if va < best - 1e-6:
                best, wait, self.best_epoch = va, 0, epoch
                best_params = {k: p.copy() for k, p in self.params.items()}
            else:
                wait += 1
                if wait >= cfg.patience:
                    break
        if best_params is not None:
            self.params = best_params
        return self

    def logits(self, x: np.ndarray) -> np.ndarray:
        return self._forward(self._scale(x))[0]

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            path,
            mean=self.mean,
            std=self.std,
            pos_weight=self.pos_weight,
            seed=np.array(self.seed),
            best_epoch=np.array(self.best_epoch),
            cfg=np.array(list(asdict(self.cfg).items()), dtype=object),
            **{f"p_{k}": v for k, v in self.params.items()},
        )
        return path

    @classmethod
    def load(cls, path: str | Path) -> Head:
        z = np.load(path, allow_pickle=True)
        cfg = HeadConfig(**{k: type(getattr(HeadConfig, k))(v) for k, v in z["cfg"]})
        d_in, k = len(z["mean"]), len(z["p_b2"])
        h = cls(cfg, d_in, k, int(z["seed"]))
        h.params = {name[2:]: z[name] for name in z.files if name.startswith("p_")}
        h.mean, h.std, h.pos_weight = z["mean"], z["std"], z["pos_weight"]
        h.best_epoch = int(z["best_epoch"])
        return h
