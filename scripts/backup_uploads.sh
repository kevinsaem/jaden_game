#!/usr/bin/env bash
# ============================================================
# prod 일일 자동 백업 — uploads/ + DB
# /etc/cron.d/game-backup 에 등록해 매일 02:00 실행.
#
# 보관: /opt/game-backup/uploads-YYYY-MM-DD/ 7일치
#       /opt/game-backup/db-YYYY-MM-DD.sql.gz 7일치
# 손실 시 복구: rsync -a /opt/game-backup/uploads-2026-06-23/ /opt/game/uploads/
# ============================================================
set -euo pipefail

BACKUP_ROOT="/opt/game-backup"
DATE=$(date +%Y-%m-%d)
KEEP_DAYS=7

mkdir -p "$BACKUP_ROOT"

# 1) uploads/ rsync 스냅샷
SRC="/opt/game/uploads/"
DST="$BACKUP_ROOT/uploads-$DATE/"
rsync -a --delete "$SRC" "$DST"
echo "[$(date)] uploads backup → $DST"

# 2) DB dump (game 테이블만 — booking·admin 공유 테이블은 제외)
#    .pgpass 또는 환경변수로 인증 설정 필요.
#    여기서는 .env.prod 의 DATABASE_URL 파싱.
ENV_FILE="/opt/game/.env.prod"
if [ -f "$ENV_FILE" ]; then
  DB_URL=$(grep -E '^DATABASE_URL=' "$ENV_FILE" | head -1 | cut -d= -f2- | tr -d '"' | tr -d "'")
  if [ -n "$DB_URL" ]; then
    DUMP="$BACKUP_ROOT/db-$DATE.sql.gz"
    # 게임 테이블만 dump (접두사 game_ / student_game_)
    pg_dump "$DB_URL" \
      --table='student_game_*' --table='game_*' \
      --no-owner --no-acl \
      | gzip > "$DUMP"
    echo "[$(date)] db backup → $DUMP ($(du -h "$DUMP" | cut -f1))"
  fi
fi

# 3) 오래된 백업 정리 (7일 초과)
find "$BACKUP_ROOT" -maxdepth 1 -name "uploads-*" -type d -mtime +$KEEP_DAYS -exec rm -rf {} +
find "$BACKUP_ROOT" -maxdepth 1 -name "db-*.sql.gz" -mtime +$KEEP_DAYS -delete

echo "[$(date)] 백업 완료, ${KEEP_DAYS}일 이전 자동 삭제"
