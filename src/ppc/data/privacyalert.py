"""PrivacyAlert → harmless-image list (`benign.csv`) for the interim model (D-084, D-087).

PrivacyAlert (Zhao et al., ICWSM 2022) labels Flickr photos as public or private and publishes
the labels with links, not the images (Zenodo record 6406870). Its file layout is not
documented anywhere we could check, so this follows the PRISM pattern: inspect, fill a config,
then build.

  download  fetch the Zenodo archive and unpack it (run in Colab: Zenodo refuses some cloud
            networks), recording its SHA-256
  inspect   list the files, columns, row counts and the values of short columns, so the
            config's label / split / id / url fields can be filled from facts
  build     config → data/raw/benign/benign.csv (id,url,split,source,label), the input of
            `python -m ppc.data.benign build`; only rows whose label is in `public_values`
            are marked public, every other row is marked private and dropped there

Never reads image content; the test split is written to the list but never read before
`policy-v1.0` (the guard applies where features and labels are loaded).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import yaml

from ppc import runtime

RECORD = "6406870"
URL = f"https://zenodo.org/records/{RECORD}/files/privacy_detection_dataset_v2.zip?download=1"
SOURCE = "privacyalert"
SPLITS = ("train", "val", "test")


def download(out: Path, url: str = URL, transport=None) -> dict:
    import httpx

    out.mkdir(parents=True, exist_ok=True)
    zpath = out / "privacyalert.zip"
    with httpx.Client(follow_redirects=True, timeout=120, transport=transport) as c:
        r = c.get(url)
        if r.status_code != 200:
            raise SystemExit(
                f"download failed: HTTP {r.status_code} from {url}. Zenodo blocks some cloud "
                "networks; run this in Colab or download the file by hand into " + str(out)
            )
        zpath.write_bytes(r.content)
    with zipfile.ZipFile(zpath) as z:
        bad = [n for n in z.namelist() if n.startswith("/") or ".." in Path(n).parts]
        if bad:
            raise SystemExit(f"refusing archive with unsafe paths: {bad[:3]}")
        z.extractall(out)
        names = z.namelist()
    rep = {
        "provenance": runtime.provenance(),
        "url": url,
        "sha256": hashlib.sha256(zpath.read_bytes()).hexdigest(),
        "bytes": zpath.stat().st_size,
        "files": names,
    }
    (out / "download.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


def _junk(p: Path) -> bool:
    """macOS archive debris (`__MACOSX/`, `._name`, `.DS_Store`): never data."""
    return "__MACOSX" in p.parts or p.name.startswith("._") or p.name == ".DS_Store"


def _files(root: Path, glob: str) -> list[Path]:
    return sorted(p for p in root.glob(glob) if p.is_file() and not _junk(p))


def _read(path: Path) -> pd.DataFrame:
    sep = "\t" if path.suffix.lower() == ".tsv" else None
    return pd.read_csv(path, sep=sep, engine="python", dtype=str, keep_default_na=False)


def inspect(root: Path, glob: str = "**/*", max_values: int = 12) -> dict:
    files = _files(root, glob)
    out: dict = {
        "root": str(root),
        "files": [str(p.relative_to(root)) for p in files],
        "tables": {},
    }
    for p in files:
        if p.suffix.lower() not in {".csv", ".tsv", ".txt"}:
            continue
        try:
            df = _read(p)
        except Exception as e:  # report and go on: one odd file must not hide the others
            out["tables"][str(p.relative_to(root))] = {"error": str(e)[:200]}
            continue
        cols = {}
        for c in df.columns:
            vc = df[c].value_counts()
            cols[c] = {
                "distinct": len(vc),
                "values": {str(k): int(v) for k, v in vc.head(max_values).items()}
                if len(vc) <= max_values
                else None,
                "example": str(df[c].iloc[0]) if len(df) else None,
            }
        out["tables"][str(p.relative_to(root))] = {"rows": len(df), "columns": cols}
    return out


def _hash_split(ids: pd.Series, frac: dict) -> pd.Series:
    seed = str(frac.get("seed", 0))
    cut_train = float(frac["train"])
    cut_val = cut_train + float(frac["val"])

    def one(i: str) -> str:
        h = int(hashlib.sha256(f"{seed}:{i}".encode()).hexdigest()[:12], 16) / 16**12
        return "train" if h < cut_train else ("val" if h < cut_val else "test")

    return ids.map(one)


def _split_of(name: str, prefixes: dict) -> str | None:
    hits = [s for s, pre in prefixes.items() if name.startswith(str(pre))]
    return hits[0] if len(hits) == 1 else None


def _build_separate(root: Path, cfg: dict, config: Path) -> tuple[pd.DataFrame, dict]:
    """Labels and links in different files, joined on the photo id found in each URL.

    The split comes from the label file's name (`split_from_filename`); files of a split in
    `skip_splits` (default: test) are never opened.
    """
    f, sep = cfg["fields"], cfg["separate"]
    missing = [k for k in ("id", "label") if not f.get(k)]
    missing += [
        k
        for k in ("labels_glob", "urls_glob", "url_id_regex", "split_from_filename")
        if not sep.get(k)
    ]
    if not cfg.get("public_values"):
        missing.append("public_values")
    if missing:
        raise SystemExit(f"{config}: fill {missing} first (see the inspect output)")
    prefixes = {k: v for k, v in sep["split_from_filename"].items()}
    unknown = sorted(set(prefixes) - set(SPLITS))
    if unknown:
        raise SystemExit(f"split_from_filename names unknown splits {unknown}")
    skip = set(sep.get("skip_splits", ["test"]))
    id_re = re.compile(sep["url_id_regex"])

    label_files = _files(root, sep["labels_glob"])
    url_files = _files(root, sep["urls_glob"])
    if not label_files or not url_files:
        raise SystemExit(f"no files for labels_glob or urls_glob under {root}")

    frames, used, skipped = [], [], []
    for p in label_files:
        split = _split_of(p.name, prefixes)
        if split is None:
            raise SystemExit(f"cannot tell the split of {p.name}; fix split_from_filename")
        if split in skip:
            skipped.append(str(p.relative_to(root)))
            continue  # never opened
        d = _read(p)
        if f["id"] not in d.columns or f["label"] not in d.columns:
            raise SystemExit(f"{p.name} has no columns {f['id']!r} and {f['label']!r}")
        frames.append(
            pd.DataFrame({"id": d[f["id"]].str.strip(), "label_raw": d[f["label"]], "split": split})
        )
        used.append(str(p.relative_to(root)))
    if not frames:
        raise SystemExit("every label file was skipped; check skip_splits")
    labels = pd.concat(frames, ignore_index=True)
    if labels["id"].duplicated().any():
        raise SystemExit("a photo id appears in more than one label file")

    links: dict[str, str] = {}
    url_used = []
    for p in url_files:
        split = _split_of(p.name, prefixes)
        if split in skip:
            skipped.append(str(p.relative_to(root)))
            continue
        url_used.append(str(p.relative_to(root)))
        for cell in _read(p).to_numpy().ravel():
            cell = str(cell).strip()
            m = id_re.search(cell) if cell.startswith("http") else None
            if m:
                links.setdefault(m.group(1), cell)

    labels["url"] = labels["id"].map(links)
    no_url = int(labels["url"].isna().sum())
    labels = labels.dropna(subset=["url"])
    public = set(map(str, cfg["public_values"]))
    out = pd.DataFrame(
        {
            "id": labels["id"],
            "url": labels["url"],
            "split": labels["split"],
            "source": SOURCE,
            "label": labels["label_raw"].map(lambda v: "public" if v in public else "private"),
        }
    ).reset_index(drop=True)
    rep = {
        "layout": "separate",
        "label_files": used,
        "url_files": url_used,
        "skipped_files_never_read": skipped,
        "rows": len(out),
        "dropped_no_url": no_url,
        "public": int((out["label"] == "public").sum()),
        "private": int((out["label"] == "private").sum()),
        "public_per_split": {
            s: int(((out["label"] == "public") & (out["split"] == s)).sum()) for s in SPLITS
        },
        "split_source": f"label file name {prefixes}; skipped {sorted(skip)}",
        "label_values": {str(k): int(v) for k, v in labels["label_raw"].value_counts().items()},
    }
    return out, rep


def build(root: Path, config: Path) -> tuple[pd.DataFrame, dict]:
    cfg = yaml.safe_load(config.read_text())
    if cfg.get("layout", "single") == "separate":
        return _build_separate(root, cfg, config)
    f = cfg["fields"]
    missing = [k for k in ("id", "label") if not f.get(k)]
    if not f.get("url") and not cfg.get("url_template"):
        missing.append("url (or url_template)")
    if not cfg.get("public_values"):
        missing.append("public_values")
    if missing:
        raise SystemExit(
            f"{config}: fill {missing} first — run `python -m ppc.data.privacyalert inspect "
            f"{root}` and copy the column names and label values it prints"
        )
    files = _files(root, cfg.get("files_glob", "**/*.csv"))
    frames = [_read(p) for p in files]
    frames = [d for d in frames if f["id"] in d.columns and f["label"] in d.columns]
    if not frames:
        raise SystemExit(f"no file under {root} has columns {f['id']!r} and {f['label']!r}")
    raw = pd.concat(frames, ignore_index=True).drop_duplicates()
    if raw[f["id"]].duplicated().any():
        raise SystemExit("a photo id appears with different rows; set files_glob to one file")
    url = (
        raw[f["url"]]
        if f.get("url")
        else raw[f["id"]].map(lambda i: cfg["url_template"].format(id=i))
    )
    public = set(map(str, cfg["public_values"]))
    if f.get("split"):
        sv = {str(k): v for k, v in (cfg.get("split_values") or {}).items()}
        split = raw[f["split"]].map(lambda s: sv.get(s, s))
        unknown = sorted(set(split) - set(SPLITS))
        if unknown:
            raise SystemExit(f"unmapped split values {unknown}; add them to split_values")
        split_source = f"release column {f['split']!r}"
    else:
        split = _hash_split(raw[f["id"]], cfg["fallback_split"])
        split_source = f"deterministic hash split by photo id ({cfg['fallback_split']})"
    out = pd.DataFrame(
        {
            "id": raw[f["id"]],
            "url": url,
            "split": split,
            "source": SOURCE,
            "label": raw[f["label"]].map(lambda v: "public" if v in public else "private"),
        }
    )
    rep = {
        "files": [str(p.relative_to(root)) for p in files],
        "rows": len(out),
        "public": int((out["label"] == "public").sum()),
        "private": int((out["label"] == "private").sum()),
        "public_per_split": {
            s: int(((out["label"] == "public") & (out["split"] == s)).sum()) for s in SPLITS
        },
        "split_source": split_source,
        "label_values": {str(k): int(v) for k, v in raw[f["label"]].value_counts().items()},
    }
    return out, rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download")
    d.add_argument("out", nargs="?", default="data/raw/privacyalert")
    i = sub.add_parser("inspect")
    i.add_argument("root", nargs="?", default="data/raw/privacyalert")
    i.add_argument("--out", default="results/interim/privacyalert_inspect.json")
    b = sub.add_parser("build")
    b.add_argument("root", nargs="?", default="data/raw/privacyalert")
    b.add_argument("--config", default="configs/data/privacyalert.yaml")
    b.add_argument("--out", default="data/raw/benign/benign.csv")
    b.add_argument("--report", default="results/interim/privacyalert_build.json")
    a = ap.parse_args(argv)
    if a.cmd == "download":
        res = download(Path(a.out))
    elif a.cmd == "inspect":
        res = inspect(Path(a.root))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2) + "\n")  # full; stdout is cut
    else:
        df, res = build(Path(a.root), Path(a.config))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(a.out, index=False)
        res = {"provenance": runtime.provenance(), "out": a.out, **res}
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2)[:6000])


if __name__ == "__main__":
    main()
