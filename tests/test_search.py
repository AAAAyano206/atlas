import pytest

from atlas import db, ingest, search


@pytest.fixture()
def conn(tmp_path):
    root = tmp_path / "docs"
    (root).mkdir()
    (root / "sqlite.md").write_text(
        "# SQLite\n\nWAL 模式让读写不互相阻塞，适合本地应用。\n\n## FTS5\n\n中文需要 trigram 分词器。",
        encoding="utf-8",
    )
    (root / "cook.md").write_text("# 番茄炒蛋\n\n先炒蛋，再下番茄，加盐。", encoding="utf-8")
    (root / "search.md").write_text("# 检索\n\nBM25 是关键词检索，向量检索看语义。", encoding="utf-8")
    connection = db.connect(str(tmp_path / "test.db"))
    ingest.ingest(connection, [str(root)])
    yield connection
    connection.close()


def test_bm25_finds_keyword(conn):
    hits = search.search(conn, "trigram", mode="bm25")
    assert hits and hits[0]["path"].endswith("sqlite.md")
    assert hits[0]["lexical"] > 0


def test_vector_finds_related_chunk(conn):
    hits = search.search(conn, "语义 向量", mode="vector")
    assert hits
    assert any(hit["path"].endswith("search.md") for hit in hits[:3])


def test_hybrid_prefers_both(conn):
    hits = search.search(conn, "SQLite WAL", mode="hybrid")
    assert hits[0]["path"].endswith("sqlite.md")
    assert hits[0]["score"] > 0
    assert hits[0]["vector"] >= 0


def test_limit_and_empty(conn):
    assert len(search.search(conn, "番茄", limit=1)) == 1
    assert search.search(conn, "完全不存在的词xyzzy") == []


def test_fts_query_escapes(conn):
    hits = search.search(conn, '"quoted" AND (x)', mode="bm25")
    assert isinstance(hits, list)
