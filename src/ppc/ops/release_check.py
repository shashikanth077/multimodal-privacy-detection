"""What may be deployed where (Phase 6, D-059). Run by deploy.yml before anything is built.

  python -m ppc.ops.release_check --env prod --ref refs/tags/v0.2.0

- staging: anything that passed CI (mock, interim or frozen).
- prod: only from a version tag `v<major>.<minor>.<patch>` on a commit of master; never the
  mock detector; the served policy must be `interim` or `frozen`.
- prod `v1.0.0` and later (= `app-v1.0`, the thesis demo): the frozen policy
  `policy/rules.yaml` (status `frozen`, tag `policy-v1.0` exists) and a non-interim model.
Reads only configs/serving.yaml, the policy file and Git tags; prints every problem at once.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path

import yaml

from ppc.policy.schema import Policy

REPO = Path(__file__).resolve().parents[3]
TAG = re.compile(r"^refs/tags/v(\d+)\.(\d+)\.(\d+)$")
FROZEN_POLICY = "policy/rules.yaml"


def check(
    env: str, ref: str, serving: dict, policy: Policy, tags: Iterable[str], on_master: bool
) -> list[str]:
    if env == "staging":
        return []
    if env != "prod":
        return [f"unknown environment {env!r}"]
    errors: list[str] = []
    m = TAG.match(ref)
    if not m:
        errors.append(f"prod deploys only from a version tag vX.Y.Z, not {ref!r}")
    if not on_master:
        errors.append("the tagged commit is not on master")
    model = serving.get("model")
    if not model:
        errors.append("configs/serving.yaml serves the mock detector; prod never does")
    if policy.status not in ("interim", "frozen"):
        errors.append(f"policy status {policy.status!r}: prod needs an interim or frozen policy")
    if m and int(m.group(1)) >= 1:
        if serving.get("policy") != FROZEN_POLICY or policy.status != "frozen":
            errors.append(f"v1+ (app-v1.0) must serve the frozen {FROZEN_POLICY}")
        if "policy-v1.0" not in set(tags):
            errors.append("v1+ needs the tag policy-v1.0")
        if model and str(model).startswith("interim"):
            errors.append(f"v1+ must not serve the interim model {model}")
    return errors


def _git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--env", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--serving", default="configs/serving.yaml")
    a = ap.parse_args(argv)
    serving = yaml.safe_load(Path(a.serving).read_text(encoding="utf-8"))
    policy = Policy.load(REPO / serving["policy"])
    tags = _git("tag", "--list").splitlines()
    on_master = (
        subprocess.run(
            ["git", "-C", str(REPO), "merge-base", "--is-ancestor", "HEAD", "origin/master"],
            capture_output=True,
        ).returncode
        == 0
    )
    errors = check(a.env, a.ref, serving, policy, tags, on_master)
    print(
        f"env={a.env} ref={a.ref} model={serving.get('model') or 'mock'} "
        f"policy={policy.version} ({policy.status})"
    )
    for e in errors:
        print(f"REFUSED: {e}")
    if errors:
        raise SystemExit(1)
    print("release check passed")


if __name__ == "__main__":
    main()
