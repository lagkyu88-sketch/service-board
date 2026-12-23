import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from board_mcp import api, auth
from board_mcp.db import BoardStore

SERVICE = {
    "title": "로그인 테스트 앱",
    "description": "Google 로그인으로 쓴 소개글",
    "github_url": "https://github.com/example/login",
    "demo_url": "https://www.youtube.com/watch?v=abc123",
    "deploy_url": "https://login.example.com",
}
SITE = "http://testserver"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("SESSION_SECRET", "s" * 40)
    monkeypatch.delenv("SITE_URL", raising=False)
    api.set_store(BoardStore())
    seen = {}

    def fake_exchange(code, verifier, redirect_uri):
        seen.update(code=code, verifier=verifier, redirect_uri=redirect_uri)
        sub = {"code-alice": "111", "code-bob": "222"}[code]
        name = {"111": "앨리스", "222": "밥"}[sub]
        return {"sub": sub, "name": name, "email": f"{sub}@example.com", "picture": "https://lh3.googleusercontent.com/a"}

    monkeypatch.setattr(auth, "exchange_code", fake_exchange)
    yield seen
    api.set_store(None)


def login(client: TestClient, code: str, next_path: str = "/posts/1") -> str:
    r = client.get("/api/auth/google/login", params={"next": next_path}, follow_redirects=False)
    assert r.status_code == 302
    q = parse_qs(urlparse(r.headers["location"]).query)
    r = client.get("/api/auth/google/callback", params={"code": code, "state": q["state"][0]}, follow_redirects=False)
    assert r.status_code == 302
    return r.headers["location"]


def test_disabled_without_env(monkeypatch):
    for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "SESSION_SECRET"):
        monkeypatch.delenv(k, raising=False)
    c = TestClient(api.app)
    assert c.get("/api/auth/me").json() == {"enabled": False, "user": None}
    assert c.get("/api/auth/google/login", follow_redirects=False).status_code == 503


def test_login_redirect_uses_state_and_pkce(env):
    c = TestClient(api.app)
    r = c.get("/api/auth/google/login", params={"next": "/posts/new"}, follow_redirects=False)
    loc = urlparse(r.headers["location"])
    q = parse_qs(loc.query)
    assert loc.netloc == "accounts.google.com"
    assert q["redirect_uri"] == [f"{SITE}/api/auth/google/callback"]
    assert q["scope"] == ["openid email profile"] and q["code_challenge_method"] == ["S256"]
    assert "sb_oauth" in r.cookies and "httponly" in r.headers["set-cookie"].lower()
    # 콜백에서 PKCE verifier가 challenge와 맞는지
    c.get("/api/auth/google/callback", params={"code": "code-alice", "state": q["state"][0]}, follow_redirects=False)
    digest = base64.urlsafe_b64encode(hashlib.sha256(env["verifier"].encode()).digest()).rstrip(b"=").decode()
    assert digest == q["code_challenge"][0]


def test_full_login_and_me(env):
    c = TestClient(api.app)
    assert login(c, "code-alice", "/posts/new") == "/posts/new"
    me = c.get("/api/auth/me").json()
    assert me["enabled"] is True and me["user"]["name"] == "앨리스"
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").json()["user"] is None


