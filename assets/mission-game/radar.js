// MISSION DOGFIGHT — 레이더 모니터 (R)
// 좌하 누운 원반 + 적기 점 + 회전 sweep + 다음 카드 미리보기
// 정직성: 적기 0이면 NO BOGEYS

import { CFG } from './config.js';

const W = 220, H = 130;
// 누운 원반 — 위(far) 좁고 아래(near) 넓은 사선 ellipse
const CX = W / 2;
const CY = H * 0.62;
const RX = W * 0.42;
const RY = H * 0.30;

// 난이도 → 색 (정직: 카테고리 색이 아니라 위협도)
function pointColor(card) {
  const d = card?.difficulty || 1;
  if (d >= 3) return '#FF6B6B';     // 위험
  if (d === 2) return '#F4C430';    // 핵심
  return '#3FD7C9';                  // 일반
}

export function createRadar(canvas) {
  if (!canvas) return null;
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d');
  let sweepAngle = 0;

  /**
   * @param {Object3D[]} enemies  active enemies
   * @param {Object} waveStatus   wave.status()
   * @param {Object|null} nextCard  다음 스폰 카드 (preview)
   * @param {number} now           performance.now()
   */
  function draw(enemies, waveStatus, nextCard, now) {
    sweepAngle = (sweepAngle + 0.045) % (Math.PI * 2);

    // 배경
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = 'rgba(7,10,16,.7)';
    ctx.fillRect(0, 0, W, H);

    // 상단 라벨
    ctx.font = 'bold 9px "JetBrains Mono", monospace';
    ctx.fillStyle = 'rgba(63,215,201,.7)';
    ctx.textAlign = 'left';
    ctx.fillText('RADAR · BOGEYS', 8, 14);

    ctx.textAlign = 'right';
    ctx.fillStyle = enemies.length > 0 ? '#3FD7C9' : 'rgba(220,224,235,.4)';
    ctx.fillText(enemies.length > 0 ? `${enemies.length} ACTIVE` : 'NO BOGEYS', W - 8, 14);

    // ── 원반 그리드 (3 ring) ──
    ctx.strokeStyle = 'rgba(63,215,201,.18)';
    ctx.lineWidth = 1;
    for (let i = 1; i <= 3; i++) {
      const k = i / 3;
      ctx.beginPath();
      ctx.ellipse(CX, CY, RX * k, RY * k, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    // 가운데 십자
    ctx.beginPath();
    ctx.moveTo(CX - RX, CY); ctx.lineTo(CX + RX, CY);
    ctx.moveTo(CX, CY - RY); ctx.lineTo(CX, CY + RY);
    ctx.strokeStyle = 'rgba(63,215,201,.10)';
    ctx.stroke();

    // ── Sweep (회전 부채꼴) ──
    ctx.save();
    ctx.translate(CX, CY);
    ctx.scale(1, RY / RX);   // ellipse 비율
    ctx.rotate(sweepAngle);
    const grad = ctx.createLinearGradient(0, 0, RX, 0);
    grad.addColorStop(0, 'rgba(63,215,201,.0)');
    grad.addColorStop(1, 'rgba(63,215,201,.32)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.arc(0, 0, RX, -0.22, 0.22);
    ctx.closePath();
    ctx.fill();
    ctx.restore();

    // ── 외곽선 ──
    ctx.strokeStyle = 'rgba(63,215,201,.55)';
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.ellipse(CX, CY, RX, RY, 0, 0, Math.PI * 2);
    ctx.stroke();

    // ── 적기 점 ──
    for (const e of enemies) {
      const card = e.userData.card;
      const px = e.position.x;        // -9~9
      const pz = e.position.z;        // -50~8 (정면 멀리=음수)
      // 정규화
      const nx = Math.max(-1, Math.min(1, px / 9));
      const distFwd = Math.max(0, -pz);   // 0~50
      const normFwd = 1 - Math.min(1, distFwd / 30);  // 0(far)=원반 상단, 1(near)=원반 하단

      // 누운 원반 위로 매핑: 상단 = far, 하단 = near
      const x = CX + nx * RX * 0.85;
      const y = CY - RY * (1 - normFwd * 2);

      // 크기 = 가까울수록 큼 (2~6px)
      const r = 2 + normFwd * 4;
      ctx.fillStyle = pointColor(card);
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
      // 글로우
      ctx.beginPath();
      ctx.arc(x, y, r + 2, 0, Math.PI * 2);
      ctx.strokeStyle = pointColor(card);
      ctx.globalAlpha = 0.35;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    // ── NEXT IN 미리보기 ──
    const remaining = Math.max(0, waveStatus?.nextSpawnAt ? (waveStatus.nextSpawnAt - now) : 0);
    ctx.font = '8px "JetBrains Mono", monospace';
    ctx.textAlign = 'left';
    ctx.fillStyle = 'rgba(220,224,235,.55)';
    ctx.fillText('NEXT', 8, H - 18);
    if (nextCard && remaining > 0) {
      const sec = Math.max(0, Math.ceil(remaining / 1000));
      ctx.fillStyle = '#F4C430';
      ctx.font = 'bold 11px "JetBrains Mono", monospace';
      ctx.fillText(`${sec}s`, 8, H - 5);
      ctx.fillStyle = 'rgba(245,247,250,.85)';
      ctx.font = '10px Pretendard, sans-serif';
      const name = (nextCard.name || '').slice(0, 14);
      ctx.fillText(name, 36, H - 5);
      ctx.fillStyle = 'rgba(63,215,201,.7)';
      ctx.font = 'bold 9px "JetBrains Mono", monospace';
      ctx.textAlign = 'right';
      ctx.fillText(`${nextCard.minutes || 25}'`, W - 8, H - 5);
    } else if (waveStatus?.phase === 'intro') {
      ctx.fillStyle = 'rgba(63,215,201,.6)';
      ctx.font = 'bold 11px Teko, sans-serif';
      ctx.fillText('STAND BY', 40, H - 5);
    } else {
      ctx.fillStyle = 'rgba(220,224,235,.35)';
      ctx.fillText('—', 40, H - 5);
    }
  }

  return { draw };
}
