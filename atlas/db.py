"""SQLite + FTS5：文档、块、向量。"""

from __future__ import annotations

import array
import json
import os
import sqlite3
import time
from typing import Dict, List, Optional, Sequence

from . import embed

DEFAULT_DB = os.path.join(os.path.expanduser("~"), ".atlas", "atlas.db")


class AtlasError(RuntimeError):
    pass


def default_path() -> str:
    return os.environ.get("ATLAS_DB") or DEFAULT_DB


def connect(path: Optional[str] = None) -> sqlite3.Connection:
    path = path or default_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY,
            path TEXT UNIQUE NOT NULL,
            title TEXT,
            kind TEXT,
            mtime REAL,
            size INTEGER,
            chunks INTEGER,
            ingested_at TEXT
        );
        CREATE TABLE IF NOT EXISTS chunks(
            id INTEGER PRIMARY KEY,
            doc_id INTEGER NOT NULL,
            ord INTEGER,
            heading TEXT,
            text TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
            text, chunk_id UNINDEXED, doc_id UNINDEXED
        );
        CREATE TABLE IF NOT EXISTS vectors(
            chunk_id INTEGER PRIMARY KEY,
            dim INTEGER,
            data BLOB
        );
        CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
        """
    )
    return conn


def replace_document(
    conn: sqlite3.Connection,
    path: str,
    title: str,
    kind: str,
    mtime: float,
    size: int,
    chunks: Sequence[Dict[str, str]],
    idf: Optional[Dict[str, float]] = None,
) -> int:
    old = conn.execute("SELECT id FROM docs WHERE path = ?", (path,)).fetchone()
    if old:
        remove_document_id(conn, int(old["id"]))
    cursor = conn.execute(
        "INSERT INTO docs(path, title, kind, mtime, size, chunks, ingested_at) VALUES (?,?,?,?,?,?,?)",
        (path, title, kind, mtime, size, len(chunks), time.strftime("%Y-%m-%dT%H:%M:%S")),
    )
    doc_id = int(cursor.lastrowid)
    for index, chunk in enumerate(chunks):
        text = chunk["text"]
        heading = chunk.get("heading") or ""
        chunk_cursor = conn.execute(
            "INSERT INTO chunks(doc_id, ord, heading, text) VALUES (?,?,?,?)",
            (doc_id, index, heading, text),
        )
        chunk_id = int(chunk_cursor.lastrowid)
        searchable = text + " " + " ".join(embed.tokens(heading + "\n" + text))
        conn.execute(
            "INSERT INTO fts(text, chunk_id, doc_id) VALUES (?,?,?)", (searchable, chunk_id, doc_id)
        )
        values = embed.vector(heading + "\n" + text, idf)
        conn.execute(
            "INSERT INTO vectors(chunk_id, dim, data) VALUES (?,?,?)",
            (chunk_id, embed.DIM, embed.to_bytes(values)),
        )
    conn.commit()
    return doc_id


def remove_document_id(conn: sqlite3.Connection, doc_id: int) -> None:
    conn.execute("DELETE FROM fts WHERE doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM vectors WHERE chunk_id IN (SELECT id FROM chunks WHERE doc_id = ?)", (doc_id,))
    conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM docs WHERE id = ?", (doc_id,))
    conn.commit()


def remove_document(conn: sqlite3.Connection, path: str) -> bool:
    row = conn.execute("SELECT id FROM docs WHERE path = ?", (path,)).fetchone()
    if not row:
        return False
    remove_document_id(conn, int(row["id"]))
    return True


def docs(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM docs ORDER BY path"))


def doc(conn: sqlite3.Connection, doc_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM docs WHERE id = ?", (doc_id,)).fetchone()
    if not row:
        raise AtlasError("没有这个文档：%s" % doc_id)
    return row


def chunks_of(conn: sqlite3.Connection, doc_id: int) -> List[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM chunks WHERE doc_id = ? ORDER BY ord", (doc_id,)))


def stats(conn: sqlite3.Connection) -> Dict[str, int]:
    return {
        "docs": int(conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]),
        "chunks": int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]),
        "vectors": int(conn.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]),
    }


def all_vectors(conn: sqlite3.Connection) -> List[tuple]:
    rows = conn.execute(
        "SELECT v.chunk_id, v.data, c.doc_id, c.heading, c.text, d.path, d.title "
        "FROM vectors v JOIN chunks c ON c.id = v.chunk_id JOIN docs d ON d.id = c.doc_id"
    ).fetchall()
    return [(int(row["chunk_id"]), embed.from_bytes(row["data"]), row) for row in rows]


def chunk_text(conn: sqlite3.Connection, chunk_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT c.*, d.path, d.title FROM chunks c JOIN docs d ON d.id = c.doc_id WHERE c.id = ?",
        (chunk_id,),
    ).fetchone()
