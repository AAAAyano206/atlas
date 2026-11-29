import pytest

from atlas import db, ingest


def test_ingest_mixed_tree(tmp_path):
    root = tmp_path / "docs"
    (root / "sub").mkdir(parents=True)
    (root / "a.md").write_text("# 标题\n\n内容 A", encoding="utf-8")
    (root / "sub" / "b.txt").write_text("纯文本 B", encoding="utf-8")
    (root / "skip.bin").write_bytes(b"\x00\x01")
    conn = db.connect(str(tmp_path / "atlas.db"))
    stats = ingest.ingest(conn, [str(root)])
    assert stats["added"] == 2
    assert stats["failed"] == 0
    assert {row["path"] for row in db.docs(conn)} == {str(root / "a.md"), str(root / "sub" / "b.txt")}
    again = ingest.ingest(conn, [str(root)])
    assert again["unchanged"] == 2
    assert again["added"] == 0
    conn.close()


def test_modified_file_updates(tmp_path):
    note = tmp_path / "note.md"
    note.write_text("# 一\n\n老内容", encoding="utf-8")
    conn = db.connect(str(tmp_path / "atlas.db"))
    ingest.ingest(conn, [str(note)])
    note.write_text("# 一\n\n新内容加长一点", encoding="utf-8")
    stats = ingest.ingest(conn, [str(note)])
    assert stats["updated"] == 1
    assert len(db.docs(conn)) == 1
    row = db.docs(conn)[0]
    text = "\n".join(chunk["text"] for chunk in db.chunks_of(conn, int(row["id"])))
    assert "新内容" in text
    conn.close()


def test_missing_path_fails(tmp_path):
    conn = db.connect(str(tmp_path / "atlas.db"))
    with pytest.raises(ingest.IngestError):
        ingest.ingest(conn, [str(tmp_path / "nope.md")])
    conn.close()
