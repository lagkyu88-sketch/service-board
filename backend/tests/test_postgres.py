"""실제 Postgres에서의 동작 (CI에서 실행). TEST_DATABASE_URL이 없으면 건너뜁니다.

로컬에서 돌리려면: TEST_DATABASE_URL=postgresql://user:pw@localhost:5432/board_test uv run pytest tests/test_postgres.py
주의: 테스트용 DB의 posts·comments·alembic_version 테이블을 지웁니다.
"""

import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL 없음 (CI에서 실행)")

SERVICE = {
    "title": "PG 테스트",
    "description": "Postgres에서 도는지",
    "author": "CI",
    "github_url": "https://github.com/example/pg",
    "demo_url": "https://youtu.be/abcdefg",
    "deploy_url": "https://pg.example.com",
}

LEGACY = [
    """CREATE TABLE posts (id BIGSERIAL PRIMARY KEY, board TEXT NOT NULL DEFAULT 'free', title TEXT NOT NULL,
       description TEXT NOT NULL, author TEXT NOT NULL, github_url TEXT NOT NULL, demo_url TEXT NOT NULL,
       deploy_url TEXT NOT NULL, password_hash TEXT NOT NULL, views INTEGER NOT NULL DEFAULT 0,
       likes INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE comments (id BIGSERIAL PRIMARY KEY, post_id BIGINT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
       content TEXT NOT NULL, author TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """INSERT INTO posts (title, description, author, github_url, demo_url, deploy_url, password_hash, created_at, updated_at)
       VALUES ('옛 글', '설명', '저자', 'https://github.com/a/b', 'https://youtu.be/abcdefg', 'https://a.example.com', '!', 't', 't')""",
]


def reset(legacy: bool = False) -> None:
    import psycopg

    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS comments, posts, alembic_version CASCADE")
        if legacy:
            for stmt in LEGACY:
                conn.execute(stmt)


def test_crud_on_postgres():
    from board_mcp.db import BoardStore, Forbidden

    reset()
    store = BoardStore(URL)
    assert store.postgres
    post = store.create_post(**SERVICE, password="1234")
    mine = store.create_post(**SERVICE, password=None, owner_id="google:1")
    assert store.list_posts(keyword="pg")["total"] == 2
    assert store.get_post(mine["id"], viewer="google:1")["mine"] is True
    store.update_post(mine["id"], None, owner_id="google:1", title="바꿈")
    with pytest.raises(Forbidden):
        store.delete_post(mine["id"], owner_id="google:2")
    c = store.add_comment(post["id"], "좋아요", password="abcd")
    assert store.like_post(post["id"]) == 1
    store.delete_comment(c["id"], "abcd")
    store.delete_post(post["id"], "1234")
    assert store.list_posts()["total"] == 1


def test_legacy_postgres_upgrade():
    from board_mcp.db import BoardStore

    reset(legacy=True)
    store = BoardStore(URL)
    post = store.get_post(1, increase_views=False)
    assert post["title"] == "옛 글" and post["verified"] is False
    with store._engine.connect() as conn:  # noqa: SLF001
        assert conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == "0002"
    BoardStore(URL)  # 두 번째 열기(이미 head)도 문제없음
