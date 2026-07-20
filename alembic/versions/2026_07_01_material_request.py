"""student_game_material_request — 학생이 학원에 재료를 신청."""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "a2b7c4d9"
down_revision: Union[str, None] = "f1c4d8a2"   # student_feedback 다음
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _has_table("student_game_material_request"):
        return
    op.create_table(
        "student_game_material_request",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("shop_url", sa.String(500), nullable=True),
        sa.Column("qty", sa.Integer(), nullable=True,
                  comment="학생이 입력한 희망 수량"),
        sa.Column("unit_price", sa.Integer(), nullable=True,
                  comment="admin이 채우는 단가(원)"),
        sa.Column("total_price", sa.Integer(), nullable=True,
                  comment="admin이 채우는 총액(원) = qty * unit_price"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending",
                  comment="pending | in_progress | done | failed | rejected"),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_sgmr_user_created", "student_game_material_request",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    if _has_table("student_game_material_request"):
        op.drop_table("student_game_material_request")
