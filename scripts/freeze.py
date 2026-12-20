"""Freeze an artefact: hash its files, record them, print the tag command (/freeze-artifact).

  uv run python scripts/freeze.py freeze labels v1 data/label_mapping.csv docs/annotation-guide.md
  uv run python scripts/freeze.py freeze splits v1 data/manifests/finevip_final.parquet \
      data/manifests/prism_final.parquet configs/data/splits.yaml
  uv run python scripts/freeze.py freeze policy v1.0 policy/rules.yaml policy/schema.json \
      policy/baselines/caption_keywords.yaml   # the KW list too: the test evaluation checks it
  uv run python scripts/freeze.py verify data/frozen/splits-v1.sha256

Writes data/frozen/<artefact>-<version>.sha256 (sha256sum format, repo-relative paths) and
appends a section to data/FROZEN.md. Refuses to overwrite an existing freeze: a change is a
new version. Refuses a dirty working tree, so the freeze points at a commit that exists.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FROZEN = REPO / "data" / "frozen"
LOG = REPO / "data" / "FROZEN.md"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(*args: str, repo: Path = REPO) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True).stdout.strip()


def freeze(
    artefact: str, version: str, files: list[str], repo: Path = REPO, allow_dirty: bool = False
) -> Path:
    tag = f"{artefact}-{version}"
    out = repo / "data" / "frozen" / f"{tag}.sha256"
    if out.exists():
        raise SystemExit(f"{out.relative_to(repo)} exists — a change must be a new version")
    if not allow_dirty and _git("status", "--porcelain", "--untracked-files=no", repo=repo):
        raise SystemExit("working tree has uncommitted changes: commit first, then freeze")
    paths = [(repo / f).resolve() for f in files]
    if missing := [str(p) for p in paths if not p.is_file()]:
        raise SystemExit(f"missing files: {missing}")
    lines = [f"{sha256(p)}  {p.relative_to(repo.resolve())}" for p in paths]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    commit = _git("rev-parse", "HEAD", repo=repo) or "unknown"
    log = repo / "data" / "FROZEN.md"
    if not log.exists():
        log.write_text(
            "# Frozen artefacts\n\nNever edited after freezing; a change is a new version.\n"
        )
    with log.open("a") as f:
        f.write(
            f"\n## {tag} — {time.strftime('%Y-%m-%d')}\n\n"
            f"Commit `{commit[:12]}`. Verify: `uv run python scripts/freeze.py verify "
            f"data/frozen/{tag}.sha256`\n\n```\n" + "\n".join(lines) + "\n```\n"
        )
    return out


def verify(sha_file: str, repo: Path = REPO) -> list[str]:
    bad = []
    for line in (repo / sha_file).read_text().splitlines():
        digest, rel = line.split("  ", 1)
        p = repo / rel
        if not p.is_file() or sha256(p) != digest:
            bad.append(rel)
    return bad


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("artefact", choices=["labels", "splits", "models", "policy", "results"])
    f.add_argument("version")
    f.add_argument("files", nargs="+")
    v = sub.add_parser("verify")
    v.add_argument("sha_file")
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        out = freeze(a.artefact, a.version, a.files)
        tag = f"{a.artefact}-{a.version}"
        print(f"wrote {out.relative_to(REPO)} and data/FROZEN.md. Next:")
        print(f'  git add data/frozen data/FROZEN.md && git commit -m "data: freeze {tag}"')
        print(f'  git tag -a {tag} -m "freeze {tag}" && git push origin {tag}')
    else:
        bad = verify(a.sha_file)
        print("all files match" if not bad else f"CHANGED: {bad}")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
