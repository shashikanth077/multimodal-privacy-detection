"""Audit which image URLs of a dataset still resolve (FineViP: 17,670 of 24,783 released).

Polite by design: bounded concurrency, timeouts, a generic client name, HEAD first and a
1-byte ranged GET as fallback. Writes counts (never images) to results/p1/.

Run on your own machine (not CI):
  uv run python -m ppc.data.links data/manifests/finevip_raw.parquet \
      results/p1/finevip_links.json --concurrency 16
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

import httpx

from ppc import runtime
from ppc.data import manifest

USER_AGENT = "ppc-research-link-audit/0.1"


def classify(status: int | None, error: str | None) -> str:
    if error:
        return "error"
    if status is None:
        return "error"
    if 200 <= status < 300:
        return "ok"
    if status in (404, 410):
        return "gone"
    if status in (401, 403):
        return "forbidden"
    return "other"


async def _check_one(client: httpx.AsyncClient, url: str) -> tuple[int | None, str | None]:
    try:
        r = await client.head(url)
        if r.status_code in (405, 501) or r.status_code >= 400:
            r = await client.get(url, headers={"Range": "bytes=0-0"})
        return r.status_code, None
    except httpx.HTTPError as e:
        return None, type(e).__name__


async def check(urls: Iterable[str], concurrency: int = 16, timeout: float = 15.0) -> dict:
    sem = asyncio.Semaphore(concurrency)
    results: dict[str, str] = {}
    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:

        async def run(u: str) -> None:
            async with sem:
                status, err = await _check_one(client, u)
                results[u] = classify(status, err)

        await asyncio.gather(*(run(u) for u in dict.fromkeys(urls)))
    return results


def report(results: dict[str, str]) -> dict:
    counts = Counter(results.values())
    total = len(results)
    return {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_unique_urls": total,
        "counts": dict(sorted(counts.items())),
        "share_ok": round(counts.get("ok", 0) / total, 4) if total else 0.0,
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest_path")
    ap.add_argument("out_json")
    ap.add_argument("--concurrency", type=int, default=16)
    a = ap.parse_args(argv)
    df = manifest.read(a.manifest_path)
    results = asyncio.run(check(df["image_url"].dropna(), a.concurrency))
    out = {"provenance": runtime.provenance(), "manifest": a.manifest_path, **report(results)}
    Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out_json).write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
