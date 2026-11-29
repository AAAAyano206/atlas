# Changelog

## v0.1.0 — 2026-11-29

第一个版本。

- 摄取 Markdown / 纯文本 / PDF（pypdf），按标题与段落切块，长段落按标点断开并保留 120 字重叠
- SQLite FTS5 做 BM25 关键词检索
- 256 维哈希词袋向量（中文单字 + 二元组，子线性词频 + IDF），余弦检索
- 混合检索：0.6 × 排名归一化 BM25 + 0.4 × 余弦
- CLI：init / ingest / search / ask / docs / show / stats / rm / serve / mcp
- 本地网页：搜索框 + 三种模式切换 + 延迟统计
- MCP server（stdio JSON-RPC 2.0）：`search_knowledge`、`get_document`
- 26 个测试覆盖切块、向量、检索、摄取、MCP 与网页