def test_bad_state_and_cancel(env):
    c = TestClient(api.app)
    c.get("/api/auth/google/login", params={"next": "/posts/2"}, follow_redirects=False)
    r = c.get("/api/auth/google/callback", params={"code": "code-alice", "state": "forged"}, follow_redirects=False)
    assert r.headers["location"].startswith("/posts/2?login_error=")
    assert c.get("/api/auth/me").json()["user"] is None
    r = c.get("/api/auth/google/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert "login_error=" in r.headers["location"]


@pytest.mark.parametrize("bad", ["//evil.example.com", "https://evil.example.com", "/\\evil", "/api/posts"])
def test_next_must_be_local_path(env, bad):
    assert login(TestClient(api.app), "code-alice", bad) == "/"


def test_tampered_session_is_ignored(env):
    c = TestClient(api.app)
    login(c, "code-alice")
    token = c.cookies.get("sb_session")
    body, mac = token.rsplit(".", 1)
    c.cookies.clear()
    c.cookies.set("sb_session", token)
    assert c.get("/api/auth/me").json()["user"]["name"] == "앨리스"  # 원본은 통과
    c.cookies.clear()
    c.cookies.set("sb_session", body[:-2] + "AA." + mac)  # 내용을 바꾸면 서명이 안 맞음
    assert c.get("/api/auth/me").json()["user"] is None


def test_logged_in_post_without_password(env):
    alice, bob, guest = TestClient(api.app), TestClient(api.app), TestClient(api.app)
    login(alice, "code-alice")
    login(bob, "code-bob")

    r = alice.post("/api/posts", json=SERVICE)  # 저자·비밀번호 없이
    assert r.status_code == 201
    post = r.json()
    assert post["author"] == "앨리스" and post["verified"] is True and post["mine"] is True
    assert "owner_id" not in post

    assert bob.get(f"/api/posts/{post['id']}").json()["mine"] is False
    assert guest.get("/api/posts").json()["posts"][0]["verified"] is True

    # 다른 계정·비로그인은 수정·삭제 불가
    r = bob.patch(f"/api/posts/{post['id']}", json={"title": "가로채기"})
    assert r.status_code == 403 and "Google 계정" in r.json()["detail"]
    assert guest.request("DELETE", f"/api/posts/{post['id']}", json={"password": "1234"}).status_code == 403

    # 작성자는 비밀번호 없이 수정·삭제
    r = alice.patch(f"/api/posts/{post['id']}", json={"title": "새 이름"})
    assert r.status_code == 200 and r.json()["title"] == "새 이름" and r.json()["mine"] is True
    assert alice.delete(f"/api/posts/{post['id']}").status_code == 204


def test_guest_still_needs_password(env):
    guest = TestClient(api.app)
    r = guest.post("/api/posts", json={**SERVICE, "author": "손님"})
    assert r.status_code == 422 and "비밀번호" in r.json()["detail"]
    r = guest.post("/api/posts", json={**SERVICE, "author": "손님", "password": "1234"})
    assert r.status_code == 201 and r.json()["verified"] is False and r.json()["mine"] is False


def test_logged_in_user_can_use_password_post(env):
    """로그인해도 비밀번호로 쓴 다른 사람 글은 비밀번호로만 지울 수 있습니다."""
    guest, alice = TestClient(api.app), TestClient(api.app)
    pid = guest.post("/api/posts", json={**SERVICE, "author": "손님", "password": "1234"}).json()["id"]
    login(alice, "code-alice")
    assert alice.request("DELETE", f"/api/posts/{pid}").status_code == 403
    assert alice.request("DELETE", f"/api/posts/{pid}", json={"password": "1234"}).status_code == 204


def test_cross_site_write_ignores_session(env):
    alice = TestClient(api.app)
    login(alice, "code-alice")
    r = alice.post("/api/posts", json=SERVICE, headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 422  # 세션을 안 쓰므로 저자·비밀번호가 없다고 거절
    r = alice.post("/api/posts", json=SERVICE, headers={"Origin": SITE})
    assert r.status_code == 201


def test_logged_in_comment(env):
    alice, bob = TestClient(api.app), TestClient(api.app)
    login(alice, "code-alice")
    login(bob, "code-bob")
    pid = alice.post("/api/posts", json=SERVICE).json()["id"]
    c = bob.post(f"/api/posts/{pid}/comments", json={"content": "좋아요"}).json()
    assert c["author"] == "밥" and c["verified"] is True and c["mine"] is True
    comments = alice.get(f"/api/posts/{pid}").json()["comments"]
    assert comments[0]["mine"] is False
    assert alice.delete(f"/api/comments/{c['id']}").status_code == 403
    assert bob.delete(f"/api/comments/{c['id']}").status_code == 204


def test_session_cookie_flags_on_https(env, monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://service-board-two.vercel.app")
    c = TestClient(api.app)
    r = c.get("/api/auth/google/login", follow_redirects=False)
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["redirect_uri"] == ["https://service-board-two.vercel.app/api/auth/google/callback"]
    cookie = r.headers["set-cookie"].lower()
    assert "secure" in cookie and "samesite=lax" in cookie and "httponly" in cookie


def test_argon2_and_legacy_rehash():
    from board_mcp import db as dbmod

    store = BoardStore()
    post = store.create_post(**SERVICE, author="손님", password="1234")
    with store._tx() as db:  # noqa: SLF001
        stored = db.one("SELECT password_hash FROM posts WHERE id = ?", (post["id"],))["password_hash"]
        assert stored.startswith("$argon2id$")
        # 이전 형식 해시로 바꿔 두고, 맞는 비밀번호로 수정하면 Argon2id로 다시 저장되는지
        db.run("UPDATE posts SET password_hash = ? WHERE id = ?", (dbmod._legacy_hash("1234"), post["id"]))
    with pytest.raises(dbmod.Forbidden):
        store.update_post(post["id"], "wrong", title="x")
    store.update_post(post["id"], "1234", title="새 이름")
    with store._tx() as db:  # noqa: SLF001
        assert db.one("SELECT password_hash FROM posts WHERE id = ?", (post["id"],))["password_hash"].startswith("$argon2id$")


def test_hsts_on_https():
    c = TestClient(api.app, base_url="https://testserver")
    assert "max-age=" in c.get("/api/health").headers["strict-transport-security"]
    assert "strict-transport-security" not in TestClient(api.app).get("/api/health").headers
