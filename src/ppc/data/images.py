"""Fetch released image URLs into the local/Drive cache, keyed by SHA-256 (D-018).

Resumable: an index (`<cache>/index.parquet`, url → status, sha256) is updated in batches,
so a Colab disconnect loses at most one batch. Images are stored as
`<cache>/<sha[:2]>/<sha>.<ext>` — never in Git, never uploaded to Azure.

Output: a copy of the manifest with `image_sha256` filled for fetched rows, plus a report
with counts and exact duplicates (same bytes under different items), flagged when the
duplicates sit in different splits (a leak to fix before freezing).

Run (laptop or Colab):
  uv run python -m ppc.data.images fetch data/manifests/finevip_raw.parquet \
      data/manifests/finevip_fetched.parquet --report results/p1/finevip_images.json
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import httpx
import pandas as pd

from ppc import runtime
from ppc.data import manifest
from ppc.data.links import USER_AGENT

MAX_BYTES = 20 * 1024 * 1024
EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
INDEX_COLUMNS = ["url", "status", "sha256", "bytes"]


def cache_path(cache: Path, sha: str, content_type: str) -> Path:
    return cache / sha[:2] / f"{sha}.{EXT.get(content_type, 'img')}"


def load_index(cache: Path) -> pd.DataFrame:
    p = cache / "index.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=INDEX_COLUMNS)


def save_index(cache: Path, index: pd.DataFrame) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cache / "index.parquet.tmp"
    index.drop_duplicates("url", keep="last").to_parquet(tmp, index=False)
    tmp.replace(cache / "index.parquet")  # atomic: a disconnect never leaves half a file


async def _fetch_one(client: httpx.AsyncClient, url: str, cache: Path) -> dict:
    try:
        r = await client.get(url)
    except httpx.HTTPError as e:
        return {"url": url, "status": f"error:{type(e).__name__}", "sha256": None, "bytes": 0}
    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if r.status_code != 200:
        return {"url": url, "status": f"http:{r.status_code}", "sha256": None, "bytes": 0}
    if not ctype.startswith("image/"):
        # e.g. Flickr serves a placeholder page/image for removed photos
        return {"url": url, "status": "not_image", "sha256": None, "bytes": 0}
    body = r.content
    if len(body) > MAX_BYTES:
        return {"url": url, "status": "too_large", "sha256": None, "bytes": len(body)}
    sha = hashlib.sha256(body).hexdigest()
    path = cache_path(cache, sha, ctype)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return {"url": url, "status": "ok", "sha256": sha, "bytes": len(body)}


async def fetch_urls(
    urls: Sequence[str],
    cache: Path,
    concurrency: int = 16,
    batch: int = 500,
    transport: httpx.AsyncBaseTransport | None = None,
) -> pd.DataFrame:
    index = load_index(cache)
    done = set(index.loc[index["status"] == "ok", "url"])
    todo = [u for u in dict.fromkeys(urls) if u not in done]
    sem = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
        transport=transport,
    ) as client:

        async def run(u: str) -> dict:
            async with sem:
                return await _fetch_one(client, u, cache)

        for i in range(0, len(todo), batch):
            rows = await asyncio.gather(*(run(u) for u in todo[i : i + batch]))
            index = pd.concat([index, pd.DataFrame(rows)], ignore_index=True)
            save_index(cache, index)
            print(f"fetched {min(i + batch, len(todo))}/{len(todo)}", flush=True)
    return load_index(cache)


def apply(df: pd.DataFrame, index: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    ok = index[index["status"] == "ok"].set_index("url")["sha256"]
    out = df.copy()
    out["image_sha256"] = out["image_url"].map(ok).astype("string")
    status = out["image_url"].map(
        index.drop_duplicates("url", keep="last").set_index("url")["status"]
    )
    status = status.fillna("no_url").where(out["image_url"].notna(), "no_url")
    fetched = out[out["image_sha256"].notna()]
    dup = fetched.groupby("image_sha256").agg(n=("item_id", "size"), splits=("split", "nunique"))
    dup = dup[dup["n"] > 1]
    return out, {
        "items": len(out),
        "status": dict(sorted(Counter(status).items())),
        "fetched": len(fetched),
        "exact_duplicate_groups": len(dup),
        "exact_duplicate_items": int(dup["n"].sum()) if len(dup) else 0,
        "duplicate_groups_across_splits": int((dup["splits"] > 1).sum()) if len(dup) else 0,
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("manifest_in")
    f.add_argument("manifest_out")
    f.add_argument("--cache", default="data/images")
    f.add_argument("--report", required=True)
    f.add_argument("--concurrency", type=int, default=16)
    a = ap.parse_args(argv)
    df = manifest.read(a.manifest_in)
    urls = [u for u in df["image_url"].dropna() if str(u).startswith(("http://", "https://"))]
    index = asyncio.run(fetch_urls(urls, Path(a.cache), a.concurrency))
    out, rep = apply(df, index)
    sha = manifest.write(out, a.manifest_out)
    manifest.record_hash(a.manifest_out)
    rep = {"provenance": runtime.provenance(), "manifest": a.manifest_out, "sha256": sha, **rep}
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()


def cached_file(cache: Path, sha: str) -> Path | None:
    """Path of a cached image by its SHA-256 (any extension), or None if not cached."""
    hits = sorted((Path(cache) / sha[:2]).glob(f"{sha}.*"))
    return hits[0] if hits else None
