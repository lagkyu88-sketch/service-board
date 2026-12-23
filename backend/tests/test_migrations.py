"""Alembic 마이그레이션: 빈 DB, 그리고 Alembic 도입 전에 만든 DB(운영 Neon과 같은 상황)."""

import sqlite3

import sqlalchemy as sa

from board_mcp.db import BoardStore

# Alembic 도입 전 스키마(owner_id 없음, alembic_version 없음)
LEGACY = """
CREATE TABLE posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, board TEXT NOT NULL DEFAULT 'free', title TEXT NOT NULL,
    description TEXT NOT NULL, author TEXT NOT NULL, github_url TEXT NOT NULL, demo_url TEXT NOT NULL,
    deploy_url TEXT NOT NULL, password_hash TEXT NOT NULL, views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    content TEXT NOT NULL, author TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
INSERT INTO posts (title, description, author, github_url, demo_url, deploy_url, password_hash, created_at, updated_at)
VALUES ('옛 글', '설명', '저자', 'https://github.com/a/b', 'https://youtu.be/abcdefg', 'https://a.example.com', '!', 't', 't');
INSERT INTO comments (post_id, content, author, password_hash, created_at) VALUES (1, '옛 댓글', '익명', '!', 't');
"""


def version(store: BoardStore) -> str:
    with store._engine.connect() as conn:  # noqa: SLF001
        return conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()


def test_fresh_db_at_head(tmp_path):
    store = BoardStore(tmp_path / "new.db")
    assert version(store) == "0002"
    cols = {c["name"] for c in sa.inspect(store._engine).get_columns("comments")}  # noqa: SLF001
    assert "owner_id" in cols


def test_legacy_db_upgrades_and_keeps_data(tmp_path):
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY)
    conn.close()

    store = BoardStore(path)
    assert version(store) == "0002"
    post = store.get_post(1, increase_views=False)
    assert post["title"] == "옛 글" and post["verified"] is False
    assert post["comments"][0]["content"] == "옛 댓글"
    # 외래 키 CASCADE가 마이그레이션 뒤에도 살아 있는지
    store.delete_post(1, admin=True)
    assert store.list_comments(1) == []
    # 다시 열어도(이미 head) 문제없음
    assert version(BoardStore(path)) == "0002"
