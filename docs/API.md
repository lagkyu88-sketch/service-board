# 서비스 쇼케이스 API 설계

웹(React), 앱(Expo), MCP가 모두 이 API 하나를 씁니다.

```
             ┌──────────── https://service-board-two.vercel.app ────────────┐
 브라우저 ──▶ │  /            web 서비스 (Vite + React, 정적 파일)            │
 Expo 앱 ───▶ │  /api/...     backend 서비스 (FastAPI)  ──┐                   │
 Claude ────▶ │  /mcp         backend 서비스 (원격 MCP) ──┼──▶ Neon Postgres  │
 에이전트 ──▶ │  /llms.txt    backend 서비스 (에이전트 안내)                  │
             └──────────────────────────────────────────────────────────────┘
```

- 한 Vercel 프로젝트 안에 두 서비스(web, backend)를 두고 `vercel.json`의 `rewrites`로 주소를 나눕니다 (Vercel Services, 베타).
- 웹은 같은 주소의 `/api`를 부르므로 CORS가 필요 없습니다. 앱은 브라우저가 아니라 CORS 제약이 없습니다.
- 대화형 문서(OpenAPI): `/api/docs`, 스키마: `/api/openapi.json`
- 공용 클라이언트와 타입: `shared/api.ts` (웹·앱이 같은 파일을 씁니다)

## 공통 규칙

| 항목 | 규칙 |
|---|---|
| 형식 | 요청·응답 본문은 JSON(UTF-8) |
| 시간 | ISO 8601, UTC (`2026-12-22T01:55:12+00:00`). 화면에서는 한국 시간으로 보여 줍니다 |
| 인증 | 계정이 없습니다. 글마다 정한 **비밀번호**로 수정·삭제합니다 |
| 관리자 | `Authorization: Bearer <ADMIN_TOKEN>`이면 비밀번호 없이 수정·삭제. 토큰은 서버 환경 변수에만 있습니다 |
| 캐시 | `/api/` 응답은 `Cache-Control: no-store` |
| 오류 | `{"detail": "한국어 오류 문장"}` + 상태 코드 |

### 상태 코드

| 코드 | 뜻 | 예 |
|---|---|---|
| 200 | 성공 | 목록, 상세, 수정 |
| 201 | 만들어짐 | 글 등록, 댓글 등록 |
| 204 | 성공(본문 없음) | 삭제 |
| 403 | 비밀번호 없음·틀림, 관리자 토큰 틀림 | `{"detail": "비밀번호가 맞지 않습니다."}` |
| 404 | 없는 글·댓글 | `{"detail": "7번 게시글이 없습니다."}` |
| 422 | 입력값 오류 | `{"detail": "데모 영상 링크는 http:// 또는 https://로 시작하는 올바른 주소여야 합니다."}` |

## 자원

### Post (소개글)

| 필드 | 타입 | 규칙 |
|---|---|---|
| `id` | number | 서버가 정함 |
| `title` | string | 서비스 이름, 필수, 100자 이내 |
| `author` | string | 만든 사람/팀, 필수, 50자 이내 |
| `description` | string | 일반 텍스트, 필수, 10,000자 이내 |
| `github_url` | string | 필수, `https://github.com/...`만 |
| `deploy_url` | string | 필수, http(s) |
| `demo_url` | string | 필수, http(s). YouTube·Vimeo·https `.mp4`/`.webm`은 화면에서 바로 재생 |
| `password` | string | 쓰기 전용, 4~100자. Google로 로그인한 요청이면 생략 가능. 응답에 나오지 않음(Argon2id 해시로 저장) |
| `verified` | boolean | Google 계정으로 로그인해서 쓴 글 |
| `mine` | boolean | 지금 로그인한 계정이 쓴 글 (그 계정은 비밀번호 없이 수정·삭제) |
| `views`, `likes` | number | 조회수, 좋아요 |
| `created_at`, `updated_at` | string | ISO 8601 |

목록에서는 `description` 대신 앞부분 300자인 `summary`와 `comment_count`가 옵니다.

### Comment (댓글)

| 필드 | 타입 | 규칙 |
|---|---|---|
| `id`, `post_id` | number | |
| `content` | string | 필수, 2,000자 이내 |
| `author` | string | 비우면 `"익명"` |
| `password` | string | 선택. 주면 나중에 직접 지울 수 있고, 비우면 관리자만 지울 수 있음 (로그인했으면 그 계정으로 지움) |
| `verified`, `mine` | boolean | Post와 같음 |

## 엔드포인트

