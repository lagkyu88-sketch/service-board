"use strict";
// 서비스 쇼케이스 화면. 사용자 입력은 모두 textContent로 넣어 HTML로 해석되지 않게 합니다.

const app = document.getElementById("app");
const state = { q: "", page: 1 };
let promptText = null;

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
  const res = await fetch(path, { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* 본문 없음 */ }
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(Array.isArray(d) ? d.join(" ") : d || `요청이 실패했습니다 (${res.status})`);
  }
  return data;
}

function safeUrl(url) {
  try { const u = new URL(url); return u.protocol === "http:" || u.protocol === "https:" ? u.href : null; }
  catch { return null; }
}
const shortUrl = (url) => url.replace(/^https?:\/\//, "").replace(/\/$/, "");
const ext = (href, label, cls) => safeUrl(href)
  ? h("a", { href: safeUrl(href), target: "_blank", rel: "noopener noreferrer", class: cls, text: label })
  : h("span", { text: label });
const link = (href, label, cls) => h("a", { href, "data-link": true, class: cls, text: label });

// 데모 영상 주소 → { kind: youtube|vimeo|file, embed, thumb }
function video(url) {
  let u;
  try { u = new URL(url); } catch { return null; }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  const host = u.hostname.replace(/^www\.|^m\./, "");
  let id = null;
  if (host === "youtube.com" || host === "youtube-nocookie.com") {
    if (u.pathname === "/watch") id = u.searchParams.get("v");
    else { const m = u.pathname.match(/^\/(?:embed|shorts|live)\/([\w-]+)/); if (m) id = m[1]; }
  } else if (host === "youtu.be") id = u.pathname.slice(1).split("/")[0];
  if (id && /^[\w-]{6,20}$/.test(id)) {
    return { kind: "youtube", embed: `https://www.youtube-nocookie.com/embed/${id}`, thumb: `https://i.ytimg.com/vi/${id}/hqdefault.jpg` };
  }
  if (host === "vimeo.com" || host === "player.vimeo.com") {
    const m = u.pathname.match(/(\d{6,12})/);
    if (m) return { kind: "vimeo", embed: `https://player.vimeo.com/video/${m[1]}` };
  }
  if (u.protocol === "https:" && /\.(mp4|webm)$/i.test(u.pathname)) return { kind: "file", src: u.href };
  return null;
}

// 한국 시간 "2026-12-22 10:20"
function fmtDate(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return iso;
  const p = Object.fromEntries(new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

function render(title, ...nodes) {
  document.title = title ? `${title} - 서비스 쇼케이스` : "서비스 쇼케이스";
  app.replaceChildren(...nodes.flat().filter((n) => n != null && n !== false));
}
function navigate(path) { history.pushState(null, "", path); route(); window.scrollTo(0, 0); }
function errorView(msg) { render("오류", h("div", { class: "panel" }, h("p", { class: "error", text: msg }), link("/", "목록으로"))); }

// ---------- 코딩 에이전트에게 맡기기 ----------
function agentPanel() {
  const pre = h("pre", { tabindex: "0", "aria-label": "코딩 에이전트에게 줄 프롬프트", text: promptText || "불러오는 중…" });
  const copy = h("button", { class: "btn btn-light", type: "button", text: "프롬프트 복사", onclick: async () => {
    try { await navigator.clipboard.writeText(promptText); copy.textContent = "복사했습니다"; }
    catch { const r = document.createRange(); r.selectNodeContents(pre); getSelection().removeAllRanges(); getSelection().addRange(r); copy.textContent = "Ctrl+C로 복사하세요"; }
    setTimeout(() => { copy.textContent = "프롬프트 복사"; }, 2000);
  } });
  if (!promptText) fetch("/prompt.txt").then((r) => r.text()).then((t) => { promptText = t; pre.textContent = t; });
  return h("section", { class: "agent", "aria-labelledby": "agent-title" },
    h("div", {},
      h("h2", { id: "agent-title", text: "코딩 에이전트에게 맡기기" }),
      h("p", { text: "Claude Code·Codex·Cursor 같은 코딩 에이전트에 이 프롬프트를 붙여 넣으면, 에이전트가 프로젝트를 읽고 6개 항목을 채워 줍니다. 데모 영상이 없으면 녹화 방법부터 함께 준비하고, 글은 여러분이 내용을 확인한 뒤에만 올립니다." }),
      h("div", { class: "row" }, copy, h("a", { class: "ext", href: "/llms.txt", target: "_blank", rel: "noopener", text: "llms.txt 보기 ↗" }))),
    pre);
}

// ---------- 목록 ----------
function thumb(p) {
  const v = video(p.demo_url);
  const href = `/posts/${p.id}`;
  if (v && v.kind === "youtube") return h("a", { class: "thumb", href, "data-link": true }, h("img", { src: v.thumb, alt: `${p.title} 데모 영상 썸네일`, loading: "lazy" }));
  if (v && v.kind === "file") return h("a", { class: "thumb", href, "data-link": true, "aria-label": `${p.title} 데모 영상 첫 장면` },
    h("video", { src: `${v.src}#t=2`, preload: "metadata", muted: true, playsinline: true, "aria-hidden": "true" }));
  return h("a", { class: "thumb", href, "data-link": true }, h("span", { class: "placeholder", text: "▶ 데모 영상" }));
}

async function listView() {
  const params = new URLSearchParams({ page: state.page, per_page: 12 });
  if (state.q) params.set("q", state.q);
  const data = await api(`/api/posts?${params}`);

  const search = h("input", { type: "search", placeholder: "서비스 이름·설명·저자 검색", value: state.q, "aria-label": "검색어" });
  const bar = h("div", { class: "listbar" },
    h("span", { class: "muted", text: state.q ? `"${state.q}" 검색 결과 ${data.total}개` : `총 ${data.total}개` }),
    h("form", { role: "search", onsubmit: (e) => { e.preventDefault(); state.q = search.value.trim(); state.page = 1; route(); } },
      search, h("button", { class: "btn", type: "submit", text: "검색" })));

  const cards = data.posts.length
    ? h("div", { class: "cards" }, data.posts.map((p) => h("article", { class: "card" },
        thumb(p),
        h("div", { class: "body" },
          h("h2", {}, link(`/posts/${p.id}`, p.title)),
          h("div", { class: "meta", text: `${p.author} · ${fmtDate(p.created_at)}` }),
          h("p", { class: "excerpt", text: (p.summary || p.description || "").replace(/\s+/g, " ").trim() }),
          h("div", { class: "foot" }, ext(p.deploy_url, "서비스 열기 ↗"), ext(p.github_url, "GitHub ↗"), h("span", { class: "views", text: `조회 ${p.views}` }))))))
    : h("div", { class: "empty" }, h("p", { text: state.q ? "검색 결과가 없습니다." : "아직 소개된 서비스가 없습니다." }),
        link("/posts/new", "첫 서비스 등록하기", "btn btn-primary"));

  const pager = data.total_pages > 1 ? h("div", { class: "pager" },
    h("button", { class: "btn", disabled: state.page <= 1, text: "이전", onclick: () => { state.page--; route(); } }),
    h("span", { class: "muted", text: `${data.page} / ${data.total_pages}` }),
    h("button", { class: "btn", disabled: state.page >= data.total_pages, text: "다음", onclick: () => { state.page++; route(); } })) : null;

  render(null, h("section", { class: "hero" }, h("h1", { text: "만든 웹 서비스를 소개해 주세요" }),
    h("p", { text: "모든 서비스는 GitHub 저장소, 데모 영상, 배포 링크, 저자, 설명을 함께 올립니다." })),
    agentPanel(), bar, cards, pager);
}

// ---------- 상세 ----------
function player(p) {
  const v = video(p.demo_url);
  if (!v) return null;
  if (v.kind === "file") return h("div", { class: "player" }, h("video", { src: `${v.src}#t=2`, controls: true, preload: "metadata", playsinline: true, "aria-label": `${p.title} 데모 영상` }));
  return h("div", { class: "player" }, h("iframe", { src: v.embed, title: `${p.title} 데모 영상`, allow: "fullscreen; picture-in-picture",
    allowfullscreen: true, loading: "lazy", referrerpolicy: "strict-origin-when-cross-origin" }));
}

async function detailView(id, countView = true) {
  const p = await api(`/api/posts/${id}?view=${countView}`);

  // 삭제: 그 자리에서 열리는 비밀번호 칸. 오류는 칸 바로 아래에 보여 줍니다.
  const pw = h("input", { type: "password", placeholder: "비밀번호", "aria-label": "삭제 비밀번호", required: true, autocomplete: "current-password" });
  const delErr = h("p", { class: "error", role: "alert", hidden: true });
  const delBtn = h("button", { class: "btn btn-primary", type: "submit", text: "삭제 확인" });
  const del = h("details", { class: "delete" },
    h("summary", { class: "btn btn-danger-text", text: "삭제" }),
    h("form", { class: "delete-box", onsubmit: async (e) => {
      e.preventDefault(); delErr.hidden = true; delBtn.disabled = true;
      try { await api(`/api/posts/${id}`, { method: "DELETE", body: JSON.stringify({ password: pw.value }) }); navigate("/"); }
      catch (ex) { delErr.textContent = ex.message; delErr.hidden = false; pw.select(); }
      finally { delBtn.disabled = false; }
    } }, h("div", { class: "row" }, pw, delBtn), delErr));
  del.addEventListener("toggle", () => { if (del.open) pw.focus(); });

  const cName = h("input", { placeholder: "이름 (비우면 익명)", maxlength: 50, "aria-label": "이름 (비우면 익명)" });
  const cBody = h("textarea", { placeholder: "써 본 소감이나 피드백을 남겨 주세요", required: true, maxlength: 2000, "aria-label": "댓글 내용" });
  const cErr = h("p", { class: "error", role: "alert", hidden: true });
  const cForm = h("form", { class: "comment-form", onsubmit: async (e) => {
    e.preventDefault(); cErr.hidden = true;
    try {
      await api(`/api/posts/${id}/comments`, { method: "POST", body: JSON.stringify({ author: cName.value, content: cBody.value }) });
      await detailView(id, false);
    } catch (ex) { cErr.textContent = ex.message; cErr.hidden = false; }
  } }, cName, cBody, cErr, h("div", { class: "submit" }, h("button", { class: "btn btn-primary", type: "submit", text: "댓글 등록" })));

  render(p.title,
    h("article", { class: "panel detail" },
      h("h1", { text: p.title }),
      h("div", { class: "meta" }, h("span", {}, "저자 ", h("b", { text: p.author })), h("span", { text: fmtDate(p.created_at) }), h("span", { text: `조회 ${p.views}` })),
      player(p),
      h("div", { class: "links" },
        h("div", { class: "linkbox" }, h("small", { text: "배포 링크" }), ext(p.deploy_url, `${shortUrl(p.deploy_url)} ↗`)),
        h("div", { class: "linkbox" }, h("small", { text: "GitHub" }), ext(p.github_url, `${shortUrl(p.github_url)} ↗`)),
        h("div", { class: "linkbox" }, h("small", { text: "데모 영상" }), ext(p.demo_url, `${shortUrl(p.demo_url)} ↗`))),
      h("h2", { text: "설명" }),
      h("p", { class: "desc", text: p.description }),
      h("div", { class: "actions" }, link("/", "목록", "btn"), link(`/posts/${id}/edit`, "수정", "btn"), del)),
    h("section", { class: "panel comments" },
      h("h2", { text: `댓글 ${p.comments.length}` }),
      p.comments.map((c) => h("div", { class: "comment" },
        h("div", {}, h("b", { text: c.author }), h("span", { class: "muted", text: ` · ${fmtDate(c.created_at)}` })),
        h("p", { text: c.content }))),
      cForm));
}

// ---------- 등록 / 수정 ----------
const FIELDS = [
  ["title", "서비스 이름", "text", 100, "예: 오늘 뭐 먹지"],
  ["author", "저자", "text", 50, "만든 사람 또는 팀"],
  ["deploy_url", "배포 링크", "url", 500, "https://my-service.vercel.app"],
  ["github_url", "GitHub 링크", "url", 500, "https://github.com/아이디/저장소"],
  ["demo_url", "데모 영상", "url", 500, "YouTube·Vimeo 링크 또는 https://….mp4"],
];

function formView(existing) {
  const inputs = {};
  const field = ([name, label, type, max, ph], hint) => {
    inputs[name] = h("input", { id: `f-${name}`, name, type, placeholder: ph, required: true, maxlength: max, value: existing ? existing[name] : "" });
    return h("div", {}, h("label", { for: `f-${name}`, text: label }), inputs[name], hint ? h("div", { class: "hint", text: hint }) : null);
  };
  inputs.description = h("textarea", { id: "f-description", required: true, maxlength: 10000,
    placeholder: "어떤 서비스인지, 어떤 문제를 푸는지, 주요 기능, 기술 스택, 써 보는 방법을 적어 주세요." });
  if (existing) inputs.description.value = existing.description;
  inputs.password = h("input", { id: "f-password", type: "password", required: true, minlength: 4, maxlength: 100,
    autocomplete: existing ? "current-password" : "new-password" });
  const err = h("p", { class: "error", role: "alert", hidden: true });
  const submit = h("button", { class: "btn btn-primary", type: "submit", text: existing ? "저장" : "등록" });

  const form = h("form", { class: "post-form panel", onsubmit: async (e) => {
    e.preventDefault(); err.hidden = true; submit.disabled = true;
    const body = {};
    for (const k of ["title", "author", "deploy_url", "github_url", "demo_url", "description", "password"]) body[k] = inputs[k].value;
    try {
      const saved = existing
        ? await api(`/api/posts/${existing.id}`, { method: "PATCH", body: JSON.stringify(body) })
        : await api("/api/posts", { method: "POST", body: JSON.stringify(body) });
      navigate(`/posts/${saved.id}`);
    } catch (ex) { err.textContent = ex.message; err.hidden = false; err.scrollIntoView({ block: "center" }); }
    finally { submit.disabled = false; }
  } },
    field(FIELDS[0]),
    field(FIELDS[1]),
    h("div", { class: "grid2" }, field(FIELDS[2]), field(FIELDS[3], "github.com 주소만 받습니다.")),
    field(FIELDS[4], "YouTube·Vimeo 링크나 https로 시작하는 .mp4/.webm 주소는 상세 화면에서 바로 재생됩니다."),
    h("div", {}, h("label", { for: "f-description", text: "설명" }), inputs.description, h("div", { class: "hint", text: "일반 텍스트로 적습니다. 줄바꿈은 그대로 보입니다." })),
    h("div", {}, h("label", { for: "f-password", text: "비밀번호" }), inputs.password,
      h("div", { class: "hint", text: existing ? "등록할 때 정한 비밀번호" : "수정·삭제할 때 필요합니다 (4자 이상)" })),
    err,
    h("div", { class: "form-actions" }, link(existing ? `/posts/${existing.id}` : "/", "취소", "btn"), submit));

  render(existing ? "서비스 수정" : "서비스 등록", h("h1", { class: "page-title", text: existing ? "서비스 수정" : "서비스 등록" }),
    existing ? null : agentPanel(), form);
}

// ---------- 라우터 ----------
async function route() {
  const path = location.pathname.replace(/\/+$/, "") || "/";
  let m;
  try {
    if (path === "/") await listView();
    else if (path === "/posts/new") formView(null);
    else if ((m = path.match(/^\/posts\/(\d+)\/edit$/))) formView(await api(`/api/posts/${m[1]}?view=false`));
    else if ((m = path.match(/^\/posts\/(\d+)$/))) await detailView(m[1]);
    else errorView("없는 페이지입니다.");
  } catch (ex) { errorView(ex.message); }
}

// 같은 사이트 안의 링크는 새로고침 없이 화면만 바꿉니다.
document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-link]");
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
  e.preventDefault();
  if (a.getAttribute("href") === "/") { state.q = ""; state.page = 1; }
  navigate(a.getAttribute("href"));
});
window.addEventListener("popstate", route);
// 예전 주소(#/post/3) 호환
if (location.hash.startsWith("#/post/")) history.replaceState(null, "", location.hash.slice(1).replace("/post/", "/posts/"));
route();
