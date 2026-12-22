"use strict";
// 웹 서비스 소개 게시판 화면. 사용자 입력은 모두 textContent로 넣어 HTML로 해석되지 않게 합니다.

const app = document.getElementById("app");
const state = { board: "", keyword: "", page: 1 };

// ---------- 공통 ----------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* 본문 없음 */ }
  if (!res.ok) throw new Error((data && data.detail) || `요청이 실패했습니다 (${res.status})`);
  return data;
}

function safeUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch { return null; }
}

function extLink(url, label) {
  const href = safeUrl(url);
  return href ? h("a", { href, target: "_blank", rel: "noopener noreferrer", text: label || url })
              : h("span", { text: url });
}

// YouTube / Vimeo 주소를 안전한 임베드 주소로 바꿉니다. 그 밖의 주소는 링크로만 보여 줍니다.
function embedUrl(url) {
  let u;
  try { u = new URL(url); } catch { return null; }
  const host = u.hostname.replace(/^www\.|^m\./, "");
  let id = null;
  if (host === "youtube.com" || host === "youtube-nocookie.com") {
    if (u.pathname === "/watch") id = u.searchParams.get("v");
    else { const m = u.pathname.match(/^\/(?:embed|shorts|live)\/([\w-]{6,})/); if (m) id = m[1]; }
    if (id && /^[\w-]{6,20}$/.test(id)) return `https://www.youtube-nocookie.com/embed/${id}`;
  }
  if (host === "youtu.be") {
    id = u.pathname.slice(1).split("/")[0];
    if (/^[\w-]{6,20}$/.test(id)) return `https://www.youtube-nocookie.com/embed/${id}`;
  }
  if (host === "vimeo.com" || host === "player.vimeo.com") {
    const m = u.pathname.match(/(\d{6,12})/);
    if (m) return `https://player.vimeo.com/video/${m[1]}`;
  }
  return null;
}

function fmtDate(iso) {
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString("ko-KR", { dateStyle: "medium", timeStyle: "short" });
}

function render(...nodes) { app.replaceChildren(...nodes.flat().filter((n) => n != null && n !== false)); window.scrollTo(0, 0); }
function errorView(msg) { render(h("div", { class: "panel" }, h("p", { class: "error", text: msg }), h("a", { href: "#/", text: "목록으로" }))); }

// 비밀번호 팝업. onConfirm이 실패하면 오류를 팝업 안에 보여 주고 닫지 않습니다.
const dialog = document.getElementById("pw-dialog");
function askPassword({ title, desc, okText, onConfirm }) {
  const form = document.getElementById("pw-form");
  const input = document.getElementById("pw-input");
  const err = document.getElementById("pw-error");
  const ok = document.getElementById("pw-ok");
  document.getElementById("pw-title").textContent = title;
  document.getElementById("pw-desc").textContent = desc || "";
  ok.textContent = okText || "확인";
  input.value = ""; err.hidden = true;
  form.onsubmit = async (e) => {
    e.preventDefault();
    ok.disabled = true; err.hidden = true;
    try { await onConfirm(input.value); dialog.close(); }
    catch (ex) { err.textContent = ex.message; err.hidden = false; input.select(); }
    finally { ok.disabled = false; }
  };
  document.getElementById("pw-cancel").onclick = () => dialog.close();
  dialog.showModal();
  input.focus();
}

// ---------- 목록 ----------
async function listView() {
  const params = new URLSearchParams({ page: state.page, page_size: 12 });
  if (state.board) params.set("board", state.board);
  if (state.keyword) params.set("keyword", state.keyword);
  const [data, boards] = await Promise.all([api(`/api/posts?${params}`), api("/api/boards")]);

  const search = h("input", { type: "search", placeholder: "서비스 이름, 설명, 저자 검색", value: state.keyword, "aria-label": "검색어" });
  const searchForm = h("form", { class: "toolbar", onsubmit: (e) => { e.preventDefault(); state.keyword = search.value.trim(); state.page = 1; route(); } },
    search, h("button", { class: "btn", type: "submit", text: "검색" }),
    state.keyword ? h("button", { class: "btn", type: "button", text: "초기화", onclick: () => { state.keyword = ""; state.page = 1; route(); } }) : null);

  const chip = (label, value) => h("button", { class: "chip", type: "button", "aria-pressed": String(state.board === value),
    onclick: () => { state.board = value; state.page = 1; route(); } }, label);
  const total = boards.reduce((a, b) => a + b.post_count, 0);
  const chips = h("div", { class: "chips" }, chip(`전체 ${total}`, ""), boards.map((b) => chip(`${b.board} ${b.post_count}`, b.board)));

  const cards = data.posts.length
    ? h("div", { class: "cards" }, data.posts.map((p) => h("a", { class: "card", href: `#/post/${p.id}` },
        h("span", { class: "tag", text: p.board }),
        h("h2", { text: p.title }),
        h("div", { class: "meta muted", text: `${p.author} · ${fmtDate(p.created_at)}` }),
        h("div", { class: "stats" }, h("span", { text: `조회 ${p.views}` }), h("span", { text: `좋아요 ${p.likes}` }), h("span", { text: `댓글 ${p.comment_count}` })))))
    : h("div", { class: "empty panel" }, h("p", { text: state.keyword ? "검색 결과가 없습니다." : "아직 소개글이 없습니다." }),
        h("a", { class: "btn btn-primary", href: "#/new", text: "첫 소개글 쓰기" }));

  const pager = data.total_pages > 1 ? h("div", { class: "pager" },
    h("button", { class: "btn", disabled: state.page <= 1, text: "이전", onclick: () => { state.page--; route(); } }),
    h("span", { class: "muted", text: `${data.page} / ${data.total_pages}` }),
    h("button", { class: "btn", disabled: state.page >= data.total_pages, text: "다음", onclick: () => { state.page++; route(); } })) : null;

  render(h("h1", { text: "웹 서비스 소개" }), h("p", { class: "muted", text: `직접 만든 웹 서비스를 깃허브, 데모 영상, 배포 링크와 함께 소개해 주세요. 전체 ${data.total}건` }),
    searchForm, chips, cards, pager);
}

