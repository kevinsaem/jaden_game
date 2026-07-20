// MISSION DOGFIGHT — 적기 풀 (E1: 종별 행동·체력·엔진 트레일)
import * as THREE from 'three';
import { CFG } from './config.js';
import { makeCardTexture, makeEnemyArmorTexture } from './textures.js';
import { getModelInstance } from './models.js';

const CAT_COLOR = {
  'c-code':     0x3FD7C9,
  'c-build':    0xF4C430,
  'c-creat':    0xB19BFF,
  'c-train':    0x5FE08A,
  'c-mentor':   0xFF7DA0,
  'c-team':     0x5AA8FF,
  'c-textbook': 0x6366f1,
  'c-plaza':    0xFF9E3D,
  'default':    0xC8D0E0,
};
const ADVANCED_BOOK_COLOR = 0xE91E63;  // 자홍 (advanced 교재 변질)

function colorFor(cat) { return CAT_COLOR[cat] || CAT_COLOR.default; }
/** 카드 단위 색 — advanced 교재는 자홍, 그 외는 카테고리 색 */
export function colorForCat(catOrCard) {
  if (typeof catOrCard === 'string') return colorFor(catOrCard);
  if (catOrCard && typeof catOrCard === 'object') {
    if (catOrCard.cat === 'c-textbook' && catOrCard.level === 'advanced') {
      return ADVANCED_BOOK_COLOR;
    }
    return colorFor(catOrCard.cat);
  }
  return CAT_COLOR.default;
}

// 카테고리별 base speed 보정 (1.0 = 기본)
const SPEED_MULT = {
  'c-code':     1.0,
  'c-build':    0.65,  // 육중·느림
  'c-creat':    0.95,
  'c-train':    1.45,  // 빠름
  'c-mentor':   0.85,  // (멈춤·재가속 패턴이 위에서 추가 감속)
  'c-team':     1.0,
  'c-textbook': 0.9,   // basic/advanced에 따라 spawn 시 또 보정
  'c-plaza':    0.85,  // 측면 진입, 큰 곡선
};

// === field 모드 ===
// 적기가 카메라 쪽으로 다가오지 않고, 정해진 spawn 위치 주변에서 표류·호버
let _fieldMode = false;
let _fxTextures = null;   // Kenney 화염 텍스처 참조 (createEffectSystem.TEX)
let _fsMode = false;      // FUTURE STACK 모드 — 카드 라벨 숨김 + 적기 정면 회전 강제
export function setFxTextures(tex) { _fxTextures = tex; }
export function setFieldMode(v) { _fieldMode = !!v; }
export function isFieldMode() { return _fieldMode; }
export function setFsMode(v) { _fsMode = !!v; }
export function isFsMode() { return _fsMode; }

// 카테고리별 행동 함수 — 매 프레임 호출. base z 전진은 updateEnemies가 따로 적용
const BEHAVIORS = {
  // SCOUT-CODE: 가까워지면 좌우 페이크
  'c-code': (e, dt, elapsed) => {
    const distToCam = -e.position.z;
    if (distToCam < 14) {
      const t = (14 - distToCam) / 14;
      e.position.x += Math.sin(elapsed * 9 + e.userData.seed) * 0.06 * t;
    }
  },
  // FORGE-BUILD: 직진만 (회피 X)
  'c-build': (e, dt, elapsed) => {},
  // MUSE-CREAT: 부드러운 사인파
  'c-creat': (e, dt, elapsed) => {
    e.position.x += Math.sin(elapsed * 1.6 + e.userData.seed) * 0.028;
    e.position.y += Math.cos(elapsed * 1.3 + e.userData.seed) * 0.018;
  },
  // DRILL-TRAIN: 직진 (속도 보정으로 표현)
  'c-train': (e, dt, elapsed) => {},
  // GUIDE-MENTOR: 멈춤·재가속 (속도 펄스)
  'c-mentor': (e, dt, elapsed) => {
    const pulse = (Math.sin(elapsed * 2.4 + e.userData.seed) + 1) * 0.5; // 0~1
    // base z 전진 위에 추가로 ±50% 변동
    e.position.z += e.userData.speed * (pulse - 0.5) * 1.0 * dt;
  },
  // WING-TEAM: 미세 동기 펄스 (편대 자체는 E2)
  'c-team': (e, dt, elapsed) => {
    e.position.y += Math.sin(elapsed * 3.5) * 0.012;
  },
  // CODEX-BOOK: 직진 (level에 따라 spawn 시 speed 보정)
  'c-textbook': (e, dt, elapsed) => {},
  // STAR-PLAZA: 측면에서 크게 곡선 진입
  'c-plaza': (e, dt, elapsed) => {
    e.position.x += Math.sin(elapsed * 0.7 + e.userData.seed) * 0.05;
    e.position.y += Math.cos(elapsed * 0.6 + e.userData.seed) * 0.028;
  },
};

