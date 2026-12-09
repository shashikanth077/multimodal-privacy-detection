"""Small load test of POST /analyze (Phase 6, D-061) — evidence for the deployment chapter.

  python -m ppc.ops.load_test https://<api> --n 200 --concurrency 10 \
      --out results/p6/load_staging.json

Sends a generated 1x1 PNG (never a real image) with a neutral caption, using the detector the
API says it serves. Measures the first answer separately (a scaled-to-zero Container App needs a
cold start), then latency percentiles, throughput and status codes for the rest. The result
file holds numbers only. Keep it small: the API scales to at most two replicas by design.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import httpx
import numpy as np

from ppc import runtime

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
CAPTION = "load test: a plain caption with nothing private in it"


async def _run(
    base: str, n: int, concurrency: int, transport: httpx.AsyncBaseTransport | None, timeout: float
) -> dict:
    async with httpx.AsyncClient(base_url=base, transport=transport, timeout=timeout) as c:
        t0 = time.perf_counter()
        v = await c.get("/version")
        first_ms = (time.perf_counter() - t0) * 1000
        v.raise_for_status()
        variant = v.json()["variants"][-1]
        sem = asyncio.Semaphore(concurrency)
        lat: list[float] = []
        codes: Counter[str] = Counter()

        async def one() -> None:
            async with sem:
                t = time.perf_counter()
                try:
                    r = await c.post(
                        "/analyze",
                        files={"image": ("load.png", TINY_PNG, "image/png")},
                        data={"caption": CAPTION, "variant": variant},
                    )
                    codes[str(r.status_code)] += 1
                except httpx.HTTPError as e:
                    codes[type(e).__name__] += 1
                lat.append((time.perf_counter() - t) * 1000)

        t_all = time.perf_counter()
        await asyncio.gather(*(one() for _ in range(n)))
        wall = time.perf_counter() - t_all
    arr = np.asarray(lat)
    ok = codes.get("200", 0)
    return {
        "target": base,
        "variant": variant,
        "detector": v.json().get("detector"),
        "model": v.json().get("model"),
        "requests": n,
        "concurrency": concurrency,
        "first_response_ms": round(first_ms, 1),
        "errors": n - ok,
        "status_counts": dict(codes),
        "throughput_rps": round(n / wall, 2) if wall else None,
        "latency_ms": {
            k: round(float(np.percentile(arr, q)), 1)
            for k, q in (("p50", 50), ("p95", 95), ("p99", 99), ("max", 100))
        },
    }


def run(
    base: str,
    n: int = 100,
    concurrency: int = 10,
    transport: httpx.AsyncBaseTransport | None = None,
    timeout: float = 120.0,
) -> dict:
    res = asyncio.run(_run(base.rstrip("/"), n, concurrency, transport, timeout))
    return {"provenance": runtime.provenance(), **res}


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("api")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--out")
    ap.add_argument("--max-error-rate", type=float, default=0.01)
    ap.add_argument("--max-p95-ms", type=float, default=None)
    a = ap.parse_args(argv)
    res = run(a.api, a.n, a.concurrency)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps({k: res[k] for k in ("first_response_ms", "errors", "latency_ms")}))
    if res["errors"] > a.max_error_rate * a.n:
        raise SystemExit(f"error rate above {a.max_error_rate:.0%}: {res['status_counts']}")
    if a.max_p95_ms is not None and res["latency_ms"]["p95"] > a.max_p95_ms:
        raise SystemExit(f"p95 {res['latency_ms']['p95']} ms above {a.max_p95_ms} ms")


if __name__ == "__main__":
    main()
