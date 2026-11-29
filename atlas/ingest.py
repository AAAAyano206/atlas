"""把文件读成文本，切块，写进索引。"""

from __future__ import annotations

import os
import sqlite3
from typing import Dict, List, Sequence, Tuple

from . import chunk, db

KINDS = {".md": "markdown", ".markdown": "markdown", ".txt": "text", ".pdf": "pdf"}
MAX_BYTES = 20 * 1024 * 1024


class IngestError(db.AtlasError):
    pass


def extract_pdf(path: str) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise IngestError("读 PDF 需要 pypdf：pip install pypdf") from exc
    reader = PdfReader(path)
    parts = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n\n".join(part for part in parts if part.strip())


def read_document(path: str) -> Tuple[str, str]:
    suffix = os.path.splitext(path)[1].lower()
    if suffix not in KINDS:
        raise IngestError("暂不支持这种文件：%s" % suffix)
    if os.path.getsize(path) > MAX_BYTES:
        raise IngestError("文件太大（>20MB）：%s" % path)
    if KINDS[suffix] == "pdf":
        return "pdf", extract_pdf(path)
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return KINDS[suffix], handle.read()


def iter_files(paths: Sequence[str]) -> List[str]:
    found: List[str] = []
    for path in paths:
        target = os.path.abspath(os.path.expanduser(path))
        if os.path.isdir(target):
            for root, dirs, names in os.walk(target):
                dirs[:] = [name for name in dirs if not name.startswith(".") and name not in ("node_modules", "__pycache__")]
                for name in sorted(names):
                    if os.path.splitext(name)[1].lower() in KINDS:
                        found.append(os.path.join(root, name))
        elif os.path.isfile(target):
            found.append(target)
        else:
            raise IngestError("找不到路径：%s" % path)
    return found


def ingest(conn: sqlite3.Connection, paths: Sequence[str], verbose: bool = False) -> Dict[str, int]:
    stats = {"added": 0, "updated": 0, "unchanged": 0, "failed": 0}
    for path in iter_files(paths):
        try:
            kind, text = read_document(path)
        except Exception as exc:
            stats["failed"] += 1
            if verbose:
                print("  ✗ %s：%s" % (path, exc))
            continue
        if not text.strip():
            stats["failed"] += 1
            if verbose:
                print("  ✗ %s：没有可索引的文字" % path)
            continue
        existing = conn.execute("SELECT id, mtime, size FROM docs WHERE path = ?", (path,)).fetchone()
        info = os.stat(path)
        if existing and float(existing["mtime"]) == info.st_mtime and int(existing["size"]) == info.st_size:
            stats["unchanged"] += 1
            if verbose:
                print("  = %s（没变）" % path)
            continue
        pieces = chunk.chunk_text(text, heading=chunk.title_for(text, os.path.basename(path)))
        title = chunk.title_for(text, os.path.basename(path))
        db.replace_document(conn, path, title, kind, info.st_mtime, info.st_size, pieces)
        stats["updated" if existing else "added"] += 1
        if verbose:
            print("  + %s（%d 块）" % (path, len(pieces)))
    return stats