// === FIELD 모드 — 드리프트/호버 ===
// 카메라 쪽으로 다가오지 않음. 안정 위치(anchor) 주변에서 표류
const FIELD_BEHAVIORS = {
  'c-code': (e, dt, elapsed) => {
    // 좌우 슬라이드 + 미세 yaw
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 1.0 + e.userData.seed) * 1.2;
    e.position.y = e.userData.anchorY + Math.cos(elapsed * 0.8 + e.userData.seed) * 0.3;
  },
  'c-build': (e, dt, elapsed) => {
    // 거의 호버, 미세 z 진동
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 0.5 + e.userData.seed) * 0.18;
    e.position.y = e.userData.anchorY + Math.cos(elapsed * 0.4 + e.userData.seed) * 0.15;
    e.position.z = e.userData.anchorZ + Math.sin(elapsed * 0.6 + e.userData.seed) * 0.4;
  },
  'c-creat': (e, dt, elapsed) => {
    // 3D 사인 곡선
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 0.9 + e.userData.seed) * 1.6;
    e.position.y = e.userData.anchorY + Math.cos(elapsed * 0.7 + e.userData.seed) * 0.9;
    e.position.z = e.userData.anchorZ + Math.sin(elapsed * 0.5 + e.userData.seed) * 0.6;
  },
  'c-train': (e, dt, elapsed) => {
    // 빠른 짧은 지그재그
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 2.2 + e.userData.seed) * 0.7;
    e.position.y = e.userData.anchorY + Math.cos(elapsed * 1.8 + e.userData.seed) * 0.4;
  },
  'c-mentor': (e, dt, elapsed) => {
    // 천천히 z 앞뒤 + 호흡
    const z = (Math.sin(elapsed * 0.45 + e.userData.seed) + 1) * 0.5;
    e.position.z = e.userData.anchorZ + z * 3 - 1.5;
    e.position.x = e.userData.anchorX + Math.cos(elapsed * 0.55 + e.userData.seed) * 0.3;
  },
  'c-team': (e, dt, elapsed) => {
    // 편대 V자 위·아래 동기
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 0.6 + e.userData.seed) * 0.7;
    e.position.y = e.userData.anchorY + Math.sin(elapsed * 1.4) * 0.35;
  },
  'c-textbook': (e, dt, elapsed) => {
    // 정지 + 미세 회전 (모델 자체)
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 0.35 + e.userData.seed) * 0.25;
    e.position.y = e.userData.anchorY + Math.cos(elapsed * 0.3 + e.userData.seed) * 0.18;
    if (e.userData.modelRoot) e.userData.modelRoot.rotation.y += dt * 0.3;
  },
  'c-plaza': (e, dt, elapsed) => {
    // 크고 느린 원궤도 (8자 풍)
    e.position.x = e.userData.anchorX + Math.sin(elapsed * 0.4 + e.userData.seed) * 2.4;
    e.position.y = e.userData.anchorY + Math.cos(elapsed * 0.3 + e.userData.seed) * 1.3;
    e.position.z = e.userData.anchorZ + Math.sin(elapsed * 0.5 + e.userData.seed) * 0.8;
  },
};

export function createEnemyPool(scene) {
  const pool = [];
  for (let i = 0; i < CFG.enemy.poolSize; i++) {
    const group = new THREE.Group();

    // 카드 라벨 빌보드 (P.1: 2.0×1.0 — 모델 위 더 크고 가독성)
    const card = new THREE.Mesh(
      new THREE.PlaneGeometry(2.0, 1.0),
      new THREE.MeshBasicMaterial({ transparent: true, side: THREE.DoubleSide, depthTest: true })
    );
    card.position.set(0, 1.7, 0);
    group.add(card);

    // 락온 ring (모델 1.4x 따라 커짐)
    const lockRing = new THREE.Mesh(
      new THREE.RingGeometry(1.2, 1.32, 32),
      new THREE.MeshBasicMaterial({ color: 0xF4C430, transparent: true, opacity: 0, side: THREE.DoubleSide })
    );
    group.add(lockRing);

    group.visible = false;
    group.userData = {
      active: false, card: null, baseSpeed: 0, speed: 0, seed: 0,
      modelRoot: null, cardPlane: card, lockRing,
      hp: 1, hpMax: 1,
      flashUntil: 0,             // 화이트 플래시 종료 시각 (ms)
      kbUntil: 0,                // knockback 종료 시각
      _materialBackup: null,     // emissive 색 복원용
      _lastTrailAt: 0,
      cocoon: null,              // c-mentor 보호막 (펄스용)
      wingmen: [],               // c-team 윙맨 (편대용, 펄스 동기)
      baseEmissive: 0,           // 2026-06-10: 형광 발광 제거 — Quaternius 원본 PBR 그대로
      // 죽음 모션
      dying: false,
      dyingStartAt: 0,
      dyingDuration: 480,
      dyingSpinV: null,
      dyingFallV: null,
      _lastSparkAt: 0,
    };
    scene.add(group);
    pool.push(group);
  }
  return pool;
}

