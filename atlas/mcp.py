"""MCP server（stdio JSON-RPC 2.0）：让 Claude/其他 agent 直接搜本地知识库。"""

from __future__ import annotations

import json
import sys
from typing import Dict, List, Optional, TextIO

from . import __version__, db, search

PROTOCOL = "2024-11-05"

TOOLS: List[Dict[str, object]] = [
    {
        "name": "search_knowledge",
        "description": "在本地知识库里做混合检索（BM25 + 向量），返回最相关的片段。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索词"},
                "limit": {"type": "integer", "description": "返回条数，默认 8", "minimum": 1, "maximum": 30},
                "mode": {"type": "string", "enum": ["hybrid", "bm25", "vector"], "description": "检索模式"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_document",
        "description": "按路径或 id 取一篇文档的完整正文与元信息。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文档路径（可只给结尾一段）"},
                "id": {"type": "integer", "description": "文档 id"},
            },
        },
    },
]


class McpError(RuntimeError):
    pass


def _result(mid, payload) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "result": payload}


def _error(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _text(payload: object) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}], "isError": False}


def find_document(conn, path: Optional[str], doc_id: Optional[int]):
    if doc_id is not None:
        row = db.doc(conn, int(doc_id))
        return row
    if path:
        rows = conn.execute("SELECT * FROM docs WHERE path LIKE ?", ("%" + path,)).fetchall()
        if len(rows) == 1:
            return db.doc(conn, int(rows[0]["id"]))
        if len(rows) > 1:
            raise McpError("路径匹配到 %d 篇，请写得更具体" % len(rows))
    raise McpError("找不到这篇文档")


def handle(conn, message: Dict[str, object]) -> Optional[Dict[str, object]]:
    method = str(message.get("method") or "")
    mid = message.get("id")
    params = message.get("params") or {}
    if not isinstance(params, dict):
        params = {}
    if method == "initialize":
        return _result(
            mid,
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "atlas", "version": __version__},
            },
        )
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _result(mid, {})
    if method == "tools/list":
        return _result(mid, {"tools": TOOLS})
    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _error(mid, -32602, "arguments 必须是对象")
        try:
            if name == "search_knowledge":
                query = str(args.get("query") or "").strip()
                if not query:
                    return _error(mid, -32602, "query 不能为空")
                limit = int(args.get("limit") or 8)
                mode = str(args.get("mode") or "hybrid")
                if mode not in search.MODES:
                    mode = "hybrid"
                return _result(mid, _text(search.search(conn, query, limit=limit, mode=mode)))
            if name == "get_document":
                row = find_document(conn, args.get("path"), args.get("id"))
                text = "\n\n".join(chunk["text"] for chunk in db.chunks_of(conn, int(row["id"])))
                return _result(
                    mid,
                    _text({"path": row["path"], "title": row["title"], "kind": row["kind"], "chunks": row["chunks"], "text": text}),
                )
            return _error(mid, -32601, "未知工具：%s" % name)
        except (db.DbError, McpError) as exc:
            return _result(mid, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
    if method.startswith("notifications/"):
        return None
    return _error(mid, -32601, "未知方法：%s" % method)


def serve(db_path: str, stdin: TextIO = None, stdout: TextIO = None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    conn = db.connect(db_path)
    try:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            response = handle(conn, message)
            if response is not None:
                stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                stdout.flush()
    finally:
        conn.close()
    return 0
