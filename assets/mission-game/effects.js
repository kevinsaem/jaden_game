// MISSION DOGFIGHT — 폭발 이펙트 (Kenney Particle Pack 2026-06-10)
// 텍스처 스프라이트 기반: 진짜 화염·연기·스파크 PNG
import * as THREE from 'three';

const RING_LIFE_MS = 480;
const SHARD_LIFE_MS = 850;
const TRAIL_LIFE_MS = 520;
const TRAIL_EMIT_MS = 50;

const FX_BASE = 'assets/mission-game/textures/fx/';
const _texLoader = new THREE.TextureLoader();

function loadFxTex(name, colorSpace = THREE.SRGBColorSpace) {
  const t = _texLoader.load(FX_BASE + name);
  t.colorSpace = colorSpace;
  t.minFilter = THREE.LinearFilter;
  t.magFilter = THREE.LinearFilter;
  return t;
}

export function createEffectSystem(scene) {
  // ── 텍스처 로드 (Kenney Particle Pack PNG) ──
  const TEX = {
    spark:    loadFxTex('spark_05.png'),
    fire:     loadFxTex('fire_01.png'),
    flame:    loadFxTex('flame_03.png'),
    smoke:    loadFxTex('smoke_05.png'),
    light:    loadFxTex('light_01.png'),
    flare:    loadFxTex('flare_01.png'),
    muzzle:   loadFxTex('muzzle_01.png'),
  };

  // ── Ring 풀 — 충격파 ──
  const rings = [];
  for (let i = 0; i < 8; i++) {
    const m = new THREE.Mesh(
      new THREE.RingGeometry(0.3, 0.45, 32),
      new THREE.MeshBasicMaterial({
        color: 0xFFAA44, transparent: true, opacity: 0,
        side: THREE.DoubleSide,
      })
    );
    m.visible = false;
    m.userData = { active: false, spawnedAt: 0 };
    scene.add(m);
    rings.push(m);
  }

  // ── 파편 스프라이트 풀 — 화염 폭발 (Kenney fire/flame 텍스처) ──
  const shards = [];
  for (let i = 0; i < 64; i++) {
    const sprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: TEX.fire,
        color: 0xffffff,
        transparent: true,
        opacity: 0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    sprite.visible = false;
    sprite.userData = {
      active: false, spawnedAt: 0,
      vel: new THREE.Vector3(),
      rotV: 0,
      startSize: 1, kind: 'fire',
    };
    scene.add(sprite);
    shards.push(sprite);
  }

  // ── 트레일 스프라이트 풀 — 엔진 화염·연기 ──
  const trails = [];
  for (let i = 0; i < 128; i++) {
    const sprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: TEX.spark,
        color: 0xffffff,
        transparent: true,
        opacity: 0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    sprite.visible = false;
    sprite.userData = {
      active: false, spawnedAt: 0,
      startSize: 1, kind: 'spark',
      drift: new THREE.Vector3(),
    };
    scene.add(sprite);
    trails.push(sprite);
  }

  function explode(pos, color = 0xFF7733) {
    const now = performance.now();
    // ring
    const ring = rings.find(r => !r.userData.active);
    if (ring) {
      ring.position.copy(pos);
      ring.scale.set(0.4, 0.4, 0.4);
      ring.lookAt(0, pos.y, pos.z + 1);
      ring.material.color.setHex(color);
      ring.material.opacity = 1;
      ring.visible = true;
      ring.userData.active = true;
      ring.userData.spawnedAt = now;
    }
    // 파편 — 화염·연기 혼합 (12개로 강화)
    let count = 0;
    for (const s of shards) {
      if (s.userData.active) continue;
      s.position.copy(pos);
      const speed = 3 + Math.random() * 4;
      s.userData.vel.set(
        (Math.random() - 0.5) * 2,
        (Math.random() - 0.5) * 1.5 + 0.5,
        (Math.random() - 0.5) * 2 + 0.5,
      ).normalize().multiplyScalar(speed);
      s.userData.rotV = (Math.random() - 0.5) * 6;
      s.userData.startSize = 1.0 + Math.random() * 1.2;
      s.scale.set(s.userData.startSize, s.userData.startSize, 1);
      s.material.rotation = Math.random() * Math.PI * 2;
      // 50% 화염, 30% 플레임, 20% 연기 (다양한 텍스처 믹스)
      const r = Math.random();
      if (r < 0.5) {
        s.material.map = TEX.fire;
        s.material.color.setHex(0xFFCC44);
        s.userData.kind = 'fire';
      } else if (r < 0.8) {
        s.material.map = TEX.flame;
        s.material.color.setHex(0xFF7733);
        s.userData.kind = 'flame';
      } else {
        s.material.map = TEX.smoke;
        s.material.color.setHex(0x444444);
        s.material.blending = THREE.NormalBlending;  // 연기는 일반 블렌딩
        s.userData.kind = 'smoke';
      }
      s.material.opacity = 1;
      s.material.needsUpdate = true;
      s.visible = true;
      s.userData.active = true;
      s.userData.spawnedAt = now;
      count++;
      if (count >= 12) break;
    }
    // 중심 큰 플래시 (light 텍스처, 빠르게 사라짐)
    const flash = trails.find(x => !x.userData.active);
    if (flash) {
      flash.position.copy(pos);
      flash.material.map = TEX.light;
      flash.material.color.setHex(0xFFEEAA);
      flash.material.blending = THREE.AdditiveBlending;
      flash.material.opacity = 1;
      flash.material.needsUpdate = true;
      flash.userData.startSize = 4 + Math.random() * 2;
      flash.scale.set(flash.userData.startSize, flash.userData.startSize, 1);
      flash.userData.kind = 'flash';
      flash.userData.drift.set(0, 0, 0);
      flash.userData.active = true;
      flash.userData.spawnedAt = now;
      flash.visible = true;
    }
  }

  function emitTrail(pos, color = 0xFFAA44, size = 1.0) {
    const t = trails.find(x => !x.userData.active);
    if (!t) return;
    t.position.copy(pos);
    // 색이 어두우면(연기) smoke 텍스처, 밝으면 spark/light
    const isSmoke = ((color >> 16) & 0xff) < 0x80 && ((color >> 8) & 0xff) < 0x80;
    if (isSmoke) {
      t.material.map = TEX.smoke;
      t.material.blending = THREE.NormalBlending;
      t.userData.kind = 'smoke';
    } else {
      t.material.map = Math.random() < 0.5 ? TEX.spark : TEX.light;
      t.material.blending = THREE.AdditiveBlending;
      t.userData.kind = 'spark';
    }
    t.material.color.setHex(color);
    t.material.opacity = 0.9;
    t.material.rotation = Math.random() * Math.PI * 2;
    t.material.needsUpdate = true;
    t.scale.set(size, size, 1);
    t.userData.startSize = size;
    t.userData.drift.set(
      (Math.random() - 0.5) * 0.3,
      Math.random() * 0.4 + (isSmoke ? 0.3 : 0),
      (Math.random() - 0.5) * 0.3,
    );
    t.userData.active = true;
    t.userData.spawnedAt = performance.now();
    t.visible = true;
  }

  function update(dtSec) {
    const now = performance.now();
    // trails — 위로 살짝 떠오르며 사라짐 (연기 느낌)
    for (const t of trails) {
      if (!t.userData.active) continue;
      const lifeMs = t.userData.kind === 'flash' ? 220 : TRAIL_LIFE_MS;
      const k = (now - t.userData.spawnedAt) / lifeMs;
      if (k >= 1) {
        t.visible = false; t.userData.active = false; continue;
      }
      // 드리프트 (위로 천천히)
      t.position.addScaledVector(t.userData.drift, dtSec);
      // 크기 (연기는 커지면서 사라짐, 스파크는 작아짐)
      let scaleK;
      if (t.userData.kind === 'smoke') {
        scaleK = 1 + k * 0.8;
      } else if (t.userData.kind === 'flash') {
        scaleK = 1 + k * 1.5;
      } else {
        scaleK = 1 - k * 0.6;
      }
      const s = t.userData.startSize * scaleK;
      t.scale.set(s, s, 1);
      t.material.opacity = (t.userData.kind === 'smoke' ? 0.6 : 0.9) * (1 - k);
    }
    // rings
    for (const r of rings) {
      if (!r.userData.active) continue;
      const t = (now - r.userData.spawnedAt) / RING_LIFE_MS;
      if (t >= 1) {
        r.visible = false; r.userData.active = false; continue;
      }
      const sc = 0.4 + t * 4.5;
      r.scale.set(sc, sc, sc);
      r.material.opacity = 1 - t;
    }
    // shards — 화염 파편 (회전 + 중력 + 페이드)
    for (const s of shards) {
      if (!s.userData.active) continue;
      const t = (now - s.userData.spawnedAt) / SHARD_LIFE_MS;
      if (t >= 1) {
        s.visible = false; s.userData.active = false; continue;
      }
      s.position.addScaledVector(s.userData.vel, dtSec);
      s.userData.vel.y -= 3.0 * dtSec;
      s.material.rotation += s.userData.rotV * dtSec;
      // 크기는 약간 커지면서 페이드 (폭발이 퍼지는 효과)
      const sc = s.userData.startSize * (1 + t * 0.6);
      s.scale.set(sc, sc, 1);
      s.material.opacity = 1 - t;
    }
  }

  return { explode, emitTrail, update, TRAIL_EMIT_MS, TEX };
}