function applyEmissive(modelRoot, colorHex, intensity = 0.6) {
  // 2026-06-10: intensity가 0이거나 음수면 emissive를 검정으로 — 형광 발광 완전 제거
  if (!intensity || intensity <= 0) {
    modelRoot.traverse((obj) => {
      if (obj.isMesh && obj.material && 'emissive' in obj.material) {
        obj.material.emissive.setHex(0x000000);
        obj.material.emissiveIntensity = 0;
      }
    });
    return;
  }
  modelRoot.traverse((obj) => {
    if (obj.isMesh && obj.material && 'emissive' in obj.material) {
      obj.material.emissive.setHex(colorHex);
      obj.material.emissiveIntensity = intensity;
    }
  });
}

/** 동체 emissive intensity만 갱신 (펄스용, 색은 안 건드림) */
function setEmissiveIntensity(modelRoot, intensity) {
  modelRoot.traverse((obj) => {
    if (obj.isMesh && obj.material && 'emissiveIntensity' in obj.material) {
      obj.material.emissiveIntensity = intensity;
    }
  });
}

export function spawnEnemy(pool, card) {
  const free = pool.find((e) => !e.userData.active);
  if (!free) return null;
  const d = free.userData;

  // 위치 결정
  let x, y, z;
  if (_fieldMode) {
    // 2026-06-10: 트레드밀 게임 방식 — 멀리 정면 또는 측면에서 시작, 카메라(0,0,0)쪽으로 다가옴
    const r = Math.random();
    if (r < 0.65) {
      // 정면 — 더 넓게 펼쳐 (14 → 28, 7 → 14)
      x = (Math.random() - 0.5) * 28;
      y = (Math.random() - 0.5) * 14;
      z = -90 - Math.random() * 40;
    } else {
      // 좌우 측면 — 더 멀리·더 넓게
      x = (Math.random() < 0.5 ? -1 : 1) * (22 + Math.random() * 18);
      y = (Math.random() - 0.5) * 14;
      z = -60 - Math.random() * 35;
    }
  } else if (card.cat === 'c-plaza') {
    // wave 모드 측면 진입
    x = (Math.random() < 0.5 ? -1 : 1) * (CFG.enemy.spawnAreaXZ / 2 + 4);
    y = (Math.random() - 0.5) * 5;
    z = -CFG.enemy.spawnDistance;
  } else {
    const halfX = CFG.enemy.spawnAreaXZ / 2;
    x = (Math.random() - 0.5) * halfX * 2;
    const [yMin, yMax] = CFG.enemy.spawnHeightRange;
    y = yMin + Math.random() * (yMax - yMin);
    z = -CFG.enemy.spawnDistance;
  }
  free.position.set(x, y, z);
  free.rotation.set(0, 0, 0);

  // 모델 교체
  if (d.modelRoot) { free.remove(d.modelRoot); d.modelRoot = null; }
  d.cocoon = null;
  d.wingmen = [];
  const emissiveColor = colorForCat(card);   // advanced 교재 = 자홍, 그 외 카테고리 색
  const model = getModelInstance(card.cat);
  if (model) {
    model.rotation.y = Math.PI;
    // CODEX-BOOK advanced 변질: 크기 1.35x
    if (card.cat === 'c-textbook' && card.level === 'advanced') {
      model.scale.multiplyScalar(1.35);
    }
    // 2026-06-10 v8: Quaternius 원본 머터리얼 100% 그대로 사용
    // (이전 v7의 강제 그레이 컬러 제거 — 실제 원인은 applyEmissive였음)
    model.traverse((obj) => {
      if (obj.isMesh && obj.material) {
        const mat = obj.material;
        if ('emissive' in mat) mat.emissive.setHex(0x000000);
        if ('emissiveIntensity' in mat) mat.emissiveIntensity = 0;
        if ('emissiveMap' in mat) mat.emissiveMap = null;
        mat.needsUpdate = true;
      }
    });
    // P.3: 엔진 글로우 — 후방 2점
    const eng1 = new THREE.Mesh(
      new THREE.SphereGeometry(0.13, 8, 8),
      new THREE.MeshBasicMaterial({ color: 0xFF7733, transparent: true, opacity: 0.95 })
    );
    eng1.position.set(-0.35, -0.05, 0.7);
    model.add(eng1);
    const eng2 = eng1.clone();
    eng2.material = eng1.material.clone();
    eng2.position.set(0.35, -0.05, 0.7);
    model.add(eng2);
    // P.3: 안테나 — 위쪽 얇은 cylinder
    const ant = new THREE.Mesh(
      new THREE.CylinderGeometry(0.012, 0.012, 0.4, 6),
      new THREE.MeshStandardMaterial({ color: 0x1a2230, emissive: 0xC8D0E0, emissiveIntensity: 0.5 })
    );
    ant.position.set(0, 0.45, 0.05);
    model.add(ant);
    // 안테나 끝 작은 발광 점
    const antTip = new THREE.Mesh(
      new THREE.SphereGeometry(0.04, 6, 6),
      new THREE.MeshBasicMaterial({ color: emissiveColor })
    );
    antTip.position.set(0, 0.68, 0.05);
    model.add(antTip);
    free.add(model);
    d.modelRoot = model;
    if (card.cat === 'c-textbook' && card.level === 'advanced') {
      applyEmissive(model, 0xff44ff, 0.15);
    }

    // 2026-06-10: 엔진 배출구 화염 — Kenney 화염 텍스처 스프라이트
    // 내부 핵(light) + 외곽 화염(fire/flame) 2겹, 둘 다 카메라 향함
    if (_fxTextures) {
      // 1) 코어 — 밝은 light 텍스처 (뜨거운 중심)
      const core = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: _fxTextures.light,
          color: 0xfff0a0,
          transparent: true, opacity: 0.95,
          blending: THREE.AdditiveBlending, depthWrite: false,
        })
      );
      core.position.set(0, 0, -0.55);
      core.scale.set(0.6, 0.6, 1);
      core.renderOrder = 5;
      free.add(core);

      // 2) 외곽 화염 — fire 텍스처 (뒤로 길게)
      const flame = new THREE.Sprite(
        new THREE.SpriteMaterial({
          map: _fxTextures.fire,
          color: 0xff8844,
          transparent: true, opacity: 0.80,
          blending: THREE.AdditiveBlending, depthWrite: false,
        })
      );
      flame.position.set(0, 0, -0.95);
      flame.scale.set(0.9, 1.2, 1);
      flame.renderOrder = 4;
      free.add(flame);

      d.engineCore = core;
      d.engineFlame = flame;
    }
  } else {
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(1.2, 0.4, 1.6),
      new THREE.MeshStandardMaterial({
        color: 0x141a26, emissive: 0x000000,
        emissiveIntensity: 0, metalness: 0.5, roughness: 0.5,
      })
    );
    free.add(box);
    d.modelRoot = box;
  }

  // === E2 종별 추가 비주얼 ===
  // GUIDE-MENTOR 보호막 코쿤 — 반투명 흰 sphere, 펄스 적용 (updateEnemies에서)
  if (card.cat === 'c-mentor' && d.modelRoot) {
    const cocoon = new THREE.Mesh(
      new THREE.SphereGeometry(1.05, 18, 14),
      new THREE.MeshBasicMaterial({
        color: 0xFFE4F0, transparent: true, opacity: 0.18,
        depthWrite: false, side: THREE.BackSide,
      })
    );
    d.modelRoot.add(cocoon);
    d.cocoon = cocoon;
  }
  // WING-TEAM 편대 — 좌우 윙맨 2대 (시각 데코레이션, 같은 모델 축소)
  if (card.cat === 'c-team' && d.modelRoot) {
    const offsets = [
      { x: -1.55, y: -0.25, z: 0.55 },
      { x:  1.55, y: -0.25, z: 0.55 },
    ];
    for (const o of offsets) {
      const wm = getModelInstance(card.cat);
      if (wm) {
        wm.rotation.y = Math.PI;
        wm.position.set(o.x, o.y, o.z);
        wm.scale.multiplyScalar(0.75);
        applyEmissive(wm, emissiveColor, 0.55);
        d.modelRoot.add(wm);
        d.wingmen.push(wm);
      }
    }
  }

  d.cardPlane.material.map = makeCardTexture(card);
  d.cardPlane.material.needsUpdate = true;
  d.cardPlane.material.opacity = 0;   // E3: 거리 따라 페이드 인
  d.cardPlane.visible = !_fsMode;     // FUTURE STACK 모드: 미션 이름 라벨 숨김
  d.cardPlane.scale.set(0.7, 0.7, 0.7);
  d.lockRing.material.opacity = 0;
  // 죽음 상태 리셋
  d.dying = false;
  d.dyingSpinV = null;
  d.dyingFallV = null;
  d._lastSparkAt = 0;
  // emissive 펄스 중심값
  d.baseEmissive = (card.cat === 'c-textbook' && card.level === 'advanced') ? 0.15 : 0;

  // base speed: 카테고리 보정 + level(교재) 보정 + 난수
  let mult = SPEED_MULT[card.cat] || 1.0;
  if (card.cat === 'c-textbook' && card.level === 'advanced') mult *= 0.7;     // advanced 느림
  if (card.cat === 'c-textbook' && card.level === 'basic')    mult *= 1.15;    // basic 빠름
  d.baseSpeed = CFG.enemy.baseSpeed * mult * (1 + (Math.random() - 0.5) * CFG.enemy.speedJitter);
  d.speed = d.baseSpeed;
  d.seed = Math.random() * Math.PI * 2;
  // 2026-06-10 v2: 트레드밀 — 카메라(0,0,0) 쪽으로 다가옴
  // 약간의 흩어짐 + 5~9 units/sec 정도 (느리지 않게)
  {
    const dx = -free.position.x + (Math.random() - 0.5) * 5;
    const dy = -free.position.y + (Math.random() - 0.5) * 4;
    const dz = -free.position.z;
    const len = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1;
    const sp = 2.0 + Math.random() * 1.8;  // 5~9 → 2~3.8 (느리게)
    d.driftV = new THREE.Vector3(
      (dx / len) * sp,
      (dy / len) * sp,
      (dz / len) * sp,
    );
  }

  // HP = 난이도 (1/2/3)
  d.hpMax = Math.max(1, Math.min(3, Math.floor(card.difficulty || 1)));
  d.hp = d.hpMax;
  d.flashUntil = 0;
  d.kbUntil = 0;

  d.active = true;
  d.card = card;
  d._lastTrailAt = 0;
  // FIELD 모드 anchor 저장 (drift 중심)
  d.anchorX = x;
  d.anchorY = y;
  d.anchorZ = z;
  free.visible = true;
  return free;
}

