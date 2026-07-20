#!/usr/bin/env bash
# ============================================================
# 안전한 prod 배포 스크립트 — 학생 데이터 보호 우선
#
# 사용:
#   ./scripts/deploy.sh                # 코드만 배포 (기본)
#   ./scripts/deploy.sh --no-restart   # 재시작 없이 파일만 sync
#
# ⚠ 절대 규칙
#   1) uploads/ 폴더는 절대 rsync 대상에서 제외 (학생 업로드 파일)
#   2) .env.* 시크릿 파일 절대 동기화 금지
#   3) --delete 사용 시 위 두 가지가 exclude 되어야만 안전
#
# 이 스크립트만 통해서 배포하면 학생 데이터 손실 사고 재발 X.
# ============================================================
set -euo pipefail

cd "$(dirname "$0")/.."   # 프로젝트 루트로

REMOTE_HOST="kevinsaem"
REMOTE_PATH="/opt/game/"
RESTART=true

for arg in "$@"; do
  case "$arg" in
    --no-restart) RESTART=false ;;
    -h|--help)
      sed -n '1,30p' "$0"; exit 0 ;;
  esac
done

echo "==> 안전 배포 시작 (uploads·.env 자동 제외)"

# 1) rsync — 절대 --delete 시 uploads/ 보호
rsync -az --delete \
  --exclude='uploads/' \
  --exclude='.venv/' \
  --exclude='__pycache__/' \
  --exclude='*.pyc' \
  --exclude='.env.local' \
  --exclude='.env.dev' \
  --exclude='.env.prod' \
  --exclude='node_modules/' \
  --exclude='_site/' \
  --exclude='.DS_Store' \
  --exclude='references/' \
  --exclude='.git/' \
  --exclude='tests/__pycache__/' \
  ./ "${REMOTE_HOST}:${REMOTE_PATH}"

echo "==> rsync 완료"

# 2) prod 측 필수 디렉토리 보장 (없으면 자동 생성)
ssh "$REMOTE_HOST" '
  mkdir -p /opt/game/uploads/work-thumbs
  mkdir -p /opt/game/uploads/lab-covers
  chown -R www-data:www-data /opt/game/uploads 2>/dev/null || true
  chmod -R u+rwX,go+rX /opt/game/uploads
'
echo "==> uploads/ 디렉토리 보장 완료"

# 3) 재시작 (옵션)
if $RESTART; then
  ssh "$REMOTE_HOST" 'systemctl restart game'
  sleep 5
  health=$(curl -s https://game.kevinsaem.com/api/health)
  echo "==> 재시작 + 헬스체크: $health"
fi

echo "✅ 배포 완료"
