"""atlas 命令行：摄取、检索、网页、MCP。"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from typing import List, Optional

from . import __version__, db, ingest, mcp, search, web


class CliError(RuntimeError):
    pass


def _open(path: Optional[str]):
    return db.connect(path or db.default_path())


def _print_hit(index: int, hit: dict) -> None:
    heading = "  § " + hit["heading"] if hit.get("heading") else ""
    print("%2d. %s%s" % (index, hit["path"], heading))
    print("    %s" % hit["snippet"])
    print("    score %.3f · bm25 %.3f · cosine %.3f" % (hit["score"], hit["lexical"], hit["vector"]))


def cmd_init(args) -> int:
    conn = _open(args.db)
    conn.close()
    print("知识库建好了：%s" % (args.db or db.default_path()))
    return 0


def cmd_ingest(args) -> int:
    if not args.paths:
        raise CliError("至少给一个文件或目录")
    conn = _open(args.db)
    try:
        stats = ingest.ingest(conn, args.paths, verbose=args.verbose)
    finally:
        conn.close()
    print(
        "摄取完成：新增 %(added)d · 更新 %(updated)d · 未变 %(unchanged)d · 失败 %(failed)d" % stats
    )
    return 0


def cmd_search(args) -> int:
    conn = _open(args.db)
    try:
        hits = search.search(conn, args.query, limit=args.limit, mode=args.mode)
    finally:
        conn.close()
    if not hits:
        print("没找到关于「%s」的片段" % args.query)
        return 1
    for index, hit in enumerate(hits, 1):
        _print_hit(index, hit)
    return 0


def cmd_ask(args) -> int:
    conn = _open(args.db)
    try:
        hits = search.search(conn, args.query, limit=args.context, mode=args.mode)
    finally:
        conn.close()
    if not hits:
        print("知识库里还没有能回答这个问题的内容")
        return 1
    print("根据 %d 个相关片段，可能的答案：" % len(hits))
    for hit in hits[:3]:
        print("\n· %s%s" % (hit["path"], ("  § " + hit["heading"]) if hit.get("heading") else ""))
        print("  %s" % hit["snippet"])
    return 0


def cmd_docs(args) -> int:
    conn = _open(args.db)
    try:
        rows = db.docs(conn)
    finally:
        conn.close()
    if not rows:
        print("知识库还是空的，先 atlas ingest <目录>")
        return 0
    for row in rows:
        print("%4d  %-8s %5d 段  %s" % (row["id"], row["kind"], row["chunks"], row["path"]))
    return 0


def cmd_show(args) -> int:
    conn = _open(args.db)
    try:
        row = db.doc(conn, args.id) if args.id is not None else None
        if row is None and args.path:
            rows = conn.execute("SELECT * FROM docs WHERE path LIKE ?", ("%" + args.path,)).fetchall()
            if len(rows) != 1:
                raise CliError("路径要能唯一匹配到一篇文档")
            row = rows[0]
        if row is None:
            raise CliError("给个 id 或 path")
        chunks = db.chunks_of(conn, int(row["id"]))
    finally:
        conn.close()
    print("%s  (%s, %d 段)" % (row["path"], row["kind"], row["chunks"]))
    for chunk in chunks:
        if chunk["heading"]:
            print("\n## %s" % chunk["heading"])
        print(chunk["text"])
    return 0


def cmd_stats(args) -> int:
    conn = _open(args.db)
    try:
        data = db.stats(conn)
    finally:
        conn.close()
    print("知识库：%s" % (args.db or db.default_path()))
    print("  %(docs)d 篇文档 · %(chunks)d 个片段" % data)
    return 0


def cmd_rm(args) -> int:
    conn = _open(args.db)
    try:
        if args.id is not None:
            db.remove_document_id(conn, args.id)
            print("删掉了 doc #%d" % args.id)
            return 0
        if not args.path:
            raise CliError("给个 id 或 path")
        if db.remove_document(conn, args.path):
            print("删掉了 %s" % args.path)
            return 0
        raise CliError("知识库里没有这篇文档")
    finally:
        conn.close()


def cmd_serve(args) -> int:
    return web.serve(args.db or db.default_path(), host=args.host, port=args.port)


def cmd_mcp(args) -> int:
    return mcp.serve(args.db or db.default_path())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atlas", description="本地知识库：BM25 + 向量混合检索")
    parser.add_argument("--version", action="version", version="atlas %s" % __version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", default=None, help="数据库路径（默认 ~/.atlas/atlas.db）")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("init", parents=[common], help="初始化知识库")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("ingest", parents=[common], help="摄取 Markdown / 文本 / PDF")
    p.add_argument("paths", nargs="*")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("search", parents=[common], help="搜索")
    p.add_argument("query")
    p.add_argument("-n", "--limit", type=int, default=8)
    p.add_argument("--mode", choices=search.MODES, default="hybrid")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("ask", parents=[common], help="给一个问题的摘录式回答")
    p.add_argument("query")
    p.add_argument("--context", type=int, default=5)
    p.add_argument("--mode", choices=search.MODES, default="hybrid")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("docs", parents=[common], help="列出文档")
    p.set_defaults(func=cmd_docs)

    p = sub.add_parser("show", parents=[common], help="看一篇文档")
    p.add_argument("--id", type=int)
    p.add_argument("--path")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("stats", parents=[common], help="看统计")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("rm", parents=[common], help="删一篇文档")
    p.add_argument("--id", type=int)
    p.add_argument("--path")
    p.set_defaults(func=cmd_rm)

    p = sub.add_parser("serve", parents=[common], help="起本地网页")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8766)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("mcp", parents=[common], help="把知识库暴露成 MCP server（stdio）")
    p.set_defaults(func=cmd_mcp)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except (db.AtlasError, CliError, OSError) as exc:
        print("atlas: %s" % exc, file=sys.stderr)
        return 2
