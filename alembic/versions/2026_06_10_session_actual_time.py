"""student_game_session_actual_time — 학생의 실제 수업 시작/종료 시각 기록."""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "c4e6f8b1"
down_revision: Union[str, None] = "b1d3f5a7"
branch_labels = None
depends_on = None


def _has_table(table_name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return inspector.has_table(table_name)


def upgrade() -> None:
    if _has_table("student_game_session_actual_time"):
        return  # 멱등
    op.create_table(
        "student_game_session_actual_time",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        # 자유연습/세션 미배정 학생 대응 위해 NULL 허용 (FK는 DB 마이그레이션에서만)
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("actual_start_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("actual_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        # 학생 + 날짜 = 1행 (자유연습이든 정규든 하루 1건)
        sa.UniqueConstraint("user_id", "session_date",
                            name="uq_sgsat_user_date"),
    )
    op.create_index(
        "ix_sgsat_user_session", "student_game_session_actual_time",
        ["user_id", "session_id"]
    )


def downgrade() -> None:
    if not _has_table("student_game_session_actual_time"):
        return
    op.drop_index("ix_sgsat_user_session",
                  table_name="student_game_session_actual_time")
    op.drop_table("student_game_session_actual_time")
