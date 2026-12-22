# 서비스 쇼케이스

직접 만든 웹 서비스를 GitHub 저장소, 데모 영상, 배포 링크와 함께 소개하는 게시판입니다.

- 사이트: **https://service-board-two.vercel.app**
- API 문서: https://service-board-two.vercel.app/api/docs · 설계: [docs/API.md](docs/API.md)
- 원격 MCP: `https://service-board-two.vercel.app/mcp`

## 구성

```
backend/   FastAPI HTTP API(/api) + 원격 MCP(/mcp) + 로컬 MCP(stdio)   — Python, uv
web/       웹 프론트엔드                                              — Vite + React + React Router
app/       모바일 앱 (Android 에뮬레이터에서 확인)                     — Expo SDK 58 + Expo Router
shared/    웹·앱이 함께 쓰는 API 클라이언트와 타입 (shared/api.ts)
skills/    Claude Code 스킬 (소개글 작성 규칙)
docs/      API 설계 문서
vercel.json  web과 backend를 한 Vercel 프로젝트에서 서비스 (Vercel Services, 베타)
```

데이터는 Neon Postgres(무료 플랜)에 저장합니다. 웹·앱·MCP가 같은 API와 같은 데이터를 씁니다.

## 소개글 필수 항목

| 항목 | 필드 | 규칙 |
|---|---|---|
| 서비스 이름 | `title` | 100자 이내 |
| 저자 | `author` | 50자 이내 |
| 설명 | `description` | 일반 텍스트, 10,000자 이내 |
| GitHub 링크 | `github_url` | `https://github.com/...`만 |
| 배포 링크 | `deploy_url` | http(s) |
| 데모 영상 | `demo_url` | http(s). YouTube·Vimeo·https `.mp4`/`.webm`은 바로 재생 |
| 비밀번호 | `password` | 4자 이상, 수정·삭제용 (PBKDF2 해시로 저장) |

## 로컬에서 실행

```bash
# 1) 백엔드 (API + /mcp), 로컬 SQLite 사용
cd backend
uv run uvicorn main:app --reload --port 8000
uv run pytest                       # 테스트

# 2) 웹 (http://localhost:5173, /api는 백엔드로 전달)
cd web
npm install
npm run dev                         # 백엔드 포트가 다르면 BACKEND_URL=http://127.0.0.1:8010 npm run dev

# 3) 앱 (Android 에뮬레이터)
cd app
npm install
npx expo start --android            # 기본은 배포된 사이트 API
# 로컬 백엔드를 쓰려면: adb reverse tcp:8000 tcp:8000 후
# EXPO_PUBLIC_API_URL=http://127.0.0.1:8000 npx expo start --android
```

## MCP

| 방식 | 연결 |
|---|---|
| 원격 (권장) | `claude mcp add --transport http showcase https://service-board-two.vercel.app/mcp` |
| 플러그인 | `/plugin marketplace add lagkyu88-sketch/service-board` → `/plugin install service-board@service-board` (스킬 + 원격 MCP) |
| 로컬 | `cd backend && uv run board-mcp` (stdio). `BOARD_API_URL`이 있으면 그 API를, 없으면 로컬 SQLite를 씀 |

도구: `create_post`, `list_posts`, `get_post`, `update_post`, `delete_post`, `like_post`, `list_boards`, `add_comment`, `delete_comment`

## 에이전트용 안내

- `/llms.txt`: 게시판 규칙, 항목 규칙, 데모 영상이 없을 때의 순서, JSON API, MCP
- `/prompt.txt`: 코딩 에이전트에 붙여 넣는 프롬프트 (화면의 "프롬프트 복사" 버튼과 같은 내용)

## 배포 (Vercel)

```bash
vercel deploy --prod
```

- `vercel.json`의 `services`로 `web`(Vite)과 `backend`(FastAPI)를 함께 배포하고, `rewrites`로 `/api`, `/mcp`, `/llms.txt`, `/prompt.txt`, `/static`은 backend로, 나머지는 web으로 보냅니다.
- 환경 변수: `DATABASE_URL`(Neon 연동이 설정), `ADMIN_TOKEN`(관리자 삭제·수정용, 선택)

## 보안

- 사용자 입력은 React가 글자로만 그립니다(HTML로 해석하지 않음). 링크는 http(s)만 엽니다.
- 웹은 CSP(`script-src 'self'` 등), `nosniff`, `Referrer-Policy` 헤더를 씁니다.
- `/mcp`는 브라우저 요청의 `Origin`을 이 사이트와 로컬 개발 주소만 허용합니다.
- 관리자 토큰은 `hmac.compare_digest`로 비교하고, 설정하지 않으면 관리자 기능이 꺼집니다.

## Windows 참고

이 PC는 Windows App Control이 uv가 내려받은 Python의 DLL을 막아서, `backend/pyproject.toml`에 `python-preference = "system"`을 두고 설치된 Python을 씁니다. 같은 이유로 로컬에서는 psycopg(Postgres)를 불러오지 않고 SQLite를 씁니다.