const _camPos = new THREE.Vector3();
const _tmpV = new THREE.Vector3();
const _startTs = performance.now();

export function updateEnemies(pool, dtSec, camera, fx, onMissed, onKilled) {
  if (camera) camera.getWorldPosition(_camPos);
  const now = performance.now();
  const elapsed = (now - _startTs) / 1000;

  for (const e of pool) {
    if (!e.userData.active) continue;
    const d = e.userData;

    // === 0) 죽음 모션 (다단계 폭발·낙하·연기, 2026-06-10 강화) ===
    if (d.dying) {
      const t = (now - d.dyingStartAt) / d.dyingDuration;
      if (t >= 1) {
        // 최종 거대 폭발 + 콜백
        if (fx && fx.explode) {
          // 큰 폭발 한 번 + 그 주변 2~3개 작은 보조 폭발
          fx.explode(e.position.clone(), 0xFF7733);
          for (let k = 0; k < 3; k++) {
            const offset = new THREE.Vector3(
              (Math.random() - 0.5) * 1.5,
              (Math.random() - 0.5) * 1.5,
              (Math.random() - 0.5) * 1.5,
            );
            setTimeout(() => {
              if (fx && fx.explode) fx.explode(e.position.clone().add(offset), 0xFFCC44);
            }, 60 + k * 80);
          }
        }
        // 연속 폭발음 (boom 후 약간 늦게 추가)
        if (window.kgSfx) {
          setTimeout(() => window.kgSfx('boom'), 180);
        }
        if (onKilled) onKilled(d.card);
        deactivateEnemy(e);
        continue;
      }
      // spin (격렬하게) + fall
      e.rotation.x += d.dyingSpinV.x * dtSec;
      e.rotation.y += d.dyingSpinV.y * dtSec;
      e.rotation.z += d.dyingSpinV.z * dtSec;
      e.position.addScaledVector(d.dyingFallV, dtSec);
      d.dyingFallV.y -= 5.5 * dtSec;   // 중력 강화 (4.5 → 5.5)
      // 폭죽 sparks + 검은 연기 (다층, 사장님 요청 — 리얼한 폭발 연출)
      if (fx && fx.emitTrail && now - d._lastSparkAt >= 22) {
        // 불꽃 (주황·노랑·흰)
        const fireColor = (Math.random() < 0.35) ? 0xFF5522 : (Math.random() < 0.7 ? 0xFFCC44 : 0xFFFFFF);
        fx.emitTrail(e.position.clone(), fireColor, 1.0 + Math.random() * 0.8);
        // 검은 연기 (회색 짙음)
        if (Math.random() < 0.7) {
          const smokeColor = 0x444444 + Math.floor(Math.random() * 0x202020);
          const offset = new THREE.Vector3(
            (Math.random() - 0.5) * 0.6,
            0.3 + Math.random() * 0.4,
            (Math.random() - 0.5) * 0.6,
          );
          fx.emitTrail(e.position.clone().add(offset), smokeColor, 1.4 + Math.random() * 0.6);
        }
        d._lastSparkAt = now;
      }
      // 중간 보조 폭발음 (낙하 도중 한 번)
      if (!d._midCrashSfx && t > 0.45) {
        if (window.kgSfx) window.kgSfx('hit');
        d._midCrashSfx = true;
      }
      // 카메라 빌보드
      if (camera) d.cardPlane.lookAt(_camPos);
      continue;
    }

    // 1) 트레드밀 — FIELD 모드는 적기가 카메라(0,0,0)쪽으로 다가옴 (2026-06-10 v2)
    // 주인공 우주선은 정지(시점 회전만), 적기가 멀리서 점처럼 나타나 가까이 다가옴.
    if (_fieldMode) {
      if (now < d.kbUntil) {
        // 격추 직전 미사일 충격 — 잠시 뒤로 밀림
        e.position.z -= d.speed * 0.4 * dtSec;
      } else if (d.driftV) {
        e.position.addScaledVector(d.driftV, dtSec);
        // 적기가 카메라(z=0) 통과·옆 비껴 사라짐 → 다시 멀리서 등장
        const passedPlayer = (
          e.position.z > 5 ||
          Math.abs(e.position.x) > 42 ||
          Math.abs(e.position.y) > 24
        );
        if (passedPlayer) {
          // 멀리 다시 등장 — 더 넓게 펼쳐
          if (Math.random() < 0.65) {
            e.position.set(
              (Math.random() - 0.5) * 28,
              (Math.random() - 0.5) * 14,
              -90 - Math.random() * 40,
            );
          } else {
            e.position.set(
              (Math.random() < 0.5 ? -1 : 1) * (22 + Math.random() * 18),
              (Math.random() - 0.5) * 14,
              -60 - Math.random() * 35,
            );
          }
          // 새 방향 — 카메라쪽, 천천히
          const dx = -e.position.x + (Math.random() - 0.5) * 5;
          const dy = -e.position.y + (Math.random() - 0.5) * 4;
          const dz = -e.position.z;
          const len = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1;
          const sp = 2.0 + Math.random() * 1.8;
          d.driftV.set(
            (dx / len) * sp,
            (dy / len) * sp,
            (dz / len) * sp,
          );
        }
        // 함정이 진행 방향(드리프트V) 바라보도록 회전 — 카메라 쪽으로 정면
        const vx = d.driftV.x, vy = d.driftV.y, vz = d.driftV.z;
        const horizLen = Math.sqrt(vx * vx + vz * vz);
        if (horizLen > 0.01) {
          e.rotation.y = Math.atan2(vx, vz);
          e.rotation.x = -Math.atan2(vy, horizLen) * 0.7;
        }
      }
    } else {
      if (now < d.kbUntil) {
        e.position.z -= d.speed * 0.6 * dtSec;
      } else {
        e.position.z += d.speed * dtSec;
      }
    }

    // 2) 종별 행동 — FIELD vs WAVE
    const beh = _fieldMode
      ? (FIELD_BEHAVIORS[d.card?.cat] || FIELD_BEHAVIORS['c-build'])
      : BEHAVIORS[d.card?.cat];
    if (beh) beh(e, dtSec, elapsed);

    // 3) 모델 자체 살짝 흔들기 — FS 모드는 lookAt이 회전 전체를 잡으므로 wobble 생략
    if (d.modelRoot && !_fsMode) {
      d.modelRoot.rotation.z = Math.sin(elapsed * 2 + e.position.x) * 0.08;
    }

    // 3-z) 엔진 화염 깜빡임 — Sprite 텍스처 회전 + 크기 펄럭
    if (d.engineCore) {
      const sCore = 0.55 + Math.sin(elapsed * 18 + d.seed) * 0.08 + Math.random() * 0.08;
      d.engineCore.scale.set(sCore, sCore, 1);
      d.engineCore.material.opacity = 0.85 + Math.random() * 0.13;
      d.engineCore.material.rotation += dtSec * 1.5;
    }
    if (d.engineFlame) {
      const sx = 0.85 + Math.random() * 0.18;
      const sy = 1.0 + Math.sin(elapsed * 14 + d.seed * 1.3) * 0.30 + Math.random() * 0.18;
      d.engineFlame.scale.set(sx, sy, 1);
      d.engineFlame.material.opacity = 0.55 + Math.random() * 0.30;
      d.engineFlame.material.rotation += dtSec * 0.8;
    }

    // 3-a) GUIDE-MENTOR 보호막 코쿤 펄스
    if (d.cocoon) {
      const k = 1 + Math.sin(elapsed * 2.4 + d.seed) * 0.07;
      d.cocoon.scale.set(k, k, k);
      d.cocoon.material.opacity = 0.13 + Math.sin(elapsed * 3 + d.seed) * 0.06;
    }
    // 3-b) WING-TEAM 윙맨 — 좌우 위아래 동기 펄스 (V자 흔들림)
    if (d.wingmen.length && d.card?.cat === 'c-team') {
      const p = Math.sin(elapsed * 3.5 + d.seed) * 0.08;
      d.wingmen[0].position.y = -0.25 + p;
      if (d.wingmen[1]) d.wingmen[1].position.y = -0.25 - p;
    }

    // 4) 카드 라벨 빌보드 — FUTURE STACK 모드는 라벨 자체를 안 씀
    if (!_fsMode) {
      if (camera) d.cardPlane.lookAt(_camPos);
      const dist = -e.position.z;
      let alpha;
      if (_fieldMode) {
        alpha = 1;   // FIELD 모드 — 항상 보임 (학생이 비교·선택)
      } else if (dist > 32) alpha = 0;
      else if (dist > 12) alpha = (32 - dist) / 20;
      else alpha = 1;
      d.cardPlane.material.opacity = alpha;
      const sc = 0.7 + (1 - Math.min(1, Math.max(0, (dist - 4) / 24))) * 0.55;
      d.cardPlane.scale.set(sc, sc, sc);
    }

    // 4-fs) FUTURE STACK — 적기가 카메라(=플레이어)를 직접 향하도록 정면 회전 강제
    // wave 모드에서는 enemy group(e)는 회전 X, modelRoot에 Math.PI 만 적용돼 있음.
    // 모델마다 forward 축이 달라 "방향성 모호"하므로 매 프레임 lookAt 으로 정면 강제.
    if (_fsMode && camera && d.modelRoot) {
      d.modelRoot.lookAt(_camPos);
      // Quaternius 함정은 보통 +Z가 nose 방향 → lookAt(camera)은 -Z 방향을 카메라로 향하게 함
      // 그래서 nose가 카메라 반대 방향을 보게 되므로 Y축 180° 보정
      d.modelRoot.rotateY(Math.PI);
    }

    // 5) 화이트 플래시 끝나면 복원
    if (d.flashUntil > 0 && now >= d.flashUntil) {
      if (d.modelRoot) {
        applyEmissive(d.modelRoot, colorForCat(d.card), d.baseEmissive);
      }
      d.flashUntil = 0;
    }
    // 5-a) 코어 emissive 펄스 — baseEmissive 가 0이면 펄스 비활성화 (사장님 요청: 발광 제거)
    if (d.modelRoot && d.flashUntil === 0 && d.baseEmissive > 0) {
      const intensity = d.baseEmissive + Math.sin(elapsed * 2.6 + d.seed) * 0.18;
      setEmissiveIntensity(d.modelRoot, intensity);
    }

    // 6) 엔진 불꽃 트레일 — 진행 방향 반대쪽(꼬리)에서 분출, 주황·노랑·흰 불꽃색 (2026-06-10 강화)
    if (fx && fx.emitTrail) {
      // FIELD 모드는 더 자주 분출 (이동·불꽃 효과 강조)
      const emitInterval = _fieldMode ? Math.max(28, fx.TRAIL_EMIT_MS * 0.5) : fx.TRAIL_EMIT_MS;
      if (now - d._lastTrailAt >= emitInterval) {
        // 진행 방향 (FIELD = driftV 반대, WAVE = +Z 방향)
        if (_fieldMode && d.driftV) {
          const dx = d.driftV.x, dy = d.driftV.y, dz = d.driftV.z;
          const len = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1;
          // 함정 뒤쪽 1.0~1.2 units (진행 방향 반대로)
          const back = 1.0;
          _tmpV.copy(e.position);
          _tmpV.x -= (dx / len) * back;
          _tmpV.y -= (dy / len) * back;
          _tmpV.z -= (dz / len) * back;
        } else {
          _tmpV.copy(e.position);
          _tmpV.z += 0.6;
          _tmpV.y -= 0.1;
        }
        // 불꽃 색 — 주황·노랑·흰 랜덤 (엔진 화염 느낌)
        const r = Math.random();
        const flameColor = r < 0.45 ? 0xFF5511   // 주황
                          : r < 0.80 ? 0xFFAA22   // 노랑
                          : 0xFFFFFF;             // 흰 코어
        const sz = 0.65 + Math.random() * 0.4;
        fx.emitTrail(_tmpV, flameColor, sz);
        // 2번째 더 작은 파편 (가운데 코어 강조)
        if (Math.random() < 0.5) {
          fx.emitTrail(_tmpV, 0xFFEEAA, sz * 0.55);
        }
        d._lastTrailAt = now;
        // 윙맨도 trail (c-team 편대)
        if (d.wingmen.length && d.card?.cat === 'c-team' && d.modelRoot) {
          for (const wm of d.wingmen) {
            const wp = wm.getWorldPosition(new THREE.Vector3());
            wp.z += 0.3;
            fx.emitTrail(wp, 0xFFAA22, sz * 0.7);
          }
        }
      }
    }

    // 7) 화면 통과 = miss (FIELD 모드는 통과 없음)
    if (!_fieldMode && e.position.z > CFG.enemy.despawnDistance) {
      const card = d.card;
      e.visible = false; d.active = false; d.card = null;
      d.lockRing.material.opacity = 0;
      if (onMissed) onMissed(card);
    }
  }
}

