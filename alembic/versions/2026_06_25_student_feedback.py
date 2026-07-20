"""student_game_feedback — 수강생이 작성하는 오류·제안·질문 게시글."""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "f1c4d8a2"
down_revision: Union[str, None] = "e8f3c5d2"   # cash_market 다음
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _has_table("student_game_feedback"):
        return
    op.create_table(
        "student_game_feedback",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False,
                  comment="bug | suggestion | question | other"),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("page_url", sa.String(300), nullable=True,
                  comment="발생한 페이지 URL (자동 수집)"),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="open",
                  comment="open | answered | closed"),
        sa.Column("admin_reply", sa.Text(), nullable=True),
        sa.Column("admin_replied_by", sa.BigInteger(), nullable=True),
        sa.Column("admin_replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False, index=True),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_sgf_user_created", "student_game_feedback",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    if _has_table("student_game_feedback"):
        op.drop_table("student_game_feedback")
