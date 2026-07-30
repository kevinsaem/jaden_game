"""하루 1회 '나만의 미션' 학부모 리포트 발송 — cron 진입점 (매일 21:00).

학생별로 아직 안 보낸(report_sent_at NULL) 완료 차시들을 묶어 알림톡 1건씩 보낸다.
per-차시 즉시 발송을 대체한다. (2026-07-28 사장님 결정)

실행:
  cd /opt/game && APP_ENV=prod .venv/bin/python -m app.jobs.explore_daily_report
"""
from __future__ import annotations

import logging

from app.core.db import SessionLocal
from app.core.explore_report_send import send_daily_reports

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("explore_daily_report")


def main() -> None:
    db = SessionLocal()
    try:
        stats = send_daily_reports(db)
        logger.info("[explore daily report] done: %s", stats)
    except Exception:  # noqa: BLE001
        logger.exception("[explore daily report] 실패")
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
    finally:
        db.close()


if __name__ == "__main__":
    main()
