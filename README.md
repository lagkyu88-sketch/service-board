# 서비스 쇼케이스 (board-mcp)

직접 만든 웹 서비스를 소개하는 게시판입니다. **사이트: https://service-board-two.vercel.app** (API 문서: https://service-board-two.vercel.app/api/docs)

한 저장소에 세 가지가 들어 있습니다.

| 구성 | 설명 |
|---|---|
| 웹 사이트 + HTTP API | FastAPI. 목록·검색, 상세(YouTube/Vimeo 데모 영상 재생), 작성·수정, 비밀번호 삭제 팝업, 댓글, 좋아요. Vercel에 배포 |
| MCP 서버 | 같은 기능을 MCP 도구로 제공. `BOARD_API_URL`이 있으면 배포된 API를, 없으면 로컬 SQLite를 사용 |
| Claude Code 플러그인 | 스킬(작성 규칙) + MCP 서버 묶음 |

## 소개글 필수 항목

| 항목 | 인자 | 규칙 |
|---|---|---|
| 서비스 이름 | `title` | 200자 이하 |
| 설명 | `description` | 필수 |
| 저자 | `author` | 50자 이하 |
| 깃허브 링크 | `github_url` | `https://github.com/...` |
| 데모 영상 | `demo_url` | http/https URL |
| 배포 링크 | `deploy_url` | http/https URL |
| 비밀번호 | `password` | 4자 이상, 수정·삭제용 |

하나라도 비었거나 URL 형식이 틀리면 글이 등록되지 않습니다. 수정할 때도 필수 항목을 빈 값으로 바꿀 수 없습니다.

## 에이전트용 안내

- `/llms.txt`: 코딩 에이전트가 읽는 게시판 규칙, 항목 규칙, 데모 영상이 없을 때의 순서, JSON API 설명
- `/prompt.txt`: 사람이 코딩 에이전트에 붙여 넣는 프롬프트 (목록·등록 화면의 "프롬프트 복사" 버튼과 같은 내용)
- Claude Code에서 플러그인 설치: `/plugin marketplace add lagkyu88-sketch/service-board` → `/plugin install service-board@service-board`

## MCP 도구

| 도구 | 설명 |
|---|---|
| `create_post` | 소개글 작성 (위 필수 항목 + 선택 `board`, 기본 `free`) |
| `list_posts` | 최신순 목록, 분류 필터·키워드 검색(이름/설명/저자)·페이지네이션 |
| `get_post` | 소개글 + 댓글 조회 (조회수 +1) |
| `update_post` | 바꿀 항목만 수정 (비밀번호 필요) |
| `delete_post` | 소개글 삭제, 댓글도 함께 삭제 (비밀번호 필요) |
| `like_post` | 좋아요 |
| `list_boards` | 분류별 글 수 |
| `add_comment` / `delete_comment` | 댓글 작성/삭제 (삭제 시 비밀번호 필요) |

- 리소스: `board://posts/{post_id}` (조회수 증가 없음)
- 프롬프트: `summarize_post`
- 비밀번호는 PBKDF2-SHA256(솔트 포함)으로 해시해 저장하고, 응답에는 포함하지 않습니다.

## Claude Code 플러그인 (`service-board`)

이 폴더 자체가 Claude Code 플러그인입니다. 설치하면 스킬과 MCP 서버가 함께 들어옵니다.

| 구성 | 위치 |
|---|---|
| 매니페스트 | `.claude-plugin/plugin.json` |
| 스킬 | `skills/service-board/SKILL.md` (소개글 작성 규칙: 필수 항목 수집, 빠진 항목은 질문, 등록 전 확인) |
| MCP 서버 | `mcp-servers.json` (plugin.json에서 지정) → `uv --directory ${CLAUDE_PLUGIN_ROOT} run board-mcp` |

