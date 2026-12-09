"""Thesis chapters: placeholders, the numbers rule and the docx build (Phase 7, D-075, D-078).

Chapters are Markdown files in ``thesis/chapters/`` (built in file-name order). Two placeholders
pull values from committed result files, so no thesis number is ever typed by hand (rule 5):

    {{num:results/p5/test/evaluation.json#by_source.finevip.rq1.M4.macro_ap.estimate:.3f}}
    {{table:results/p5/tables/test/rq1_finevip.md}}

A value or table that does not exist yet renders as "not available yet" and is listed by
``check``; ``check --strict`` (the draft-v1 gate) fails on it. In the chapters listed under
``numbers_from_results`` in ``thesis/thesis.yaml`` a decimal number or percentage outside a
placeholder fails the check, and so does a placeholder that reads a validation rehearsal or an
interim-model file (they are never thesis results, D-049). Every ``D-xxx`` reference must exist
in ``docs/decisions.md``. See docs/phases/phase-07-writing.html.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

NOT_AVAILABLE = "*not available yet*"
PLACEHOLDER = re.compile(r"\{\{\s*(?P<kind>[a-z]+)\s*:\s*(?P<arg>[^{}]*?)\s*\}\}")
COMMENT = re.compile(r"<!--.*?-->", re.S)
DECISION_REF = re.compile(r"\bD-(\d{3})\b")
DECISION_ROW = re.compile(r"^\|\s*D-(\d{3})\s*\|", re.M)
# a decimal number (0.82, .82) or a percentage (82%, 82.1 %) typed into the text
TYPED_NUMBER = re.compile(r"(?<![\w.])(?:\d+\.\d+|\.\d+|\d+(?:\.\d+)?\s?%)(?![\w])")
# numbering that is not a result: "Table 5.2", "Fig. 3", "Section 4.1", "RQ1", "v1.0", "M4"
ALLOWED_BEFORE = re.compile(
    r"(?:Table|Tables|Fig\.|Figure|Figures|Section|Sections|Chapter|Eq\.|Appendix|version|"
    r"Python|v|policy-v|labels-v|splits-v|models-v|results-v|draft-v|app-v)\s*$",
    re.I,
)
NUMBER_OK = "<!-- number-ok -->"
# never thesis results (rule 1 rehearsal banner, D-049 interim model)
FORBIDDEN_IN_RESULTS = (
    re.compile(r"results/p5/(?:tables/)?val/"),
    re.compile(r"interim"),
)


@dataclass
class Issue:
    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


@dataclass
class Report:
    errors: list[Issue] = field(default_factory=list)
    missing: list[Issue] = field(default_factory=list)
    words: dict[str, int] = field(default_factory=dict)

    def ok(self, strict: bool = False) -> bool:
        return not self.errors and not (strict and self.missing)


@dataclass
class Config:
    root: Path
    chapters: Path
    numbers_from_results: list[str]
    bibliography: Path
    reference_doc: Path
    build_dir: Path
    word_targets: dict[str, int]
    title: str
    output: str = "thesis.docx"  # file name in build_dir; its suffix picks the pandoc writer

    @classmethod
    def load(cls, root: Path, path: str = "thesis/thesis.yaml") -> Config:
        raw = yaml.safe_load((root / path).read_text(encoding="utf-8")) or {}
        return cls(
            root=root,
            chapters=root / raw.get("chapters", "thesis/chapters"),
            numbers_from_results=list(raw.get("numbers_from_results", [])),
            bibliography=root / raw.get("bibliography", "thesis/references.bib"),
            reference_doc=root / raw.get("reference_doc", "thesis/reference.docx"),
            build_dir=root / raw.get("build_dir", "thesis/build"),
            word_targets={str(k): int(v) for k, v in (raw.get("word_targets") or {}).items()},
            title=str(raw.get("title", "")),
            output=str(raw.get("output", "thesis.docx")),
        )

    def chapter_files(self) -> list[Path]:
        return sorted(self.chapters.glob("*.md"))

    def is_results_chapter(self, name: str) -> bool:
        """``numbers_from_results: ["*"]`` puts every file under the numbers rule (slides)."""
        return "*" in self.numbers_from_results or name in self.numbers_from_results


def _lookup(data: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        if isinstance(data, list) and part.lstrip("-").isdigit():
            idx = int(part)
            data = data[idx] if -len(data) <= idx < len(data) else None
        elif isinstance(data, dict):
            data = data.get(part)
        else:
            return None
        if data is None:
            return None
    return data


class Resolver:
    """Turns placeholders into text; records what is missing or not allowed."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._json: dict[Path, Any] = {}

    def _source(self, rel: str) -> Path | str:
        rel = rel.strip()
        if not rel.startswith("results/") or ".." in Path(rel).parts:
            return f"placeholder source must be a file under results/: {rel!r}"
        return self.root / rel

    def _load_json(self, path: Path) -> Any:
        if path not in self._json:
            self._json[path] = json.loads(path.read_text(encoding="utf-8"))
        return self._json[path]

    def resolve(self, kind: str, arg: str) -> tuple[str, str | None, str | None]:
        """Return (text, error, missing)."""
        if kind == "num":
            m = re.fullmatch(r"(?P<path>[^#]+)#(?P<key>[^:]+)(?::(?P<fmt>.+))?", arg)
            if not m:
                return (
                    NOT_AVAILABLE,
                    f"bad num placeholder {arg!r} (file#dotted.key[:format])",
                    None,
                )
            src = self._source(m["path"])
            if isinstance(src, str):
                return NOT_AVAILABLE, src, None
            if not src.is_file():
                return NOT_AVAILABLE, None, f"{m['path'].strip()} does not exist yet"
            try:
                value = _lookup(self._load_json(src), m["key"].strip())
            except (json.JSONDecodeError, UnicodeDecodeError):
                return NOT_AVAILABLE, f"{m['path'].strip()} is not valid JSON", None
            if value is None:
                return NOT_AVAILABLE, None, f"{m['path'].strip()}#{m['key'].strip()} has no value"
            fmt = (m["fmt"] or ".3f").strip()
            try:
                return format(value, fmt), None, None
            except (TypeError, ValueError):
                return str(value), f"format {fmt!r} does not fit value {value!r}", None
        if kind == "table":
            src = self._source(arg)
            if isinstance(src, str):
                return NOT_AVAILABLE, src, None
            if not src.is_file():
                return (
                    f"*Table not available yet (`{arg.strip()}`).*",
                    None,
                    f"{arg.strip()} does not exist yet",
                )
            return src.read_text(encoding="utf-8").strip(), None, None
        return NOT_AVAILABLE, f"unknown placeholder kind {kind!r} (num or table)", None


