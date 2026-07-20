// MISSION DOGFIGHT — 진입점·게임 루프 (M2 1차)
import * as THREE from 'three';
import { CFG } from './config.js';
import { loadGameContext, buildCardPool, shuffle } from './api.js';
import { createScene } from './scene.js';
import { createCockpit } from './cockpit.js';
import { createEnemyPool, spawnEnemy, updateEnemies, deactivateEnemy, activeEnemies, colorForCat, damageEnemy, setFieldMode, setFxTextures, setFsMode } from './enemies.js';
import { createBulletPool, fireBullet, updateBullets } from './bullets.js';
import { checkCollisions } from './collision.js';
import { createInput } from './input.js?v=20260611-camera-relative';
import { createLockOn } from './lockon.js';
import { createEffectSystem } from './effects.js';
import { preloadModels } from './models.js';
// (waves.js는 REPORT 모드에서만 사용 — 이 페이지는 FIELD 모드)
import { createRadar } from './radar.js';

// ── HUD DOM ──
const hud = {
  timeBar:     document.getElementById('hud-timebar-fill'),
  timeNum:     document.getElementById('hud-time-num'),
  total:       document.getElementById('hud-time-total'),
  callsign:    document.getElementById('hud-callsign'),
  lockCut:     document.getElementById('lock-cut'),
  keysRow:     document.getElementById('hud-keys-row'),
  // 시간 수정 모달
  tmod:        document.getElementById('tmod'),
  tmodName:    document.getElementById('tmod-name'),
  tmodVal:     document.getElementById('tmod-val'),
  tmodInfo:    document.getElementById('tmod-info'),
  tmodMinus:   document.getElementById('tmod-minus'),
  tmodPlus:    document.getElementById('tmod-plus'),
  tmodSave:    document.getElementById('tmod-save'),
  tmodCancel:  document.getElementById('tmod-cancel'),
  waveBadge:   document.getElementById('hud-wave-badge'),
  waveProgress:document.getElementById('hud-wave-progress'),
  waveIntro:   document.getElementById('wave-intro'),
  waveIntroNum:document.getElementById('wave-intro-num'),
  waveIntroName:document.getElementById('wave-intro-name'),
  waveIntroSub:document.getElementById('wave-intro-sub'),
  radar:       document.getElementById('hud-radar'),
  cooldown:    document.getElementById('hud-cooldown-fill'),
  queue:       document.getElementById('hud-queue'),
  queueSum:    document.getElementById('hud-queue-sum'),
  targetName:  document.getElementById('hud-target-name'),
  targetMeta:  document.getElementById('hud-target-meta'),
  status:      document.getElementById('hud-status'),
  toast:       document.getElementById('hud-toast'),
  rtb:         document.getElementById('hud-rtb'),
  resultModal: document.getElementById('result-modal'),
  resultBody:  document.getElementById('result-body'),
  resultClose: document.getElementById('result-close'),
  resultAgain: document.getElementById('result-again'),
  resultExit:  document.getElementById('result-exit'),
};

function setStatus(msg) {
  if (hud.status) hud.status.textContent = msg;
}

// ─── 조준 보조 (Aim Snap) ───────────────────────────────────
// 락온 타겟이 있으면 우선, 없으면 시야 콘(±coneDeg) 안의 가장 가까운 적기로 미사일 방향 보정.
// 표적이 정확히 정면 아니어도 콘 안에 있으면 명중률 크게 상승.
const _snapVec = new THREE.Vector3();
const _toEnemy = new THREE.Vector3();
function _computeAimSnap(origin, aimDir, enemies, lockTarget) {
  // 락온 타겟이 있으면 그쪽으로 (시각 락온 표시와 일치)
  if (lockTarget && lockTarget.userData?.active) {
    _snapVec.subVectors(lockTarget.position, origin).normalize();
    return _snapVec;
  }
  if (!CFG.aimAssist) return null;
  const coneCos = Math.cos((CFG.aimAssist.coneDeg || 18) * Math.PI / 180);
  const maxDist = CFG.aimAssist.maxDist || 80;
  const minDist = CFG.aimAssist.minDist || 0.5;
  // 콘 안에서 점수 최대(가장 정면에 가깝고 가까운 거리) 적기 선택
  let best = null;
  let bestScore = -Infinity;
  for (const e of enemies) {
    if (!e.userData?.active) continue;
    _toEnemy.subVectors(e.position, origin);
    const dist = _toEnemy.length();
    if (dist < minDist || dist > maxDist) continue;
    _toEnemy.divideScalar(dist); // 정규화
    const dot = aimDir.dot(_toEnemy);
    if (dot < coneCos) continue;  // 콘 밖
    // 정렬: dot이 클수록 우선 + 거리 가까울수록 우선
    const score = dot * 100 + (1 - dist / maxDist) * 5;
    if (score > bestScore) {
      bestScore = score;
      best = e;
    }
  }
  if (!best) return null;
  _snapVec.subVectors(best.position, origin).normalize();
  return _snapVec;
}
function showToast(msg, ms = 1800) {
  if (!hud.toast) return;
  hud.toast.textContent = msg;
  hud.toast.classList.add('on');
  setTimeout(() => hud.toast.classList.remove('on'), ms);
}

