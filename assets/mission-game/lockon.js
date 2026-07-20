// MISSION DOGFIGHT — 락온 (N.2: 십자 안 들어오면 즉시 락온)
// 좁은 시야각(8°) 안 적기 = 즉시 락온. 발사 명중 보장.
import * as THREE from 'three';
import { CFG } from './config.js';

const _vec = new THREE.Vector3();
const INSTANT_LOCK_ANGLE_DEG = 8;          // 십자선 안 8° = 락온 인정

export function createLockOn() {
  const state = {
    currentTarget: null,
    locked: false,
  };

  function update(dtSec, enemies, aimDir, aimOrigin) {
    // 카메라 정면 ±8° 안 적기 중 가장 가까운 것
    const minDot = Math.cos(INSTANT_LOCK_ANGLE_DEG * Math.PI / 180);
    let best = null;
    let bestDist = Infinity;
    for (const e of enemies) {
      if (!e.userData.active) continue;
      _vec.copy(e.position).sub(aimOrigin);
      const dist = _vec.length();
      _vec.divideScalar(dist);   // normalize
      const dot = _vec.dot(aimDir);
      if (dot >= minDot && dist < bestDist) {
        bestDist = dist;
        best = e;
      }
    }

    const justLocked = !!(best && best !== state.currentTarget);
    state.currentTarget = best;
    state.locked = !!best;

    return {
      target: best,
      progress: best ? 1 : 0,    // 즉시 락온
      locked: state.locked,
      justLocked,
    };
  }

  function clear() {
    state.currentTarget = null;
    state.locked = false;
  }

  return { update, clear, get target() { return state.currentTarget; } };
}
