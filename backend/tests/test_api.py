import socket
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient

from board_mcp import api
from board_mcp.db import BoardError, BoardStore, Forbidden, NotFound, topic
from board_mcp.remote import RemoteBoard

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
def client(monkeypatch):
    api.set_store(BoardStore())
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    yield TestClient(api.app)
    api.set_store(None)


def test_topic_particle():
    assert topic("설명") == "설명은"
    assert topic("데모 영상 링크") == "데모 영상 링크는"
    assert topic("URL") == "URL은(는)"


def test_root_and_head(client):
    r = client.get("/")
    assert r.status_code == 200 and r.json()["mcp"] == "/mcp"
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert client.head("/").status_code == 200  # 링크 점검기
    assert client.get("/api/health").json() == {"ok": True, "database": "sqlite"}


def test_create_and_validation(client):
    r = client.post("/api/posts", json=SERVICE)
    assert r.status_code == 201 and r.json()["id"] == 1 and "password_hash" not in r.json()
    r = client.post("/api/posts", json={k: v for k, v in SERVICE.items() if k != "demo_url"})
    assert r.status_code == 422 and "demo_url" in r.json()["detail"]
    r = client.post("/api/posts", json={**SERVICE, "demo_url": "javascript:alert(1)"})
    assert r.status_code == 422 and "데모 영상 링크는" in r.json()["detail"]
    r = client.post("/api/posts", json={**SERVICE, "github_url": "https://gitlab.com/a/b"})
    assert r.status_code == 422


def test_read_update_delete(client):
    client.post("/api/posts", json=SERVICE)
    assert client.get("/api/posts/1").json()["views"] == 1
    assert client.get("/api/posts/1?view=false").json()["views"] == 1
    assert client.get("/api/posts/99").status_code == 404
    r = client.patch("/api/posts/1", json={"password": "1234", "deploy_url": "https://new.example.com"})
    assert r.status_code == 200 and r.json()["deploy_url"] == "https://new.example.com"
    assert client.patch("/api/posts/1", json={"password": "nope", "title": "x"}).status_code == 403
    assert client.request("DELETE", "/api/posts/1", json={"password": "nope"}).status_code == 403
    assert client.request("DELETE", "/api/posts/1").status_code == 403
    assert client.request("DELETE", "/api/posts/1", json={"password": "1234"}).status_code == 204
    assert client.get("/api/posts/1").status_code == 404


def test_admin_delete(client):
    client.post("/api/posts", json=SERVICE)
    assert client.delete("/api/posts/1", headers={"X-Admin-Token": "fake"}).status_code == 403
    assert client.delete("/api/posts/1", headers={"X-Admin-Token": "admin-secret"}).status_code == 204


