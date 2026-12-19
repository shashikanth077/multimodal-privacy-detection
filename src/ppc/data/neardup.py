"""Near-duplicate images by perceptual hash, for the dataset audit (D-094d).

dHash: grey 9x8 thumbnail, one bit per "left pixel brighter than right" → 64 bits. Two images
are near-duplicates when their hashes differ in at most `max_distance` bits (default 6:
recompressed, resized or lightly edited copies). Candidate pairs come from 8 one-byte
buckets: with at most 7 differing bits, two hashes always share at least one byte exactly
(pigeonhole), so no pair within the distance is missed and the search stays far below n^2.

Only hashes and counts leave this module; the images stay in the private cache (D-018).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

import numpy as np

MAX_DISTANCE = 6


def dhash(path: str | Path, size: int = 8) -> int:
    from PIL import Image

    with Image.open(path) as im:
        g = np.asarray(im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS), float)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def pairs(hashes: Sequence[int], max_distance: int = MAX_DISTANCE) -> list[tuple[int, int, int]]:
    """(i, j, distance) for every pair within `max_distance` bits, i < j."""
    if max_distance > 7:
        raise ValueError("bucket search is exact only up to 7 differing bits")
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, h in enumerate(hashes):
        for byte in range(8):
            buckets[(byte, (h >> (8 * byte)) & 0xFF)].append(i)
    seen: set[tuple[int, int]] = set()
    out = []
    for members in buckets.values():
        for x in range(len(members)):
            for y in range(x + 1, len(members)):
                i, j = members[x], members[y]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                d = distance(hashes[i], hashes[j])
                if d <= max_distance:
                    out.append((i, j, d))
    return sorted(out)


def report(
    item_ids: Sequence[str],
    splits: Sequence[str | None],
    groups: Sequence[str],
    hashes: Sequence[int],
    max_distance: int = MAX_DISTANCE,
) -> dict:
    """Counts only: near-duplicate pairs, those crossing splits, those crossing groups."""
    found = pairs(hashes, max_distance)
    cross_split = [
        (i, j) for i, j, _ in found if splits[i] and splits[j] and splits[i] != splits[j]
    ]
    cross_group = [(i, j) for i, j, _ in found if groups[i] != groups[j]]
    return {
        "hashed_images": len(hashes),
        "max_distance_bits": max_distance,
        "near_duplicate_pairs": len(found),
        "pairs_across_splits": len(cross_split),
        "pairs_across_groups": len(cross_group),
        "items_in_cross_split_pairs": sorted({item_ids[k] for p in cross_split for k in p})[:200],
    }
