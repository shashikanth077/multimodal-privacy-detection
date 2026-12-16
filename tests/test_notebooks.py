import ast
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bn", REPO / "scripts" / "build_notebooks.py")
bn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bn)


def test_committed_notebooks_match_generator() -> None:
    for name, text in bn.render().items():
        assert (REPO / name).read_text(encoding="utf-8") == text, (
            f"{name} is out of date: run `uv run python scripts/build_notebooks.py`"
        )


def test_notebook_code_cells_are_valid_python() -> None:
    for name, text in bn.render().items():
        nb = json.loads(text)
        for cell in nb["cells"]:
            if cell["cell_type"] != "code":
                continue
            src = "".join(cell["source"])
            py = "\n".join(line for line in src.splitlines() if not line.startswith("!"))
            ast.parse(py, filename=name)


def test_notebooks_only_call_existing_scripts_and_stages() -> None:
    stages = {
        s["name"]
        for s in __import__("yaml").safe_load((REPO / "configs" / "pipeline.yaml").read_text())[
            "stages"
        ]
    }
    for text in bn.render().values():
        for cell in json.loads(text)["cells"]:
            for line in "".join(cell["source"]).splitlines():
                if "run_pipeline.py --stages" in line:
                    words = line.split("--stages", 1)[1].split()
                    flags = {w for w in words if w.startswith("--")}
                    assert flags <= {"--force", "--dry-run"}, flags  # run_pipeline's own flags
                    named = [w for w in words if not w.startswith("--")]
                    assert set(named) <= stages, named
                if line.startswith("!bash colab/"):
                    assert (REPO / line.split()[1]).exists()


def test_token_is_never_printed() -> None:
    for text in bn.render().values():
        for cell in json.loads(text)["cells"]:
            src = "".join(cell["source"])
            assert "print(token" not in src and "echo $GH_TOKEN" not in src


def test_colab_guide_lists_every_pipeline_stage() -> None:
    import re

    import yaml

    stages = [
        s["name"]
        for s in yaml.safe_load((REPO / "configs" / "pipeline.yaml").read_text())["stages"]
    ]
    html = (REPO / "docs" / "colab.html").read_text(encoding="utf-8")
    listed = re.findall(r"^ \['([a-z0-9_.]+)',\d,", html, flags=re.M)
    assert listed == stages, "docs/colab.html STAGES must mirror configs/pipeline.yaml"


def test_built_phase_pages_match_sources() -> None:
    spec = importlib.util.spec_from_file_location("bd", REPO / "scripts" / "build_docs.py")
    bd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bd)
    pages = bd.render()
    assert pages, "no page sources in docs/phases/_src"
    for name, text in pages.items():
        assert (REPO / "docs" / "phases" / name).read_text(encoding="utf-8") == text, (
            f"docs/phases/{name} is out of date: run `uv run python scripts/build_docs.py`"
        )
        assert "/*KIT:" not in text
