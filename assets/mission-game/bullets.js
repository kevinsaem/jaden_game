// MISSION DOGFIGHT — 발사체 풀 (N.7: 분 단위 미사일)
// 분에 따라 크기·색·발광 다름. 미사일에 .minutes 저장
import * as THREE from 'three';
import { CFG } from './config.js';

/**
 * 분 → 시각 속성
 * 5분=시안 / 10~30분=시안 / 40~60분=골드 / 70~90분=주황 큰
 */
function visualForMinutes(min) {
  let color = 0x3FD7C9;     // 시안 기본
  let radius = CFG.bullet.radius;
  let trail = 0.6;
  if (min >= 70)      { color = 0xFF7733; radius = 0.34; trail = 1.2; }
  else if (min >= 50) { color = 0xF4C430; radius = 0.27; trail = 1.0; }
  else if (min >= 30) { color = 0x5BE5D8; radius = 0.22; trail = 0.85; }
  else if (min >= 15) { color = 0x3FD7C9; radius = 0.17; trail = 0.7; }
  else                { color = 0x9BE8E0; radius = 0.14; trail = 0.55; }
  return { color, radius, trail };
}

export function createBulletPool(scene) {
  const pool = [];
  for (let i = 0; i < CFG.bullet.poolSize; i++) {
    const mat = new THREE.MeshBasicMaterial({ color: 0x3FD7C9 });
    const b = new THREE.Mesh(new THREE.SphereGeometry(CFG.bullet.radius, 10, 10), mat);
    b.visible = false;
    b.userData = { active: false, vel: new THREE.Vector3(), spawnedAt: 0, minutes: 30 };
    scene.add(b);
    pool.push(b);
  }
  return pool;
}

/**
 * 발사 — minutes(분 수)에 따라 시각 결정
 */
export function fireBullet(pool, originVec, dirVec, minutes = 30) {
  const free = pool.find((b) => !b.userData.active);
  if (!free) return null;
  const vis = visualForMinutes(minutes);
  free.position.copy(originVec);
  free.userData.vel.copy(dirVec).normalize().multiplyScalar(CFG.bullet.speed);
  free.userData.active = true;
  free.userData.spawnedAt = performance.now();
  free.userData.minutes = minutes;
  // scale = radius / base
  const s = vis.radius / CFG.bullet.radius;
  free.scale.set(s, s, s);
  free.material.color.setHex(vis.color);
  free.visible = true;
  return free;
}

export function updateBullets(pool, dtSec) {
  const now = performance.now();
  for (const b of pool) {
    if (!b.userData.active) continue;
    b.position.addScaledVector(b.userData.vel, dtSec);
    if (now - b.userData.spawnedAt > CFG.bullet.lifeMs) {
      b.visible = false;
      b.userData.active = false;
    }
  }
}

export function deactivateBullet(b) {
  b.visible = false;
  b.userData.active = false;
}

export { visualForMinutes };
