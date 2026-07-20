"""리포트 바이럴 공유 시스템 — 테이블 3개 + 포인트룰 3개

student_game_report_cheer   : 부모 응원메시지
student_game_report_share   : 공유 토큰 + 비식별 스냅샷
student_game_share_view     : 외부 조회 이벤트 = 디바이스 지급 원장

포인트룰: report_share_first(50) / report_share_view(10) / cheer_received(20)

★ 전부 신규 테이블(student_game_* 접두사) + 포인트룰 데이터만.
  unified 소유 테이블(users/class_sessions 등) 스키마 변경 없음 → 운영 DB 안전.
  users 만 FK(ON DELETE CASCADE), class_session_id 는 소프트참조(FK 안 검 — 앱간 결합 회피).

Revision ID: a6b7c8d9
Revises: f5a6b7c8
Create Date: 2026-07-20 12:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "a6b7c8d9"
down_revision: Union[str, None] = "f5a6b7c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# 확정 결정(2026-07-20): 첫반응 50P / 새방문 10P / 부모응원 20P.
# limit_per_day=NULL — 실제 한도는 share_view 테이블의 디바이스·주 게이트가 처리.
_NEW_RULES = [
    ("report_share_first", "공유 첫 반응",   50, None, 30),
    ("report_share_view",  "공유 새 방문",   10, None, 31),
    ("cheer_received",     "부모 응원 도착", 20, None, 32),
]


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    # ── (A) 부모 응원메시지 ──
    if not _has_table("student_game_report_cheer"):
        op.create_table(
            "student_game_report_cheer",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("class_session_id", sa.Integer(), nullable=False),  # 소프트참조
            sa.Column("student_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("short_code", sa.String(length=16), nullable=True),  # 어느 리포트코드에서 왔나(감사)
            sa.Column("author_role", sa.String(length=16),
                      server_default="parent", nullable=False),
            sa.Column("author_user_id", sa.Integer(), nullable=True),
            sa.Column("message", sa.String(length=500), nullable=False),  # 원문, 출력 시 이스케이프
            sa.Column("is_ai_assisted", sa.Boolean(),
                      server_default=sa.text("false"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("class_session_id", "author_role", "author_user_id",
                                name="uq_sgrc_session_author"),
        )
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgrc_student "
                   "ON student_game_report_cheer (student_id)")
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgrc_session "
                   "ON student_game_report_cheer (class_session_id)")

    # ── (B) 공유 링크/토큰 + 비식별 스냅샷 ──
    if not _has_table("student_game_report_share"):
        op.create_table(
            "student_game_report_share",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("share_token", sa.String(length=24), nullable=False),  # secrets.token_urlsafe(16)
            sa.Column("class_session_id", sa.Integer(), nullable=False),
            sa.Column("student_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("cheer_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_report_cheer.id", ondelete="SET NULL"),
                      nullable=True),
            sa.Column("created_by_role", sa.String(length=16),
                      server_default="parent", nullable=False),  # parent | student
            sa.Column("public_snapshot", postgresql.JSONB(), nullable=False),
            sa.Column("og_image_url", sa.String(length=300), nullable=True),
            sa.Column("is_active", sa.Boolean(),
                      server_default=sa.text("true"), nullable=False),
            sa.Column("total_view_count", sa.Integer(),
                      server_default="0", nullable=False),
            sa.Column("unique_reward_count", sa.Integer(),
                      server_default="0", nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("share_token", name="uq_sgrs_token"),
        )
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgrs_student "
                   "ON student_game_report_share (student_id)")
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgrs_session "
                   "ON student_game_report_share (class_session_id)")

    # ── (C) 외부 조회 이벤트 = 디바이스 지급 원장 ──
    if not _has_table("student_game_share_view"):
        op.create_table(
            "student_game_share_view",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("share_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_report_share.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("student_id", sa.Integer(), nullable=False),  # 보상 수령 학생(denorm)
            sa.Column("device_id", sa.String(length=64), nullable=False),  # kv_device 쿠키
            sa.Column("ip_hash", sa.String(length=64), nullable=True),   # 소금해시만
            sa.Column("ua_hash", sa.String(length=64), nullable=True),
            sa.Column("is_mobile", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("is_bot", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("rewarded", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("reward_point", sa.Integer(), server_default="0", nullable=False),
            sa.Column("skip_reason", sa.String(length=30), nullable=True),  # 차단 사유(모니터링)
            sa.Column("point_log_id", sa.BigInteger(), nullable=True),      # 감사 링크
            sa.Column("week_start", sa.Date(), nullable=False),            # 주 버킷(월요일)
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
        )
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgsv_dev "
                   "ON student_game_share_view (share_id, device_id, created_at)")
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgsv_ip "
                   "ON student_game_share_view (share_id, ip_hash, created_at)")
        op.execute("CREATE INDEX IF NOT EXISTS ix_sgsv_stu "
                   "ON student_game_share_view (student_id, created_at)")
        # 이중지급 하드가드 — 학생당 디바이스 주1회(리포트 무관): (student_id, device_id, week_start)
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_sgsv_reward "
            "ON student_game_share_view (student_id, device_id, week_start) WHERE rewarded"
        )

    # ── 포인트룰 3개 (멱등) ──
    if _has_table("student_game_point_rule"):
        for key, label, delta, lim, order in _NEW_RULES:
            op.execute(
                sa.text(
                    "INSERT INTO student_game_point_rule "
                    "(key, label, delta, limit_per_day, sort_order, is_active) "
                    "VALUES (:k, :l, :d, :lim, :o, true) "
                    "ON CONFLICT (key) DO NOTHING"
                ).bindparams(k=key, l=label, d=delta, lim=lim, o=order)
            )


def downgrade() -> None:
    if _has_table("student_game_point_rule"):
        op.execute(
            "DELETE FROM student_game_point_rule "
            "WHERE key IN ('report_share_first', 'report_share_view', 'cheer_received')"
        )
    for t in ("student_game_share_view",
              "student_game_report_share",
              "student_game_report_cheer"):
        if _has_table(t):
            op.drop_table(t)