- 설치하는 PC에 [uv](https://docs.astral.sh/uv/)가 있어야 합니다. 첫 실행 때 uv가 의존성을 설치합니다.
- 게시판 DB는 사용자마다 각자의 PC(`~/.board-mcp/board.db`)에 따로 생깁니다.
- 로컬에서 바로 써 보기: `claude --plugin-dir C:/Users/woalt/orca/projects/2026.12.22`
- 검사: `claude plugin validate .`

## HTTP API

| 메서드 | 경로 | 설명 | 주요 응답 |
|---|---|---|---|
| GET/HEAD | `/` | 웹 화면 | 200 |
| GET | `/api/posts?board=&keyword=&page=&page_size=` | 목록·검색 | 200 |
| POST | `/api/posts` | 작성 | 201, 필수 항목 누락·잘못된 링크 422 |
| GET | `/api/posts/{id}?view=true` | 상세(조회수 +1, `view=false`면 그대로) | 200, 없음 404 |
| PATCH | `/api/posts/{id}` | 수정 (`password` 필수) | 200, 비밀번호 틀림 403 |
| DELETE | `/api/posts/{id}` | 삭제 (`X-Post-Password` 헤더나 본문 `{"password"}`, 관리자는 `Authorization: Bearer`) | 204, 403 |
| POST | `/api/posts/{id}/like` | 좋아요 | 200 |
| POST | `/api/posts/{id}/comments` | 댓글 작성 (`{content, author}`, 이름을 비우면 익명) | 201 |
| DELETE | `/api/comments/{id}` | 댓글 삭제 (비밀번호 또는 관리자 토큰) | 204, 403 |
| GET | `/api/boards` | 분류별 글 수 | 200 |
| GET | `/api/docs` | API 문서(Swagger) | 200 |

보안: 비밀번호는 PBKDF2 해시로만 저장, 링크는 http/https만 허용(`javascript:` 차단), 화면은 사용자 입력을 텍스트로만 표시,
CSP·nosniff 헤더, 데모 영상은 YouTube(nocookie)·Vimeo만 임베드, 관리자 토큰은 `ADMIN_TOKEN` 환경 변수가 있을 때만 동작.

## Vercel 배포

1. vercel.com → Add New → Project → 이 GitHub 저장소 Import (Framework는 자동으로 FastAPI, 진입점은 `app.py`)
2. 프로젝트의 Storage 탭 → Neon(Postgres) 생성 후 프로젝트에 연결 → `DATABASE_URL` 등이 자동으로 들어갑니다
3. (선택) Settings → Environment Variables에 `ADMIN_TOKEN` 추가
4. Redeploy. `https://<배포 주소>/api/health`가 `{"ok":true,"database":"postgres"}`면 성공

로컬 실행: `uv run uvicorn app:app --reload` → http://127.0.0.1:8000 (SQLite 사용)

## 실행

```bash
uv sync
uv run board-mcp                                           # stdio
uv run board-mcp --transport streamable-http --port 8000   # http://127.0.0.1:8000/mcp
uv run mcp dev src/board_mcp/server.py                     # MCP Inspector
uv run pytest
```

DB 위치는 기본 `~/.board-mcp/board.db`이며, `BOARD_DB_PATH` 환경 변수로 바꿀 수 있습니다.

## 플러그인 없이 MCP만 등록하기

```bash
claude mcp add board -- uv --directory C:/Users/woalt/orca/projects/2026.12.22 run board-mcp
```

```json
{
  "mcpServers": {
    "board": {
      "command": "uv",
      "args": ["--directory", "C:/Users/woalt/orca/projects/2026.12.22", "run", "board-mcp"]
    }
  }
}
```

## 참고: Windows 애플리케이션 제어 정책

이 PC에서는 uv가 내려받은 Python 빌드의 `_sqlite3`, `_asyncio`, `_hashlib` DLL이 차단됩니다. 그래서
`pyproject.toml`에 `python-preference = "system"`을 설정해, 설치된 시스템 Python을 먼저 쓰고 없을 때만 uv가 Python을 내려받게 했습니다.
