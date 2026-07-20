// MISSION DOGFIGHT — 콕핏 셸 (M2)
// 6각형 사다리꼴 시야창 PlaneGeometry + 십자선 + 락온 게이지 링
import * as THREE from 'three';
import { CFG } from './config.js';
import { makeCockpitTexture } from './textures.js';

export function createCockpit(scene, camera) {
  const group = new THREE.Group();

  // ── 1. 콕핏 프레임 (대형 plane, 카메라 앞 1m) ──
  const frameTex = makeCockpitTexture();
  const frame = new THREE.Mesh(
    new THREE.PlaneGeometry(2.4, 1.2),
    new THREE.MeshBasicMaterial({
      map: frameTex, transparent: true, depthWrite: false, depthTest: false,
    })
  );
  frame.position.set(0, 0, -1);
  frame.renderOrder = 999;
  group.add(frame);

  // ── 2. 십자선 (4 브래킷 + 다이아) ──
  const matCyan = new THREE.LineBasicMaterial({ color: CFG.cockpit.crosshair, transparent: true, opacity: 0.85, depthTest: false });
  function line(arr) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3));
    const l = new THREE.LineSegments(g, matCyan);
    l.renderOrder = 1000;
    return l;
  }
  const s = 0.035, t = 0.022;
  group.add(line([
    -s, s, 0,   -s - t, s, 0,
    -s, s, 0,   -s, s + t, 0,
    s, s, 0,   s + t, s, 0,
    s, s, 0,   s, s + t, 0,
    -s, -s, 0,  -s - t, -s, 0,
    -s, -s, 0,  -s, -s - t, 0,
    s, -s, 0,   s + t, -s, 0,
    s, -s, 0,   s, -s - t, 0,
  ]));
  // 중앙 다이아
  const dia = 0.012;
  group.add(line([
    -dia, 0, 0,   0, dia, 0,
    0, dia, 0,   dia, 0, 0,
    dia, 0, 0,   0, -dia, 0,
    0, -dia, 0,  -dia, 0, 0,
  ]));

  // ── 3. 락온 게이지 링 (십자선 외곽, 진행 표시) ──
  const lockRing = new THREE.Mesh(
    new THREE.RingGeometry(0.07, 0.085, 64, 1, 0, Math.PI * 2),
    new THREE.MeshBasicMaterial({ color: 0xF4C430, transparent: true, opacity: 0, side: THREE.DoubleSide, depthTest: false })
  );
  lockRing.renderOrder = 1001;
  group.add(lockRing);

  group.position.set(0, 0, -1);
  camera.add(group);
  scene.add(camera);

  return {
    group,
    /**
     * 락온 진행도 0~1
     */
    setLockProgress(p) {
      if (p <= 0) {
        lockRing.material.opacity = 0;
        return;
      }
      lockRing.material.opacity = 0.85;
      // Three.js RingGeometry는 매 프레임 재생성 비용 있음 → ThetaLength 변경 위해 새 지오메트리
      // 비용 절감: 매 5도 단위로만 갱신
      const step = Math.round(p * 24) / 24;
      if (lockRing.userData._lastP !== step) {
        lockRing.geometry.dispose();
        lockRing.geometry = new THREE.RingGeometry(0.07, 0.085, 64, 1, Math.PI / 2, -Math.PI * 2 * step);
        lockRing.userData._lastP = step;
      }
    },
    flashLock() {
      // LOCK ACQUIRED 컷 — 0.18초 화이트 플래시 + 골드 확대
      lockRing.material.color.setHex(0xffffff);
      lockRing.material.opacity = 1;
      setTimeout(() => {
        lockRing.material.color.setHex(0xF4C430);
      }, 180);
    },
  };
}
