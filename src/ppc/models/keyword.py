"""Caption keyword baseline (D-095): a transparent word list per category, not a model.

Two uses, one list (`policy/baselines/caption_keywords.yaml`):
- thesis: the "keyword baseline for captions" in the Introduction draft's baseline list -
  `score --like <M1 score file>` writes KW score files on the same posts, targets and reference
  columns as M1-M4 (`ppc.models.predict`), one copy per seed, plus `KW_PROVENANCE.json`;
- demo: the API reads the caption with it while the served model sees the image only.

A category scores 1.0 when any of its patterns matches the caption, else 0.0. The score is
binary by definition, so it is not calibrated and its threshold is not tuned.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT = Path(__file__).resolve().parents[3] / "policy" / "baselines" / "caption_keywords.yaml"
NAME = "KW"  # id of the baseline in score files and tables (not one of M1-M4)


@dataclass(frozen=True)
class KeywordBaseline:
    name: str
    version: str
    patterns: dict[str, list[re.Pattern[str]]]

    @classmethod
    def load(cls, path: str | Path = DEFAULT) -> KeywordBaseline:
        doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        pats = {
            cat: [re.compile(p, re.IGNORECASE) for p in ps]
            for cat, ps in (doc.get("categories") or {}).items()
        }
        if not pats:
            raise ValueError(f"{path}: no categories")
        return cls(name=str(doc["name"]), version=str(doc["version"]), patterns=pats)

    @property
    def categories(self) -> list[str]:
        return sorted(self.patterns)

    def spans(self, caption: str) -> dict[str, list[tuple[int, int]]]:
        """Matched character spans [start, end) per category (only categories with a match)."""
        out: dict[str, list[tuple[int, int]]] = {}
        for cat, ps in self.patterns.items():
            found = sorted({(m.start(), m.end()) for p in ps for m in p.finditer(caption or "")})
            if found:
                out[cat] = found
        return out

    def scores(self, caption: str) -> dict[str, float]:
        hit = self.spans(caption)
        return {cat: 1.0 if cat in hit else 0.0 for cat in self.patterns}


def score_split(
    manifest: Path | Sequence[Path],
    split: str,
    out: Path,
    keywords: Path = DEFAULT,
    like: Path | None = None,
) -> Path:
    """Score one split. With `like` (an M1-M4 score file of the same split, e.g.
    `M1_seed0.parquet`) the ids, group, labels and reference columns are copied from it, so KW
    covers exactly the same posts and targets as M1-M4 (rule 2) and can join the evaluation.
    Without it every post of the split is scored with its raw labels (a quick look only).
    Reads labels, so it goes through the test-split guard."""
    import pandas as pd

    from ppc.data import manifest as mf
    from ppc.guard import assert_split_allowed

    assert_split_allowed(split)
    kb = KeywordBaseline.load(keywords)
    paths = [manifest] if isinstance(manifest, (str, Path)) else list(manifest)
    df = pd.concat([mf.read(Path(m)) for m in paths], ignore_index=True)
    df = df[df["split"] == split]
    captions = dict(zip(df["item_id"], df["caption"].fillna(""), strict=True))
    if like is not None:
        ref = pd.read_parquet(like)
        if set(ref["split"]) != {split}:
            raise ValueError(f"{like}: not a {split} score file")
        missing = set(ref["id"]) - set(captions)
        if missing:
            raise ValueError(f"{len(missing)} ids of {like} are not in {paths}")
        out_df = ref.drop(columns=[c for c in ref.columns if c.startswith("p_")]).copy()
        for cat in kb.categories:
            if f"y_{cat}" not in out_df:
                raise ValueError(f"{like}: no y_{cat} column (category lists differ)")
            out_df[f"p_{cat}"] = [kb.scores(captions[i])[cat] for i in out_df["id"]]
    else:
        rows = []
        for r in df.itertuples(index=False):
            labels = set(list(r.labels) if r.labels is not None else [])
            row = {"id": r.item_id, "group": r.group_id, "split": split, "source": r.dataset}
            sc = kb.scores(r.caption or "")
            for cat in kb.categories:
                row[f"y_{cat}"] = int(cat in labels)
                row[f"p_{cat}"] = sc[cat]
            rows.append(row)
        out_df = pd.DataFrame(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_parquet(out, index=False)
    return out


def provenance(keywords: Path, manifests: Sequence[Path], like: Path | None) -> dict:
    """What a KW score file was made from: list version and hash, inputs, commit."""
    import hashlib
    import subprocess

    def sha(p: Path) -> str:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"
    kb = KeywordBaseline.load(keywords)
    return {
        "baseline": NAME,
        "name": kb.name,
        "version": kb.version,
        "keywords_sha256": sha(keywords),
        "manifests": {str(m): sha(m) for m in manifests},
        "like": str(like) if like else None,
        "commit": commit,
        "note": "deterministic: the seed files are identical copies so the seed loop can read KW",
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m ppc.models.keyword", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score", help="write a KW score file for one split")
    s.add_argument("--manifest", type=Path, nargs="+", required=True, help="one or more")
    s.add_argument("--split", default="val")
    s.add_argument("--out", type=Path, default=None, help="output folder")
    s.add_argument("--keywords", type=Path, default=DEFAULT)
    s.add_argument("--like", type=Path, default=None, help="M1-M4 score file of the same split")
    s.add_argument("--seeds", type=int, nargs="+", default=[0])
    m = sub.add_parser("match", help="print the matches for one caption")
    m.add_argument("caption")
    m.add_argument("--keywords", type=Path, default=DEFAULT)
    a = ap.parse_args(argv)
    if a.cmd == "match":
        kb = KeywordBaseline.load(a.keywords)
        for cat, sp in kb.spans(a.caption).items():
            print(cat, [a.caption[i:j] for i, j in sp])
        return
    import json

    root = a.out or Path(f"results/p2/scores/{a.split}")
    first = score_split(
        a.manifest, a.split, root / f"{NAME}_seed{a.seeds[0]}.parquet", a.keywords, a.like
    )
    for seed in a.seeds[1:]:
        (root / f"{NAME}_seed{seed}.parquet").write_bytes(first.read_bytes())
    prov = provenance(a.keywords, a.manifest, a.like)
    (root / f"{NAME}_PROVENANCE.json").write_text(json.dumps(prov, indent=2) + "\n")
    print(first)


if __name__ == "__main__":
    main()
