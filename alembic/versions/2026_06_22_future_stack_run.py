"""student_game_future_stack_run — FUTURE STACK 한 판당 1행."""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "d7a2b4e9"
down_revision: Union[str, None] = "c4e6f8b1"
branch_labels = None
depends_on = None


def _has_table(table_name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return inspector.has_table(table_name)


def upgrade() -> None:
    if _has_table("student_game_future_stack_run"):
        return  # 멱등
    op.create_table(
        "student_game_future_stack_run",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("score_ai", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("score_cash", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("score_stack", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("score_impact", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("title_key", sa.String(40), nullable=True,
                  comment="ai+cash / ai+stack / ... / master / null"),
        sa.Column("title_name", sa.String(80), nullable=True),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column("accuracy", sa.Integer(), nullable=True,
                  comment="0~100 명중률 %"),
        sa.Column("max_combo", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False, index=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_sgfsr_user_created", "student_game_future_stack_run",
        ["user_id", "created_at"]
    )


def downgrade() -> None:
    if not _has_table("student_game_future_stack_run"):
        return
    op.drop_index("ix_sgfsr_user_created",
                  table_name="student_game_future_stack_run")
    op.drop_table("student_game_future_stack_run")
