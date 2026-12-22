# 서비스 쇼케이스 백엔드

FastAPI HTTP API(`/api/...`)와 원격 MCP(`/mcp`), 로컬 MCP 서버(`board-mcp`)입니다.
전체 설명과 API 설계는 저장소 루트의 README.md와 docs/API.md를 보세요.

```bash
uv run uvicorn main:app --reload --port 8000   # API + /mcp
uv run board-mcp                               # 로컬 MCP (stdio)
uv run pytest
```