def _strip_for_number_scan(line: str) -> str:
    line = PLACEHOLDER.sub(" ", line)
    line = re.sub(r"`[^`]*`", " ", line)  # inline code
    line = re.sub(r"<!--.*?-->", " ", line)  # comments
    line = re.sub(r"\[@[^\]]*\]|@\w[\w:-]*", " ", line)  # citations
    line = re.sub(r"\]\([^)]*\)", "]", line)  # link targets
    line = re.sub(r"^\s*#+\s*[\d.]*", "", line)  # heading numbers
    return line


def typed_numbers(text: str) -> list[tuple[int, str]]:
    """Decimal numbers and percentages typed into the text (line, token)."""
    found: list[tuple[int, str]] = []
    in_code = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
            continue
        if in_code or NUMBER_OK in line:
            continue
        scan = _strip_for_number_scan(line)
        for m in TYPED_NUMBER.finditer(scan):
            if ALLOWED_BEFORE.search(scan[: m.start()]):
                continue
            found.append((n, m.group(0).strip()))
    return found


def known_decisions(root: Path) -> set[str]:
    path = root / "docs" / "decisions.md"
    return set(DECISION_ROW.findall(path.read_text(encoding="utf-8"))) if path.is_file() else set()


def word_count(text: str) -> int:
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = PLACEHOLDER.sub(" x ", text)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    return len(re.findall(r"[A-Za-zÀ-žĄČĘĖĮŠŲŪŽąčęėįšųūž0-9][\w'\u2019-]*", text))


