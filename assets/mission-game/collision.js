// MISSION DOGFIGHT — 충돌 검출 (2026-06-09 고도화)
// 1) 연속 충돌(CCD, swept sphere): 빠른 미사일의 1프레임 관통(tunneling) 방지
// 2) 선분 ↔ 구 거리 최소화 — 미사일 경로 어느 지점이든 표적과 가까우면 적중
import { CFG } from './config.js';

/**
 * 미사일 × 적기 — 미사일의 이전 위치 → 현재 위치 선분 vs 적기 구
 * dt가 없으면 점-거리 비교로 폴백 (호환성).
 *
 * @param {Mesh[]} bullets - active bullets
 * @param {Mesh[]} enemies - active enemies
 * @param {Function} onHit (enemy, bullet) - 적중 콜백
 * @param {number} [dt=1/60] - 직전 프레임 시간 (s)
 */
export function checkCollisions(bullets, enemies, onHit, dt = 1/60) {
  const hitRSq = CFG.collision.hitRSq;

  for (const b of bullets) {
    if (!b.userData.active) continue;
    // 이전 프레임 위치 = 현재 - 속도 * dt
    const vx = b.userData.vel?.x || 0;
    const vy = b.userData.vel?.y || 0;
    const vz = b.userData.vel?.z || 0;
    const prevX = b.position.x - vx * dt;
    const prevY = b.position.y - vy * dt;
    const prevZ = b.position.z - vz * dt;
    const sx = b.position.x - prevX;
    const sy = b.position.y - prevY;
    const sz = b.position.z - prevZ;
    const sLen2 = sx*sx + sy*sy + sz*sz;

    for (const e of enemies) {
      if (!e.userData.active) continue;
      const ex = e.position.x;
      const ey = e.position.y;
      const ez = e.position.z;

      let cx, cy, cz; // 미사일 경로 중 표적에 가장 가까운 점
      if (sLen2 < 1e-6) {
        // 속도 0이거나 정지 — 현재 위치 그대로 비교
        cx = b.position.x; cy = b.position.y; cz = b.position.z;
      } else {
        // t = (E - prev) · seg / |seg|² , [0,1]로 클램프
        const dpx = ex - prevX;
        const dpy = ey - prevY;
        const dpz = ez - prevZ;
        let t = (dpx*sx + dpy*sy + dpz*sz) / sLen2;
        if (t < 0) t = 0; else if (t > 1) t = 1;
        cx = prevX + sx * t;
        cy = prevY + sy * t;
        cz = prevZ + sz * t;
      }

      const dx = cx - ex;
      const dy = cy - ey;
      const dz = cz - ez;
      if (dx*dx + dy*dy + dz*dz < hitRSq) {
        onHit(e, b);
        break;
      }
    }
  }
}
