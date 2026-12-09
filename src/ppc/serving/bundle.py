"""Model bundle: the unit that moves Colab → GitHub Release → Azure Blob → API (D-050).

A bundle is a folder with:
    encoder.onnx   image encoder (CLIP visual tower), exported once in Colab
    encoder.json   encoder spec: open_clip arch + pretrained tag, input size, mean/std
    head.npz       W (K, D), b (K), cal_a (K), cal_b (K): logistic head + Platt calibration
    model.json     name, categories (ordered), variants served, provenance, val metrics
    SHA256SUMS     sha256 of every other file (sha256sum format)
`verify` checks every hash before anything is loaded; a changed file refuses to load.
`fetch_blob` downloads a bundle with the API's managed identity (no keys).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import httpx

FILES = ("encoder.onnx", "encoder.json", "head.npz", "model.json")


class BundleError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sums(folder: Path) -> Path:
    lines = [f"{sha256(folder / f)}  {f}" for f in FILES]
    out = folder / "SHA256SUMS"
    out.write_text("\n".join(lines) + "\n")
    return out


def verify(folder: Path) -> dict:
    sums = folder / "SHA256SUMS"
    if not sums.exists():
        raise BundleError(f"{folder}: SHA256SUMS missing")
    expected = dict(reversed(line.split("  ", 1)) for line in sums.read_text().splitlines() if line)
    if set(expected) != set(FILES):
        raise BundleError(f"{folder}: SHA256SUMS must list exactly {FILES}")
    for f, digest in expected.items():
        if not (folder / f).exists() or sha256(folder / f) != digest:
            raise BundleError(f"{folder}/{f}: missing or hash mismatch — refusing to load")
    return json.loads((folder / "model.json").read_text())


def _identity_token(client: httpx.Client) -> str:
    """Token for Azure Storage from the Container Apps managed-identity endpoint."""
    endpoint, header = os.environ.get("IDENTITY_ENDPOINT"), os.environ.get("IDENTITY_HEADER")
    if not endpoint or not header:
        raise BundleError("no managed identity in this environment (IDENTITY_ENDPOINT unset)")
    params = {"api-version": "2019-08-01", "resource": "https://storage.azure.com/"}
    if os.environ.get("AZURE_CLIENT_ID"):
        params["client_id"] = os.environ["AZURE_CLIENT_ID"]
    r = client.get(endpoint, params=params, headers={"X-IDENTITY-HEADER": header})
    r.raise_for_status()
    return r.json()["access_token"]


def fetch_blob(
    base_url: str, name: str, cache: Path, transport: httpx.BaseTransport | None = None
) -> Path:
    """Download <base_url>/<name>/<file> for every bundle file into cache/<name>, verify."""
    target = cache / name
    if (target / "SHA256SUMS").exists():
        try:
            verify(target)
            return target
        except BundleError:
            shutil.rmtree(target)
    tmp = cache / f".{name}.part"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    with httpx.Client(timeout=120, transport=transport, follow_redirects=True) as c:
        headers = {"Authorization": f"Bearer {_identity_token(c)}", "x-ms-version": "2021-08-06"}
        for f in (*FILES, "SHA256SUMS"):
            with c.stream("GET", f"{base_url.rstrip('/')}/{name}/{f}", headers=headers) as r:
                if r.status_code != 200:
                    raise BundleError(f"download {name}/{f}: HTTP {r.status_code}")
                with (tmp / f).open("wb") as out:
                    for chunk in r.iter_bytes(1 << 20):
                        out.write(chunk)
    verify(tmp)
    tmp.rename(target)
    return target
