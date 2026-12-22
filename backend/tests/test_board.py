import json

import anyio
import pytest
from mcp import Client

from board_mcp.db import BoardError, BoardStore
from board_mcp.server import mcp, set_store

SERVICE = {
    "title": "할일 관리 앱",
    "description": "팀 단위로 할 일을 공유하는 웹 서비스",
    "author": "철수",
    "github_url": "https://github.com/example/todo",
    "demo_url": "https://www.youtube.com/watch?v=abc123",
    "deploy_url": "https://todo.example.com",
    "password": "1234",
}


@pytest.fixture
def store():
    s = BoardStore()
    set_store(s)
    return s


def make(store, **over):
    return store.create_post(**{**SERVICE, **over})


def test_create_has_all_fields(store):
    p = make(store)
    assert p["id"] == 1 and "password_hash" not in p
    for k in ("title", "description", "author", "github_url", "demo_url", "deploy_url"):
        assert p[k] == SERVICE[k]


@pytest.mark.parametrize("field", ["title", "description", "author", "github_url", "demo_url", "deploy_url"])
def test_every_field_required(store, field):
    with pytest.raises(BoardError):
        make(store, **{field: "  "})


@pytest.mark.parametrize(
    "field,value",
    [
        ("github_url", "https://gitlab.com/a/b"),
        ("github_url", "github.com/a/b"),
        ("demo_url", "youtube"),
        ("deploy_url", "ftp://example.com"),
    ],
)
def test_url_validation(store, field, value):
    with pytest.raises(BoardError):
        make(store, **{field: value})


def test_update_delete(store):
    make(store)
    assert store.get_post(1)["views"] == 1
    p = store.update_post(1, "1234", deploy_url="https://new.example.com", title="새 이름")
    assert p["deploy_url"] == "https://new.example.com" and p["title"] == "새 이름"
    assert p["github_url"] == SERVICE["github_url"]  # 안 바꾼 항목은 그대로
    with pytest.raises(BoardError):
        store.update_post(1, "1234", demo_url="")  # 필수 항목을 비울 수 없음
    with pytest.raises(BoardError):
        store.update_post(1, "1234", github_url="https://example.com/x")
    with pytest.raises(BoardError):
        store.update_post(1, "wrong", title="x")
    with pytest.raises(BoardError):
        store.update_post(1, "1234")
    store.delete_post(1, "1234")
    with pytest.raises(BoardError):
        store.get_post(1)


def test_list_search_paging(store):
    for i in range(15):
        make(store, title=f"서비스{i}", description="파이썬 웹앱" if i % 2 else "웹앱", board="free" if i < 10 else "ai")
    r = store.list_posts(page=2, page_size=10)
    assert r["total"] == 15 and r["total_pages"] == 2 and len(r["posts"]) == 5
    assert r["posts"][0]["title"] == "서비스4"  # 최신순
    assert r["posts"][0]["deploy_url"] == SERVICE["deploy_url"]
    assert store.list_posts(board="ai")["total"] == 5
    assert store.list_posts(keyword="파이썬")["total"] == 7
    assert store.list_boards() == [{"board": "ai", "post_count": 5}, {"board": "free", "post_count": 10}]


def test_comments_cascade(store):
    make(store)
    c = store.add_comment(1, "멋져요", "영희", "abcd")
    assert store.get_post(1)["comments"][0]["content"] == "멋져요"
    with pytest.raises(BoardError):
        store.delete_comment(c["id"], "nope")
    store.delete_post(1, "1234")
    assert store.list_comments(1) == []


def test_persistence(tmp_path):
    path = tmp_path / "board.db"
    make(BoardStore(path))
    again = BoardStore(path)
    assert again.get_post(1)["title"] == SERVICE["title"]


def test_old_schema_rejected(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE posts (id INTEGER PRIMARY KEY, content TEXT)")
    conn.commit()
    conn.close()
    with pytest.raises(RuntimeError, match="이전 형식"):
        BoardStore(path)


def test_mcp_tools(store):
    async def run():
        async with Client(mcp) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            required = set(tools["create_post"].input_schema["required"])
            assert {"title", "description", "author", "github_url", "demo_url", "deploy_url", "password"} <= required

            r = await client.call_tool("create_post", SERVICE)
            assert not r.is_error and r.structured_content["github_url"] == SERVICE["github_url"]

            missing = {k: v for k, v in SERVICE.items() if k != "demo_url"}
            r = await client.call_tool("create_post", missing)
            assert r.is_error

            r = await client.call_tool("create_post", {**SERVICE, "github_url": "https://gitlab.com/x"})
            assert r.is_error and "github.com" in r.content[0].text

            r = await client.call_tool("delete_post", {"post_id": 1, "password": "bad!"})
            assert r.is_error and "비밀번호" in r.content[0].text
            res = await client.read_resource("board://posts/1")
            assert json.loads(res.contents[0].text)["deploy_url"] == SERVICE["deploy_url"]

    anyio.run(run)
