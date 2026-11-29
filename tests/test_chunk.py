from atlas import chunk

DOC = """# 安装

用 pipx 安装即可。

## 配置

设置 ATLAS_DB 环境变量。

```bash
atlas init
```

# 检索

BM25 和向量一起用。
"""


def test_sections_split_by_heading():
    chunks = chunk.chunk_text(DOC)
    headings = [item["heading"] for item in chunks]
    assert headings[0] == "安装"
    assert "配置" in headings
    assert "检索" in headings
    joined = "".join(item["text"] for item in chunks)
    assert "用 pipx 安装即可" in joined
    assert "BM25 和向量一起用" in joined


def test_chunks_have_size_limit():
    text = "# 长文\n\n" + ("这是一句话。" * 800)
    chunks = chunk.chunk_text(text)
    assert len(chunks) > 1
    assert all(len(item["text"]) <= chunk.TARGET + chunk.OVERLAP + 40 for item in chunks)


def test_title_for():
    assert chunk.title_for("# 你好\n\n正文", "/tmp/notes/sqlite.md") == "你好"
    assert chunk.title_for("没有标题的正文", "/tmp/notes/sqlite.md") == "/tmp/notes/sqlite.md"
