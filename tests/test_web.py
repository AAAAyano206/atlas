import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from atlas import db, ingest, web


@pytest.fixture()
def server(tmp_path):
    root = tmp_path / "docs"
    root.mkdir()
    (root / "w.md").write_text("# WAL\n\nSQLite 的 WAL 模式。", encoding="utf-8")
    path = str(tmp_path / "kb.db")
    conn = db.connect(path)
    ingest.ingest(conn, [str(root)])
    conn.close()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.make_handler(path))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=5)


def test_index_page(server):
    with urllib.request.urlopen("http://127.0.0.1:%d/" % server, timeout=5) as response:
        body = response.read().decode("utf-8")
    assert "atlas" in body and "/api/search" in body


def test_search_api(server):
    with urllib.request.urlopen("http://127.0.0.1:%d/api/search?q=WAL" % server, timeout=5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    assert payload["results"]
    assert payload["results"][0]["path"].endswith("w.md")
    assert "ms" in payload


def test_stats_api(server):
    with urllib.request.urlopen("http://127.0.0.1:%d/api/stats" % server, timeout=5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    assert payload["docs"] == 1 and payload["chunks"] >= 1
