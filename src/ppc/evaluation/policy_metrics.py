"""RQ3 metrics: does the written policy produce the expected actions, and consistently?

- agreement: share of scenarios where the action equals the expected action (+ 3x3 table);
- missed_required: expected a warning or review, got no_warning (the costly error);
- unnecessary: expected no_warning, got a warning or review;
- consistency: share of posts that get the same action from every seed's model.
Compared for "model alone" (policy off baseline) and "model + policy".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ppc.policy.schema import ACTIONS  # all five actions, by severity (D-066)


def agreement(expected: Sequence[str], actual: Sequence[str]) -> dict:
    if len(expected) != len(actual) or not expected:
        raise ValueError("expected and actual must be non-empty and equally long")
    table = {e: {a: 0 for a in ACTIONS} for e in ACTIONS}
    for e, a in zip(expected, actual, strict=True):
        table[e][a] += 1
    n = len(expected)
    required = [i for i, e in enumerate(expected) if e != "no_warning"]
    harmless = [i for i, e in enumerate(expected) if e == "no_warning"]
    missed = sum(actual[i] == "no_warning" for i in required)
    unnecessary = sum(actual[i] != "no_warning" for i in harmless)
    return {
        "n": n,
        "agreement": sum(e == a for e, a in zip(expected, actual, strict=True)) / n,
        "missed_required": missed,
        "missed_required_rate": missed / len(required) if required else None,
        "unnecessary": unnecessary,
        "unnecessary_rate": unnecessary / len(harmless) if harmless else None,
        "table_expected_by_actual": table,
    }


def consistency(actions_by_seed: Mapping[int | str, Sequence[str]]) -> float:
    runs = list(actions_by_seed.values())
    if len(runs) < 2 or len({len(r) for r in runs}) != 1:
        raise ValueError("need at least two seeds with the same posts")
    same = sum(len({r[i] for r in runs}) == 1 for i in range(len(runs[0])))
    return same / len(runs[0])