def process(cfg: Config) -> tuple[Report, dict[str, str]]:
    """Check every chapter and return the report plus the resolved Markdown per chapter."""
    report = Report()
    resolver = Resolver(cfg.root)
    decisions = known_decisions(cfg.root)
    resolved: dict[str, str] = {}
    files = cfg.chapter_files()
    names = {p.name for p in files}
    for name in cfg.numbers_from_results:
        if name != "*" and name not in names:
            report.errors.append(
                Issue("thesis/thesis.yaml", 1, f"numbers_from_results lists missing chapter {name}")
            )
    for path in files:
        rel = path.relative_to(cfg.root).as_posix()
        text = path.read_text(encoding="utf-8")
        results_chapter = cfg.is_results_chapter(path.name)
        report.words[path.name] = word_count(text)

        comments = [m.span() for m in COMMENT.finditer(text)]
        parts: list[str] = []
        pos = 0
        for m in PLACEHOLDER.finditer(text):
            if any(a <= m.start() < b for a, b in comments):
                continue  # placeholders inside <!-- notes --> are not resolved
            line = text.count("\n", 0, m.start()) + 1
            kind, arg = m["kind"], m["arg"]
            if results_chapter and any(p.search(arg) for p in FORBIDDEN_IN_RESULTS):
                report.errors.append(
                    Issue(
                        rel,
                        line,
                        f"{arg.strip()}: rehearsal or interim result, not a thesis result",
                    )
                )
            out, err, miss = resolver.resolve(kind, arg)
            if err:
                report.errors.append(Issue(rel, line, err))
            if miss:
                report.missing.append(Issue(rel, line, miss))
            parts += [text[pos : m.start()], out]
            pos = m.end()
        resolved[path.name] = "".join(parts) + text[pos:]
        if results_chapter:
            for line, token in typed_numbers(text):
                report.errors.append(
                    Issue(
                        rel,
                        line,
                        f"hand-typed number {token!r}: use a {{{{num:…}}}} placeholder (rule 5)",
                    )
                )
        for n, line in enumerate(text.splitlines(), 1):
            for d in DECISION_REF.findall(line):
                if d not in decisions:
                    report.errors.append(Issue(rel, n, f"D-{d} is not in docs/decisions.md"))
    return report, resolved


def build(cfg: Config, pandoc: str | None = None) -> tuple[Report, Path | None]:
    """Write build/<output>.md and, if pandoc is available, build/<output> (.docx or .pptx)."""
    report, resolved = process(cfg)
    if report.errors:
        return report, None
    cfg.build_dir.mkdir(parents=True, exist_ok=True)
    md = cfg.build_dir / f"{Path(cfg.output).stem}.md"
    head = f"---\ntitle: {json.dumps(cfg.title)}\n---\n\n" if cfg.title else ""
    md.write_text(head + "\n\n".join(t.strip() for t in resolved.values()) + "\n", encoding="utf-8")
    exe = pandoc or shutil.which("pandoc")
    if not exe:
        return report, md
    out = cfg.build_dir / cfg.output
    cmd = [exe, str(md), "-o", str(out), f"--resource-path={cfg.root}"]
    bib = cfg.bibliography
    if bib.is_file() and re.search(r"@\w+\s*\{", bib.read_text(encoding="utf-8")):
        cmd += ["--citeproc", f"--bibliography={bib}"]
    if cfg.reference_doc.is_file():
        cmd.append(f"--reference-doc={cfg.reference_doc}")
    subprocess.run(cmd, check=True)
    return report, out
