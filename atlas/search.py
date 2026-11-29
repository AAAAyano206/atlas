"""检索：BM25 与向量各自打分，再按名次融合。"""

from __future__ import annotations

import re
import sqlite3
from typing import Dict, List, Optional

from . import db, embed

MODES = ("hybrid", "bm25", "vector")
CANDIDATES = 40
MIN_COS = 0.12


def _fts_query(query: str) -> str:
    pieces = [piece for piece in embed.tokens(query) if piece]
    if not pieces:
        return '""'
    seen = []
    for piece in pieces:
        if piece not in seen:
            seen.append(piece)
    return " OR ".join('"%s"' % piece.replace('"', "") for piece in seen[:32])


def _snippet(text: str, query: str, width: int = 220) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    needle = (query or "").strip().lower()
    position = flat.lower().find(needle.split()[0]) if needle else -1
    if position < 0:
        return flat[:width] + ("…" if len(flat) > width else "")
    start = max(0, position - width // 3)
    end = min(len(flat), start + width)
    piece = flat[start:end]
    return ("…" if start else "") + piece + ("…" if end < len(flat) else "")


def _row(conn: sqlite3.Connection, chunk_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT c.id, c.heading, c.text, c.doc_id, d.path, d.title "
        "FROM chunks c JOIN docs d ON d.id = c.doc_id WHERE c.id = ?",
        (chunk_id,),
    ).fetchone()


def lexical(conn: sqlite3.Connection, query: str, limit: int = CANDIDATES, doc_id: Optional[int] = None) -> List[sqlite3.Row]:
    try:
        rows = conn.execute(
            "SELECT chunk_id, bm25(fts) AS score FROM fts WHERE fts MATCH ? ORDER BY score LIMIT ?",
            (_fts_query(query), limit * 3),
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    result = []
    for row in rows:
        chunk_id = int(row["chunk_id"])
        item = _row(conn, chunk_id)
        if item is None:
            continue
        if doc_id is not None and int(item["doc_id"]) != doc_id:
            continue
        result.append((chunk_id, float(row["score"]), item))
        if len(result) >= limit:
            break
    return result


def semantic(conn: sqlite3.Connection, query: str, limit: int = CANDIDATES, doc_id: Optional[int] = None) -> List[sqlite3.Row]:
    qvec = embed.vector(query)
    scored = []
    for chunk_id, values, row in db.all_vectors(conn):
        if doc_id is not None and int(row["doc_id"]) != doc_id:
            continue
        score = embed.cosine(qvec, values)
        if score > MIN_COS:
            scored.append((chunk_id, score, row))
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]


def search(
    conn: sqlite3.Connection,
    query: str,
    limit: int = 8,
    mode: str = "hybrid",
    doc_id: Optional[int] = None,
) -> List[Dict[str, object]]:
    if mode not in MODES:
        raise db.AtlasError("未知检索模式：%s" % mode)
    lex = lexical(conn, query, doc_id=doc_id)
    vec = semantic(conn, query, doc_id=doc_id)
    results: Dict[int, Dict[str, object]] = {}
    terms = []
    for piece in embed.tokens(query):
        if piece and piece not in terms:
            terms.append(piece)
    lex_score = {}
    lex = [
        (chunk_id, bm25_score, row)
        for chunk_id, bm25_score, row in lex
        if len(terms) < 4
        or sum(1 for term in terms if term in str(row["text"]).lower()) / float(len(terms)) >= 0.34
    ]
    for chunk_id, bm25_score, row in lex:
        text = str(row["text"]).lower()
        matched = sum(1 for term in terms if term in text)
        coverage = matched / float(len(terms) or 1)
        strength = abs(bm25_score) / (1.0 + abs(bm25_score))
        lex_score[chunk_id] = 0.55 * coverage + 0.45 * strength
    vec = [(chunk_id, score, row) for chunk_id, score, row in vec if float(score) >= 0.3]
    vec_score = {chunk_id: max(0.0, float(score)) for chunk_id, score, _row in vec}

    for chunk_id, score, row in lex + vec:
        item = results.get(chunk_id)
        if item is None:
            item = {
                "chunk_id": chunk_id,
                "doc_id": int(row["doc_id"]),
                "path": row["path"],
                "title": row["title"],
                "heading": row["heading"],
                "snippet": _snippet(row["text"], query),
                "lexical": 0.0,
                "vector": 0.0,
            }
            results[chunk_id] = item
        item["lexical"] = max(float(item["lexical"]), lex_score.get(chunk_id, 0.0))
        item["vector"] = max(float(item["vector"]), vec_score.get(chunk_id, 0.0))

    for chunk_id, item in results.items():
        if mode == "bm25":
            item["score"] = item["lexical"]
        elif mode == "vector":
            item["score"] = item["vector"]
        else:
            item["score"] = 0.6 * float(item["lexical"]) + 0.4 * float(item["vector"])
    ordered = sorted(results.values(), key=lambda item: float(item["score"]), reverse=True)
    return ordered[:limit]
