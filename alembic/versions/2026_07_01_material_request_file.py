"""student_game_material_request_file — 재료 신청에 첨부되는 파일(다중, 예: STL)."""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "b3c8d5e0"
down_revision: Union[str, None] = "a2b7c4d9"   # material_request 다음
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _has_table("student_game_material_request_file"):
        return
    op.create_table(
        "student_game_material_request_file",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("original_name", sa.String(300), nullable=False,
                  comment="학생이 올린 원본 파일명"),
        sa.Column("stored_path", sa.String(500), nullable=False,
                  comment="uploads 루트 기준 상대경로 (예: material-requests/12/uuid.stl)"),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["request_id"], ["student_game_material_request.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_sgmrf_request", "student_game_material_request_file", ["request_id"],
    )


def downgrade() -> None:
    if _has_table("student_game_material_request_file"):
        op.drop_table("student_game_material_request_file")
