from atlas import embed


def test_tokens_chinese_bigrams():
    tokens = embed.tokens("数据库检索")
    assert "数" in tokens and "据" in tokens
    assert "数据" in tokens and "据库" in tokens


def test_vector_is_normalized_and_stable():
    left = embed.vector("SQLite 的 WAL 模式")
    right = embed.vector("SQLite 的 WAL 模式")
    assert list(left) == list(right)
    assert abs(embed.cosine(left, left) - 1.0) < 1e-5
    assert 0 < sum(value * value for value in left) < 1.001


def test_similar_text_scores_higher():
    base = embed.vector("SQLite 的 WAL 模式让读写不阻塞")
    near = embed.vector("WAL 模式下 SQLite 读写不阻塞")
    far = embed.vector("今天天气不错，适合出门散步")
    assert embed.cosine(base, near) > embed.cosine(base, far)


def test_bytes_roundtrip():
    values = embed.vector("hello world")
    assert list(embed.from_bytes(embed.to_bytes(values))) == list(values)


def test_idf_table():
    table = embed.idf_table(["a b c", "a b", "a"])
    assert table["c"] > table["a"]
