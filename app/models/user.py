"""User 모델 — kevinsaem_unified와 공유되는 운영 테이블.

★★★ 절대 자유 수정 금지 ★★★
이 파일은 `/Users/kevin/project/kevinsaem_unified/app/models/user.py`의 사본.
컬럼 추가/변경이 필요하면 **반드시 unified 쪽에서 먼저 결정·마이그레이션** 후
이 사본을 동기화해야 한다. 한쪽만 수정하면 alembic 충돌·런타임 오류.

원본 위치: /Users/kevin/project/kevinsaem_unified/app/models/user.py
복사 시점: 2026-05-21
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class User(Base):
    """사용자 기본 테이블. 게임 사이트에서는 학생(primary_role='student')만 주로 사용."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), comment="실명")
    nickname: Mapped[Optional[str]] = mapped_column(String(50), comment="닉네임(게임명 재사용)")
    phone: Mapped[Optional[str]] = mapped_column(String(20), index=True, comment="전화번호")
    email: Mapped[Optional[str]] = mapped_column(String(100), index=True, unique=True)
    pin_hash: Mapped[Optional[str]] = mapped_column(String(128), comment="bcrypt 4자리 PIN")
    password_hash: Mapped[Optional[str]] = mapped_column(String(128))
    pin_fail_count: Mapped[int] = mapped_column(default=0)
    pin_locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    primary_role: Mapped[str] = mapped_column(
        String(20), default="student", index=True,
        comment="student | parent | mentor | admin | super_admin | ..."
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    profile_image_url: Mapped[Optional[str]] = mapped_column(String(500))
    bio: Mapped[Optional[str]] = mapped_column(Text)
    grade: Mapped[Optional[str]] = mapped_column(String(20), comment="초1~고3, 성인")
    grade_year_updated: Mapped[Optional[int]] = mapped_column()
    birth_year: Mapped[Optional[int]] = mapped_column()
    center_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("centers.id"), index=True
    )
    parent_phone: Mapped[Optional[str]] = mapped_column(String(20), index=True)
    school_name: Mapped[Optional[str]] = mapped_column(String(100))
    enrollment_status: Mapped[Optional[str]] = mapped_column(
        String(20), default="active", index=True,
        comment="active | paused | withdrawn | waiting | trial | counseling | hold"
    )
    zip_code: Mapped[Optional[str]] = mapped_column(String(10))
    address_line1: Mapped[Optional[str]] = mapped_column(String(300))
    address_line2: Mapped[Optional[str]] = mapped_column(String(200))
    recommended_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), index=True)
    channel_code: Mapped[Optional[str]] = mapped_column(String(30), index=True)
    material_balance: Mapped[int] = mapped_column(default=0, comment="재료비 잔액(원)")
    mentor_type: Mapped[Optional[str]] = mapped_column(String(20), index=True, nullable=True)
    kakao_id: Mapped[Optional[str]] = mapped_column(String(40), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # === 관계 ===
    roles: Mapped[list["UserRole"]] = relationship(
        "UserRole",
        back_populates="user",
        lazy="selectin",
        foreign_keys="UserRole.user_id",
    )

    @property
    def role_names(self) -> set[str]:
        return {r.role for r in self.roles if r.is_active}

    @property
    def is_student(self) -> bool:
        return "student" in self.role_names or self.primary_role == "student"

    @property
    def is_reviewer(self) -> bool:
        """작품 심사 권한 — 멘토·관리자·시니어 멘토."""
        names = self.role_names | {self.primary_role}
        return bool(names & {"mentor", "senior_mentor", "admin", "super_admin"})

    def __repr__(self) -> str:
        return f"<User id={self.id} name={self.name!r} role={self.primary_role}>"


class UserRole(Base):
    """복수 역할 — 한 사람이 여러 역할 보유 가능."""
    __tablename__ = "user_roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20), index=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    granted_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))

    user: Mapped["User"] = relationship(
        "User", back_populates="roles", foreign_keys=[user_id]
    )

    __table_args__ = (
        UniqueConstraint("user_id", "role", name="uq_user_role"),
    )

    def __repr__(self) -> str:
        return f"<UserRole user_id={self.user_id} role={self.role!r}>"
