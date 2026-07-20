// MISSION DOGFIGHT — 카드 텍스처 동적 생성 (M2)
// 적기 옆면에 붙는 카드 라벨 (이름·분·난이도·카테고리 색)
import * as THREE from 'three';

const CAT_HEX = {
  'c-code':     '#3FD7C9',
  'c-build':    '#F4C430',
  'c-creat':    '#B19BFF',
  'c-train':    '#5FE08A',
  'c-mentor':   '#FF7DA0',
  'c-team':     '#5AA8FF',
  'c-textbook': '#6366f1',
  'c-plaza':    '#FF9E3D',
};

const KO_CAT = {
  'c-code': '코딩', 'c-build': '제작', 'c-creat': '창의',
  'c-train': '연습', 'c-mentor': '멘토', 'c-team': '팀',
  'c-textbook': '교재', 'c-plaza': '광장',
};

const _cache = new Map();
function trimName(s, max) {
  if (!s) return '';
  s = String(s);
  if (s.length <= max) return s;
  return s.slice(0, max - 1) + '…';
}

/**
 * 카드 텍스처 생성 (P.1: 512×256 — 가독성·크기 한 단계 더)
 */
export function makeCardTexture(card) {
  const key = card.ref || card.id;
  if (_cache.has(key)) return _cache.get(key);

  const W = 512, H = 256;
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const ctx = c.getContext('2d');
  const color = CAT_HEX[card.cat] || '#C8D0E0';
  const koCat = KO_CAT[card.cat] || '';

  // 배경
  ctx.fillStyle = '#0a0e18';
  ctx.fillRect(0, 0, W, H);

  // 좌측 카테고리 띠 (더 두껍게)
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 16, H);

  // 외곽선
  ctx.strokeStyle = color;
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, W - 4, H - 4);

  // 카테고리 라벨 (한글, 상단)
  ctx.font = 'bold 28px Pretendard, sans-serif';
  ctx.fillStyle = color;
  ctx.textBaseline = 'top';
  ctx.fillText(koCat, 38, 20);

  // 시간 (우측 상단, 큰 모노)
  ctx.font = 'bold 42px "JetBrains Mono", monospace';
  ctx.textAlign = 'right';
  ctx.fillStyle = color;
  ctx.fillText(`${card.minutes || 25}′`, W - 26, 14);
  ctx.textAlign = 'left';

  // 미션 이름 (중앙, 매우 큰 글자) — 2줄까지 wrap 가능
  ctx.fillStyle = '#FFFFFF';
  const nameStr = card.name || '???';
  if (nameStr.length <= 9) {
    ctx.font = 'bold 56px Pretendard, sans-serif';
    ctx.fillText(trimName(nameStr, 12), 38, 90);
  } else {
    ctx.font = 'bold 40px Pretendard, sans-serif';
    ctx.fillText(trimName(nameStr.slice(0, 9), 9), 38, 84);
    ctx.fillText(trimName(nameStr.slice(9), 12), 38, 132);
  }

  // 난이도 별 (하단)
  const d = Math.max(1, Math.min(3, card.difficulty || 1));
  ctx.font = 'bold 40px Arial, sans-serif';
  ctx.fillStyle = '#F4C430';
  ctx.fillText('★'.repeat(d), 38, H - 56);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.minFilter = THREE.LinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  _cache.set(key, tex);
  return tex;
}

/**
 * 적 우주선 아머 텍스처 (512×512 tileable) — 메탈 패널 + 리벳 + 스크래치 + 웨더링.
 * 2026-06-10: 사장님 요청 — 실제 우주선/건쉽 표면 느낌.
 * map으로 입혀서 GLB 머터리얼 color와 multiply되어 카테고리 톤 유지.
 */
