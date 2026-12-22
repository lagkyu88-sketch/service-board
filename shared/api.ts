// 서비스 쇼케이스 API 클라이언트 — 웹(web/, React)과 앱(app/, Expo)이 함께 씁니다.
// 설계 문서: docs/API.md

export interface PostSummary {
  id: number;
  board: string;
  title: string;
  author: string;
  github_url: string;
  demo_url: string;
  deploy_url: string;
  views: number;
  likes: number;
  created_at: string;
  /** 설명 앞부분(최대 300자) */
  summary: string;
  comment_count: number;
}

export interface Comment {
  id: number;
  post_id: number;
  author: string;
  content: string;
  created_at: string;
}

export interface Post extends Omit<PostSummary, "summary" | "comment_count"> {
  description: string;
  updated_at: string;
  comments: Comment[];
}

export interface PostPage {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  posts: PostSummary[];
}

/** 소개글의 6개 필수 항목 */
export interface PostFields {
  title: string;
  author: string;
  description: string;
  github_url: string;
  deploy_url: string;
  demo_url: string;
}

export interface NewPost extends PostFields {
  /** 수정·삭제용, 4자 이상 */
  password: string;
}

/** API가 돌려준 오류. status: 403 비밀번호, 404 없음, 422 입력값 */
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

export function createClient(baseUrl = "") {
  const base = baseUrl.replace(/\/+$/, "");

  async function call<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
    let res: Response;
    try {
      res = await fetch(base + path, {
        method,
        headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch {
      throw new ApiError(0, "서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요.");
    }
    if (res.status === 204) return undefined as T;
    let data: any = null;
    try { data = await res.json(); } catch { /* 본문 없음 */ }
    if (!res.ok) {
      const d = data?.detail;
      throw new ApiError(res.status, Array.isArray(d) ? d.join(" ") : d || `요청이 실패했습니다 (${res.status})`);
    }
    return data as T;
  }

  return {
    listPosts: (opts: { q?: string; page?: number; perPage?: number } = {}) => {
      const p = new URLSearchParams({ page: String(opts.page ?? 1), per_page: String(opts.perPage ?? 12) });
      if (opts.q) p.set("q", opts.q);
      return call<PostPage>("GET", `/api/posts?${p}`);
    },
    getPost: (id: number | string, countView = true) => call<Post>("GET", `/api/posts/${id}?view=${countView}`),
    createPost: (post: NewPost) => call<Post>("POST", "/api/posts", post),
    updatePost: (id: number | string, changes: Partial<PostFields> & { password: string }) =>
      call<Post>("PATCH", `/api/posts/${id}`, changes),
    deletePost: (id: number | string, password: string) =>
      call<void>("DELETE", `/api/posts/${id}`, undefined, { "X-Post-Password": password }),
    addComment: (postId: number | string, content: string, author?: string) =>
      call<Comment>("POST", `/api/posts/${postId}/comments`, { content, author: author || undefined }),
    prompt: async () => {
      const res = await fetch(base + "/prompt.txt");
      return res.text();
    },
  };
}

export type ApiClient = ReturnType<typeof createClient>;

// ---------- 화면 공용 도우미 ----------

/** http(s) 주소만 통과 */
export function safeUrl(url: string): string | null {
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

export const shortUrl = (url: string) => url.replace(/^https?:\/\//, "").replace(/\/$/, "");

export type Video =
  | { kind: "youtube"; id: string; embed: string; thumb: string }
  | { kind: "vimeo"; embed: string }
  | { kind: "file"; src: string };

/** 데모 영상 주소 해석: YouTube, Vimeo, https .mp4/.webm */
export function parseVideo(url: string): Video | null {
  let u: URL;
  try { u = new URL(url); } catch { return null; }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  const host = u.hostname.replace(/^www\.|^m\./, "");
  let id: string | null = null;
  if (host === "youtube.com" || host === "youtube-nocookie.com") {
    if (u.pathname === "/watch") id = u.searchParams.get("v");
    else id = u.pathname.match(/^\/(?:embed|shorts|live)\/([\w-]+)/)?.[1] ?? null;
  } else if (host === "youtu.be") {
    id = u.pathname.slice(1).split("/")[0];
  }
  if (id && /^[\w-]{6,20}$/.test(id)) {
    return { kind: "youtube", id, embed: `https://www.youtube-nocookie.com/embed/${id}`, thumb: `https://i.ytimg.com/vi/${id}/hqdefault.jpg` };
  }
  if (host === "vimeo.com" || host === "player.vimeo.com") {
    const m = u.pathname.match(/(\d{6,12})/);
    if (m) return { kind: "vimeo", embed: `https://player.vimeo.com/video/${m[1]}` };
  }
  if (u.protocol === "https:" && /\.(mp4|webm)$/i.test(u.pathname)) return { kind: "file", src: u.href };
  return null;
}

/** 한국 시간 "2026-12-22 10:20" */
export function formatDate(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  const k = new Date(d.getTime() + 9 * 3600 * 1000); // Intl 시간대 지원이 없는 환경(앱)도 고려
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${k.getUTCFullYear()}-${pad(k.getUTCMonth() + 1)}-${pad(k.getUTCDate())} ${pad(k.getUTCHours())}:${pad(k.getUTCMinutes())}`;
}

/** 등록 화면의 항목 정의 (웹·앱 공용) */
export const POST_FIELDS: { key: keyof PostFields; label: string; placeholder: string; max: number; hint?: string; url?: boolean }[] = [
  { key: "title", label: "서비스 이름", placeholder: "예: 오늘 뭐 먹지", max: 100 },
  { key: "author", label: "저자", placeholder: "만든 사람 또는 팀", max: 50 },
  { key: "deploy_url", label: "배포 링크", placeholder: "https://my-service.vercel.app", max: 500, url: true },
  { key: "github_url", label: "GitHub 링크", placeholder: "https://github.com/아이디/저장소", max: 500, url: true, hint: "github.com 주소만 받습니다." },
  { key: "demo_url", label: "데모 영상", placeholder: "YouTube·Vimeo 링크 또는 https://….mp4", max: 500, url: true,
    hint: "YouTube·Vimeo 링크나 https로 시작하는 .mp4/.webm 주소는 바로 재생됩니다." },
];
