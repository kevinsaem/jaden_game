// MISSION DOGFIGHT — 상수 (M1)
// 모든 튜닝 값은 여기 모음. 개별 모듈은 import해서 사용.

export const CFG = {
  scene: {
    fovDeg: 75,
    near: 0.1,
    far: 500,
    bg: 0x070a14,           // 우주 배경 (살짝 밝게 — 멀리 적기 식별 2026-06-10)
    fogColor: 0x101828,     // 안개도 살짝 밝게
    fogDensity: 0.008,      // 0.018→0.008 — 멀리 적기 가시도 20%→48%로 상승
    starCount: 80,
    pixelRatioCap: 1.5,
  },
  cockpit: {
    frameColor: 0x0e1218,
    edgeGlow: 0x3FD7C9,
    crosshair: 0x3FD7C9,
  },
  camera: {
    pos: [0, 0, 0],         // 콕핏 안 1인칭
    look: [0, 0, -1],
    yawSwayDeg: 8,          // 마우스 따라 시선 흔들리는 최대 각
    pitchSwayDeg: 6,
  },
  enemy: {
    poolSize: 24,           // field 모드 — 한 화면에 많이 떠다님
    spawnDistance: 80,      // wave 모드용 (정면에서 다가옴)
    despawnDistance: 8,
    baseSpeed: 6.5,
    speedJitter: 0.4,
    bodyHalf: 0.6,
    spawnAreaXZ: 18,        // wave 모드 좌우 펼침
    spawnHeightRange: [-3, 3.5],
    // field 모드 — 한 번에 다 펼쳐서 떠다님. 가까이·크게 (사장님 3x 요청)
    fieldSpawnXRange: [-18, 18],
    fieldSpawnYRange: [-5, 5],
    fieldSpawnZRange: [-26, -12],     // 멀리 -42 → 가깝게 -12, 부피 좁힘 보정
    fieldTargetCount: 15,             // 가까워졌으니 척수 조금 줄임 (20→15)
    fieldRespawnDelayMs: 1500,
  },
  bullet: {
    poolSize: 20,
    radius: 0.15,
    speed: 60,              // units/sec
    cooldownMs: 600,        // 0.6s
    lifeMs: 1400,           // 발사 후 자동 회수
  },
  collision: {
    hitR: 1.0,              // 2026-06-09: 0.75 → 1.0 (관대함 증가)
    hitRSq: 1.0 * 1.0,
  },
  // 조준 보조 (2026-06-09 추가) — 정면 아니어도 콘 안에 표적 있으면 자동 스냅
  aimAssist: {
    enabled: true,
    coneDeg: 18,            // 조준 콘 반각 (±18°)
    maxDist: 80,            // 이 거리 안 표적만 보조
    minDist: 0.5,           // 너무 가까운 건 제외 (불릿이 안에 있음)
  },
  lock: {
    holdMs: 400,            // 0.4초 머물면 락온
    losMaxAngleDeg: 25,     // 시야 밖으로 25도 넘어가면 해제
  },
  session: {
    classMinutesDefault: 90,
    classMinutesHighSchool: 150,
    autoNoteMinutes: 5,
    waves: 3,
    enemiesPerWave: [3, 4, 5], // 합 12대 = 풀 한도
    waveGapMs: 1500,
  },
  ui: {
    timeWarnPct: 0.6,       // 60%+ 골드
    timeDangerPct: 0.8,     // 80%+ 레드
  },
};