let _enemyArmorTex = null;
export function makeEnemyArmorTexture() {
  if (_enemyArmorTex) return _enemyArmorTex;
  const W = 512, H = 512;
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const ctx = c.getContext('2d');

  // ── 1. 베이스 메탈 그라데이션 (밝게 — multiply 시 디테일 잘 보이게) ──
  const baseGrad = ctx.createLinearGradient(0, 0, 0, H);
  baseGrad.addColorStop(0,    '#e8edf3');
  baseGrad.addColorStop(0.45, '#cdd4dc');
  baseGrad.addColorStop(0.85, '#b4bcc6');
  baseGrad.addColorStop(1,    '#909aa5');
  ctx.fillStyle = baseGrad;
  ctx.fillRect(0, 0, W, H);

  // ── 2. 브러시드 가로결 ──
  ctx.save();
  ctx.globalAlpha = 0.10;
  ctx.strokeStyle = '#3a4555';
  ctx.lineWidth = 1;
  for (let y = 0; y < H; y += 2) {
    ctx.beginPath();
    ctx.moveTo(0, y + Math.random() * 0.5);
    ctx.lineTo(W, y + Math.random() * 0.5);
    ctx.stroke();
  }
  ctx.restore();

  // ── 3. 패널 분할 (비정형, 마치 실제 함체 외판) ──
  // 가로 패널 시임
  const horizSeams = [
    H * 0.18, H * 0.42, H * 0.58, H * 0.82,
  ];
  // 세로 패널 시임 (Y 구간마다 다르게)
  const verticalSeams = [
    { y: 0,        h: H * 0.18, xs: [W * 0.32, W * 0.66] },
    { y: H * 0.18, h: H * 0.24, xs: [W * 0.22, W * 0.55, W * 0.78] },
    { y: H * 0.42, h: H * 0.16, xs: [W * 0.45, W * 0.72] },
    { y: H * 0.58, h: H * 0.24, xs: [W * 0.28, W * 0.62] },
    { y: H * 0.82, h: H * 0.18, xs: [W * 0.40, W * 0.70] },
  ];

  function drawSeam(x0, y0, x1, y1) {
    // 어두운 음각 라인 (더 진하게 + 두껍게)
    ctx.strokeStyle = 'rgba(15,18,25,.95)';
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    // 위쪽 1px 하이라이트 (베벨)
    ctx.strokeStyle = 'rgba(255,255,255,.45)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    if (Math.abs(x1 - x0) > Math.abs(y1 - y0)) {
      ctx.moveTo(x0, y0 - 1.5); ctx.lineTo(x1, y1 - 1.5);
    } else {
      ctx.moveTo(x0 - 1.5, y0); ctx.lineTo(x1 - 1.5, y1);
    }
    ctx.stroke();
  }

  for (const y of horizSeams) drawSeam(0, y, W, y);
  for (const seg of verticalSeams) {
    for (const x of seg.xs) drawSeam(x, seg.y, x, seg.y + seg.h);
  }

  // ── 4. 일부 패널에 약간 다른 톤 (실제 함체처럼 패치 워크) ──
  const patches = [
    { x: W * 0.0,  y: 0,         w: W * 0.32, h: H * 0.18, color: 'rgba(70,80,95,.10)' },
    { x: W * 0.32, y: 0,         w: W * 0.34, h: H * 0.18, color: 'rgba(0,0,0,.06)' },
    { x: W * 0.22, y: H * 0.18,  w: W * 0.33, h: H * 0.24, color: 'rgba(40,50,65,.08)' },
    { x: W * 0.78, y: H * 0.18,  w: W * 0.22, h: H * 0.24, color: 'rgba(0,0,0,.07)' },
    { x: 0,        y: H * 0.58,  w: W * 0.28, h: H * 0.24, color: 'rgba(50,60,75,.10)' },
    { x: W * 0.62, y: H * 0.58,  w: W * 0.38, h: H * 0.24, color: 'rgba(0,0,0,.05)' },
    { x: W * 0.40, y: H * 0.82,  w: W * 0.30, h: H * 0.18, color: 'rgba(60,70,85,.08)' },
  ];
  for (const p of patches) {
    ctx.fillStyle = p.color;
    ctx.fillRect(p.x, p.y, p.w, p.h);
  }

  // ── 5. 리벳 (패널 가장자리 따라) ──
  function rivet(x, y, r) {
    // 그림자
    ctx.fillStyle = 'rgba(10,15,22,.85)';
    ctx.beginPath(); ctx.arc(x + 0.8, y + 0.8, r, 0, Math.PI * 2); ctx.fill();
    // 본체 (어두운 메탈)
    ctx.fillStyle = '#3a4452';
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    // 하이라이트 (밝게)
    ctx.fillStyle = 'rgba(240,245,255,.95)';
    ctx.beginPath(); ctx.arc(x - r * 0.35, y - r * 0.35, r * 0.50, 0, Math.PI * 2); ctx.fill();
  }
  // 가로 시임 위 리벳 (더 크게)
  for (const y of horizSeams) {
    for (let x = 14; x < W; x += 24) rivet(x, y - 5, 2.8);
  }
  // 세로 시임 위 리벳
  for (const seg of verticalSeams) {
    for (const x of seg.xs) {
      for (let y = seg.y + 10; y < seg.y + seg.h - 4; y += 24) rivet(x - 5, y, 2.8);
    }
  }
  // 가장자리 (텍스처 외곽, 큰 리벳)
  for (let x = 10; x < W; x += 32) {
    rivet(x, 8, 3.2);
    rivet(x, H - 8, 3.2);
  }
  for (let y = 28; y < H - 28; y += 32) {
    rivet(8, y, 3.2);
    rivet(W - 8, y, 3.2);
  }

  // ── 6. 마이크로 노이즈 (표면 거칠기) ──
  ctx.save();
  ctx.globalAlpha = 0.10;
  for (let i = 0; i < 2200; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const v = Math.random() * 255;
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(x, y, 1, 1);
  }
  ctx.restore();

  // ── 7. 스크래치 (전투 흔적) ──
  ctx.save();
  ctx.globalAlpha = 0.30;
  ctx.strokeStyle = 'rgba(230,235,245,1)';
  ctx.lineWidth = 0.7;
  for (let i = 0; i < 22; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const len = 25 + Math.random() * 90;
    const ang = Math.random() * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len);
    ctx.stroke();
  }
  // 더 깊은 스크래치 몇 줄 (어둡게)
  ctx.strokeStyle = 'rgba(25,28,35,.55)';
  ctx.lineWidth = 1.2;
  for (let i = 0; i < 8; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const len = 30 + Math.random() * 70;
    const ang = Math.random() * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len);
    ctx.stroke();
  }
  ctx.restore();

  // ── 8. 웨더링 (검은 그을음 얼룩) ──
  ctx.save();
  for (let i = 0; i < 12; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const r = 20 + Math.random() * 60;
    const grad = ctx.createRadialGradient(x, y, 0, x, y, r);
    grad.addColorStop(0, 'rgba(20,22,28,.30)');
    grad.addColorStop(0.6, 'rgba(20,22,28,.10)');
    grad.addColorStop(1, 'rgba(20,22,28,0)');
    ctx.fillStyle = grad;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  }
  ctx.restore();

  // ── 9. 녹/녹슨 얼룩 (소수, 따뜻한 갈색) ──
  ctx.save();
  for (let i = 0; i < 5; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const r = 8 + Math.random() * 26;
    const grad = ctx.createRadialGradient(x, y, 0, x, y, r);
    grad.addColorStop(0, 'rgba(120,68,38,.50)');
    grad.addColorStop(0.7, 'rgba(120,68,38,.20)');
    grad.addColorStop(1, 'rgba(120,68,38,0)');
    ctx.fillStyle = grad;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  }
  ctx.restore();

  // ── 10. 작은 경고 마킹 (텍스트, 군용 느낌) ──
  ctx.save();
  ctx.globalAlpha = 0.45;
  ctx.fillStyle = '#1c1f25';
  ctx.font = 'bold 14px "JetBrains Mono", monospace';
  ctx.fillText('XV-7', W * 0.06, H * 0.10);
  ctx.font = 'bold 11px "JetBrains Mono", monospace';
  ctx.fillText('NO STEP', W * 0.30, H * 0.13);
  ctx.fillText('SN-44Δ', W * 0.62, H * 0.10);
  ctx.fillText('CAUTION', W * 0.08, H * 0.78);
  ctx.fillText('HATCH-A2', W * 0.55, H * 0.78);
  ctx.font = 'bold 9px "JetBrains Mono", monospace';
  ctx.fillStyle = 'rgba(180,40,40,.55)';
  ctx.fillText('▲ HIGH VOLT', W * 0.74, H * 0.78);
  ctx.restore();

  // ── 11. 위험 빗금 작은 줄무늬 (1~2개) ──
  ctx.save();
  ctx.globalAlpha = 0.32;
  const stripeX = W * 0.55, stripeY = H * 0.45, stripeW = W * 0.30, stripeH = 6;
  ctx.beginPath();
  ctx.rect(stripeX, stripeY, stripeW, stripeH);
  ctx.clip();
  for (let i = -stripeH; i < stripeW + stripeH; i += 9) {
    ctx.fillStyle = (Math.floor(i / 9) % 2 === 0) ? '#d6a82a' : '#1a1418';
    ctx.beginPath();
    ctx.moveTo(stripeX + i, stripeY);
    ctx.lineTo(stripeX + i + 9, stripeY);
    ctx.lineTo(stripeX + i + 9 + stripeH, stripeY + stripeH);
    ctx.lineTo(stripeX + i + stripeH, stripeY + stripeH);
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();

  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  // 1.4 → 1.0 — 디테일이 모델 사이즈에 맞게 크게 보이도록
  tex.repeat.set(1.0, 1.0);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.generateMipmaps = true;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  _enemyArmorTex = tex;
  return tex;
}


