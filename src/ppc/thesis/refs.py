"""Reference-list check against the VGTU guideline (D-094g).

Counts the BibTeX entries in thesis/references.bib and the pandoc citations (`@key`,
`[@key; @other]`) in the chapters, and compares them with the guideline minimums: at least
50 different sources, all cited; at least 10 from the last five years; at least 20 journal
articles. Uncited entries and citations without an entry are listed (exact match both ways).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

MIN_TOTAL = 50
MIN_RECENT = 10
RECENT_YEARS = 5
MIN_JOURNAL = 20

ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,")
YEAR = re.compile(r"\byear\s*=\s*[{\"]?\s*(\d{4})", re.IGNORECASE)
CITE = re.compile(r"(?<![\w.])@([A-Za-z0-9_][\w:.#$%&+?<>~/-]*[A-Za-z0-9_])")


@dataclass
class Entry:
    key: str
    kind: str
    year: int | None


def entries(bib: Path) -> list[Entry]:
    if not bib.is_file():
        return []
    text = bib.read_text(encoding="utf-8")
    out = []
    starts = [m for m in ENTRY.finditer(text) if m.group(1).lower() not in {"comment", "string"}]
    for k, m in enumerate(starts):
        body = text[m.end() : starts[k + 1].start() if k + 1 < len(starts) else len(text)]
        y = YEAR.search(body)
        out.append(Entry(m.group(2), m.group(1).lower(), int(y.group(1)) if y else None))
    return out


def citations(chapters: list[Path]) -> set[str]:
    keys: set[str] = set()
    for f in chapters:
        text = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf-8"), flags=re.S)  # comments
        text = re.sub(r"`[^`]*`", "", text)  # no code spans
        text = re.sub(r"\S+@\S+\.\w+", "", text)  # no e-mail addresses
        keys |= set(CITE.findall(text))
    return keys


def check(bib: Path, chapters: list[Path], today: date | None = None) -> dict:
    today = today or date.today()
    es = entries(bib)
    keys = {e.key for e in es}
    cited = citations(chapters)
    recent = [e for e in es if e.year and e.year >= today.year - RECENT_YEARS]
    journal = [e for e in es if e.kind == "article"]
    dupes = sorted({e.key for e in es if [x.key for x in es].count(e.key) > 1})
    gaps = []
    if len(keys) < MIN_TOTAL:
        gaps.append(f"{len(keys)} sources; the guideline asks for at least {MIN_TOTAL}")
    if len(recent) < MIN_RECENT:
        gaps.append(f"{len(recent)} from the last {RECENT_YEARS} years; at least {MIN_RECENT}")
    if len(journal) < MIN_JOURNAL:
        gaps.append(f"{len(journal)} journal articles; at least {MIN_JOURNAL}")
    return {
        "entries": len(keys),
        "recent": len(recent),
        "journal_articles": len(journal),
        "cited_in_text": len(cited & keys),
        "uncited_entries": sorted(keys - cited),
        "citations_without_entry": sorted(cited - keys),
        "duplicate_keys": dupes,
        "gaps": gaps,
        "ok": not gaps and not (keys - cited) and not (cited - keys) and not dupes,
    }
