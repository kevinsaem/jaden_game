// MISSION DOGFIGHT — 적기 GLTF 모델 매핑 + 프리로더 (M2 2차)
// Kenney Space Kit (CC0) — 8 craft를 8 카테고리에 매핑
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

// 카테고리 → glTF 파일 + 표준 크기 스케일
// 2026-06-10: Kenney 저폴리곤 → Quaternius Ultimate Spaceships (CC0) 헤비 함정 교체.
// gltf 파일에 텍스처 base64 임베드 — 단독 파일로 동작. PBR 머터리얼 풍부.
export const MODEL_MAP = {
  'c-code':     { file: 'Spitfire.gltf',     scale: 0.32 },  // 정찰·빠름
  'c-build':    { file: 'Dispatcher.gltf',   scale: 0.30 },  // 운송·작업
  'c-creat':    { file: 'Pancake.gltf',      scale: 0.35 },  // 독특·디스크형
  'c-train':    { file: 'Bob.gltf',          scale: 0.32 },  // 균형 기본
  'c-mentor':   { file: 'Imperial.gltf',     scale: 0.28 },  // 제국 지휘함
  'c-team':     { file: 'Striker.gltf',      scale: 0.32 },  // 공격기
  'c-textbook': { file: 'Executioner.gltf',  scale: 0.28 },  // 묵직한 대형
  'c-plaza':    { file: 'Omen.gltf',         scale: 0.32 },  // 신비로운 형태
};

const BASE = 'assets/mission-game/models/';

// 로드된 원본 (Scene)
const _loaded = {};

/**
 * 8개 GLB를 모두 프리로드.
 * @param {Function} onProgress (loaded, total)
 */
export async function preloadModels(onProgress) {
  const loader = new GLTFLoader();
  const entries = Object.entries(MODEL_MAP);
  let done = 0;
  await Promise.all(entries.map(([cat, info]) =>
    new Promise((resolve, reject) => {
      loader.load(
        BASE + info.file,
        (gltf) => {
          _loaded[cat] = gltf.scene;
          done++;
          if (onProgress) onProgress(done, entries.length);
          resolve();
        },
        undefined,
        (err) => {
          console.warn('[GLTF load 실패]', cat, info.file, err);
          done++;
          if (onProgress) onProgress(done, entries.length);
          resolve(); // 부분 실패해도 진행
        }
      );
    })
  ));
}

/**
 * 카테고리에 맞는 모델 인스턴스 (clone). 없으면 null.
 */
export function getModelInstance(cat) {
  const src = _loaded[cat];
  if (!src) return null;
  const info = MODEL_MAP[cat];
  const cloned = src.clone(true);
  // 재질도 clone (적기마다 색·발광 다르게 줄 수 있도록)
  cloned.traverse((obj) => {
    if (obj.isMesh && obj.material) {
      obj.material = obj.material.clone();
    }
  });
  cloned.scale.set(info.scale, info.scale, info.scale);
  return cloned;
}