// ---------- 상세 ----------
async function detailView(id, countView = true) {
  const p = await api(`/api/posts/${id}?view=${countView}`);
  const embed = embedUrl(p.demo_url);
  const likeBtn = h("button", { class: "btn", text: `좋아요 ${p.likes}`, onclick: async () => {
    likeBtn.disabled = true;
    try { const r = await api(`/api/posts/${id}/like`, { method: "POST" }); likeBtn.textContent = `좋아요 ${r.likes}`; }
    finally { likeBtn.disabled = false; }
  } });

  const del = () => askPassword({ title: "소개글 삭제", desc: "작성할 때 정한 비밀번호를 입력하세요. 댓글도 함께 삭제됩니다.", okText: "삭제",
    onConfirm: async (pw) => { await api(`/api/posts/${id}`, { method: "DELETE", body: JSON.stringify({ password: pw }) }); location.hash = "#/"; } });

  const comments = h("div", {}, p.comments.length ? p.comments.map((c) => h("div", { class: "comment" },
    h("div", {}, h("strong", { text: c.author }), h("span", { class: "muted", text: ` · ${fmtDate(c.created_at)}` }), h("p", { text: c.content })),
    h("button", { class: "btn", text: "삭제", onclick: () => askPassword({ title: "댓글 삭제", desc: "댓글을 쓸 때 정한 비밀번호를 입력하세요.", okText: "삭제",
      onConfirm: async (pw) => { await api(`/api/comments/${c.id}`, { method: "DELETE", body: JSON.stringify({ password: pw }) }); await detailView(id, false); } }) })))
    : h("p", { class: "muted", text: "첫 댓글을 남겨 주세요." }));

  const cAuthor = h("input", { placeholder: "이름", required: true, maxlength: 50, "aria-label": "댓글 작성자" });
  const cPw = h("input", { type: "password", placeholder: "비밀번호 (삭제용, 4자 이상)", required: true, minlength: 4, autocomplete: "new-password", "aria-label": "댓글 비밀번호" });
  const cBody = h("textarea", { placeholder: "써 본 소감이나 피드백을 남겨 주세요", required: true, maxlength: 2000, "aria-label": "댓글 내용" });
  const cErr = h("p", { class: "error", role: "alert", hidden: true });
  const cForm = h("form", { class: "comment-form", onsubmit: async (e) => {
    e.preventDefault(); cErr.hidden = true;
    try {
      await api(`/api/posts/${id}/comments`, { method: "POST", body: JSON.stringify({ author: cAuthor.value, password: cPw.value, content: cBody.value }) });
      await detailView(id, false);
    } catch (ex) { cErr.textContent = ex.message; cErr.hidden = false; }
  } }, h("div", { class: "row" }, cAuthor, cPw), cBody, cErr, h("div", { class: "form-actions" }, h("button", { class: "btn btn-primary", type: "submit", text: "댓글 등록" })));

  render(h("article", { class: "panel detail" },
    h("span", { class: "tag", text: p.board }),
    h("h1", { text: p.title }),
    h("div", { class: "muted", text: `${p.author} · ${fmtDate(p.created_at)}${p.updated_at !== p.created_at ? " (수정됨)" : ""} · 조회 ${p.views}` }),
    embed ? h("div", { class: "video" }, h("iframe", { src: embed, title: `${p.title} 데모 영상`, allow: "fullscreen; picture-in-picture", allowfullscreen: true, loading: "lazy", referrerpolicy: "strict-origin-when-cross-origin" })) : null,
    h("div", { class: "links" },
      h("div", { class: "linkbox" }, h("small", { text: "배포 링크" }), extLink(p.deploy_url)),
      h("div", { class: "linkbox" }, h("small", { text: "깃허브" }), extLink(p.github_url)),
      h("div", { class: "linkbox" }, h("small", { text: "데모 영상" }), extLink(p.demo_url))),
    h("h2", { class: "muted", text: "설명" }),
    h("p", { class: "desc", text: p.description }),
    h("div", { class: "actions" }, likeBtn, h("a", { class: "btn", href: "#/", text: "목록" }),
      h("a", { class: "btn", href: `#/post/${id}/edit`, text: "수정" }), h("button", { class: "btn btn-danger", text: "삭제", onclick: del }))),
  h("section", { class: "panel comments" }, h("h2", { text: `댓글 ${p.comments.length}` }), comments, cForm));
}

