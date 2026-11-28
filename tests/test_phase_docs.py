import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_phase_docs", Path(__file__).resolve().parents[1] / "scripts" / "check_phase_docs.py"
)
check_phase_docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_phase_docs)


def test_readme_roadmap_and_phase_pages_agree() -> None:
    assert check_phase_docs.check() == []