/**
 * 적중 처리 — HP 차감. HP 남으면 flash·knockback. HP 0이면 죽음 모션 시작 = true 반환
 */
export function damageEnemy(enemy) {
  const d = enemy.userData;
  d.hp -= 1;
  const now = performance.now();
  if (d.hp > 0) {
    // 화이트 플래시
    if (d.modelRoot) applyEmissive(d.modelRoot, 0xffffff, 3.5);
    d.flashUntil = now + 130;
    // 살짝 후퇴 (180ms)
    d.kbUntil = now + 180;
    return false;
  }
  // 격추 — 죽음 모션 시작 (실제 폭발·deactivate는 updateEnemies에서)
  d.dying = true;
  d.dyingStartAt = now;
  d.dyingSpinV = new THREE.Vector3(
    (Math.random() - 0.5) * 14,
    (Math.random() - 0.5) * 14,
    (Math.random() - 0.5) * 14
  );
  d.dyingFallV = new THREE.Vector3(
    (Math.random() - 0.5) * 2.0,
    -1.5 - Math.random() * 1.5,
    (Math.random() - 0.5) * 1.5
  );
  d.cardPlane.visible = false;
  d.lockRing.material.opacity = 0;
  if (d.cocoon) d.cocoon.material.opacity = 0;
  if (d.modelRoot) applyEmissive(d.modelRoot, 0xff7733, 2.0);  // 격추 직후 주황 발광
  return true;  // 죽음 시작
}

export function deactivateEnemy(enemy) {
  enemy.visible = false;
  enemy.userData.active = false;
  enemy.userData.card = null;
  enemy.userData.lockRing.material.opacity = 0;
  if (enemy.userData.modelRoot) {
    enemy.remove(enemy.userData.modelRoot);
    enemy.userData.modelRoot = null;
  }
  // 엔진 화염도 정리 (2026-06-10)
  if (enemy.userData.engineCore) {
    enemy.remove(enemy.userData.engineCore);
    enemy.userData.engineCore.geometry.dispose();
    enemy.userData.engineCore.material.dispose();
    enemy.userData.engineCore = null;
  }
  if (enemy.userData.engineFlame) {
    enemy.remove(enemy.userData.engineFlame);
    enemy.userData.engineFlame.geometry.dispose();
    enemy.userData.engineFlame.material.dispose();
    enemy.userData.engineFlame = null;
  }
}

export function activeEnemies(pool) {
  return pool.filter((e) => e.userData.active);
}