// ---------- 작성 / 수정 ----------
const FIELDS = [
  ["title", "서비스 이름", "text", "예: 팀 할일 공유 앱"],
  ["author", "저자", "text", "이름 또는 팀 이름"],
  ["deploy_url", "배포 링크", "url", "https://my-service.vercel.app"],
  ["github_url", "깃허브 링크", "url", "https://github.com/아이디/저장소"],
  ["demo_url", "데모 영상 링크", "url", "https://www.youtube.com/watch?v=… 또는 https://vimeo.com/…"],
];

function formView(existing) {
  const inputs = {};
  const field = ([name, label, type, ph]) => {
    inputs[name] = h("input", { id: `f-${name}`, name, type, placeholder: ph, required: true, value: existing ? existing[name] : "",
      maxlength: name === "title" ? 200 : name === "author" ? 50 : 500 });
    return h("div", {}, h("label", { for: `f-${name}` }, label, h("span", { class: "req", text: "*" })), inputs[name],
      name === "demo_url" ? h("div", { class: "hint", text: "YouTube·Vimeo 주소는 상세 화면에서 바로 재생됩니다." }) : null);
  };
  inputs.description = h("textarea", { id: "f-description", required: true, maxlength: 20000,
    placeholder: "한 줄 소개, 주요 기능, 기술 스택, 만든 계기 등을 적어 주세요." });
  if (existing) inputs.description.value = existing.description;
  inputs.board = h("input", { id: "f-board", value: existing ? existing.board : "free", maxlength: 30, disabled: !!existing });
  inputs.password = h("input", { id: "f-password", type: "password", required: true, minlength: 4, maxlength: 100,
    autocomplete: existing ? "current-password" : "new-password" });
  const err = h("p", { class: "error", role: "alert", hidden: true });
  const submit = h("button", { class: "btn btn-primary", type: "submit", text: existing ? "수정 저장" : "등록" });

  const form = h("form", { class: "post-form panel", onsubmit: async (e) => {
    e.preventDefault(); err.hidden = true; submit.disabled = true;
    const body = {};
    for (const k of ["title", "author", "deploy_url", "github_url", "demo_url", "description", "password"]) body[k] = inputs[k].value;
    try {
      let saved;
      if (existing) saved = await api(`/api/posts/${existing.id}`, { method: "PATCH", body: JSON.stringify(body) });
      else saved = await api("/api/posts", { method: "POST", body: JSON.stringify({ ...body, board: inputs.board.value || "free" }) });
      location.hash = `#/post/${saved.id}`;
    } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    finally { submit.disabled = false; }
  } },
    field(FIELDS[0]),
    h("div", { class: "grid2" }, field(FIELDS[1]),
      h("div", {}, h("label", { for: "f-board", text: "분류" }), inputs.board, h("div", { class: "hint", text: existing ? "분류는 수정할 수 없습니다." : "예: ai, game, productivity (기본 free)" }))),
    field(FIELDS[2]), field(FIELDS[3]), field(FIELDS[4]),
    h("div", {}, h("label", { for: "f-description" }, "설명", h("span", { class: "req", text: "*" })), inputs.description),
    h("div", {}, h("label", { for: "f-password" }, existing ? "비밀번호 확인" : "비밀번호", h("span", { class: "req", text: "*" })), inputs.password,
      h("div", { class: "hint", text: existing ? "작성할 때 정한 비밀번호" : "수정·삭제할 때 필요합니다 (4자 이상)" })),
    err,
    h("div", { class: "form-actions" }, h("a", { class: "btn", href: existing ? `#/post/${existing.id}` : "#/", text: "취소" }), submit));

  render(h("h1", { text: existing ? "소개글 수정" : "웹 서비스 소개글 쓰기" }),
    h("p", { class: "muted", text: "* 표시 항목은 모두 필수입니다." }), form);
}

// ---------- 라우터 ----------
async function route() {
  const hash = location.hash || "#/";
  let m;
  try {
    if (hash === "#/" || hash === "#") await listView();
    else if (hash === "#/new") formView(null);
    else if ((m = hash.match(/^#\/post\/(\d+)\/edit$/))) formView(await api(`/api/posts/${m[1]}?view=false`));
    else if ((m = hash.match(/^#\/post\/(\d+)$/))) await detailView(m[1]);
    else errorView("없는 페이지입니다.");
  } catch (ex) { errorView(ex.message); }
}

window.addEventListener("hashchange", route);
route();
