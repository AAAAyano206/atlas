import json

from atlas import db, ingest, mcp


def make_conn(tmp_path):
    root = tmp_path / "docs"
    root.mkdir()
    (root / "sqlite.md").write_text("# SQLite\n\nWAL 模式让读写不阻塞。", encoding="utf-8")
    conn = db.connect(str(tmp_path / "kb.db"))
    ingest.ingest(conn, [str(root)])
    return conn


def test_initialize_and_tools(tmp_path):
    conn = make_conn(tmp_path)
    init = mcp.handle(conn, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "atlas"
    assert init["result"]["protocolVersion"] == mcp.PROTOCOL
    names = [tool["name"] for tool in mcp.handle(conn, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
    assert names == ["search_knowledge", "get_document"]
    assert mcp.handle(conn, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    conn.close()


def test_tool_call_search_and_document(tmp_path):
    conn = make_conn(tmp_path)
    response = mcp.handle(
        conn,
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_knowledge", "arguments": {"query": "WAL"}}},
    )
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload and "sqlite.md" in payload[0]["path"]
    doc = mcp.handle(
        conn,
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_document", "arguments": {"path": "sqlite.md"}}},
    )
    text = json.loads(doc["result"]["content"][0]["text"])
    assert "WAL" in text["text"] and text["kind"] == "markdown"
    conn.close()


def test_unknown_tool_and_method(tmp_path):
    conn = make_conn(tmp_path)
    bad = mcp.handle(conn, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "nope"}})
    assert bad["error"]["code"] == -32601
    unknown = mcp.handle(conn, {"jsonrpc": "2.0", "id": 6, "method": "nope"})
    assert unknown["error"]["code"] == -32601
    conn.close()