/**
 * 콕핏 프레임 텍스처 (1024×512, 6각형 사다리꼴 시야창)
 * 2026-06-10 리매핑: 실제 우주선 표면 느낌 — 메탈 패널·리벳·노이즈·마킹·경고 스트라이프
 */
let _cockpitTex = null;
export function makeCockpitTexture() {
  if (_cockpitTex) return _cockpitTex;
  const W = 1024, H = 512;
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const ctx = c.getContext('2d');

  // 시야창 경로 (재사용)
  const path = (c) => {
    c.beginPath();
    c.moveTo(W * 0.05, H * 0.11);
    c.lineTo(W * 0.95, H * 0.11);
    c.lineTo(W * 0.99, H * 0.24);
    c.lineTo(W * 0.93, H * 0.91);
    c.lineTo(W * 0.07, H * 0.91);
    c.lineTo(W * 0.01, H * 0.24);
    c.closePath();
  };

  // ── 1. 베이스 메탈 그라데이션 (브러시드 다크 그레이) ──
  const baseGrad = ctx.createLinearGradient(0, 0, 0, H);
  baseGrad.addColorStop(0, '#2a313d');     // 위쪽 (약간 밝은 하이라이트)
  baseGrad.addColorStop(0.35, '#1a1f2a');
  baseGrad.addColorStop(0.7, '#141821');
  baseGrad.addColorStop(1, '#0a0d14');     // 아래쪽 (어두운 셰도우)
  ctx.fillStyle = baseGrad;
  ctx.fillRect(0, 0, W, H);

  // ── 2. 브러시드 메탈 가로결 (얇은 가로선 다수) ──
  ctx.save();
  ctx.globalAlpha = 0.06;
  ctx.strokeStyle = '#7a8a9f';
  ctx.lineWidth = 1;
  for (let y = 0; y < H; y += 2) {
    ctx.beginPath();
    ctx.moveTo(0, y + Math.random() * 0.5);
    ctx.lineTo(W, y + Math.random() * 0.5);
    ctx.stroke();
  }
  ctx.restore();

  // ── 3. 패널 분할 (3개 가로 패널 + 세로 분할선) ──
  const seams = [
    { y: H * 0.30, alpha: 0.55 },
    { y: H * 0.55, alpha: 0.45 },
    { y: H * 0.78, alpha: 0.45 },
  ];
  // 패널 본체 약간 다른 색조
  ctx.fillStyle = 'rgba(55,62,75,.18)';
  ctx.fillRect(0, H * 0.30, W, H * 0.25);
  ctx.fillStyle = 'rgba(30,35,42,.20)';
  ctx.fillRect(0, H * 0.78, W, H * 0.13);

  // 가로 시임 (어두운 음각선 + 위에 1px 하이라이트)
  ctx.strokeStyle = 'rgba(0,0,0,.55)';
  ctx.lineWidth = 2;
  for (const s of seams) {
    ctx.beginPath();
    ctx.moveTo(0, s.y); ctx.lineTo(W, s.y);
    ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(160,180,200,.18)';
  ctx.lineWidth = 1;
  for (const s of seams) {
    ctx.beginPath();
    ctx.moveTo(0, s.y - 1); ctx.lineTo(W, s.y - 1);
    ctx.stroke();
  }
  // 세로 분할 (양 옆 부분만 — 시야창 안 침범 X)
  ctx.strokeStyle = 'rgba(0,0,0,.45)';
  ctx.lineWidth = 1.5;
  for (const xPct of [0.08, 0.92]) {
    ctx.beginPath();
    ctx.moveTo(W * xPct, 0); ctx.lineTo(W * xPct, H * 0.10);
    ctx.moveTo(W * xPct, H * 0.92); ctx.lineTo(W * xPct, H);
    ctx.stroke();
  }

  // ── 4. 작은 리벳들 (패널 시임을 따라) ──
  function rivet(x, y, r, hi) {
    // 그림자
    ctx.fillStyle = 'rgba(0,0,0,.55)';
    ctx.beginPath(); ctx.arc(x + 1, y + 1, r, 0, Math.PI * 2); ctx.fill();
    // 본체
    ctx.fillStyle = '#3a4250';
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    // 하이라이트
    ctx.fillStyle = hi || 'rgba(180,195,215,.7)';
    ctx.beginPath(); ctx.arc(x - r * 0.3, y - r * 0.3, r * 0.45, 0, Math.PI * 2); ctx.fill();
  }
  // 상하단 가장자리 리벳 행
  for (let x = 30; x < W; x += 38) {
    rivet(x, 8, 3);
    rivet(x, H - 8, 3);
  }
  // 시임을 따라 리벳
  for (const s of seams) {
    for (let x = 50; x < W; x += 56) {
      rivet(x, s.y - 4, 2.5);
    }
  }
  // 세로 분할선 옆 리벳
  for (let y = 16; y < H * 0.10; y += 22) {
    rivet(W * 0.08, y, 2.2);
    rivet(W * 0.92, y, 2.2);
  }
  for (let y = H * 0.92 + 6; y < H - 6; y += 22) {
    rivet(W * 0.08, y, 2.2);
    rivet(W * 0.92, y, 2.2);
  }

  // ── 5. 표면 노이즈 (마이크로 디테일) ──
  ctx.save();
  ctx.globalAlpha = 0.06;
  const noiseDots = 1400;
  for (let i = 0; i < noiseDots; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const v = Math.random() * 255;
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(x, y, 1, 1);
  }
  ctx.restore();

  // ── 6. 표면 스크래치 (몇 줄) ──
  ctx.save();
  ctx.globalAlpha = 0.18;
  ctx.strokeStyle = 'rgba(220,230,245,1)';
  ctx.lineWidth = 0.6;
  for (let i = 0; i < 12; i++) {
    const x = Math.random() * W;
    const y = Math.random() * H;
    const len = 40 + Math.random() * 110;
    const ang = (Math.random() - 0.5) * 0.5;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len);
    ctx.stroke();
  }
  ctx.restore();

  // ── 7. 기술 마킹 (타이포) ──
  ctx.fillStyle = 'rgba(180,195,215,.55)';
  ctx.font = 'bold 11px "JetBrains Mono", monospace';
  ctx.textBaseline = 'top';
  ctx.fillText('MK-VII · AURORA-01', 18, 6);
  ctx.textAlign = 'right';
  ctx.fillText('SN: 0827-Δ · REACTOR ONLINE', W - 18, 6);
  ctx.textAlign = 'left';
  // 좌측 하단 작은 라벨
  ctx.fillStyle = 'rgba(244,196,48,.5)';
  ctx.font = 'bold 10px "JetBrains Mono", monospace';
  ctx.fillText('PWR 92%', 18, H - 22);
  ctx.fillText('O₂ NOM', 100, H - 22);
  ctx.fillText('THRUST 1.7×', 175, H - 22);
  ctx.textAlign = 'right';
  ctx.fillText('CAUTION · HIGH VOLTAGE', W - 18, H - 22);
  ctx.textAlign = 'left';

  // ── 8. 좌측 + 우측 가장자리 위험 줄무늬 (위·아래 작게) ──
  function hazardStripes(x, y, w, h) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, w, h);
    ctx.clip();
    const step = 14;
    for (let i = -h; i < w + h; i += step) {
      ctx.fillStyle = (Math.floor(i / step) % 2 === 0) ? '#F4C430' : '#1a1418';
      ctx.beginPath();
      ctx.moveTo(x + i, y);
      ctx.lineTo(x + i + step, y);
      ctx.lineTo(x + i + step + h, y + h);
      ctx.lineTo(x + i + h, y + h);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }
  ctx.save();
  ctx.globalAlpha = 0.55;
  hazardStripes(0, H - 5, W * 0.06, 5);
  hazardStripes(W - W * 0.06, H - 5, W * 0.06, 5);
  hazardStripes(0, 0, W * 0.06, 5);
  hazardStripes(W - W * 0.06, 0, W * 0.06, 5);
  ctx.restore();

  // ── 9. 작은 인디케이터 LED들 (우측 상단 안전 구역) ──
  const leds = [
    { x: W * 0.86, y: H * 0.05, color: '#3FD7C9' },
    { x: W * 0.88, y: H * 0.05, color: '#5FE08A' },
    { x: W * 0.90, y: H * 0.05, color: '#F4C430' },
  ];
  for (const l of leds) {
    ctx.fillStyle = l.color;
    ctx.shadowColor = l.color;
    ctx.shadowBlur = 6;
    ctx.beginPath(); ctx.arc(l.x, l.y, 2.5, 0, Math.PI * 2); ctx.fill();
  }
  ctx.shadowBlur = 0;

  // ── 10. 시야창 잘라내기 (위 모든 것 위에) ──
  ctx.save();
  path(ctx);
  ctx.globalCompositeOperation = 'destination-out';
  ctx.fill();
  ctx.restore();

  // ── 11. 시야창 외곽 시안 라인 + 글로우 ──
  ctx.strokeStyle = '#3FD7C9';
  ctx.lineWidth = 2.5;
  ctx.shadowColor = 'rgba(63,215,201,.7)';
  ctx.shadowBlur = 12;
  path(ctx);
  ctx.stroke();
  ctx.shadowBlur = 0;
  // 시야창 안쪽 1px 어두운 라인 (베벨 효과)
  ctx.strokeStyle = 'rgba(0,0,0,.5)';
  ctx.lineWidth = 1;
  ctx.save();
  ctx.translate(0, 1);
  path(ctx);
  ctx.stroke();
  ctx.restore();

  // ── 12. 모서리 골드 리벳 6점 (시야창 모서리 — 큰 리벳) ──
  const pts = [
    [W * 0.05, H * 0.11], [W * 0.95, H * 0.11],
    [W * 0.99, H * 0.24], [W * 0.93, H * 0.91],
    [W * 0.07, H * 0.91], [W * 0.01, H * 0.24],
  ];
  for (const [x, y] of pts) {
    // 외곽 글로우
    ctx.shadowColor = 'rgba(244,196,48,.6)';
    ctx.shadowBlur = 8;
    ctx.fillStyle = '#F4C430';
    ctx.beginPath(); ctx.arc(x, y, 5.5, 0, Math.PI * 2); ctx.fill();
    ctx.shadowBlur = 0;
    // 하이라이트
    ctx.fillStyle = '#FFE382';
    ctx.beginPath(); ctx.arc(x - 1.5, y - 1.5, 2.2, 0, Math.PI * 2); ctx.fill();
  }

  // ── 13. 헥사 그리드 (시야창 안쪽, 매우 옅게 — 헥사 패턴 유지) ──
  ctx.save();
  path(ctx);
  ctx.clip();
  ctx.strokeStyle = 'rgba(63,215,201,.06)';
  ctx.lineWidth = 1;
  const hexR = 18;
  const hexW = hexR * Math.sqrt(3);
  const hexH = hexR * 1.5;
  for (let row = -1; row < Math.ceil(H / hexH) + 1; row++) {
    for (let col = -1; col < Math.ceil(W / hexW) + 1; col++) {
      const cx = col * hexW + (row % 2 ? hexW / 2 : 0);
      const cy = row * hexH;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI / 3) * i + Math.PI / 6;
        const px = cx + Math.cos(a) * hexR;
        const py = cy + Math.sin(a) * hexR;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.stroke();
    }
  }
  ctx.restore();

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.minFilter = THREE.LinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  _cockpitTex = tex;
  return tex;
}
