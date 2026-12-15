"""Fetch the verified CLIP image encoder from a published model release (D-088).

`scripts/export_clip_onnx.py` exports the encoder and refuses it unless ONNX + our
preprocessing match open_clip (cosine >= 0.995). That check depends on the runtime's torch /
open_clip build: on Kaggle's Python 3.13 / torch 2.15 it fell to 0.988. The release
`model-interim-m1-clip-b32-v0.1` holds the encoder that passed the check and is served today,
so reusing it (a) avoids re-exporting on an unverified runtime and (b) gives v0.1 and v0.2
byte-identical features. Both files are checked against the release's SHA256SUMS.

  python -m ppc.models.encoder_release <tag> data/features/encoder-clip-vit-b-32
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from ppc import runtime

REPO = "shashikanth077/multimodal-privacy-detection"
FILES = ("encoder.onnx", "encoder.json")


def _url(tag: str, name: str, repo: str = REPO) -> str:
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


def parse_sums(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            out[parts[1].lstrip("*")] = parts[0].lower()
    return out


def fetch(tag: str, out: Path, repo: str = REPO, transport=None) -> dict:
    import httpx

    out.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=600, transport=transport) as c:

        def get(name: str) -> bytes:
            r = c.get(_url(tag, name, repo))
            if r.status_code != 200:
                raise SystemExit(f"{name} from release {tag}: HTTP {r.status_code}")
            return r.content

        sums = parse_sums(get("SHA256SUMS").decode())
        got = {}
        for name in FILES:
            if name not in sums:
                raise SystemExit(f"release {tag} SHA256SUMS lists no {name}")
            data = get(name)
            digest = hashlib.sha256(data).hexdigest()
            if digest != sums[name]:
                raise SystemExit(f"{name}: sha256 {digest[:12]}… ≠ release {sums[name][:12]}…")
            got[name] = (data, digest)
    for name, (data, _) in got.items():  # write only after every file verified
        (out / name).write_bytes(data)
    rep = {
        "provenance": runtime.provenance(),
        "release": tag,
        "repo": repo,
        "sha256": {n: d for n, (_, d) in got.items()},
        "note": "encoder reused from the release; it passed the export self-check when built",
    }
    (out / "source.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tag")
    ap.add_argument("out", nargs="?", default="data/features/encoder-clip-vit-b-32")
    a = ap.parse_args(argv)
    print(json.dumps(fetch(a.tag, Path(a.out)), indent=2))


if __name__ == "__main__":
    main()
