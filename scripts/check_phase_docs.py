"""Check that README.md, docs/phases/index.html and the phase pages agree on phase status.

Rules (from CLAUDE.md "Definition of done for a phase"):
- README phase table and the PHASES array in index.html list the same status per phase.
- At most five phases are 'current' besides P7 (a parallel start must be a logged decision:
  D-036 runs P1 and P2 together, D-039 adds P3, D-048 P4, D-052 P5, D-058 P6 — each partial).
- Every 'current' or 'done' phase has its HTML page, whose <body> carries matching
  data-phase / data-phase-status attributes.
- Every 'done' phase page contains a completion section (id="outcome") and a
  defence question bank (id="defence").
- A 'done' phase's README row links to its page.

Run: uv run python scripts/check_phase_docs.py   (also runs inside pytest)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASES_DIR = ROOT / "docs" / "phases"
STATUSES = {"planned", "current", "done"}


def readme_rows() -> dict[int, dict[str, str]]:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows: dict[int, dict[str, str]] = {}
    for line in text.splitlines():
        m = re.match(r"\|\s*P(\d)\s[^|]*\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|", line)
        if m:
            status = re.sub(r"[^a-z]", "", m.group(3).lower())
            rows[int(m.group(1))] = {"status": status, "page": m.group(4).strip()}
    return rows


def index_phases() -> dict[int, dict[str, str]]:
    text = (PHASES_DIR / "index.html").read_text(encoding="utf-8")
    out: dict[int, dict[str, str]] = {}
    for m in re.finditer(r"\{id:(\d),status:'(\w+)',.*?file:'([^']+)'", text):
        out[int(m.group(1))] = {"status": m.group(2), "file": m.group(3)}
    return out


def check() -> list[str]:
    errors: list[str] = []
    readme, index = readme_rows(), index_phases()
    if set(readme) != set(index):
        errors.append(f"phase ids differ: README {sorted(readme)} vs index.html {sorted(index)}")
    for pid in sorted(index):
        st, file = index[pid]["status"], index[pid]["file"]
        if st not in STATUSES:
            errors.append(f"P{pid}: unknown status {st!r} in index.html")
        r = readme.get(pid)
        if r and r["status"] != st:
            errors.append(f"P{pid}: README says {r['status']!r}, index.html says {st!r}")
        if st == "planned":
            continue
        page = PHASES_DIR / file
        if not page.exists():
            errors.append(f"P{pid}: status {st!r} but {page.relative_to(ROOT)} is missing")
            continue
        html = page.read_text(encoding="utf-8")
        body = re.search(r"<body[^>]*>", html)
        tag = body.group(0) if body else ""
        if f'data-phase="{pid}"' not in tag or f'data-phase-status="{st}"' not in tag:
            errors.append(
                f'P{pid}: <body> of {file} must have data-phase="{pid}" data-phase-status="{st}"'
            )
        if 'id="defence"' not in html:
            errors.append(f'P{pid}: {file} has no defence question bank (id="defence")')
        if st == "done":
            if 'id="outcome"' not in html:
                errors.append(f'P{pid}: done but {file} has no outcome section (id="outcome")')
            if r and file not in r["page"]:
                errors.append(f"P{pid}: done but README row does not link to {file}")
    # P7 (writing, W9-W38) and P8 (defence material, started early by D-079) run alongside the rest
    current = [p for p, v in index.items() if v["status"] == "current" and p not in (7, 8)]
    if len(current) > 5:
        errors.append(f"more than five current phases (besides P7 and P8): {current}")
    return errors


if __name__ == "__main__":
    errs = check()
    for e in errs:
        print("ERROR:", e)
    print("phase docs OK" if not errs else f"{len(errs)} problem(s)")
    sys.exit(1 if errs else 0)