// ── 게임 상태 ──
const state = {
  total: CFG.session.classMinutesDefault,
  used: 0,
  registered: [],
  registeredRefs: new Set(),
  lastFireAt: 0,
  shotsFired: 0,
  shotsHit: 0,
  comboCurrent: 0,
  comboMax: 0,
  gameOver: false,
  mode: 'regular',                 // 'regular' | 'free' | 'fs' (FUTURE STACK)
  startAt: 0,
  saved: false,
  savedAt: null,
  // FUTURE STACK — 4분대 점수
  squadScore: { ai: 0, cash: 0, stack: 0, impact: 0 },
};

// FUTURE STACK — 적기 cat → 분대 매핑
const SQUAD_OF_CAT = {
  'c-code': 'ai',         'c-train': 'ai',       // 🤖 AI 분대
  'c-build': 'cash',      'c-textbook': 'cash',  // 💰 CASH 분대
  'c-creat': 'stack',     'c-team': 'stack',     // 💎 STACK 분대
  'c-mentor': 'impact',   'c-plaza': 'impact',   // 🌍 IMPACT 분대
};

// FUTURE STACK — 칭호 결정 (4점수 → 상위 2 조합)
const FS_TITLES = {
  'ai+cash':       { name: '🤖 AI 트레이더',       msg: 'AI로 가치를 만들어 거래한다' },
  'ai+stack':      { name: '🦄 AI 메이커',          msg: '독창적인 스택으로 AI 제품을 만든다' },
  'ai+impact':     { name: '🌐 AI 활동가',          msg: 'AI로 더 많은 사람을 돕는다' },
  'cash+stack':    { name: '💼 자수성가 파운더',    msg: '실력과 자본을 함께 키운다' },
  'cash+impact':   { name: '🤝 임팩트 투자자',      msg: '돈으로 세상을 더 낫게 만든다' },
  'stack+impact':  { name: '🌱 오픈소스 메이커',    msg: '나만의 스택을 세상과 나눈다' },
  'master':        { name: '👑 마스터 파운더',      msg: 'AI·자본·실력·임팩트 4가지 균형 — 0.5% 희귀!' },
};

function _renderFsResult(title, fsSaved, fsErr, durationSec, acc) {
  const body = document.getElementById('result-body');
  if (!body) return;
  const s = state.squadScore;
  const max = Math.max(1, s.ai, s.cash, s.stack, s.impact);
  const pct = (v) => Math.round((v / max) * 100);
  const titleBlock = title ? `
    <div class="fs-title-card ${title.key === 'master' ? 'master' : ''}">
      <div class="ttl-lab">YOUR FUTURE TITLE</div>
      <div class="ttl-name">${title.name}</div>
      <div class="ttl-rarity">${title.msg}</div>
    </div>` : `
    <div class="fs-title-card">
      <div class="ttl-lab">YOUR FUTURE TITLE</div>
      <div class="ttl-name">🧭 EXPLORER</div>
      <div class="ttl-rarity">아직 적기를 격추하지 못했어요 — 다음 판에 도전!</div>
    </div>`;
  const rewardBlock = fsErr
    ? `<div class="fs-reward-line" style="color:#ff8a8a">${fsErr}</div>`
    : (fsSaved ? `
      <div class="fs-reward-line">
        <span>+${fsSaved.awarded_p || 0} P 적립</span>
        ${fsSaved.new_title_discovered ? `<span class="new">✨ 새 칭호 발견!</span>` : ''}
        ${fsSaved.master_first_time ? `<span class="new">👑 마스터 파운더 최초!</span>` : ''}
      </div>` : '');
  body.innerHTML = `
    <div class="fs-result">
      ${titleBlock}
      ${rewardBlock}
      <div class="fs-bars">
        <div class="fs-bar ai"><span class="ic">🤖</span><span class="nm">AI</span>
          <span class="barbox"><i style="width:${pct(s.ai)}%"></i></span><span class="num">${s.ai}</span></div>
        <div class="fs-bar cash"><span class="ic">💰</span><span class="nm">CASH</span>
          <span class="barbox"><i style="width:${pct(s.cash)}%"></i></span><span class="num">${s.cash}</span></div>
        <div class="fs-bar stack"><span class="ic">💎</span><span class="nm">STACK</span>
          <span class="barbox"><i style="width:${pct(s.stack)}%"></i></span><span class="num">${s.stack}</span></div>
        <div class="fs-bar impact"><span class="ic">🌍</span><span class="nm">IMPACT</span>
          <span class="barbox"><i style="width:${pct(s.impact)}%"></i></span><span class="num">${s.impact}</span></div>
      </div>
      <div class="rs-line" style="opacity:.7"><span>플레이 시간</span><b>${durationSec}초</b></div>
      <div class="rs-line" style="opacity:.7"><span>명중률</span><b>${acc.toFixed(0)}%</b></div>
      <div class="rs-line" style="opacity:.7"><span>최대 콤보</span><b>${state.comboMax}</b></div>
    </div>
  `;
}

