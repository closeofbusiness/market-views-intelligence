"""The document store: files named by content, and one SQLite table that says where each came from."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .http import Client, Refused

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,        -- sha256 of the file
    bank_id TEXT NOT NULL,               -- key in config/banks.yaml
    source_url TEXT NOT NULL,
    title TEXT,
    path TEXT NOT NULL,                  -- relative to the data folder
    bytes INTEGER NOT NULL,
    content_type TEXT,
    fetched_at TEXT NOT NULL,
    as_of_date TEXT,                     -- the date the document states; empty until you read it
    doc_class TEXT,                      -- empty until your classifier fills it
    class_evidence TEXT
);
CREATE TABLE IF NOT EXISTS fetch_log (
    at TEXT NOT NULL, bank_id TEXT NOT NULL, url TEXT,
    outcome TEXT NOT NULL,               -- stored | already_held | held_by_other | refused | route_failed | error
    detail TEXT
);
"""
MAX_BYTES = 300 * 1024 * 1024
SUFFIX = {"pdf": ".pdf", "html": ".html"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def kind_of(path: Path) -> str | None:
    """pdf or html from the bytes. The Content-Type header is often wrong."""
    with path.open("rb") as fh:
        head = fh.read(1024)
    if head.startswith(b"%PDF-"):
        return "pdf"
    text = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return "html" if text.startswith((b"<!doctype html", b"<html", b"<?xml")) else None


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        (self.root / "files").mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "documents.db")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def log(self, bank_id, url, outcome, detail=None) -> str:
        with self.db:
            self.db.execute("INSERT INTO fetch_log VALUES (?,?,?,?,?)",
                            (now(), bank_id, url, outcome, detail))
        return outcome

    def seen(self, url: str) -> bool:
        return self.db.execute("SELECT 1 FROM documents WHERE source_url = ?",
                               (url,)).fetchone() is not None

    def path_of(self, url: str) -> Path | None:
        row = self.db.execute("SELECT path FROM documents WHERE source_url = ?", (url,)).fetchone()
        return self.root / row["path"] if row else None

    def fetch(self, client: Client, url: str, *, bank_id: str, title: str | None = None,
              body: bytes | None = None) -> str:
        """Download (or take `body`, a page the browser already read), check, then keep.
        A bad file never reaches the store."""
        fd, name = tempfile.mkstemp(dir=self.root, prefix=".part-")
        tmp = Path(name)
        try:
            digest, size = hashlib.sha256(), 0
            resp = client.get(url, stream=True) if body is None else None
            try:
                with os.fdopen(fd, "wb") as fh:
                    fd = -1
                    for chunk in resp.iter_content(64 * 1024) if resp else [body]:
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise Refused(f"larger than {MAX_BYTES} bytes: {url}")
                        digest.update(chunk)
                        fh.write(chunk)
            finally:
                if resp:
                    resp.close()
            doc_id = digest.hexdigest()
            kind = kind_of(tmp)
            if kind is None:
                raise Refused(f"neither PDF nor HTML: {url}")
            if kind == "html" and url.split("?")[0].lower().endswith(".pdf"):
                raise Refused(f"a web page came back instead of the PDF: {url}")
            held = self.db.execute("SELECT bank_id, path FROM documents WHERE document_id = ?",
                                   (doc_id,)).fetchone()
            if held and held["bank_id"] != bank_id:
                # The same file from two banks is a question for a person, not for a rule.
                return self.log(bank_id, url, "held_by_other", held["bank_id"])
            rel = f"files/{doc_id[:2]}/{doc_id}{SUFFIX[kind]}"
            final = self.root / rel
            if held and final.exists():
                return self.log(bank_id, url, "already_held", doc_id)
            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, final)
            if held:
                return self.log(bank_id, url, "stored", f"{doc_id} (file restored)")
            with self.db:
                self.db.execute(
                    "INSERT INTO documents (document_id, bank_id, source_url, title, path, bytes,"
                    " content_type, fetched_at) VALUES (?,?,?,?,?,?,?,?)",
                    (doc_id, bank_id, url, title, rel, size, resp.headers.get("Content-Type") if resp else "text/html", now()))
            return self.log(bank_id, url, "stored", doc_id)
        finally:
            if fd != -1:
                os.close(fd)
            tmp.unlink(missing_ok=True)

    def unclassified(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM documents WHERE doc_class IS NULL ORDER BY fetched_at, document_id")]

    def set_class(self, document_id: str, doc_class: str, *, as_of_date: str | None = None,
                  evidence: dict | None = None) -> None:
        """Your classifier's answer."""
        with self.db:
            self.db.execute(
                "UPDATE documents SET doc_class = ?, class_evidence = ?, as_of_date = ? WHERE document_id = ?",
                (doc_class, json.dumps(evidence or {}, ensure_ascii=False), as_of_date, document_id))