def test_admin_disabled_without_env(client, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN")
    client.post("/api/posts", json=SERVICE)
    assert client.delete("/api/posts/1", headers={"X-Admin-Token": ""}).status_code == 403


def test_list_comments_like(client):
    client.post("/api/posts", json=SERVICE)
    client.post("/api/posts", json={**SERVICE, "title": "AI 요약기", "board": "ai"})
    assert client.get("/api/posts").json()["total"] == 2
    assert client.get("/api/posts", params={"keyword": "요약"}).json()["total"] == 1
    assert client.get("/api/posts", params={"board": "ai"}).json()["total"] == 1
    assert client.get("/api/boards").json() == [{"board": "ai", "post_count": 1}, {"board": "free", "post_count": 1}]
    assert client.post("/api/posts/1/like").json()["likes"] == 1
    c = client.post("/api/posts/1/comments", json={"content": "<script>x</script>", "author": "a", "password": "abcd"})
    assert c.status_code == 201
    assert client.get("/api/posts/1").json()["comments"][0]["content"] == "<script>x</script>"  # 저장은 그대로, 화면은 textContent
    assert client.request("DELETE", f"/api/comments/{c.json()['id']}", json={"password": "zzzz"}).status_code == 403
    assert client.request("DELETE", f"/api/comments/{c.json()['id']}", json={"password": "abcd"}).status_code == 204


@pytest.fixture
def live_server():
    api.set_store(BoardStore())
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(5)
    api.set_store(None)


def test_remote_board(live_server):
    rb = RemoteBoard(live_server)
    p = rb.create_post(**SERVICE)
    assert p["id"] == 1
    with pytest.raises(BoardError, match="github.com"):
        rb.create_post(**{**SERVICE, "github_url": "https://example.com"})
    assert rb.list_posts()["total"] == 1
    assert rb.get_post(1)["views"] == 1
    assert rb.update_post(1, "1234", title="새 이름")["title"] == "새 이름"
    with pytest.raises(Forbidden):
        rb.update_post(1, "bad!", title="x")
    assert rb.like_post(1) == 1
    c = rb.add_comment(1, "좋아요", "b", "abcd")
    assert rb.list_comments(1)[0]["id"] == c["id"]
    rb.delete_comment(c["id"], "abcd")
    rb.delete_post(1, "1234")
    with pytest.raises(NotFound):
        rb.get_post(1)


def test_pages_llms_and_instructor_style_api(client, monkeypatch):
    llms = client.get("/llms.txt")
    assert llms.status_code == 200 and "서비스 쇼케이스" in llms.text and "{{SITE}}" not in llms.text
    assert "llms.txt" in client.get("/prompt.txt").text

    post = client.post("/api/posts", json=SERVICE).json()
    pid = post["id"]
    # q, per_page 파라미터
    data = client.get("/api/posts", params={"q": SERVICE["title"][:3], "per_page": 100}).json()
    assert data["total"] == 1
    # 익명 댓글 (이름·비밀번호 없이)
    c = client.post(f"/api/posts/{pid}/comments", json={"content": "잘 봤어요"})
    assert c.status_code == 201 and c.json()["author"] == "익명"
    # 비밀번호 없이 쓴 댓글은 비밀번호로 못 지움
    assert client.request("DELETE", f"/api/comments/{c.json()['id']}", json={"password": "abcd"}).status_code == 403
    # X-Post-Password 헤더로 삭제
    assert client.delete(f"/api/posts/{pid}", headers={"X-Post-Password": "wrong"}).status_code == 403
    assert client.delete(f"/api/posts/{pid}", headers={"X-Post-Password": SERVICE["password"]}).status_code == 204


def test_bearer_admin(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "secret-token")
    pid = client.post("/api/posts", json=SERVICE).json()["id"]
    r = client.patch(f"/api/posts/{pid}", json={"title": "관리자 수정"}, headers={"Authorization": "Bearer secret-token"})
    assert r.status_code == 200 and r.json()["title"] == "관리자 수정"
    assert client.delete(f"/api/posts/{pid}", headers={"Authorization": "Bearer nope"}).status_code == 403
    assert client.delete(f"/api/posts/{pid}", headers={"Authorization": "Bearer secret-token"}).status_code == 204


def test_list_has_summary(client):
    client.post("/api/posts", json=SERVICE)
    post = client.get("/api/posts").json()["posts"][0]
    assert post["summary"] == SERVICE["description"][:300]


def test_remote_mcp_endpoint(client):
    """/mcp: 원격 MCP(streamable HTTP, stateless JSON)로 도구 목록과 호출이 동작합니다."""
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    with TestClient(api.app) as c:  # lifespan(세션 매니저) 실행
        init = c.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
        })
        assert init.status_code == 200, init.text
        assert init.json()["result"]["serverInfo"]["name"] == "board"
        tools = c.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in tools.json()["result"]["tools"]}
        assert {"create_post", "list_posts", "get_post", "add_comment"} <= names
        made = c.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                      "params": {"name": "create_post", "arguments": SERVICE}})
        assert made.json()["result"]["isError"] is False
        # MCP로 쓴 글이 HTTP API에도 보입니다 (같은 저장소)
        assert c.get("/api/posts").json()["total"] == 1
        # 다른 사이트에서 브라우저로 부르면 거절
        bad = c.post("/mcp", headers={**headers, "Origin": "https://evil.example"},
                     json={"jsonrpc": "2.0", "id": 4, "method": "tools/list"})
        assert bad.status_code == 403


def test_monitoring_scrubs_secrets(monkeypatch):
    from board_mcp import monitoring

    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert monitoring.init() is False
    event = {"request": {"headers": {"X-Post-Password": "1234", "Cookie": "sb_session=x", "Accept": "json"},
                         "cookies": {"sb_session": "x"}, "data": {"password": "1234"}}}
    out = monitoring.scrub(event)["request"]
    assert out["headers"] == {"X-Post-Password": "[Filtered]", "Cookie": "[Filtered]", "Accept": "json"}
    assert "cookies" not in out and "data" not in out