function fsOnKill(card) {
  const squad = SQUAD_OF_CAT[card?.cat] || null;
  if (!squad) return;
  state.squadScore[squad] += 1;
  // HUD 갱신
  const el = document.getElementById(`fs-sq-${squad}`);
  if (el) {
    const v = el.querySelector('.val');
    if (v) v.textContent = String(state.squadScore[squad]);
    el.classList.remove('pop');
    void el.offsetWidth; // restart animation
    el.classList.add('pop');
  }
}

function _fsComputeTitle(scores) {
  // 4점수 모두 ≥ 8 이고, 평균 대비 표준편차 작으면 master
  const vals = Object.values(scores);
  const total = vals.reduce((a,b)=>a+b, 0);
  if (total === 0) return null;
  const allHigh = vals.every(v => v >= 8);
  const avg = total / 4;
  const variance = vals.reduce((s,v) => s + (v-avg)*(v-avg), 0) / 4;
  if (allHigh && variance < (avg * 0.4)) {
    return { key: 'master', ...FS_TITLES['master'] };
  }
  // 상위 2개로 키 만들기
  const order = ['ai','cash','stack','impact']
    .map(k => ({ k, v: scores[k] }))
    .sort((a,b) => b.v - a.v);
  // 동률이면 ai > cash > stack > impact 우선
  const top2 = [order[0].k, order[1].k].sort((a,b) => {
    const O = { ai:0, cash:1, stack:2, impact:3 };
    return O[a] - O[b];
  });
  const key = top2.join('+');
  const t = FS_TITLES[key];
  if (!t) return null;
  return { key, ...t };
}

function refreshHUD() {
  if (hud.timeNum) hud.timeNum.textContent = String(state.used);
  if (hud.total) hud.total.textContent = String(state.total);
  if (hud.timeBar) {
    const pct = Math.min(100, (state.used / state.total) * 100);
    hud.timeBar.style.width = pct + '%';
    hud.timeBar.classList.remove('warn', 'danger');
    if (pct >= CFG.ui.timeDangerPct * 100) hud.timeBar.classList.add('danger');
    else if (pct >= CFG.ui.timeWarnPct * 100) hud.timeBar.classList.add('warn');
  }
  if (hud.queue) {
    hud.queue.innerHTML = '';
    const slotCount = Math.max(5, state.registered.length + 1);
    for (let i = 0; i < slotCount; i++) {
      const c = state.registered[i];
      const slot = document.createElement('span');
      slot.className = 'queue-slot';
      if (c) {
        slot.classList.add('filled', c.cat || '');
        slot.title = `${c.name} · ${c.minutes}분 — 클릭하면 시간 수정 / ×로 취소`;
        slot.innerHTML = `<span class="min">${c.minutes}′</span><span class="nm">${c.name || ''}</span><button class="x-btn" type="button" title="취소">×</button>`;
        const idx = i;
        // 본문 클릭 = 시간 수정
        slot.addEventListener('click', (e) => {
          if (e.target.closest('.x-btn')) return; // × 클릭은 별도 핸들러
          window.__openTmod(idx);
        });
        // × 버튼 = 취소
        const xBtn = slot.querySelector('.x-btn');
        if (xBtn) xBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          window.__cancelMission(idx);
        });
      } else {
        slot.innerHTML = '<span class="min">·</span>';
      }
      hud.queue.appendChild(slot);
    }
  }
  if (hud.queueSum) hud.queueSum.textContent = `Σ ${state.used} MIN`;
  // 미션 확정 버튼: 시간 100% 채워야 활성 / 자유연습은 항상 활성 (사장님 U.3)
  // 사장님 추가: 다 채워지면 사격·이동도 정지 (lock)
  if (hud.rtb) {
    if (state.mode === 'free') {
      hud.rtb.classList.add('on');
      hud.rtb.textContent = '🎯 자유 연습 종료';
    } else {
      const full = state.used >= state.total;
      if (full) hud.rtb.classList.add('on');
      else hud.rtb.classList.remove('on');
      hud.rtb.textContent = '✓ 미션 확정';
      if (window.__missionInput && window.__missionInput.setLocked) {
        window.__missionInput.setLocked(full);
      }
      // 사장님 요청 (2026-06-10): 시간 100% 차면 결과 모달로 자동 이동
      // 마지막 등록 플라잉 애니메이션이 큐에 닿는 시간 ~700ms 고려해 살짝 늦게
      if (full && !state.gameOver && !state._autoEndScheduled) {
        state._autoEndScheduled = true;
        setTimeout(() => {
          if (!state.gameOver) endGame('auto');
        }, 900);
      }
    }
  }
  // T.1: 미사일 키 활성/비활성 (남은 시간 큰 표시는 사장님 요청으로 제거됨)
  const remain = Math.max(0, state.total - state.used);
  if (hud.keysRow) {
    const kks = hud.keysRow.querySelectorAll('.kk');
    kks.forEach((el) => {
      const m = parseInt(el.dataset.min || '0', 10);
      el.classList.toggle('disabled', m > remain);
    });
  }
  // input에 max 전달
  if (window.__inputRef) window.__inputRef.setMaxAllowedMinutes(remain);
}

