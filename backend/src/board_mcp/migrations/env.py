"""Alembic 실행 환경. BoardStore가 열어 둔 연결(config.attributes["connection"])로 마이그레이션합니다.

명령줄에서 직접 돌릴 때: backend 폴더에서 `uv run alembic upgrade head` (DATABASE_URL 또는 BOARD_DB_PATH 사용)
"""

from alembic import context

from board_mcp.db import BoardStore, database_target

connection = context.config.attributes.get("connection")
if connection is None:  # alembic 명령줄
    BoardStore(database_target())  # 저장소를 열면 head까지 올라감
else:
    context.configure(connection=connection, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