| 메서드 | 경로 | 설명 | 성공 |
|---|---|---|---|
| GET | `/api/posts?q=&page=1&per_page=12` | 목록(최신순). `q`는 이름·설명·저자 검색, `per_page` 최대 100 | 200 `{page, page_size, total, total_pages, posts[]}` |
| POST | `/api/posts` | 등록. 본문 `{title, author, description, github_url, deploy_url, demo_url, password}` | 201 Post |
| GET | `/api/posts/{id}?view=true` | 상세 + `comments[]`. `view=false`면 조회수를 올리지 않음 | 200 Post |
| PATCH | `/api/posts/{id}` | 일부 수정. 본문 `{바꿀 항목..., password}` | 200 Post |
| DELETE | `/api/posts/{id}` | 삭제(댓글도 함께). 헤더 `X-Post-Password` 또는 본문 `{password}` | 204 |
| POST | `/api/posts/{id}/like` | 좋아요 +1 | 200 `{post_id, likes}` |
| POST | `/api/posts/{id}/comments` | 댓글. 본문 `{content, author?, password?}` | 201 Comment |
| DELETE | `/api/comments/{id}` | 댓글 삭제. 헤더 `X-Post-Password` 또는 본문 `{password}` | 204 |
| GET | `/api/boards` | 분류별 글 수 | 200 |
| GET/HEAD | `/api/health` | 상태 확인 `{ok, database}` | 200 |
| GET | `/api/auth/me` | 로그인 상태 `{enabled, user: {name, email, picture} \| null}` | 200 |
| GET | `/api/auth/google/login?next=/경로` | Google 로그인 화면으로 이동. 끝나면 `next`(사이트 내부 경로)로 돌아옴 | 302 |
| GET | `/api/auth/google/callback` | Google이 돌려보내는 주소 (직접 부르지 않음) | 302 |
| POST | `/api/auth/logout` | 로그아웃 | 204 |

로그인은 웹 전용 쿠키 세션입니다. 앱·MCP는 지금처럼 비밀번호를 씁니다. `/api` 쓰기 요청은 IP당 1분 30회로 제한되며, 넘으면 429를 받습니다.

### 예시

```bash
# 목록 검색
curl "https://service-board-two.vercel.app/api/posts?q=게시판&per_page=5"

# 등록
curl -X POST https://service-board-two.vercel.app/api/posts \
  -H "Content-Type: application/json" \
  -d '{"title":"오늘 뭐 먹지","author":"홍길동","description":"점심 메뉴 돌림판",
       "github_url":"https://github.com/me/lunch","deploy_url":"https://lunch.vercel.app",
       "demo_url":"https://youtu.be/xxxxxxxxxxx","password":"1234"}'

# 삭제
curl -X DELETE https://service-board-two.vercel.app/api/posts/7 -H "X-Post-Password: 1234"
```

## 원격 MCP (`/mcp`)

같은 백엔드에 MCP 서버를 붙였습니다. HTTP API와 **같은 저장소**를 쓰므로, MCP로 올린 글이 웹과 앱에 바로 보입니다.

| 항목 | 값 |
|---|---|
| 주소 | `https://service-board-two.vercel.app/mcp` |
| 전송 방식 | Streamable HTTP, 세션 없음(stateless), JSON 응답 — 서버리스에서 요청마다 처리 |
| 보안 | 브라우저 요청(`Origin` 헤더)은 이 사이트와 로컬 개발 주소만 허용(DNS 리바인딩 방지). 비밀번호 규칙은 HTTP API와 같음 |
| 도구 | `create_post`, `list_posts`, `get_post`, `update_post`, `delete_post`, `like_post`, `list_boards`, `add_comment`, `delete_comment` |
| 리소스 | `board://posts/{post_id}` (조회수를 올리지 않음) |
| 프롬프트 | `summarize_post` |

연결 방법:

```bash
# Claude Code
claude mcp add --transport http showcase https://service-board-two.vercel.app/mcp

# 또는 플러그인 (스킬 + MCP)
/plugin marketplace add lagkyu88-sketch/service-board
/plugin install service-board@service-board
```

MCP 도구와 HTTP API의 대응:

| MCP 도구 | HTTP |
|---|---|
| `list_posts(keyword, page, page_size)` | `GET /api/posts?q=` |
| `get_post(post_id)` | `GET /api/posts/{id}` |
| `create_post(...)` | `POST /api/posts` |
| `update_post(post_id, password, ...)` | `PATCH /api/posts/{id}` |
| `delete_post(post_id, password)` | `DELETE /api/posts/{id}` |
| `add_comment(post_id, content, author?, password?)` | `POST /api/posts/{id}/comments` |

## 클라이언트

| 클라이언트 | 위치 | API 주소 |
|---|---|---|
| 웹 | `web/` (Vite + React + React Router) | 같은 주소의 `/api` (개발 중에는 Vite가 백엔드로 전달) |
| 앱 | `app/` (Expo SDK 58 + Expo Router) | `EXPO_PUBLIC_API_URL`, 기본은 배포된 사이트 |
| MCP | 원격 `/mcp`, 또는 로컬 `uv run board-mcp` | 로컬 MCP는 `BOARD_API_URL`이 있으면 그 API를, 없으면 로컬 SQLite를 씀 |
