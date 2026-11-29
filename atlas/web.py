"""本地 Web 搜索页：只读，127.0.0.1。"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import db, search

PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>atlas</title>
<style>
  :root { color-scheme: dark; }
  body { margin:0; background:#0f1117; color:#e7e9f1; font: 14px/1.65 -apple-system, "PingFang SC", sans-serif; }
  header { padding:22px 28px 12px; border-bottom:1px solid #1d2030; }
  h1 { margin:0 0 4px; font-size:19px; letter-spacing:.5px; }
  .sub { color:#6f7688; font-size:12px; }
  main { max-width: 860px; margin: 0 auto; padding: 20px 28px 60px; }
  .bar { display:flex; gap:8px; margin: 14px 0 6px; }
  input[type=search] { flex:1; background:#171a25; border:1px solid #262a3c; color:#e7e9f1; border-radius:9px; padding:11px 14px; font-size:14px; }
  button { background:#242842; color:#cfd4ea; border:0; border-radius:9px; padding:0 16px; cursor:pointer; }
  select { background:#171a25; color:#cfd4ea; border:1px solid #262a3c; border-radius:9px; padding:0 8px; }
  .hit { padding:14px 0; border-bottom:1px solid #191c29; }
  .path { color:#8fb7ff; font-size:12px; }
  .head { color:#c9a7ff; font-size:12px; }
  .snip { color:#aab0c4; margin:6px 0 0; }
  mark { background:#3a3a12; color:#ffe9a8; border-radius:3px; padding:0 1px; }
  .score { color:#5c6379; font-size:11px; }
</style></head><body>
<header><h1>atlas <span class="sub">本地知识库</span></h1>
<div class="sub" id="stats"></div></header>
<main>
  <form class="bar" id="form">
    <input id="q" type="search" placeholder="搜点什么…（回车）" autofocus>
    <select id="mode"><option value="hybrid">混合</option><option value="bm25">关键词</option><option value="vector">向量</option></select>
    <button>搜索</button>
  </form>
  <div class="sub" id="meta"></div>
  <div id="hits"></div>
</main>
<script>
const hits = document.getElementById("hits");
const meta = document.getElementById("meta");
function esc(s){return String(s||"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
async function loadStats(){
  const r = await fetch("/api/stats"); const d = await r.json();
  document.getElementById("stats").textContent = `${d.docs} 篇文档 · ${d.chunks} 个片段 · ${d.chars} 字`;
}
async function run(){
  const q = document.getElementById("q").value.trim();
  if (!q) return;
  const mode = document.getElementById("mode").value;
  const r = await fetch(`/api/search?q=${encodeURIComponent(q)}&mode=${mode}`);
  const d = await r.json();
  meta.textContent = `${d.results.length} 条结果 · ${d.ms} ms · ${d.mode}`;
  hits.innerHTML = d.results.map(h => `<div class="hit">
    <div><span class="path">${esc(h.path)}</span>${h.heading ? ` <span class="head">§ ${esc(h.heading)}</span>` : ""}</div>
    <div class="snip">${esc(h.snippet)}</div>
    <div class="score">score ${h.score.toFixed(3)} · bm25 ${h.lexical.toFixed(3)} · cosine ${h.vector.toFixed(3)}</div>
  </div>`).join("") || '<div class="sub">没找到，换个词试试</div>';
}
document.getElementById("form").addEventListener("submit", e => { e.preventDefault(); run(); });
loadStats();
const initial = new URLSearchParams(location.search).get("q");
if (initial) { document.getElementById("q").value = initial; run(); }
</script>
</body></html>
"""


def make_handler(db_path: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "atlas-web"

        def log_message(self, *args) -> None:
            pass

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload: object, status: int = 200) -> None:
            self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            conn = db.connect(db_path)
            try:
                if parsed.path == "/api/stats":
                    payload = db.stats(conn)
                    payload["chars"] = sum(len(row[1]) for row in conn.execute("SELECT id, text FROM chunks"))
                    self._json(payload)
                    return
                if parsed.path == "/api/search":
                    query = parse_qs(parsed.query).get("q", [""])[0].strip()
                    mode = parse_qs(parsed.query).get("mode", ["hybrid"])[0]
                    if not query:
                        self._json({"results": [], "ms": 0, "mode": mode})
                        return
                    import time

                    started = time.time()
                    results = search.search(conn, query, limit=12, mode=mode if mode in search.MODES else "hybrid")
                    self._json(
                        {
                            "results": results,
                            "ms": round((time.time() - started) * 1000),
                            "mode": mode,
                        }
                    )
                    return
                self._json({"error": "not found"}, status=404)
            finally:
                conn.close()

    return Handler


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8766) -> int:
    httpd = ThreadingHTTPServer((host, port), make_handler(db_path))
    print("atlas 网页：http://%s:%d  （Ctrl-C 退出）" % (host, port))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
