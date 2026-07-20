// REPORT DOGFIGHT — 웨이브 매니저 (mission waves.js와 동일 구조, REPORT_WAVES 사용)
import { REPORT_WAVES } from './report-words.js';

const INTRO_MS = 1700;

export function createReportWaveManager({ onIntro, onIntroEnd, onAllCleared } = {}) {
  const state = {
    idx: 0,
    phase: 'intro',
    introStartedAt: 0,
    kills: 0,
    lastSpawnAt: 0,
    nextSpawnAt: 0,
    cleared: false,
  };

  function startIntro() {
    state.phase = 'intro';
    state.introStartedAt = performance.now();
    state.kills = 0;
    state.nextSpawnAt = 0;
    const cfg = REPORT_WAVES[state.idx];
    if (onIntro && cfg) onIntro(state.idx + 1, cfg);
  }

  function startActive() {
    state.phase = 'active';
    const cfg = REPORT_WAVES[state.idx];
    if (cfg) state.nextSpawnAt = performance.now() + 500;
    if (onIntroEnd) onIntroEnd(state.idx + 1, cfg);
  }

  function recordKill() {
    if (state.phase !== 'active') return;
    state.kills += 1;
    const cfg = REPORT_WAVES[state.idx];
    if (cfg && state.kills >= cfg.targetKills) {
      state.idx += 1;
      if (state.idx >= REPORT_WAVES.length) {
        state.cleared = true;
        state.phase = 'cleanup';
        if (onAllCleared) onAllCleared();
      } else {
        startIntro();
      }
    }
  }

  function tick(now) {
    if (state.phase === 'intro' && now - state.introStartedAt >= INTRO_MS) {
      startActive();
    }
  }

  function shouldSpawn(now, activeCount) {
    if (state.phase !== 'active' || state.cleared) return false;
    const cfg = REPORT_WAVES[state.idx];
    if (!cfg || activeCount >= cfg.maxConcurrent) return false;
    return now >= state.nextSpawnAt;
  }

  function tickSpawned(now) {
    const cfg = REPORT_WAVES[state.idx];
    if (!cfg) return;
    const [lo, hi] = cfg.spawnIntervalMs;
    state.nextSpawnAt = now + lo + Math.random() * (hi - lo);
    state.lastSpawnAt = now;
  }

  /**
   * 현재 웨이브의 poolKey에 따라 풀에서 단어 1장 추출 (중복 방지)
   */
  function pickWordForCurrentWave(pools, usedRefs) {
    const cfg = REPORT_WAVES[state.idx];
    if (!cfg) return null;
    const pool = pools[cfg.poolKey] || [];
    const candidates = pool.filter((w) => !usedRefs.has(w.ref));
    if (candidates.length === 0) return null;
    return candidates[Math.floor(Math.random() * candidates.length)];
  }

  function status() {
    return {
      idx: state.idx,
      total: REPORT_WAVES.length,
      label: REPORT_WAVES[state.idx]?.label || '',
      name: REPORT_WAVES[state.idx]?.name || '',
      kills: state.kills,
      target: REPORT_WAVES[state.idx]?.targetKills || 0,
      phase: state.phase,
      cleared: state.cleared,
      nextSpawnAt: state.nextSpawnAt,
    };
  }

  return {
    startIntro, recordKill, tick, shouldSpawn, tickSpawned, status,
    pickWordForCurrentWave,
  };
}

export const REPORT_WAVE_INTRO_MS = INTRO_MS;
