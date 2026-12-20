"""Analysis history in SQLite — metadata only (D-065).

What is stored per analysis: a random id, the time, the served model / mock flag, the policy
version, the detector variant, policy on/off, the final action, and per category its score,
threshold, action and rule id. What is NEVER stored: the image, the caption, any hash or
fingerprint of either, caption spans or image regions, the client's IP, or any request header
except a SHA-256 of the browser's random history key.

What the metadata can still reveal (D-095): a category's score and rule id show that the post was
flagged for that category, and a caption rule id (`C…`, score 1.0) shows that the caption contained
a listed word of that category (e.g. health). The words themselves are never stored.

Scoping: the web app creates a random key per browser (`X-PPC-Client`) and sends it with
history requests. The database keeps only its SHA-256, so a stolen database cannot be used to
read another browser's list. This is separation, not authentication: anyone holding the key
can read that list. Nothing is saved unless the request opts in (`save_history=true`).

Retention: rows older than PPC_HISTORY_DAYS (default 30) are deleted on every write and read.
History is off when PPC_HISTORY_DB is unset.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from ppc.api.schemas import AnalyzeResponse
from ppc.policy.schema import Action

CLIENT_HEADER = "X-PPC-Client"
CLIENT_RE = re.compile(r"^[A-Za-z0-9-]{16,64}$")
MAX_PAGE = 100

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    client TEXT NOT NULL,
    created_at TEXT NOT NULL,
    mock INTEGER NOT NULL,
    model TEXT,
    policy_version TEXT NOT NULL,
    detector TEXT NOT NULL,
    policy_on INTEGER NOT NULL,
    action TEXT NOT NULL,
    top_category TEXT,
    top_score REAL,
    categories TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_client_time ON analyses (client, created_at);
"""


class HistoryCategory(BaseModel):
    category: str
    risk: str
    score: float
    threshold: float | None
    action: Action
    rule_id: str | None


class HistoryItem(BaseModel):
    id: str
    created_at: str
    mock: bool
    model: str | None
    policy_version: str
    detector: str
    policy_on: bool
    action: Action
    top_category: str | None
    top_score: float | None
    categories: list[HistoryCategory]


class HistoryPage(BaseModel):
    enabled: bool
    retention_days: int
    total: int
    items: list[HistoryItem]


class HistoryStatus(BaseModel):
    enabled: bool
    retention_days: int
    stored_fields: list[str] = Field(
        default_factory=lambda: list(HistoryItem.model_fields),
        description="every field kept per analysis; no image, caption or hash of either",
    )


def client_key(request: Request) -> str | None:
    """SHA-256 of the browser's random history key, or None if absent / malformed."""
    raw = request.headers.get(CLIENT_HEADER, "")
    if not CLIENT_RE.fullmatch(raw):
        return None
    return hashlib.sha256(raw.encode()).hexdigest()


class History:
    def __init__(self, path: str, days: int = 30):
        self.enabled = bool(path)
        self.days = days
        self.path = path
        self._lock = threading.Lock()
        if self.enabled:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with self._db() as db:
                db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            db = sqlite3.connect(self.path, timeout=5)
            try:
                db.row_factory = sqlite3.Row
                yield db
                db.commit()
            finally:
                db.close()

    def status(self) -> HistoryStatus:
        return HistoryStatus(enabled=self.enabled, retention_days=self.days)

    def _purge(self, db: sqlite3.Connection) -> None:
        cutoff = (datetime.now(UTC) - timedelta(days=self.days)).isoformat()
        db.execute("DELETE FROM analyses WHERE created_at < ?", (cutoff,))

    def require(self, request: Request) -> str:
        if not self.enabled:
            raise HTTPException(503, "history is switched off on this server")
        key = client_key(request)
        if key is None:
            raise HTTPException(400, f"{CLIENT_HEADER} header missing or malformed")
        return key

    def save(self, client: str, res: AnalyzeResponse) -> str:
        cats = [
            HistoryCategory(
                category=c.category,
                risk=c.risk,
                score=c.score,
                threshold=c.threshold,
                action=c.action,
                rule_id=c.rule_id,
            ).model_dump()
            for c in res.categories
        ]
        top = max(res.categories, key=lambda c: c.score, default=None)
        item_id = uuid.uuid4().hex
        with self._db() as db:
            self._purge(db)
            db.execute(
                "INSERT INTO analyses VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    item_id,
                    client,
                    datetime.now(UTC).isoformat(),
                    int(res.mock),
                    res.model,
                    res.policy_version,
                    res.detector,
                    int(res.policy_on),
                    res.action,
                    top.category if top and top.detected else None,
                    top.score if top and top.detected else None,
                    json.dumps(cats),
                ),
            )
        return item_id

    @staticmethod
    def _item(row: sqlite3.Row) -> HistoryItem:
        return HistoryItem(
            id=row["id"],
            created_at=row["created_at"],
            mock=bool(row["mock"]),
            model=row["model"],
            policy_version=row["policy_version"],
            detector=row["detector"],
            policy_on=bool(row["policy_on"]),
            action=row["action"],
            top_category=row["top_category"],
            top_score=row["top_score"],
            categories=json.loads(row["categories"]),
        )

    def page(
        self,
        client: str,
        q: str = "",
        action: str | None = None,
        detector: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> HistoryPage:
        where, args = ["client = ?"], [client]
        if action:
            where.append("action = ?")
            args.append(action)
        if detector:
            where.append("detector = ?")
            args.append(detector)
        if q:  # search the stored metadata only: categories, rule ids, model, policy version
            where.append("(categories LIKE ? OR model LIKE ? OR policy_version LIKE ?)")
            like = f"%{q[:64]}%"
            args += [like, like, like]
        sql_where = " AND ".join(where)
        with self._db() as db:
            self._purge(db)
            total = db.execute(f"SELECT COUNT(*) FROM analyses WHERE {sql_where}", args).fetchone()[
                0
            ]
            rows = db.execute(
                f"SELECT * FROM analyses WHERE {sql_where} "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                [*args, max(1, min(limit, MAX_PAGE)), max(0, offset)],
            ).fetchall()
        return HistoryPage(
            enabled=True,
            retention_days=self.days,
            total=total,
            items=[self._item(r) for r in rows],
        )

    def get(self, client: str, item_id: str) -> HistoryItem:
        with self._db() as db:
            self._purge(db)
            row = db.execute(
                "SELECT * FROM analyses WHERE client = ? AND id = ?", (client, item_id)
            ).fetchone()
        if row is None:
            raise HTTPException(404, "no such history entry")
        return self._item(row)

    def delete(self, client: str, item_id: str | None = None) -> int:
        with self._db() as db:
            if item_id is None:
                cur = db.execute("DELETE FROM analyses WHERE client = ?", (client,))
            else:
                cur = db.execute(
                    "DELETE FROM analyses WHERE client = ? AND id = ?", (client, item_id)
                )
            return cur.rowcount
