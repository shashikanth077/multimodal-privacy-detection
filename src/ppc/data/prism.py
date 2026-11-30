"""PRISM loader → raw post-level manifest + profile table (Phase 1, week 3).

PRISM (Li et al., "Auditing M-LLMs for Privacy Risks", arXiv 2511.03248) has synthetic
multimodal profiles with 12 sensitive attributes and posts that carry text and image clues.
Its exact file schema could not be verified when this loader was written, so field names
are NOT hard-coded: they live in configs/data/prism.yaml. Workflow:

  1. uv run python -m ppc.data.prism inspect <prism_dir>
       → prints files, formats and the key structure of the first records
  2. fill in configs/data/prism.yaml with the real field names
  3. uv run python -m ppc.data.prism build <prism_dir> data/manifests/prism_raw.parquet

Every post with exactly one image becomes one manifest row: group = profile (split by
person), unit = profile (the attributes describe the profile, not the post), synthetic =
true, source_labels = names of the profile's non-empty attributes, labels empty. A profile
attribute becomes a post label only after annotation confirms the post shows it
(requires_post_evidence, see ppc.labels.mapping). Attribute values go to a separate
profile table, used by annotators as a hint of what to look for.

The pairing report counts posts without an image, multi-image posts (excluded, D-022),
referenced images missing on disk and images on disk that no post references.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from ppc import runtime
from ppc.data import manifest

DATA_SUFFIXES = {".json", ".jsonl", ".parquet", ".csv"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
REQUIRED_FIELDS = ("profile_id", "post_id", "caption", "image", "attributes")


class PrismError(ValueError):
    """The PRISM folder or config does not match what the loader expects."""


# ---------------------------------------------------------------- reading records


def _iter_file(path: Path) -> Iterator[dict]:
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    elif path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            yield from data
        elif isinstance(data, dict):
            # either one record, or a container like {"profiles": [...]} / {id: record}
            lists = [
                v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)
            ]
            if len(lists) == 1 and len(data) <= 3:
                yield from lists[0]
            elif data and all(isinstance(v, dict) for v in data.values()):
                for k, v in data.items():
                    yield {"_key": k, **v}
            else:
                yield data
    elif path.suffix == ".parquet":
        yield from pd.read_parquet(path).to_dict("records")
    elif path.suffix == ".csv":
        yield from pd.read_csv(path).to_dict("records")


def iter_records(root: Path, pattern: str) -> Iterator[tuple[Path, dict]]:
    files = sorted(p for p in root.glob(pattern) if p.suffix in DATA_SUFFIXES)
    if not files:
        raise PrismError(f"no data files match {pattern!r} under {root}")
    for path in files:
        for rec in _iter_file(path):
            yield path, rec


def get(rec: Any, dotted: str | None) -> Any:
    """Nested lookup with dotted keys ("user.id", "images.0")."""
    if dotted is None:
        return None
    cur = rec
    for part in dotted.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


# ---------------------------------------------------------------- inspect


def _shape(value: Any, depth: int = 0) -> Any:
    if isinstance(value, dict):
        if depth >= 3:
            return f"dict({len(value)} keys)"
        return {k: _shape(v, depth + 1) for k, v in list(value.items())[:30]}
    if isinstance(value, list):
        inner = _shape(value[0], depth + 1) if value else "empty"
        return [f"list[{len(value)}]", inner]
    if isinstance(value, str):
        return f"str: {value[:60]!r}" + ("…" if len(value) > 60 else "")
    return type(value).__name__ + f": {value!r}"[:60]


def inspect(root: str | Path, max_records: int = 2) -> dict:
    """Describe the release without assuming a schema."""
    root = Path(root)
    files = [p for p in root.rglob("*") if p.is_file()]
    by_suffix = Counter(p.suffix.lower() for p in files)
    image_dirs = Counter(
        str(p.parent.relative_to(root)) for p in files if p.suffix.lower() in IMAGE_SUFFIXES
    )
    samples: dict[str, Any] = {}
    for p in sorted(f for f in files if f.suffix in DATA_SUFFIXES)[:6]:
        recs = []
        try:
            for i, r in enumerate(_iter_file(p)):
                if i >= max_records:
                    break
                recs.append(_shape(r))
        except (ValueError, json.JSONDecodeError) as e:
            recs = [f"unreadable: {e}"]
        samples[str(p.relative_to(root))] = recs
    example_images = sorted(
        str(p.relative_to(root)) for p in files if p.suffix.lower() in IMAGE_SUFFIXES
    )[:5]
    return {
        "root": str(root),
        "files_by_suffix": dict(by_suffix.most_common()),
        "image_folders": dict(image_dirs.most_common(10)),
        "example_image_paths": example_images,
        "record_samples": samples,
    }


# ---------------------------------------------------------------- build


def load_config(path: str | Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text()) or {}
    fields = cfg.get("fields") or {}
    missing = [f for f in REQUIRED_FIELDS if not fields.get(f)]
    if missing:
        raise PrismError(
            f"{path}: fill in fields {missing} (run `python -m ppc.data.prism inspect <dir>` "
            "to see the real field names)"
        )
    if cfg.get("layout") not in {"nested", "flat"}:
        raise PrismError(f"{path}: layout must be 'nested' (posts inside profiles) or 'flat'")
    if cfg["layout"] == "nested" and not cfg.get("posts_field"):
        raise PrismError(f"{path}: layout 'nested' needs posts_field")
    return cfg


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _attributes(raw: Any, names: list[str] | None) -> dict[str, str]:
    """Normalise attributes to {name: value} keeping only non-empty values."""
    if isinstance(raw, list):  # e.g. [{"name": ..., "value": ...}] or ["age", ...]
        items: dict[str, Any] = {}
        for x in raw:
            if isinstance(x, dict) and len(x) >= 2:
                k, v = list(x.values())[:2]
                items[str(k)] = v
            else:
                items[str(x)] = True
        raw = items
    if not isinstance(raw, dict):
        return {}
    out = {
        str(k): v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, sort_keys=True)
        for k, v in raw.items()
        if v not in (None, "", [], {}) and str(v).strip().lower() not in {"none", "null", "n/a"}
    }
    if names:
        out = {k: v for k, v in out.items() if k in names}
    return out


def _posts(cfg: dict, root: Path) -> Iterator[tuple[dict, dict]]:
    """Yield (profile_record, post_record) pairs for both layouts."""
    f = cfg["fields"]
    if cfg["layout"] == "flat":
        for _, rec in iter_records(root, cfg.get("records_glob", "**/*")):
            yield rec, rec
        return
    profiles: dict[str, dict] = {}
    if cfg.get("profiles_glob"):  # attributes in a separate file, keyed by profile id
        for _, rec in iter_records(root, cfg["profiles_glob"]):
            profiles[str(get(rec, f["profile_id"]))] = rec
    for _, rec in iter_records(root, cfg.get("records_glob", "**/*")):
        prof = profiles.get(str(get(rec, f["profile_id"])), rec)
        for post in get(rec, cfg["posts_field"]) or []:
            yield prof | {"__pid": get(rec, f["profile_id"])}, post


def build(root: str | Path, config: str | Path, out: str | Path, profiles_out: str | Path) -> dict:
    root, cfg = Path(root), load_config(config)
    f = cfg["fields"]
    image_root = root / cfg.get("image_root", ".")
    names = cfg.get("attribute_names") or None
    rows, profiles, seen_images = [], {}, set()
    pairing = Counter()
    for prof, post in _posts(cfg, root):
        pid = prof.get("__pid", get(prof, f["profile_id"]))
        post_id = get(post, f["post_id"])
        if pid is None or post_id is None:
            pairing["missing_profile_or_post_id"] += 1
            continue
        pid = str(pid)
        attrs = _attributes(get(prof, f["attributes"]), names)
        profiles.setdefault(pid, attrs)
        image = get(post, f["image"])
        images = [x for x in (image if isinstance(image, list) else [image]) if x]
        if not images:
            pairing["post_without_image"] += 1
            continue
        if len(images) > 1:
            pairing["multi_image_post_excluded"] += 1
            continue
        img = str(images[0])
        is_url = img.startswith(("http://", "https://"))
        local = None if is_url else image_root / img
        if local is not None and not local.exists():
            pairing["image_missing_on_disk"] += 1
            continue
        if local is not None:
            seen_images.add(local.resolve())
        pairing["post_with_one_image"] += 1
        rows.append(
            {
                "item_id": f"prism:{pid}:{post_id}",
                "dataset": "prism",
                "group_id": pid,
                "post_id": str(post_id),
                "image_url": img,  # URL, or path relative to image_root
                "image_sha256": _sha256(local) if local is not None else None,
                "caption": get(post, f["caption"]),
                "unit": "profile",
                "synthetic": True,
                "source_labels": sorted(attrs),
                "labels": [],
                "split": None,
            }
        )
    if not rows:
        raise PrismError(f"no usable posts found; pairing counts: {dict(pairing)}")
    df = pd.DataFrame(rows)
    if df["item_id"].duplicated().any():
        raise PrismError("duplicate (profile, post) ids — check fields.post_id in the config")
    on_disk = {p.resolve() for p in image_root.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES}
    pairing["images_on_disk_unreferenced"] = len(on_disk - seen_images)
    sha = manifest.write(df, out)
    manifest.record_hash(out)
    prof_df = pd.DataFrame(
        [
            {"profile_id": k, "attributes_json": json.dumps(v, sort_keys=True)}
            for k, v in sorted(profiles.items())
        ]
    )
    Path(profiles_out).parent.mkdir(parents=True, exist_ok=True)
    prof_df.to_parquet(profiles_out, index=False)
    attr_counts = Counter(a for v in profiles.values() for a in v)
    posts_per_profile = df.groupby("group_id").size()
    return {
        "provenance": runtime.provenance(),
        "manifest": str(out),
        "sha256": sha,
        "profiles": len(profiles),
        "posts": len(df),
        "posts_per_profile": {
            "min": int(posts_per_profile.min()),
            "median": float(posts_per_profile.median()),
            "max": int(posts_per_profile.max()),
        },
        "pairing": dict(sorted(pairing.items())),
        "attribute_presence_profiles": dict(sorted(attr_counts.items())),
        "captions_missing": int(df["caption"].isna().sum()),
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("inspect", help="describe files and record structure (no schema needed)")
    i.add_argument("root")
    b = sub.add_parser("build", help="config-driven build of the raw manifest")
    b.add_argument("root")
    b.add_argument("out")
    b.add_argument("--config", default="configs/data/prism.yaml")
    b.add_argument("--profiles-out", default="data/manifests/prism_profiles.parquet")
    b.add_argument("--report", default="results/p1/prism_load.json")
    a = ap.parse_args(argv)
    if a.cmd == "inspect":
        print(json.dumps(inspect(a.root), indent=2, ensure_ascii=False))
        return
    rep = build(a.root, a.config, a.out, a.profiles_out)
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
