"""Run the end-to-end pipeline from configs/pipeline.yaml (laptop, Colab or Kaggle).

  python scripts/run_pipeline.py --list
  python scripts/run_pipeline.py --phase 1            # all phase-1 stages, in order
  python scripts/run_pipeline.py --stages finevip.build finevip.links
  python scripts/run_pipeline.py --all --dry-run

Stages with existing outputs are skipped (resumable); --force reruns them. Stages whose
module does not exist yet are reported as planned. Every run writes a log with the run
metadata (commit, GPU, environment) to <storage>/runs/<timestamp>-<sha>/pipeline.json.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ppc import runtime  # noqa: E402


def load(path: Path = REPO / "configs" / "pipeline.yaml") -> list[dict]:
    stages = yaml.safe_load(path.read_text())["stages"]
    names = [s["name"] for s in stages]
    if len(names) != len(set(names)):
        raise SystemExit("duplicate stage names in pipeline.yaml")
    for s in stages:
        missing = {"name", "phase", "run", "outputs"} - set(s)
        if missing:
            raise SystemExit(f"stage {s.get('name')}: missing {sorted(missing)}")
    return stages


def status(stage: dict, repo: Path = REPO) -> str:
    mod = stage.get("module")
    if mod:
        try:
            found = importlib.util.find_spec(mod) is not None
        except ModuleNotFoundError:
            found = False
        if not found:
            return "planned"
    if all((repo / o).exists() for o in stage["outputs"]):
        return "done"
    if any(not (repo / n).exists() for n in stage.get("needs", [])):
        return "waiting"
    return "todo"


def select(stages: list[dict], a: argparse.Namespace) -> list[dict]:
    if a.stages:
        unknown = set(a.stages) - {s["name"] for s in stages}
        if unknown:
            raise SystemExit(f"unknown stages: {sorted(unknown)}")
        return [s for s in stages if s["name"] in a.stages]
    if a.phase is not None:
        return [s for s in stages if s["phase"] == a.phase]
    return stages if a.all else []


def run(stages: list[dict], dry_run: bool, force: bool, repo: Path = REPO) -> list[dict]:
    meta = runtime.metadata()
    log: list[dict] = []
    cuda = bool(meta.get("cuda_available"))
    for s in stages:
        st = status(s, repo)
        entry = {"stage": s["name"], "phase": s["phase"], "before": st}
        if st == "planned":
            print(f"· {s['name']:<20} planned (Phase {s['phase']}: {s['module']} not built yet)")
        elif st == "waiting":
            missing = [n for n in s["needs"] if not (repo / n).exists()]
            every = (
                load(repo / "configs" / "pipeline.yaml") if (repo / "configs").exists() else stages
            )
            makers = {o: t["name"] for t in every for o in t["outputs"]}
            why = [
                f"{n} (from stage {makers[n]})" if n in makers else f"{n} (human step)"
                for n in missing
            ]
            print(f"… {s['name']:<20} waiting for {', '.join(why)}")
        elif st == "done" and not force:
            print(f"✓ {s['name']:<20} done (outputs exist; --force to rerun)")
        elif dry_run:
            print(f"→ {s['name']:<20} would run: {s['run']}")
        else:
            if s.get("gpu") and not cuda:
                print(f"! {s['name']:<20} expects a GPU; none found (it will be slow or fail)")
            print(f"▶ {s['name']:<20} {s['run']}", flush=True)
            t0 = time.time()
            existed = {o for o in s["outputs"] if (repo / o).exists()}
            for o in s["outputs"]:
                (repo / o).parent.mkdir(parents=True, exist_ok=True)
            rc = subprocess.run(s["run"], shell=True, cwd=repo).returncode
            entry.update(returncode=rc, seconds=round(time.time() - t0, 1))
            if rc != 0:
                for o in set(s["outputs"]) - existed:  # never leave a half-written "done" output
                    if (repo / o).is_file():
                        (repo / o).unlink()
                log.append(entry)
                print(f"✗ {s['name']} failed (exit {rc}); later stages not run")
                _write_log(meta, log, dry_run)
                raise SystemExit(rc)
            print(f"✓ {s['name']:<20} finished in {entry['seconds']} s")
        log.append(entry)
    _write_log(meta, log, dry_run)
    return log


def _write_log(meta: dict, log: list[dict], dry_run: bool) -> None:
    if dry_run or not log:
        return
    sha = (meta.get("git_sha") or "nogit")[:7]
    out = runtime.storage_root() / "runs" / f"{time.strftime('%Y%m%d-%H%M%S')}-{sha}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "pipeline.json").write_text(json.dumps({"metadata": meta, "stages": log}, indent=2))
    print(f"log: {out / 'pipeline.json'}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--phase", type=int)
    ap.add_argument("--stages", nargs="+")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    stages = load()
    if a.list:
        for s in stages:
            gpu = "GPU" if s.get("gpu") else "   "
            print(f"P{s['phase']}  {gpu}  {status(s):<8} {s['name']}")
        return
    chosen = select(stages, a)
    if not chosen:
        raise SystemExit("choose --phase N, --stages ..., --all or --list")
    run(chosen, a.dry_run, a.force)


if __name__ == "__main__":
    main()
