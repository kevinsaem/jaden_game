// MISSION DOGFIGHT — Three.js scene (M1)
// 우주 배경 + 별먼지 + 라이트 + 카메라
import * as THREE from 'three';
import { CFG } from './config.js';

export function createScene(canvas) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(CFG.scene.bg);
  scene.fog = new THREE.FogExp2(CFG.scene.fogColor, CFG.scene.fogDensity);

  const camera = new THREE.PerspectiveCamera(
    CFG.scene.fovDeg,
    canvas.clientWidth / canvas.clientHeight || 1,
    CFG.scene.near, CFG.scene.far
  );
  camera.position.set(...CFG.camera.pos);
  camera.lookAt(...CFG.camera.look);

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(devicePixelRatio, CFG.scene.pixelRatioCap));
  renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;

  // ── 라이트 (멀리 적기도 보이게 강화, 2026-06-10 v2) ──
  // 앰비언트 0.55→0.95 (전체 밝기 상승)
  scene.add(new THREE.AmbientLight(0xffffff, 0.95));
  // 헤미스피어 0.6→0.9 (양 방향 부드러운 채광)
  scene.add(new THREE.HemisphereLight(0xb8d4ff, 0x202830, 0.9));
  // 키 라이트 — 정상적인 흰색
  const key = new THREE.DirectionalLight(0xffffff, 1.6);
  key.position.set(2, 4, 3);
  scene.add(key);
  // 정면 필 라이트 — 멀리 있는 적기 정면 비춤 (신규)
  const fill = new THREE.DirectionalLight(0xffffff, 0.6);
  fill.position.set(0, 0, 5);  // 카메라 뒤에서 정면 방향
  scene.add(fill);
  // 시안 림 — 함정 색에 간섭 X
  const rim = new THREE.DirectionalLight(0x3FD7C9, 0.35);
  rim.position.set(-3, 2, -2);
  scene.add(rim);

  // ── 별먼지 (느린 파티클) ──
  const starsGeom = new THREE.BufferGeometry();
  const starsPos = [];
  for (let i = 0; i < CFG.scene.starCount; i++) {
    const r = 30 + Math.random() * 100;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    starsPos.push(
      r * Math.sin(phi) * Math.cos(theta),
      r * Math.sin(phi) * Math.sin(theta),
      -Math.abs(r * Math.cos(phi)) - 5,  // 앞쪽으로 펼침
    );
  }
  starsGeom.setAttribute('position', new THREE.Float32BufferAttribute(starsPos, 3));
  const stars = new THREE.Points(
    starsGeom,
    new THREE.PointsMaterial({ color: 0xffffff, size: 0.35, transparent: true, opacity: 0.5 })
  );
  scene.add(stars);

  // ── 행성 2개 + 토성 같은 링 1개 (2026-06-10, 우주 공간 깊이감) ──
  // 1) 갈색 사막 행성 (좌상단 멀리)
  const planet1 = new THREE.Mesh(
    new THREE.SphereGeometry(10, 48, 48),
    new THREE.MeshStandardMaterial({
      color: 0x8a6a45, roughness: 0.95, metalness: 0.0,
    })
  );
  planet1.position.set(-55, 22, -110);
  scene.add(planet1);

  // 2) 파란 행성 (우측 멀리) + 링
  const planet2 = new THREE.Mesh(
    new THREE.SphereGeometry(14, 64, 64),
    new THREE.MeshStandardMaterial({
      color: 0x3a5878, roughness: 0.7, metalness: 0.05,
    })
  );
  planet2.position.set(70, -12, -130);
  scene.add(planet2);
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(16, 22, 96),
    new THREE.MeshBasicMaterial({
      color: 0xa89060, side: THREE.DoubleSide,
      transparent: true, opacity: 0.45,
    })
  );
  ring.position.copy(planet2.position);
  ring.rotation.x = -Math.PI / 3;
  scene.add(ring);

  // 3) 보조 작은 행성 (먼쪽, 분위기)
  const planet3 = new THREE.Mesh(
    new THREE.SphereGeometry(5, 32, 32),
    new THREE.MeshStandardMaterial({ color: 0x6e5570, roughness: 0.85 })
  );
  planet3.position.set(15, 32, -150);
  scene.add(planet3);

  // ── 운석 (asteroids, 35개 — 다각형으로 거친 표면 효과) ──
  const asteroids = [];
  for (let i = 0; i < 35; i++) {
    const r = 0.25 + Math.random() * 1.3;
    const geom = new THREE.DodecahedronGeometry(r, 0);  // 12면체 — 우주 운석 느낌
    // 정점 살짝 뒤틀어 비정형 모양 (선택적 — performance 영향 X, 35개라서 가능)
    const pos = geom.attributes.position;
    for (let j = 0; j < pos.count; j++) {
      const f = 1 + (Math.random() - 0.5) * 0.30;
      pos.setX(j, pos.getX(j) * f);
      pos.setY(j, pos.getY(j) * f);
      pos.setZ(j, pos.getZ(j) * f);
    }
    geom.computeVertexNormals();
    const a = new THREE.Mesh(
      geom,
      new THREE.MeshStandardMaterial({
        color: 0x55483a + Math.floor(Math.random() * 0x202020),
        roughness: 0.95, metalness: 0.05,
        flatShading: true,
      })
    );
    // 위치 — FIELD 외곽에 배치 (게임 카메라에 보이게)
    const side = Math.random() < 0.5 ? -1 : 1;
    a.position.set(
      side * (28 + Math.random() * 25),
      (Math.random() - 0.5) * 28,
      -10 - Math.random() * 60,
    );
    a.rotation.set(
      Math.random() * Math.PI,
      Math.random() * Math.PI,
      Math.random() * Math.PI,
    );
    // 천천히 회전하도록 회전축·속도
    a.userData.spinAxis = new THREE.Vector3(
      Math.random() - 0.5,
      Math.random() - 0.5,
      Math.random() - 0.5,
    ).normalize();
    a.userData.spinSpeed = 0.04 + Math.random() * 0.12;
    scene.add(a);
    asteroids.push(a);
  }
  // 행성도 천천히 자전 (planet1, planet3 만 — planet2는 링 때문에 고정)
  asteroids.push(planet1);
  planet1.userData.spinAxis = new THREE.Vector3(0, 1, 0).normalize();
  planet1.userData.spinSpeed = 0.015;
  asteroids.push(planet3);
  planet3.userData.spinAxis = new THREE.Vector3(0.2, 1, 0.1).normalize();
  planet3.userData.spinSpeed = 0.025;

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (w === 0 || h === 0) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);

  // 운석·행성 천천히 자전 (animate 루프에서 호출)
  function updateAstronomy(dtSec) {
    for (const a of asteroids) {
      const axis = a.userData.spinAxis;
      const speed = a.userData.spinSpeed;
      if (axis && speed) a.rotateOnAxis(axis, speed * dtSec);
    }
  }

  return { scene, camera, renderer, stars, asteroids, updateAstronomy, resize };
}
