// MISSION DOGFIGHT — 3웨이브 매니저 (W)
// 웨이브별 카테고리 가중치 + 등장 간격 + 동시 상한 + 목표 격추
// 마지막 웨이브 종료 시 onAllWavesCleared 콜백

export const WAVE_CONFIG = [
  {
    name: 'WARMUP',
    label: '워밍업',
    sub: '조준 감각 잡기 · 작은 적기',
    targetKills: 4,
    spawnIntervalMs: [4200, 6000],
    maxConcurrent: 2,
    catWeights: {
      'c-code': 3, 'c-train': 3, 'c-creat': 1, 'c-textbook': 1,
      'c-build': 0, 'c-mentor': 0, 'c-team': 0, 'c-plaza': 0,
    },
  },
  {
    name: 'CORE',
    label: '본론',
    sub: '교재와 창의 카드 본격 등장',
    targetKills: 5,
    spawnIntervalMs: [2800, 4400],
    maxConcurrent: 3,
    catWeights: {
      'c-code': 1, 'c-train': 1, 'c-creat': 2, 'c-build': 2,
      'c-textbook': 4, 'c-mentor': 1, 'c-team': 0, 'c-plaza': 1,
    },
  },
  {
    name: 'FINALE',
    label: '마무리',
    sub: '팀·멘토·엘리트 카드',
    targetKills: 4,
    spawnIntervalMs: [2200, 3600],
    maxConcurrent: 3,
    catWeights: {
      'c-code': 0, 'c-train': 0, 'c-creat': 1, 'c-build': 1,
      'c-textbook': 1, 'c-mentor': 2, 'c-team': 3, 'c-plaza': 3,
    },
  },
];

const INTRO_MS = 1700;     // 웨이브 인트로 컷 길이

export function createWaveManager({ onIntro, onIntroEnd, onAllCleared } = {}) {
  const state = {
    idx: 0,                    // 현재 웨이브 인덱스
    phase: 'intro',            // 'intro' | 'active' | 'cleanup'
    introStartedAt: 0,
    kills: 0,
    lastSpawnAt: 0,
    nextSpawnAt: 0,
    cleared: false,
  };

  // Fisher-Yates 한 번
  function pickWeighted(weights) {
    const entries = Object.entries(weights).filter(([, w]) => w > 0);
    const total = entries.reduce((s, [, w]) => s + w, 0);
    if (total === 0) return null;
    let r = Math.random() * total;
    for (const [cat, w] of entries) {
      r -= w;
      if (r <= 0) return cat;
    }
    return entries[entries.length - 1][0];
  }

  /** 현재 웨이브 카테고리 가중치에서 카드 1장 추출 — 풀에서 적합한 카드 찾기 */
  function pickCardForCurrentWave(pool, usedIds) {
    const cfg = WAVE_CONFIG[state.idx];
    if (!cfg) return null;
    const cat = pickWeighted(cfg.catWeights);
    if (!cat) return null;
    // 풀에서 해당 카테고리 + 미사용 카드 후보
    const candidates = pool.filter(
      (c) => c.cat === cat && !usedIds.has(c.ref)
    );
    if (candidates.length === 0) {
      // 폴백: 다른 카테고리 중 미사용
      const any = pool.filter((c) => !usedIds.has(c.ref));
      return any.length ? any[Math.floor(Math.random() * any.length)] : null;
    }
    return candidates[Math.floor(Math.random() * candidates.length)];
  }

  function startIntro() {
    state.phase = 'intro';
    state.introStartedAt = performance.now();
    state.kills = 0;
    state.nextSpawnAt = 0;
    const cfg = WAVE_CONFIG[state.idx];
    if (onIntro && cfg) onIntro(state.idx + 1, cfg);
  }

  function startActive() {
    state.phase = 'active';
    const cfg = WAVE_CONFIG[state.idx];
    if (cfg) {
      state.nextSpawnAt = performance.now() + 600;
    }
    if (onIntroEnd) onIntroEnd(state.idx + 1, cfg);
  }

  function recordKill() {
    if (state.phase !== 'active') return;
    state.kills += 1;
    const cfg = WAVE_CONFIG[state.idx];
    if (cfg && state.kills >= cfg.targetKills) {
      // 다음 웨이브로
      state.idx += 1;
      if (state.idx >= WAVE_CONFIG.length) {
        state.cleared = true;
        state.phase = 'cleanup';
        if (onAllCleared) onAllCleared();
      } else {
        startIntro();
      }
    }
  }

  /** 매 프레임 호출 — 인트로 끝났는지 체크 */
  function tick(now) {
    if (state.phase === 'intro') {
      if (now - state.introStartedAt >= INTRO_MS) {
        startActive();
      }
    }
  }

  /** 새 적기를 스폰해야 하는가? */
  function shouldSpawn(now, activeCount) {
    if (state.phase !== 'active') return false;
    if (state.cleared) return false;
    const cfg = WAVE_CONFIG[state.idx];
    if (!cfg) return false;
    if (activeCount >= cfg.maxConcurrent) return false;
    return now >= state.nextSpawnAt;
  }

  function tickSpawned(now) {
    const cfg = WAVE_CONFIG[state.idx];
    if (!cfg) return;
    const [lo, hi] = cfg.spawnIntervalMs;
    state.nextSpawnAt = now + lo + Math.random() * (hi - lo);
    state.lastSpawnAt = now;
  }

  function status() {
    return {
      idx: state.idx,
      total: WAVE_CONFIG.length,
      label: WAVE_CONFIG[state.idx]?.label || '',
      name: WAVE_CONFIG[state.idx]?.name || '',
      kills: state.kills,
      target: WAVE_CONFIG[state.idx]?.targetKills || 0,
      phase: state.phase,
      cleared: state.cleared,
      nextSpawnAt: state.nextSpawnAt,
    };
  }

  return {
    startIntro, recordKill, tick, shouldSpawn, tickSpawned, status,
    pickCardForCurrentWave,
  };
}

export { INTRO_MS as WAVE_INTRO_MS };
