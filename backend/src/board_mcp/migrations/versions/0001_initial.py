"""처음 스키마: posts, comments

Alembic 도입 전에 만들어진 DB(Neon 운영 DB 포함)에는 이미 테이블이 있으므로, 없을 때만 만듭니다.

Revision ID: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Postgres는 BIGINT(BIGSERIAL), SQLite는 INTEGER PRIMARY KEY(rowid 자동 증가)
ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("posts"):
        op.create_table(
            "posts",
            sa.Column("id", ID, primary_key=True, autoincrement=True),
            sa.Column("board", sa.Text, nullable=False, server_default="free"),
            sa.Column("title", sa.Text, nullable=False),
            sa.Column("description", sa.Text, nullable=False),
            sa.Column("author", sa.Text, nullable=False),
            sa.Column("github_url", sa.Text, nullable=False),
            sa.Column("demo_url", sa.Text, nullable=False),
            sa.Column("deploy_url", sa.Text, nullable=False),
            sa.Column("password_hash", sa.Text, nullable=False),
            sa.Column("views", sa.Integer, nullable=False, server_default="0"),
            sa.Column("likes", sa.Integer, nullable=False, server_default="0"),
            sa.Column("created_at", sa.Text, nullable=False),
            sa.Column("updated_at", sa.Text, nullable=False),
            sqlite_autoincrement=True,
        )
        op.create_index("idx_posts_board", "posts", ["board", sa.text("id DESC")])
    if not insp.has_table("comments"):
        op.create_table(
            "comments",
            sa.Column("id", ID, primary_key=True, autoincrement=True),
            sa.Column("post_id", ID, sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("content", sa.Text, nullable=False),
            sa.Column("author", sa.Text, nullable=False),
            sa.Column("password_hash", sa.Text, nullable=False),
            sa.Column("created_at", sa.Text, nullable=False),
            sqlite_autoincrement=True,
        )
        op.create_index("idx_comments_post", "comments", ["post_id", "id"])


def downgrade() -> None:
    op.drop_table("comments")
    op.drop_table("posts")
