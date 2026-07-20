// MISSION DOGFIGHT — 입력 (ROBLOX 스타일, 2026-06-09 재정의)
// W = 앞으로 이동 (Z--)
// S = 뒤로 이동 (Z++)
// A = 좌회전 (yaw left)
// D = 우회전 (yaw right)
// ↑ / ↓ = 시점 위·아래 (pitch)
// ← / → = A/D 와 동일 (yaw)
// 마우스 = 십자 조준 (커서 위치 따라감, ROBLOX 마우스 룩과 유사)
// Shift = 부스트 (이동 속도 1.7×)
// SPACE = 미사일 발사
// 숫자 1~9 = 미사일 시간 선택 (10~90분), 0 = 5분
// 잠금 상태(locked)에서는 모든 입력 무시

import * as THREE from 'three';
import { CFG } from './config.js';

export function createInput(canvas, camera) {
  // 카메라 회전 — 키 입력은 target에 누적, 실제 적용은 current에서 lerp
  const rot = { yaw: 0, pitch: 0 };
  const target = { yaw: 0, pitch: 0 };
  const TURN_RATE = 0.9;
  const SMOOTH = 6.0;
  // 사장님 요청(2026-06-09): 상하좌우 진짜 360° — yaw·pitch 모두 무제한
  const MAX_YAW = Infinity;
  const MAX_PITCH = Infinity;
  // 이동 (W/S = 정면 -Z 방향 앞·뒤. 시점 회전 영향 X — 사장님 명령)
  const MOVE_SPEED = 24;       // 14 → 24 변화가 더 잘 보이게
  const BOOST_FACTOR = 1.7;
  const MOVE_SMOOTH = 6.0;
  // 카메라 위치 클램프 — 광장 밖으로 너무 멀어지지 않게 박스 한계
  const POS_LIMIT = 60;
  const startPos = camera.position.clone();
  let moveVel = 0;
  const _forward = new THREE.Vector3();

  // keys: w=forward, s=backward, a=yaw-left, d=yaw-right, up=pitch-up, down=pitch-down
  const keys = { w: false, a: false, s: false, d: false, up: false, down: false };
  let shiftHeld = false;
  // 미션 확정 가능 상태 = 모든 입력 잠금 (사장님 요청)
  let locked = false;
  let fireFlag = false;
  let selectedMinutes = 30;
  let firedThisFrameMinutes = null;
  let maxAllowedMinutes = 999;

  // 조준 = 마우스 커서 위치 기반 Raycast (ROBLOX 스타일)
  const aimDir = new THREE.Vector3();
  const aimOrigin = new THREE.Vector3();
  const ndc = { x: 0, y: 0 };
  const raycaster = new THREE.Raycaster();
  const ndcVec = new THREE.Vector2();

  function keyMap(ev) {
    // 한글 IME 상태에서도 작동하도록 e.code(물리 키 위치) 우선 사용
    // e.key는 한글 입력 모드에서 'ㅈ', 'ㄴ' 또는 'Process'로 들어와 매칭 실패함
    const code = ev.code || '';
    if (code === 'KeyW')       return 'w';
    if (code === 'KeyS')       return 's';
    if (code === 'KeyA')       return 'a';
    if (code === 'KeyD')       return 'd';
    if (code === 'ArrowUp')    return 'up';
    if (code === 'ArrowDown')  return 'down';
    if (code === 'ArrowLeft')  return 'a';
    if (code === 'ArrowRight') return 'd';
    // 폴백: e.key (영문 모드 또는 모바일 가상 키보드)
    const k = (ev.key || '').toLowerCase();
    if (k === 'w')           return 'w';
    if (k === 's')           return 's';
    if (k === 'a')           return 'a';
    if (k === 'd')           return 'd';
    if (k === 'arrowup')     return 'up';
    if (k === 'arrowdown')   return 'down';
    if (k === 'arrowleft')   return 'a';
    if (k === 'arrowright')  return 'd';
    return null;
  }

  function onKeyDown(e) {
    console.log('[input] keydown', JSON.stringify(e.key), 'locked=', locked, 'focus=', document.activeElement?.tagName);
    if (locked) {
      console.warn('[input] LOCKED — 모든 입력 무시');
      e.preventDefault();
      return;
    }
    if (window.__inputDebug && (e.key === 'w' || e.key === 's' || e.key === 'W' || e.key === 'S')) {
      console.log('[input] key down:', e.key);
    }
    // 정책(2026-06-09): 스페이스바만 발사
    if (e.key === ' ' || e.code === 'Space') {
      fireFlag = true;
      firedThisFrameMinutes = selectedMinutes;
      e.preventDefault();
      return;
    }
    // 숫자 키 1~9 = 미사일 분 선택 + 즉시 발사 (2026-06-10 사장님 요청)
    //   1=10분 미사일 발사, 9=90분 미사일 발사. 0=5분 발사
    if (/^[0-9]$/.test(e.key)) {
      const n = parseInt(e.key, 10);
      const mins = (n === 0) ? 5 : n * 10;
      if (mins > maxAllowedMinutes) {
        if (window.__missileBlocked) window.__missileBlocked(mins, maxAllowedMinutes);
        e.preventDefault();
        return;
      }
      selectedMinutes = mins;
      fireFlag = true;                    // 즉시 발사 트리거
      firedThisFrameMinutes = mins;
      e.preventDefault();
      return;
    }
    shiftHeld = e.shiftKey;
    const k = keyMap(e);
    if (k) { keys[k] = true; e.preventDefault(); }
  }
  function onKeyUp(e) {
    shiftHeld = e.shiftKey;
    const k = keyMap(e);
    if (k) { keys[k] = false; e.preventDefault(); }
  }
  function onMouseMove(e) {
    if (locked) return;
    const rect = canvas.getBoundingClientRect();
    // NDC -1..+1
    ndc.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    ndc.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
  }

  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('keyup', onKeyUp);
  canvas.addEventListener('mousemove', onMouseMove);

  function update(dt = 1/60) {
    // 잠금 상태 — 입력 무시, 카메라 정지 (사장님 요청)
    if (locked) {
      Object.keys(keys).forEach(k => keys[k] = false);
      moveVel = 0;
      // 조준만 마지막 위치 유지 (사라지면 어색)
      ndcVec.set(0, 0);  // 잠금 상태에서도 십자 중앙 유지
      raycaster.setFromCamera(ndcVec, camera);
      aimOrigin.copy(raycaster.ray.origin);
      aimDir.copy(raycaster.ray.direction);
      return;
    }

    // 키 입력 → target 회전 누적 (A/D=yaw, ↑/↓=pitch). 360° 무제한
    if (keys.a)    target.yaw   += TURN_RATE * dt;
    if (keys.d)    target.yaw   -= TURN_RATE * dt;
    if (keys.up)   target.pitch += TURN_RATE * dt;
    if (keys.down) target.pitch -= TURN_RATE * dt;
    // pitch도 무제한 — 위로 한 바퀴, 아래로 한 바퀴 자유

    // current → target lerp (부드러운 추격, frame-rate-independent)
    const t = 1 - Math.exp(-SMOOTH * dt);
    rot.yaw   += (target.yaw   - rot.yaw)   * t;
    rot.pitch += (target.pitch - rot.pitch) * t;

    // 카메라 회전 적용 (YXZ — yaw 먼저)
    camera.rotation.order = 'YXZ';
    camera.rotation.y = rot.yaw;
    camera.rotation.x = rot.pitch;

    // W/S = 카메라 시점 기준 앞·뒤 (표준 3D FPS 방식, 2026-06-11)
    // yaw 기반 수평 평면 forward 벡터: yaw=0 → -Z, yaw=π → +Z, yaw=π/2 → -X
    // y(수직)는 변하지 않음 — pitch 영향 X (위·아래 봐도 수평 이동만)
    const baseSpeed = shiftHeld ? MOVE_SPEED * BOOST_FACTOR : MOVE_SPEED;
    const targetVel = (keys.w ? baseSpeed : 0) - (keys.s ? baseSpeed : 0);
    const mt = 1 - Math.exp(-MOVE_SMOOTH * dt);
    moveVel += (targetVel - moveVel) * mt;
    if (Math.abs(moveVel) > 0.001) {
      const fx = -Math.sin(rot.yaw);
      const fy = 0;
      const fz = -Math.cos(rot.yaw);
      const step = moveVel * dt;
      camera.position.x += fx * step;
      camera.position.y += fy * step;
      camera.position.z += fz * step;
      camera.position.x = Math.max(startPos.x - POS_LIMIT, Math.min(startPos.x + POS_LIMIT, camera.position.x));
      camera.position.y = Math.max(startPos.y - POS_LIMIT, Math.min(startPos.y + POS_LIMIT, camera.position.y));
      camera.position.z = Math.max(startPos.z - POS_LIMIT, Math.min(startPos.z + POS_LIMIT, camera.position.z));
      if (window.__inputDebug) {
        console.log('[input] move: vel=', moveVel.toFixed(2), 'pos=', camera.position.x.toFixed(2), camera.position.y.toFixed(2), camera.position.z.toFixed(2));
      }
    }

    // 조준 = 화면 정중앙 십자 가늠자 고정 (사장님 요청 2026-06-10)
    // 마우스 위치 무관 — 카메라 forward = 십자 가늠자 방향
    ndcVec.set(0, 0);
    raycaster.setFromCamera(ndcVec, camera);
    aimOrigin.copy(raycaster.ray.origin);
    aimDir.copy(raycaster.ray.direction);
  }

  function consumeFire() {
    if (locked) {
      fireFlag = false; firedThisFrameMinutes = null;
      return { fire: false, minutes: selectedMinutes };
    }
    const f = fireFlag;
    fireFlag = false;
    const m = firedThisFrameMinutes;
    firedThisFrameMinutes = null;
    return { fire: f, minutes: m || selectedMinutes };
  }
  function setLocked(v) { locked = !!v; }
  function getSelectedMinutes() { return selectedMinutes; }
  function setMaxAllowedMinutes(n) {
    maxAllowedMinutes = Math.max(0, Number(n) || 0);
    if (selectedMinutes > maxAllowedMinutes) {
      const fallback = Math.floor(maxAllowedMinutes / 10) * 10;
      selectedMinutes = fallback >= 5 ? fallback : 5;
    }
  }

  function destroy() {
    window.removeEventListener('keydown', onKeyDown);
    window.removeEventListener('keyup', onKeyUp);
    canvas.removeEventListener('mousemove', onMouseMove);
  }

  // 디버그: 현재 카메라 위치 + moveVel 확인용
  function _debug() {
    return {
      keys: { ...keys },
      shiftHeld,
      locked,
      moveVel,
      rot: { ...rot },
      target: { ...target },
      camera: {
        x: camera.position.x.toFixed(3),
        y: camera.position.y.toFixed(3),
        z: camera.position.z.toFixed(3),
      },
      ndc: { ...ndc },
    };
  }

  return {
    ndc, aimDir, aimOrigin,
    update, consumeFire,
    getSelectedMinutes, setMaxAllowedMinutes, setLocked,
    destroy,
    _rot: rot, _keys: keys, _debug,
    _camera: camera,
  };
}
