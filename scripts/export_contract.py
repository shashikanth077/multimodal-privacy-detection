"""Write the API contract (OpenAPI JSON) into the web app, where a Vitest test checks that the
TypeScript types in web/src/api/types.ts still match it.

  uv run python scripts/export_contract.py          # write web/src/types/openapi.json
  uv run python scripts/export_contract.py --check  # fail if it is out of date (CI)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
OUT = REPO / "web" / "src" / "types" / "openapi.json"


def render() -> str:
    from ppc.api.main import app

    spec = app.openapi()
    spec["info"]["version"] = "contract"  # keep the file stable across app version bumps
    return json.dumps(spec, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    text = render()
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit("web/src/types/openapi.json is out of date: run scripts/export_contract.py")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
