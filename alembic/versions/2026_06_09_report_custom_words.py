"""student_game_report_word — 학생이 리포트에서 직접 추가한 단어 (재사용)."""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "a3b4c5d6"
down_revision: Union[str, None] = "f1a2b3c4"
branch_labels = None
depends_on = None


def _has_table(table_name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return inspector.has_table(table_name)


def upgrade() -> None:
    if _has_table("student_game_report_word"):
        return  # 멱등
    op.create_table(
        "student_game_report_word",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False,
                  comment="emotion | situation | keyword"),
        sa.Column("word", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "kind", "word",
                            name="uq_sgrw_user_kind_word"),
        sa.CheckConstraint("kind IN ('emotion','situation','keyword')",
                           name="ck_sgrw_kind"),
    )
    op.create_index(
        "ix_sgrw_user_id", "student_game_report_word", ["user_id"]
    )


def downgrade() -> None:
    if not _has_table("student_game_report_word"):
        return
    op.drop_index("ix_sgrw_user_id", table_name="student_game_report_word")
    op.drop_table("student_game_report_word")
