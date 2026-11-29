import pytest

from atlas import cli


def run(capsys, *argv):
    code = cli.main(list(argv))
    return code, capsys.readouterr().out


def test_end_to_end(tmp_path, capsys):
    db_path = str(tmp_path / "kb.db")
    note = tmp_path / "note.md"
    note.write_text("# SQLite\n\nWAL 模式读写不阻塞。", encoding="utf-8")
    code, out = run(capsys, "init", "--db", db_path)
    assert code == 0 and "知识库建好了" in out
    code, out = run(capsys, "ingest", "--db", db_path, str(note))
    assert code == 0 and "新增 1" in out
    code, out = run(capsys, "search", "--db", db_path, "WAL")
    assert code == 0 and "note.md" in out
    code, out = run(capsys, "docs", "--db", db_path)
    assert "markdown" in out
    code, out = run(capsys, "stats", "--db", db_path)
    assert "1 篇文档" in out


def test_search_miss_returns_one(tmp_path, capsys):
    db_path = str(tmp_path / "kb.db")
    code, out = run(capsys, "search", "--db", db_path, "zzzz")
    assert code == 1


def test_rm_and_show(tmp_path, capsys):
    db_path = str(tmp_path / "kb.db")
    note = tmp_path / "a.md"
    note.write_text("# Hi\n\nbody", encoding="utf-8")
    run(capsys, "ingest", "--db", db_path, str(note))
    code, out = run(capsys, "show", "--db", db_path, "--path", "a.md")
    assert code == 0 and "Hi" in out
    code, out = run(capsys, "rm", "--db", db_path, "--path", str(note))
    assert code == 0
    code, out = run(capsys, "docs", "--db", db_path)
    assert "空的" in out


def test_version():
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