function registerCard(card, overrideMinutes) {
  if (state.registeredRefs.has(card.ref)) {
    showToast('이미 등록된 미션');
    return false;
  }
  // N.7: 미사일 분 수로 카드의 minutes 덮어씀 (학생이 분 결정)
  const mins = overrideMinutes || card.minutes || 25;
  if (state.used + mins > state.total) {
    showToast(`OVERLOAD · 시간 초과 (남은 ${state.total - state.used}분)`);
    return false;
  }
  state.registered.push({
    ref: card.ref, name: card.name, minutes: mins, cat: card.cat,
  });
  state.registeredRefs.add(card.ref);
  state.used += mins;
  refreshHUD();
  console.log('[REGISTER]', card.ref, card.name, `${mins}분`);
  return true;
}

async function endGame(reason) {
  if (state.gameOver) return;
  state.gameOver = true;
  setStatus(reason === 'auto' || reason === 'cleared' ? 'MISSION COMPLETE · RTB' : 'RTB SELECTED');

  const durationSec = Math.max(0, Math.round((performance.now() - state.startAt) / 1000));
  const acc = state.shotsFired === 0 ? 0 : (state.shotsHit / state.shotsFired * 100);

  // ── FUTURE STACK 모드 — 별도 저장 + 결과 카드 ──
  if (state.mode === 'fs') {
    const title = _fsComputeTitle(state.squadScore);
    let fsSaved = null, fsErr = null;
    try {
      const r = await fetch('/api/game/future-stack/run', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          score_ai: state.squadScore.ai,
          score_cash: state.squadScore.cash,
          score_stack: state.squadScore.stack,
          score_impact: state.squadScore.impact,
          title_key: title?.key || null,
          title_name: title?.name || null,
          duration_sec: durationSec,
          accuracy: Math.round(acc),
          max_combo: state.comboMax,
        }),
      });
      if (r.ok) fsSaved = await r.json();
      else fsErr = `저장 실패 (${r.status})`;
    } catch(e) { fsErr = '네트워크 오류'; }
    _renderFsResult(title, fsSaved, fsErr, durationSec, acc);
    if (hud.resultModal) hud.resultModal.classList.add('on');
    return;
  }

  // 1) 백엔드 저장 (mode·통계 포함)
  const minutesMap = {};
  for (const c of state.registered) {
    if (c.minutes) minutesMap[c.ref] = c.minutes;
  }
  // 연구노트 자동 슬롯도 함께 등록
  const refs = state.registered.map(c => c.ref);
  refs.push('auto:research-note');
  minutesMap['auto:research-note'] = CFG.session.autoNoteMinutes;

  let saveErr = null;
  try {
    const resp = await fetch('/api/game/mission/today', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        mission_refs: refs,
        minutes_map: minutesMap,
        mode: state.mode,
        stats: {
          total_shots: state.shotsFired,
          hits: state.shotsHit,
          max_combo: state.comboMax,
          duration_sec: durationSec,
        },
      }),
    });
    if (!resp.ok) {
      saveErr = `저장 실패 (${resp.status})`;
    } else {
      state.saved = true;
      state.savedAt = new Date();
    }
  } catch (e) {
    saveErr = '네트워크 오류 — 다시 시도해주세요';
  }

  // 2) 결과 모달 렌더
  if (hud.resultBody) {
    let savedBadge;
    if (state.mode === 'free') {
      savedBadge = `<div class="rs-saved free">🎯 자유 연습 — 미션 등록 X · 통계·포인트만 적립</div>`;
    } else {
      savedBadge = state.saved
        ? `<div class="rs-saved on">✓ 미션 확정 — 오늘의 작전으로 저장됨</div>`
        : `<div class="rs-saved err">${saveErr || '저장 안 됨'}</div>`;
    }
    hud.resultBody.innerHTML = `
      ${savedBadge}
      <div class="rs-line"><span>등록 미션</span><b>${state.registered.length}건</b></div>
      <div class="rs-line"><span>합계 시간</span><b>${state.used} / ${state.total}분</b></div>
      <div class="rs-line"><span>명중률</span><b>${acc.toFixed(0)}%</b></div>
      <div class="rs-line"><span>최대 콤보</span><b>${state.comboMax}</b></div>
      <div class="rs-line"><span>플레이 시간</span><b>${durationSec}초</b></div>
      <div class="rs-line"><span>+ 자동</span><b>연구노트 작성 5분</b></div>
      <div class="rs-list">
        ${state.registered.map(c => `<div class="rs-card ${c.cat||''}"><b>${c.minutes}'</b> ${c.name}</div>`).join('')}
      </div>
    `;
  }
  if (hud.resultModal) hud.resultModal.classList.add('on');
}

async function boot() {
  const canvas = document.getElementById('game-canvas');
  if (!canvas) { console.error('canvas 없음'); return; }

  setStatus('컨텍스트 로딩…');
  const ctx = await loadGameContext();
  if (!ctx.me) { location.href = '/'; return; }
  // 수업 총 분 — 1순위: 백엔드 lobby.class_minutes (career=150/hobby=90)
  //              폴백: 학년 (고/성인=150, 그 외=90)
  const apiClassMin = (ctx.lobby && Number(ctx.lobby.class_minutes)) || 0;
  if (apiClassMin > 0) {
    state.total = apiClassMin;
  } else {
    const grade = ctx.me.grade || '';
    if (grade.startsWith('고') || grade === '성인') {
      state.total = CFG.session.classMinutesHighSchool;
    }
  }
  if (hud.callsign) hud.callsign.textContent = (ctx.me.name || 'PILOT').toUpperCase().slice(0, 8);

  // 실제 수업 시작 시각 기록 (학생이 미션 만들기 게임 진입 = 수업 시작)
  // 같은 날 두 번째 진입부터는 백엔드에서 NO-OP 처리됨
  // FUTURE STACK(fs)는 순수 포인트 게임 — 미션만들기·수업기록에 영향 X → 호출 안 함
  if (window.KG_GAME_MODE !== 'fs') {
    fetch('/api/game/class-actual/start', {
      method: 'POST',
      credentials: 'same-origin',
    }).catch(() => { /* 무시 — 본 게임은 계속 */ });
  }

  // mode 자동 판정 — window.KG_GAME_MODE (future-stack.html에서 'fs' 강제) 우선
  // 그 다음 URL ?mode=, 마지막으로 서버 today_session 상태
  const urlMode = new URLSearchParams(location.search).get('mode');
  if (window.KG_GAME_MODE === 'fs' || urlMode === 'fs') {
    state.mode = 'fs';
  } else if (urlMode === 'free') {
    state.mode = 'free';
  } else {
    const ts = ctx.lobby?.today_session;
    if (!ts || !ts.is_active) state.mode = 'free';
    else state.mode = 'regular';
  }
  // FUTURE STACK: 시간은 90초(고정), 미션 등록·트레이 없음, 카드 라벨 X + 정면 회전 강제
  if (state.mode === 'fs') {
    state.total = 90;       // 한 판 90초
    setFsMode(true);
  }
  state.startAt = performance.now();

  const pool = shuffle(buildCardPool(ctx));
  let poolCursor = 0;            // FIELD 모드 — 풀 앞에서부터 차례로 spawn

  setStatus('적기 모델 로딩…');
  await preloadModels((done, total) => {
    setStatus(`모델 로딩 ${done}/${total}`);
  });

  setStatus('씬 생성…');
  // FIELD 모드 활성화 — 적기는 전진 안 함, 학생이 둘러보고 선택
  setFieldMode(true);

  const { scene, camera, renderer, resize, updateAstronomy } = createScene(canvas);
  resize();
  const cockpit = createCockpit(scene, camera);
  const enemyPool = createEnemyPool(scene);
  const bulletPool = createBulletPool(scene);
  const input = createInput(canvas, camera);
  window.__missionInput = input;  // refreshHUD가 lock 토글에 사용
  window.__inputRef = input;
  // 차단 알림
  window.__missileBlocked = (mins, max) => {
    showToast(`${mins}분 미사일 X · 남은 ${max}분`);
  };
  const lockOn = createLockOn();
  const fx = createEffectSystem(scene);
  // 적기 엔진 화염에 fx 텍스처 사용 (Kenney Particle Pack)
  if (fx.TEX) setFxTextures(fx.TEX);

  // FIELD 모드 — 웨이브 없이 부팅 직후 한꺼번에 spawn + 격추 시 보충
  const TARGET_FIELD = CFG.enemy.fieldTargetCount;
  function trySpawn() {
    const active = activeEnemies(enemyPool).length;
    const need = TARGET_FIELD - active;
    if (need <= 0) return;
    // 카드 풀에서 카테고리 분산되게 랜덤 픽업
    for (let i = 0; i < need; i++) {
      if (poolCursor >= pool.length) break;
      const card = pool[poolCursor++];
      spawnEnemy(enemyPool, card);
    }
  }

  // 부팅 인트로 컷
  if (hud.waveIntro) {
    if (hud.waveIntroNum)  hud.waveIntroNum.textContent  = 'MISSION FIELD';
    if (hud.waveIntroName) hud.waveIntroName.textContent = `${Math.min(TARGET_FIELD, pool.length)}척 표류 중`;
    if (hud.waveIntroSub)  hud.waveIntroSub.textContent  = '오늘 할 미션을 락온해 격추하세요 · RTB는 80%';
    hud.waveIntro.classList.remove('on');
    void hud.waveIntro.offsetWidth;
    hud.waveIntro.classList.add('on');
    setTimeout(() => hud.waveIntro?.classList.remove('on'), 1900);
  }
  window.kgSfx && kgSfx('enter');
  setStatus('FIELD · 미션 선택');

  // 초기 spawn — 인트로 컷이 떠 있는 동안 빠르게 펼침
  let initialSpawned = 0;
  function spawnOneInitial() {
    if (initialSpawned >= TARGET_FIELD || poolCursor >= pool.length) return;
    const card = pool[poolCursor++];
    spawnEnemy(enemyPool, card);
    initialSpawned++;
  }
  // 50ms 간격으로 펼침 (시각적 효과)
  const _spawnTimer = setInterval(() => {
    if (initialSpawned >= TARGET_FIELD || poolCursor >= pool.length) {
      clearInterval(_spawnTimer);
    } else {
      spawnOneInitial();
    }
  }, 90);

  const radar = createRadar(hud.radar);

  // 격추 후 보충 타이머 (재스폰 큐)
  const respawnQueue = [];   // [{ at: timestamp, card }]
  function scheduleRespawn(/* card */) {
    // 풀에 남은 카드가 있으면 일정 시간 뒤 보충 (랜덤 1.2~2.2초)
    if (poolCursor >= pool.length) return;
    respawnQueue.push({
      at: performance.now() + 1200 + Math.random() * 1000,
      card: pool[poolCursor++],
    });
  }
  function processRespawns(now) {
    while (respawnQueue.length && respawnQueue[0].at <= now) {
      const { card } = respawnQueue.shift();
      spawnEnemy(enemyPool, card);
    }
  }

  // 취소 — 미션 큐 슬롯 클릭으로 호출. 등록 제거 + 시간 환불 + 풀 재투입
  window.__cancelMission = (idx) => {
    const c = state.registered[idx];
    if (!c) return;
    state.registered.splice(idx, 1);
    state.registeredRefs.delete(c.ref);
    state.used = Math.max(0, state.used - (c.minutes || 0));
    refreshHUD();
    // 풀에 다시 push (poolCursor 뒤로 들어감 → 다시 등장 가능)
    pool.push({
      id: 'cancelled-' + c.ref, type: 'cancelled',
      ref: c.ref, name: c.name, cat: c.cat,
      minutes: c.minutes, difficulty: 1,
    });
    scheduleRespawn();
    showToast(`취소됨 — ${c.name}`);
  };

  refreshHUD();
  function updateFieldHUD() {
    const n = activeEnemies(enemyPool).length;
    const remaining = pool.length - poolCursor;
    if (hud.waveBadge)    hud.waveBadge.textContent    = `FIELD · ${n}척 표류`;
    if (hud.waveProgress) hud.waveProgress.textContent = `풀 ${remaining}↺`;
  }
  updateFieldHUD();

  let lastT = performance.now();

  // 미션 확정 버튼 핸들러
  if (hud.rtb) hud.rtb.addEventListener('click', () => {
    if (!hud.rtb.classList.contains('on')) return;
    endGame('confirm');
  });
  if (hud.resultAgain) hud.resultAgain.addEventListener('click', async () => {
    // FUTURE STACK(fs)는 순수 포인트 게임 — 오늘 미션 데이터를 절대 건드리지 않고 그냥 재시작
    if (state.mode === 'fs') {
      location.reload();
      return;
    }
    // 다시 출격 — 오늘 자 미션·통계·리포트·실제시간 초기화 후 리로드 (2026-06-10 버그수정)
    // 안 그러면 두 번째 확정 시 기존 미션에 누적됨
    hud.resultAgain.disabled = true;
    hud.resultAgain.textContent = '초기화 중…';
    try {
      await fetch('/api/game/mission/today', {
        method: 'DELETE', credentials: 'same-origin',
      });
    } catch (e) { /* 네트워크 실패해도 리로드는 진행 */ }
    location.reload();
  });
  if (hud.resultExit) hud.resultExit.addEventListener('click', () => location.href = '/lobby.html');
  if (hud.resultClose) hud.resultClose.addEventListener('click', () => hud.resultModal?.classList.remove('on'));

  // S.2: 미션 등록 플라잉 애니메이션 — 화면 중앙 → 하단 큐
  window.__missionFly = (name, minutes, cat) => {
    const el = document.createElement('div');
    el.className = 'mission-fly ' + (cat || 'c-code');
    el.innerHTML = `<div class="mf-lab">MISSION ACQUIRED</div>` +
                   `<div class="mf-name">${(name || '').slice(0, 16)}</div>` +
                   `<div class="mf-min">+ ${minutes}′</div>`;
    document.body.appendChild(el);
    // 페이드 인
    requestAnimationFrame(() => { el.classList.add('on'); });
    // 0.6초 후 하단 큐로 슬라이드
    setTimeout(() => { el.classList.add('to-queue'); }, 600);
    // 끝나면 제거
    setTimeout(() => { el.remove(); }, 1400);
  };

  // 시간 수정 모달 핸들러
  let tmodCurrentIdx = -1;
  let tmodCurrentVal = 30;
  window.__openTmod = (idx) => {
    const c = state.registered[idx];
    if (!c) return;
    tmodCurrentIdx = idx;
    tmodCurrentVal = c.minutes || 30;
    if (hud.tmodName) hud.tmodName.textContent = c.name || '미션';
    if (hud.tmodVal) hud.tmodVal.textContent = String(tmodCurrentVal);
    const remaining = state.total - state.used + tmodCurrentVal;  // 이 카드 분 빼고 + 자기 자신
    if (hud.tmodInfo) hud.tmodInfo.textContent = `최대 가능: ${remaining}분 / 수업 ${state.total}분`;
    if (hud.tmod) hud.tmod.classList.add('on');
  };
  function tmodAdjust(delta) {
    const next = Math.max(5, Math.min(state.total, tmodCurrentVal + delta));
    tmodCurrentVal = next;
    if (hud.tmodVal) hud.tmodVal.textContent = String(tmodCurrentVal);
  }
  if (hud.tmodMinus) hud.tmodMinus.addEventListener('click', () => tmodAdjust(-5));
  if (hud.tmodPlus) hud.tmodPlus.addEventListener('click', () => tmodAdjust(+5));
  if (hud.tmodCancel) hud.tmodCancel.addEventListener('click', () => hud.tmod?.classList.remove('on'));
  if (hud.tmodSave) hud.tmodSave.addEventListener('click', () => {
    const c = state.registered[tmodCurrentIdx];
    if (!c) { hud.tmod?.classList.remove('on'); return; }
    const others = state.used - (c.minutes || 0);
    if (others + tmodCurrentVal > state.total) {
      showToast(`${state.total - others}분까지 가능`);
      return;
    }
    state.used = others + tmodCurrentVal;
    c.minutes = tmodCurrentVal;
    refreshHUD();
    showToast(`✓ ${c.name} → ${tmodCurrentVal}분`);
    hud.tmod?.classList.remove('on');
  });

  function tick() {
    try {
    const now = performance.now();
    const dt = Math.min(0.05, (now - lastT) / 1000);
    lastT = now;

    const modalOpen = hud.tmod?.classList.contains('on') || hud.resultModal?.classList.contains('on');

    // FUTURE STACK — 90초 카운트다운 + status 표시 + 종료
    if (state.mode === 'fs' && !state.gameOver && state.startAt) {
      const elapsedSec = (now - state.startAt) / 1000;
      const remain = Math.max(0, Math.ceil(state.total - elapsedSec));
      if (hud.status) hud.status.textContent = `⏱ ${remain}s`;
      if (elapsedSec >= state.total) {
        endGame('auto');
      }
    }

    if (!state.gameOver && !modalOpen) {
      input.update(dt);

      // 락온 업데이트
      const enemies = activeEnemies(enemyPool);
      const lock = lockOn.update(dt, enemies, input.aimDir, input.aimOrigin);
      cockpit.setLockProgress(lock.progress);
      if (lock.justLocked) cockpit.flashLock();
      // 적기에 락온 ring 표시
      for (const e of enemies) {
        e.userData.lockRing.material.opacity = (e === lock.target && lock.progress > 0)
          ? Math.min(1, lock.progress * 0.9) : 0;
      }

      // 발사 (사장님 정책 2026-06-10):
      //   1) 락온된 적이 있을 때만 SPACE 인정
      //   2) 미사일은 락온된 적 위치를 향해 발사 (호밍 X — 발사 시점의 방향 고정)
      const fireRes = input.consumeFire();
      if (fireRes.fire && now - state.lastFireAt >= CFG.bullet.cooldownMs) {
        const target = lock?.target;
        if (!lock?.locked || !target) {
          // 락온 안 됨 — 발사 거부 + 피드백 사운드
          window.kgSfx && kgSfx('miss');
          if (hud.lockCut) {
            hud.lockCut.textContent = 'NO LOCK';
            hud.lockCut.classList.add('on');
            setTimeout(() => {
              if (hud.lockCut) hud.lockCut.textContent = 'TARGET ACQUIRED';
            }, 600);
          }
        } else {
          // 락온된 적 방향 = (적.position - aimOrigin).normalize()
          const dir = new THREE.Vector3()
            .subVectors(target.position, input.aimOrigin)
            .normalize();
          const bullet = fireBullet(bulletPool, input.aimOrigin, dir, fireRes.minutes);
          if (bullet) bullet.userData.missileMinutes = fireRes.minutes;
          state.lastFireAt = now;
          state.shotsFired++;
          state._lastMissileMins = fireRes.minutes;
          window.kgSfx && kgSfx('fire');
        }
      }
      // 락온 표시
      if (hud.lockCut) {
        if (lock.locked && lock.target) hud.lockCut.classList.add('on');
        else hud.lockCut.classList.remove('on');
      }
      if (hud.cooldown) {
        const t = Math.min(1, (now - state.lastFireAt) / CFG.bullet.cooldownMs);
        hud.cooldown.style.height = (t * 100) + '%';
      }

      // FIELD 모드 — 격추 후 보충 spawn 큐 처리
      processRespawns(now);

      updateEnemies(enemyPool, dt, camera, fx, null, /*onKilled*/(card) => {
        window.kgSfx && kgSfx('reward');
        // 격추된 카드 자리 보충
        scheduleRespawn();
        updateFieldHUD();
      });
      updateFieldHUD();

      // 레이더 — 풀 전체를 한 번에 보여줌
      if (radar) radar.draw(activeEnemies(enemyPool), { phase: 'active', nextSpawnAt: 0 }, null, now);
      updateBullets(bulletPool, dt);
      checkCollisions(
        bulletPool.filter(b => b.userData.active),
        enemyPool.filter(e => e.userData.active),
        (enemy, bullet) => {
          // (dt 인자는 swept collision에 사용 — 마지막 인자로 전달됨)
          const card = enemy.userData.card;
          const missileMins = bullet.userData.missileMinutes || bullet.userData.minutes || 30;
          bullet.visible = false; bullet.userData.active = false;
          state.shotsHit++;
          const downed = damageEnemy(enemy);
          if (!downed) {
            // S.1: 적중(HP 남음) — hit 효과음
            window.kgSfx && kgSfx('hit');
            return;
          }
          // 격추 — 리얼한 폭발 BOOM
          window.kgSfx && kgSfx('boom');
          const _now = performance.now();
          if (state._lastHitAt && _now - state._lastHitAt < 2000) {
            state.comboCurrent += 1;
          } else {
            state.comboCurrent = 1;
          }
          state._lastHitAt = _now;
          if (state.comboCurrent > state.comboMax) state.comboMax = state.comboCurrent;
          // S.2: 미션 등록 플라잉 애니메이션 (등록 직전 표시)
          window.__missionFly && window.__missionFly(card.name, missileMins, card.cat);
          // FUTURE STACK 모드 — 미션 등록 X, 4분대 점수만 +1
          if (state.mode === 'fs') {
            fsOnKill(card);
          } else {
            // 등록 — 미사일 분 수로 카드 minutes 결정 (N.7)
            registerCard(card, missileMins);
          }
        },
        dt   // swept collision용 dt (관통 방지)
      );
      fx.update(dt);
      // 행성·운석 천천히 자전 (우주 공간 분위기)
      if (updateAstronomy) updateAstronomy(dt);

      // 타겟 정보 (락온된 게 우선, 없으면 가장 가까운)
      const closest = lock.target || enemies.sort((a, b) => a.position.z - b.position.z)[0];
      if (closest && hud.targetName) {
        const c = closest.userData.card;
        hud.targetName.textContent = (c?.name || '').toUpperCase().slice(0, 14);
        hud.targetMeta.textContent = `${c?.minutes || 25}′  ${'★'.repeat(c?.difficulty || 1)}` + (lock.locked ? '  · LOCK' : '');
      } else if (hud.targetName) {
        hud.targetName.textContent = '— NO TARGET —';
        hud.targetMeta.textContent = '';
      }
    }

    renderer.render(scene, camera);
    } catch (err) {
      console.error('[tick error]', err);
      setStatus('TICK ERROR — F12 콘솔 확인');
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

boot().catch(err => {
  console.error(err);
  setStatus('초기화 실패 — 콘솔 확인');
});
